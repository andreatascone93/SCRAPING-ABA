"""Prova dal vivo della pagina «Reel e storie» in un browser vero (di serie il motore di Safari), su una COPIA dei dati
di Divulgazione: i post veri non vengono toccati, video e immagini finiscono in una cartella provvisoria.

    uv run --with playwright python tests/dal_vivo_ricava_pagina.py [id del post] [--motore webkit|chromium|firefox]
                                    [--scatti cartella] [--bozze /percorso/di/un/bozze.json] [--eseguibile browser]

La prima volta il motore va scaricato: `uv run --with playwright python -m playwright install webkit`.

Avvia una seconda Postilla su una porta libera (solo le pagine: niente report, niente sorveglianza delle cartelle,
niente Finder che si apre, Claude simulato) e fa quello che si fa a mano: dal Banco «Ricava reel», lo scheletro dal post, l'anteprima, il ritmo,
l'esportazione del video riguardato nella pagina, le storie con le loro immagini, la pagina alle misure dell'iPad.
Per ogni passo scrive che cosa ha visto; alla fine gli errori comparsi nella pagina. Le schermate restano in `--scatti`.

Non è una prova automatica (il nome non comincia per `test`) e non fa richieste a Claude.
"""
from __future__ import annotations

import base64
import json
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RADICE / "app"))

SID = "bozze"
MISURE = {"mac": (1440, 900), "ipad-orizzontale": (1180, 820), "ipad-verticale": (820, 1180)}


# --------------------------------------------------------------------------- #
# La seconda Postilla: stesse pagine, dati in una cartella provvisoria
# --------------------------------------------------------------------------- #

def servi(radice: Path, porta: int) -> None:
    os.environ["ABA_MOTORE_SIMULATO"] = "1"
    os.environ.setdefault("ABA_SIMULATO_ATTESA", "0.3")
    import accesso
    import attivita
    import impostazioni
    import libreria as lib
    import motori
    import report
    import sistema

    impostazioni.FILE = radice / "impostazioni.json"
    motori.LOG = attivita.LOG = radice / "logs"
    attivita.FILE = radice / "logs" / "attivita_ia.jsonl"
    lib.LIBRERIA = radice / "Libreria"
    lib.DB_PATH = radice / "dati" / "catalogo.db"
    report.REPORT_DIR = radice / "Report"
    accesso.trova_tailscale = lambda: None
    sistema.apri = lambda *_a, **_k: None        # dopo un salvataggio la pagina apre il Finder: qui no
    import uvicorn

    import server
    server.app.router.on_startup.clear()        # solo le pagine: niente report, sorveglianze, aggiornamenti
    lib.allinea_catalogo()
    uvicorn.run(server.app, host="127.0.0.1", port=porta, log_level="warning")


def prepara(radice: Path, sorgente: Path | None) -> None:
    """Copia in `radice` quello che serve alle pagine: le settimane e le bozze di Divulgazione, le impostazioni."""
    import divulgazione as dv
    import impostazioni

    (radice / "Libreria").mkdir(parents=True)
    (radice / "dati").mkdir()
    if sorgente:
        (radice / "dati" / "divulgazione").mkdir()
        shutil.copy(sorgente, radice / "dati" / "divulgazione" / "bozze.json")
    else:
        shutil.copytree(dv.cartella(), radice / "dati" / "divulgazione", ignore=shutil.ignore_patterns("backup"))
    # delle impostazioni vere solo quelle di Divulgazione (profilo, rubriche, serie, ritmo): non la cartella della libreria
    vere = {k: v for k, v in impostazioni.leggi().items() if k.startswith("divulgazione_")} if impostazioni.FILE.exists() else {}
    (radice / "impostazioni.json").write_text(json.dumps({**vere, "report_attivo": False}, ensure_ascii=False), encoding="utf-8")


def porta_libera() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def aspetta_server(base: str, processo: subprocess.Popen, secondi: int = 60) -> bool:
    for _ in range(secondi * 2):
        if processo.poll() is not None:
            return False
        try:
            with urllib.request.urlopen(base + "/divulgazione/bozze", timeout=3) as r:
                if r.status == 200:
                    return True
        except OSError:
            pass
        time.sleep(0.5)
    return False


# --------------------------------------------------------------------------- #
# Le prove
# --------------------------------------------------------------------------- #

def scrivi(r: dict) -> dict:
    print(json.dumps(r, ensure_ascii=False, indent=1), flush=True)
    return r


def chiudi(r: dict, note: list[str]) -> dict:
    r.update({"esito": "errore" if r.get("errore") else "da guardare" if note else "ok", "note": note})
    return scrivi(r)


def misure_png(file: Path) -> str:
    testa = file.read_bytes()[:24]
    return "%d×%d" % struct.unpack(">II", testa[16:24]) if testa[:8] == b"\x89PNG\r\n\x1a\n" else "non è un PNG"


class Prove:
    def __init__(self, page, base: str, pid: str, radice: Path, scatti: Path):
        self.page, self.base, self.pid, self.radice, self.scatti = page, base, pid, radice, scatti
        self.esiti: list[dict] = []

    # --- attrezzi
    def api(self, percorso: str, dati=None) -> dict:
        return self.page.evaluate(
            """async ([u, d]) => { const r = await fetch(u, d === null ? {} : {method: "POST",
                   headers: {"Content-Type": "application/json"}, body: JSON.stringify(d)});
                 return {stato: r.status, corpo: await r.json().catch(() => null)}; }""", [percorso, dati])

    def stato(self) -> dict:
        return self.api(f"/api/ricava/{SID}/{self.pid}")["corpo"] or {}

    def testo(self, selettore: str) -> str:
        return (self.page.text_content(selettore) or "").strip()

    def scatta(self, nome: str) -> str:
        self.page.screenshot(path=str(self.scatti / f"{nome}.png"))
        return f"{nome}.png"

    def fai(self, nome: str, prova) -> None:
        r: dict = {"prova": nome}
        note: list[str] = []
        try:
            prova(r, note)
        except Exception as e:  # noqa: BLE001  (qui interessa qualunque errore: il passo successivo si prova lo stesso)
            r["errore"] = f"{type(e).__name__}: {str(e).splitlines()[0][:300]}"
            try:
                r["schermata"] = self.scatta("errore-" + re.sub(r"\W+", "-", nome)[:30])
            except Exception:  # noqa: BLE001
                pass
        self.esiti.append(chiudi(r, note))

    # --- i passi
    def dal_banco(self, r: dict, note: list[str]) -> None:
        self.page.goto(f"{self.base}/divulgazione/post/{SID}/{self.pid}", wait_until="networkidle")
        r["tasti"] = [" ".join(t.split()) for t in self.page.locator("a[data-vai]").all_text_contents()]
        if not any("Ricava reel" in t for t in r["tasti"]) or not any("Ricava storie" in t for t in r["tasti"]):
            note.append("nel Banco mancano i due tasti")
        with self.page.expect_navigation(wait_until="networkidle"):
            self.page.locator("a[data-vai]", has_text="Ricava reel").first.click()
        r["arriva_a"] = self.page.url.replace(self.base, "")
        if not r["arriva_a"].endswith("/reel"):
            note.append("«Ricava reel» non porta alla pagina del reel")
        r["titolo_pagina"] = self.page.title()

    def scheletro(self, r: dict, note: list[str]) -> None:
        if self.page.locator("#v-scene .v-scena").count() == 0:
            self.page.click("#v-scheletro")
            self.page.wait_for_selector("#v-scene .v-scena", timeout=20000)
        self.page.wait_for_timeout(800)
        r.update(scene=self.page.locator("#v-scene .v-scena").count(), durata=self.testo("#v-durata"),
                 tempi_delle_scene=self.page.locator("#v-scene .v-quanto").all_text_contents())
        self.page.eval_on_selector("#v-tempo", """el => { el.value = String((+el.max || 1) * 0.3);
                                                           el.dispatchEvent(new Event("input", {bubbles: true})); }""")
        self.page.wait_for_timeout(500)
        tela = self.page.evaluate("""() => { const c = document.querySelector("#v-tela"), x = c.getContext("2d");
            const d = x.getImageData(0, 0, c.width, c.height).data, visti = new Set();
            for (let i = 0; i < d.length; i += 4 * 97) visti.add(d[i] + "," + d[i + 1] + "," + d[i + 2]);
            return {misure: c.width + "×" + c.height, colori: visti.size, png: c.toDataURL("image/png")}; }""")
        (self.scatti / "anteprima-fotogramma.png").write_bytes(base64.b64decode(tela.pop("png").split(",", 1)[1]))
        r["tela"] = tela
        if tela["colori"] < 12:
            note.append("la tela dell'anteprima sembra vuota")
        prima = self.testo("#v-orologio")
        self.page.click("#v-play")
        self.page.wait_for_timeout(1600)
        dopo = self.testo("#v-orologio")
        self.page.click("#v-play")
        r["anteprima_gira"] = f"{prima} → {dopo}"
        if prima == dopo:
            note.append("l'anteprima non si muove")
        r["schermata"] = self.scatta("1-reel")

    def ritmo(self, r: dict, note: list[str]) -> None:
        disteso = self.testo("#v-durata")
        self.page.click('.v-ritmo-capi button[data-ritmo="0.8"]')
        self.page.wait_for_timeout(500)
        serrato = self.testo("#v-durata")
        self.page.fill("#v-scene .v-scena:nth-child(2) .v-sec", "8")
        self.page.wait_for_timeout(500)
        a_mano = self.page.locator("#v-scene .v-scena:nth-child(2) .v-quanto").text_content()
        for _ in range(2):                                  # due modifiche, due «Annulla»: si torna com'era
            self.page.click("#v-annulla")
            self.page.wait_for_timeout(300)
        self.page.wait_for_timeout(1300)                     # il salvataggio automatico
        r.update(disteso=disteso, serrato=serrato, seconda_scena_a_8_secondi=a_mano, dopo_annulla=self.testo("#v-durata"),
                 salvato=self.testo("#v-salvato"))
        if disteso == serrato:
            note.append("il ritmo non cambia la durata")
        if r["dopo_annulla"] != disteso:
            note.append("«Annulla» non riporta alla durata di prima")

    def esporta(self, r: dict, note: list[str]) -> None:
        import ricava
        inizio = time.monotonic()
        self.page.click("#v-esporta")
        video: dict = {}
        while time.monotonic() - inizio < 300 and not video.get("il"):
            self.page.wait_for_timeout(500)
            video = self.stato().get("video") or {}
        r["secondi_per_esportare"] = round(time.monotonic() - inizio, 1)
        if not video.get("il"):
            r["errore"] = "dopo cinque minuti il video non c'è: " + self.testo("#v-esporta-av")[:200]
            return
        self.page.wait_for_selector("#v-video:not(.nascosto)", timeout=20000)
        r.update(sul_post={k: video.get(k) for k in ("file", "durata", "peso", "superato")}, riquadro=" ".join(self.testo("#v-video").split())[:260])
        file = Path(video["cartella"]) / "reel.mp4"
        if self.radice not in file.parents:
            note.append(f"il video è finito fuori dalla cartella provvisoria: {file}")
        letto = subprocess.run([ricava.ffmpeg()["exe"], "-hide_banner", "-i", str(file)], capture_output=True, text=True, timeout=60).stderr
        r["nel_file"] = [x.strip() for x in letto.splitlines() if re.search(r"Duration:|Stream #", x)]
        r["accanto"] = sorted(x.name for x in file.parent.iterdir())
        riga = next((x for x in r["nel_file"] if "Video:" in x), "")
        note += [cosa for pezzo, cosa in (("h264", "il video non è H.264"), ("1080x1920", "non è 1080×1920"), ("30 fps", "non è a 30 al secondo"),
                                          ("yuv420p(tv, bt709", "i colori non sono dichiarati (tv, bt709)")) if pezzo not in riga]
        self.page.locator("#v-video .btn").first.click()     # «Guarda il video»
        self.page.wait_for_timeout(3000)
        r["nella_pagina"] = self.page.evaluate("""() => { const v = document.querySelector("#v-video video");
            return v ? {misure: v.videoWidth + "×" + v.videoHeight, durata: Math.round(v.duration * 100) / 100,
                        tempo: Math.round(v.currentTime * 100) / 100, pronto: v.readyState, errore: v.error ? v.error.code : null} : null; }""")
        visto = r["nella_pagina"] or {}
        if visto.get("errore") or not (visto.get("misure") or "").startswith("1080"):
            note.append("questo browser di prova non fa vedere il video nella pagina (il file è a posto se le righe sopra tornano)")
        self.page.eval_on_selector(".v-telefono", "el => { el.scrollTop = el.scrollHeight; }")
        self.page.wait_for_timeout(300)
        r["schermata"] = self.scatta("2-video")

    def storie(self, r: dict, note: list[str]) -> None:
        self.page.click('[data-scheda="storie"]')
        self.page.wait_for_timeout(500)
        for tasto in self.page.locator("#v-st-nuove button").all():
            tasto.click()
            self.page.wait_for_timeout(250)
        r["aggiunte"] = self.page.locator(".v-storia header b").all_text_contents()
        self.page.click("#v-st-chiedi")                      # Claude è simulato: frasi di prova
        self.page.wait_for_selector("#v-st-proposta:not(.nascosto)", timeout=40000)
        self.page.click("#v-st-proposta .btn.primario")      # «Tienile tutte»
        self.page.wait_for_timeout(900)
        postilla = self.page.locator(".v-storia", has=self.page.locator("header b", has_text="Postilla")).locator(".v-campo.serve textarea")
        if postilla.count():                                 # la postilla si scrive a mano
            postilla.first.fill("Una frase di prova con l'[[evidenziatore]].")
        else:
            note.append("non trovo il campo della postilla")
        self.page.wait_for_timeout(1300)
        r["storie_sul_post"] = len(self.stato().get("storie") or [])
        if r["storie_sul_post"] != len(r["aggiunte"]):
            note.append("le storie proposte non hanno riempito quelle aggiunte dai modelli")
        self.page.evaluate("() => window.scrollTo(0, 0)")
        r["schermata"] = self.scatta("3-storie")
        self.page.click("#v-st-esporta")
        self.page.wait_for_selector("#v-st-esporta-box:not(.nascosto)", timeout=60000)
        r["tasti"] = [" ".join(t.split()) for t in self.page.locator("#v-st-esporta-box .d-esporta-tasti button").all_text_contents()]
        self.page.locator("#v-st-esporta-box .d-esporta-tasti button", has_text="Salva nella cartella").click()
        self.page.wait_for_timeout(3000)
        immagini = sorted((self.radice / "Divulgazione").rglob("storia-*.png"))
        r["immagini"] = [f"{x.name} {misure_png(x)} {round(x.stat().st_size / 1024)} kB" for x in immagini]
        if len(immagini) != r["storie_sul_post"] or any("1080×1920" not in x for x in r["immagini"]):
            note.append("le immagini salvate non sono una per storia a 1080×1920")
        self.page.click('[data-scheda="reel"]')

    def misure(self, r: dict, note: list[str]) -> None:
        r["schermate"] = []
        for nome, (larghezza, altezza) in MISURE.items():
            self.page.set_viewport_size({"width": larghezza, "height": altezza})
            self.page.wait_for_timeout(600)
            vista = self.page.evaluate("""() => { const t = document.querySelector("#v-tela").getBoundingClientRect();
                return {pagina: document.documentElement.scrollWidth, finestra: window.innerWidth,
                        tela: Math.round(t.width) + "×" + Math.round(t.height), tela_da: Math.round(t.left)}; }""")
            r[nome] = vista
            if vista["pagina"] > vista["finestra"] + 1:
                note.append(f"a {larghezza}×{altezza} la pagina esce di lato ({vista['pagina']} punti su {vista['finestra']})")
            r["schermate"].append(self.scatta(f"4-{nome}"))


def main() -> int:
    if "--server" in sys.argv:
        k = sys.argv.index("--server")
        servi(Path(sys.argv[k + 1]), int(sys.argv[k + 2]))
        return 0

    def opzione(nome: str, altrimenti: str = "") -> str:
        return sys.argv[sys.argv.index(nome) + 1] if nome in sys.argv else altrimenti

    con_valore = {opzione(n) for n in ("--motore", "--scatti", "--bozze", "--eseguibile")}
    argomenti = [a for a in sys.argv[1:] if not a.startswith("--") and a not in con_valore]
    motore = opzione("--motore", "webkit")
    sorgente = Path(opzione("--bozze")) if opzione("--bozze") else None
    scatti = Path(opzione("--scatti") or tempfile.mkdtemp(prefix="postilla-pagina-")).expanduser()
    scatti.mkdir(parents=True, exist_ok=True)
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Manca Playwright: lancia la prova con `uv run --with playwright python tests/dal_vivo_ricava_pagina.py`.")
        return 2

    with tempfile.TemporaryDirectory() as tmp:
        radice = Path(tmp).resolve()
        prepara(radice, sorgente)
        tutte = json.loads((radice / "dati" / "divulgazione" / "bozze.json").read_text(encoding="utf-8"))
        adatti = [p for p in tutte.get("post", []) if p.get("stato") != "idea" and len(p.get("slide") or []) >= 4]
        if not adatti:
            print("Nessun post con almeno quattro schede su cui provare.")
            return 2
        scelto = next((p for p in adatti if argomenti and p["id"] == argomenti[0]), adatti[0])
        for chiave in ("reel", "reel_prima", "reel_proposta", "reel_video", "storie", "storie_proposta"):
            scelto.pop(chiave, None)                         # si parte da un post senza reel né storie
        (radice / "dati" / "divulgazione" / "bozze.json").write_text(json.dumps(tutte, ensure_ascii=False), encoding="utf-8")
        porta = porta_libera()
        base = f"http://127.0.0.1:{porta}"
        registro = open(radice / "server.log", "w", encoding="utf-8")
        processo = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--server", str(radice), str(porta)],
                                    stdout=registro, stderr=subprocess.STDOUT, cwd=str(RADICE))
        errori: list[str] = []
        try:
            if not aspetta_server(base, processo):
                registro.flush()
                print("La Postilla di prova non è partita:\n" + (radice / "server.log").read_text(encoding="utf-8")[-1500:])
                return 2
            with sync_playwright() as pw:
                browser = getattr(pw, motore).launch(**({"executable_path": opzione("--eseguibile")} if opzione("--eseguibile") else {}))
                contesto = browser.new_context(viewport={"width": MISURE["mac"][0], "height": MISURE["mac"][1]})
                # ogni prova parte da un browser nuovo, che non ricorda gli avvisi già visti: qui coprirebbero la pagina
                contesto.add_init_script("""document.addEventListener("DOMContentLoaded", () => { const s = document.createElement("style");
                    s.textContent = "#notifiche{display:none!important}"; document.head.appendChild(s); });""")
                page = contesto.new_page()
                page.on("console", lambda m: errori.append("console: " + m.text[:300]) if m.type == "error" else None)
                page.on("pageerror", lambda e: errori.append("errore nella pagina: " + str(e)[:400]))
                page.on("response", lambda x: errori.append(f"risposta {x.status} {x.url.replace(base, '')}") if x.status >= 400 else None)
                page.on("dialog", lambda d: d.accept())
                scrivi({"post": scelto["id"], "titolo": scelto.get("gancio"), "schede": len(scelto["slide"]), "motore": motore,
                        "versione": browser.version, "schermate_in": str(scatti)})
                p = Prove(page, base, scelto["id"], radice, scatti)
                for nome, prova in (("dal Banco alla pagina", p.dal_banco), ("scheletro e anteprima", p.scheletro),
                                    ("ritmo, durata a mano, Annulla", p.ritmo), ("esportazione del video", p.esporta),
                                    ("storie e loro immagini", p.storie), ("misure della finestra", p.misure)):
                    p.fai(nome, prova)
                browser.close()
        finally:
            processo.terminate()
            try:
                processo.wait(timeout=10)
            except subprocess.TimeoutExpired:
                processo.kill()
            registro.close()
        coda = (radice / "server.log").read_text(encoding="utf-8").strip()
    buone = sum(e["esito"] == "ok" for e in p.esiti)
    print(f"\nERRORI NELLA PAGINA: {len(errori)}" + "".join("\n  " + e for e in errori[:20]))
    if coda:
        print("DAL SERVER DI PROVA:\n" + coda[-1200:])
    print(f"\nRIASSUNTO ({motore}): {buone} prove su {len(p.esiti)} a posto"
          + "".join(f"; esportazione in {e['secondi_per_esportare']} s" for e in p.esiti if e.get("secondi_per_esportare")))
    return 0 if buone == len(p.esiti) and not errori else 1


if __name__ == "__main__":
    sys.exit(main())
