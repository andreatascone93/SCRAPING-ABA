"""Prova dal vivo della pagina «Reel e storie» in un browser vero (di serie il motore di Safari), su una COPIA dei dati
di Divulgazione: i post veri non vengono toccati, video e immagini finiscono in una cartella provvisoria.

    uv run --with playwright python tests/dal_vivo_ricava_pagina.py [id del post] [--motore webkit|chromium|firefox]
                                    [--scatti cartella] [--bozze /percorso/di/un/bozze.json] [--eseguibile browser]

La prima volta il motore va scaricato: `uv run --with playwright python -m playwright install webkit`.

Avvia una seconda Postilla su una porta libera (solo le pagine: niente report, niente sorveglianza delle cartelle,
niente Finder che si apre, Claude simulato) e fa quello che si fa a mano: dal Banco «Ricava reel», lo scheletro dal post, l'anteprima, il ritmo,
le scritte che si scrivono e i loro suoni, l'esportazione del video riguardato nella pagina, le storie con le loro immagini
(la copia del post ha sempre una vignetta in copertina, così si prova anche la storia che la mette in grande),
la pagina alle misure dell'iPad, e alla fine la scheda «Reel» di Divulgazione, dove il reel esportato si ritrova e si guarda
(anche quando è rimasto con il solo video: allora la sua immagine è la copertina salvata accanto al video).
I suoni si provano a volume zero: dal computer non esce niente.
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
# che cosa mostra lo schermo di una voce della raccolta che non si disegna dal copione: l'immagine salvata accanto al
# video, quanto è grande, se riempie lo schermo e se dentro c'è un disegno (una copertina vuota avrebbe un colore solo)
VOCE_DELLA_RACCOLTA = """async s => { const el = document.querySelector(s), im = el && el.querySelector("img.rc-copertina");
    if (im && !im.complete) await new Promise(fatto => { im.onload = im.onerror = fatto; });
    const q = im ? im.getBoundingClientRect() : null, b = el ? el.querySelector(".rc-schermo").getBoundingClientRect() : null;
    let colori = 0;
    if (im && im.naturalWidth) {
        const c = document.createElement("canvas"); c.width = 108; c.height = 192;
        const x = c.getContext("2d", {willReadFrequently: true}); x.drawImage(im, 0, 0, 108, 192);
        const d = x.getImageData(0, 0, 108, 192).data, visti = new Set();
        for (let i = 0; i < d.length; i += 4 * 7) visti.add((d[i] >> 4) + "," + (d[i + 1] >> 4) + "," + (d[i + 2] >> 4));
        colori = visti.size;
    }
    return {voce: !!el, tela: !!(el && el.querySelector("canvas")), video_fermo: !!(el && el.querySelector(".rc-schermo video")),
            copertina: im ? im.naturalWidth + "×" + im.naturalHeight : "", colori,
            riempie: !!(q && b && q.width >= b.width - 10 && q.height >= b.height - 10),
            stato: el ? el.querySelector(".rc-stato").textContent.trim() : "",
            durata: el ? el.querySelector(".rc-durata").textContent.trim() : ""}; }"""
# la storia «Vignetta» disegnata a grandezza piena, e la stessa su un post senza vignetta: il disegno deve esserci
# (più inchiostro che con il solo testo) e niente deve restare tagliato
STORIA_CON_LA_VIGNETTA = """storia => { const D = window.DIVULGA, V = window.Verticale;
    const o = {colore: D.post.colore, post: D.post, pillola: D.testata.pillola, serie: D.testata.serie};
    const inchiostro = cv => { const d = cv.getContext("2d", {willReadFrequently: true}).getImageData(0, 0, cv.width, cv.height).data;
        let n = 0; for (let i = 0; i < d.length; i += 16) if (d[i] + d[i + 1] + d[i + 2] < 240) n++; return n; };
    const con = document.createElement("canvas"), senza = document.createElement("canvas");
    const r = V.disegnaStoria(con, storia, o, 1, {}), r2 = V.disegnaStoria(senza, storia, {...o, post: {...D.post, disegno: ""}}, 1, {});
    return {misure: con.width + "×" + con.height, tagliato: r.tagliato, senza_vignetta: r.senza_vignetta,
            inchiostro: inchiostro(con), col_solo_testo: inchiostro(senza), avviso_se_manca: r2.senza_vignetta}; }"""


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
        self.copertina_detta = ""                            # «al secondo …», come lo dice la pagina del reel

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

    def ferma_anteprima(self) -> None:
        if (self.page.get_attribute("#v-play", "aria-label") or "").startswith("Ferma"):
            self.page.click("#v-play")

    def suoni(self, r: dict, note: list[str]) -> None:
        """Le registrazioni si caricano, l'anteprima suona al passo delle immagini, le scelte si salvano col copione."""
        self.page.wait_for_function("() => window.Suoni && window.Suoni.pronto()", timeout=30000)
        r["registrazioni"] = self.page.evaluate("() => window.Suoni.famiglie()")
        if sum(r["registrazioni"].values()) < 30 or len(r["registrazioni"]) < 9:
            note.append("non tutte le registrazioni dei suoni si sono caricate")
        r["scelte"] = {k: (self.stato().get("reel") or {}).get(k) for k in ("scrittura", "pagina", "suoni")}
        self.page.eval_on_selector("#v-tempo", """el => { el.value = "0"; el.dispatchEvent(new Event("input", {bubbles: true})); }""")
        self.page.click("#v-play")
        self.page.wait_for_timeout(2000)
        r["anteprima"] = self.page.evaluate("""() => { const a = window.Suoni.orologio();
            return {audio: a == null ? null : Math.round(a * 100) / 100, immagini: +document.querySelector("#v-tempo").value}; }""")
        self.page.click("#v-play")
        a = r["anteprima"]
        if a["audio"] is None:
            note.append("in questo browser i suoni dell'anteprima non partono (l'anteprima gira muta)")
        elif abs(a["audio"] - a["immagini"]) > 0.15:
            note.append("nell'anteprima suoni e immagini non vanno insieme")
        # la traccia come la monta l'esportazione: quanti suoni, di che famiglie, quanto forte
        r["traccia"] = self.page.evaluate("""async (u) => { const V = window.Verticale, S = window.Suoni;
            const reel = (await (await fetch(u)).json()).reel, lista = V.suoni(reel, {}), per = {};
            lista.forEach(q => { per[q.s] = (per[q.s] || 0) + 1; });
            const tr = await S.traccia(lista, V.durata(reel));
            return {suoni: lista.length, per_famiglia: per, montati: tr ? tr.suoni : 0, secondi: Math.round(V.durata(reel) * 10) / 10,
                    picco_db: tr ? Math.round(200 * Math.log10(tr.picco)) / 10 : null, peso: tr ? tr.blob.size : 0}; }""",
                                          f"/api/ricava/{SID}/{self.pid}")
        t = r["traccia"]
        if not t["suoni"] or t["montati"] != t["suoni"]:
            note.append("la traccia audio non contiene tutti i suoni del reel")
        elif t["picco_db"] is None or not -12 < t["picco_db"] <= -0.9:
            note.append(f"il picco della traccia è fuori misura ({t['picco_db']} dB)")
        # le scelte: un altro modo di scrivere cambia la durata e si salva; poi tutto torna com'era
        # (un reel nuovo parte dalle ultime scelte fatte: qui si parte comunque da «macchina e matita»)
        self.page.click('#v-scritture button[data-scrittura="mista"]')
        self.page.wait_for_timeout(1500)
        self.ferma_anteprima()
        prima = self.testo("#v-durata")
        self.page.click('#v-scritture button[data-scrittura="intera"]')
        self.page.wait_for_timeout(1500)
        self.ferma_anteprima()
        r["durata"] = {"macchina e matita": prima, "scritte intere": self.testo("#v-durata")}
        salvata = (self.stato().get("reel") or {}).get("scrittura")
        if salvata != "intera":
            note.append(f"la scelta «Intere» non si è salvata (sul copione: {salvata})")
        if prima == r["durata"]["scritte intere"]:
            note.append("il modo di scrivere non cambia la durata")
        self.page.click('#v-scritture button[data-scrittura="mista"]')
        self.page.wait_for_timeout(1500)
        self.ferma_anteprima()
        if self.testo("#v-durata") != prima:                # scegliere come si scrive non deve toccare il ritmo
            note.append(f"tornando a «macchina e matita» la durata non è più quella di prima: {self.testo('#v-durata')} contro {prima}")
        self.page.eval_on_selector("#v-tempo", """el => { el.value = String((+el.max || 1) * 0.42);
                                                           el.dispatchEvent(new Event("input", {bubbles: true})); }""")
        self.page.wait_for_timeout(400)
        r["schermata"] = self.scatta("1b-scritte-e-suoni")

    def ritmo(self, r: dict, note: list[str]) -> None:
        self.page.click('.v-ritmo-capi button[data-ritmo="1"]')    # il ritmo di partenza è l'ultimo scelto: qui si parte da «Disteso»
        self.page.wait_for_timeout(500)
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
        r.update(sul_post={k: video.get(k) for k in ("file", "durata", "peso", "superato", "suoni")}, riquadro=" ".join(self.testo("#v-video").split())[:260])
        self.copertina_detta = r["copertina"] = " ".join(self.testo("#v-copertina-dice").split())
        file = Path(video["cartella"]) / "reel.mp4"
        if self.radice not in file.parents:
            note.append(f"il video è finito fuori dalla cartella provvisoria: {file}")
        letto = subprocess.run([ricava.ffmpeg()["exe"], "-hide_banner", "-i", str(file)], capture_output=True, text=True, timeout=60).stderr
        r["nel_file"] = [x.strip() for x in letto.splitlines() if re.search(r"Duration:|Stream #", x)]
        r["accanto"] = sorted(x.name for x in file.parent.iterdir())
        sentito = subprocess.run([ricava.ffmpeg()["exe"], "-hide_banner", "-i", str(file), "-map", "0:a:0", "-af", "volumedetect", "-f", "null", "-"],
                                 capture_output=True, text=True, timeout=120).stderr
        r["audio_nel_file"] = {k: float(v) for k, v in re.findall(r"(mean_volume|max_volume): (-?[\d.]+) dB", sentito)}
        if not video.get("suoni"):
            note.append("il video è uscito senza la traccia dei suoni")
        elif not -12 < r["audio_nel_file"].get("max_volume", -99) <= -0.5:
            note.append("la traccia dei suoni nel video è fuori misura (o muta)")
        riga = next((x for x in r["nel_file"] if "Video:" in x), "")
        note += [cosa for pezzo, cosa in (("h264", "il video non è H.264"), ("1080x1920", "non è 1080×1920"), ("30 fps", "non è a 30 al secondo"),
                                          ("yuv420p(tv, bt709", "i colori non sono dichiarati (tv, bt709)")) if pezzo not in riga]
        self.page.locator("#v-video .btn").first.click()     # «Guarda il video»
        self.page.wait_for_timeout(3000)
        r["nella_pagina"] = self.page.evaluate("""() => { const v = document.querySelector("#v-video video");
            return v ? {misure: v.videoWidth + "×" + v.videoHeight, durata: Math.round(v.duration * 100) / 100,
                        tempo: Math.round(v.currentTime * 100) / 100, pronto: v.readyState, errore: v.error ? v.error.code : null,
                        con_audio: !v.muted} : null; }""")
        visto = r["nella_pagina"] or {}
        if visto.get("errore") or not (visto.get("misure") or "").startswith("1080"):
            note.append("questo browser di prova non fa vedere il video nella pagina (il file è a posto se le righe sopra tornano)")
        elif video.get("suoni") and not visto.get("con_audio"):
            note.append("«Guarda il video» è partito senza audio: questo browser non lo lascia suonare dopo il tocco")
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
        if r["aggiunte"][:1] != ["Vignetta"]:
            note.append("il primo dei tasti «Aggiungi» non è la vignetta della copertina")
        r["tasto_di_claude"] = " ".join(self.page.inner_text("#v-st-chiedi").split())
        self.page.click("#v-st-chiedi")                      # Claude è simulato: frasi di prova
        self.page.wait_for_selector("#v-st-proposta:not(.nascosto)", timeout=40000)
        r["proposte"] = self.page.locator("#v-st-proposta .v-st-prop > .piccolo").all_text_contents()
        self.page.click("#v-st-proposta .btn.primario")      # «Tienile tutte»
        self.page.wait_for_timeout(900)
        # la vignetta della copertina in grande: la riga di Claude ha preso il posto di quella del modello, e il disegno c'è
        vignetta = next((x for x in self.stato().get("storie") or [] if x.get("formato") == "vignetta"), None)
        if not vignetta:
            note.append("tra le storie tenute non c'è quella con la vignetta")
        else:
            v = r["vignetta"] = {"riga": vignetta.get("testo"), **self.page.evaluate(STORIA_CON_LA_VIGNETTA, vignetta)}
            if "prova" not in (v["riga"] or ""):
                note.append("la vignetta aggiunta dal modello non ha preso la riga scritta da Claude")
            if v["senza_vignetta"] or v["tagliato"] or v["misure"] != "1080×1920" or v["inchiostro"] < v["col_solo_testo"] + 500:
                note.append("la storia con la vignetta esce senza il disegno, o tagliata")
            if not v["avviso_se_manca"]:
                note.append("su un post senza vignetta la storia non dice che il disegno manca")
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

    def raccolta(self, r: dict, note: list[str]) -> None:
        """La scheda «Reel» di Divulgazione: il reel appena esportato è lì con la sua copertina, e «Guarda» lo fa partire."""
        righe_di_schede = """() => new Set([...document.querySelectorAll(".dv-schede a")].map(a => Math.round(a.getBoundingClientRect().top))).size"""
        self.page.set_viewport_size({"width": MISURE["mac"][0], "height": MISURE["mac"][1]})
        self.page.goto(f"{self.base}/divulgazione/reel", wait_until="networkidle")
        self.page.evaluate("() => window.Verticale.pronto.then(() => true)")
        voci = self.page.evaluate("() => window.RACCOLTA.voci.map(x => ({chi: x.pid || x.id, video: !!x.video, copione: !!x.reel}))")
        r["reel_nella_raccolta"] = len(voci)
        posto = next((i for i, x in enumerate(voci) if x["chi"] == self.pid), None)
        if posto is None:
            r["errore"] = "il reel del post di prova non è nella raccolta"
            return
        qui = f'.rc-voce[data-i="{posto}"]'
        # la copertina è disegnata quando sotto compare la durata del reel (la scrive lo stesso passo che disegna)
        self.page.wait_for_function("s => /\\d/.test((document.querySelector(s + ' .rc-durata') || {}).textContent || '')", arg=qui, timeout=15000)
        r["scheda"] = {"stato": self.testo(qui + " .rc-stato"), "durata": self.testo(qui + " .rc-durata"), "testata": self.testo(qui + " .rc-tipo"),
                       "titolo": self.testo(qui + " .rc-titolo")}
        r["copertina"] = self.page.evaluate("""s => { const c = document.querySelector(s + " canvas"), copia = document.createElement("canvas");
            copia.width = c.width; copia.height = c.height;
            const x = copia.getContext("2d", {willReadFrequently: true}); x.drawImage(c, 0, 0);
            const d = x.getImageData(0, 0, c.width, c.height).data, visti = new Set();
            for (let i = 0; i < d.length; i += 4 * 53) visti.add((d[i] >> 4) + "," + (d[i + 1] >> 4) + "," + (d[i + 2] >> 4));
            return {misure: c.width + "×" + c.height, colori: visti.size}; }""", qui)
        if r["copertina"]["colori"] < 4:
            note.append("la copertina disegnata nella raccolta sembra vuota")
        # la copertina che Postilla sceglie da sé è un momento fermo: un centesimo prima e uno dopo il disegno è lo stesso
        # (se qualcosa si stesse scrivendo, o la matita fosse ancora sul foglio, cambierebbe); ed è quella della pagina del reel
        r["copertina"].update(self.page.evaluate("""i => { const x = window.RACCOLTA.voci[i], V = window.Verticale, t = window.Raccolta.copertinaDi(x.reel);
            const disegno = q => { const cv = document.createElement("canvas"); V.disegnaReel(cv, x.reel, q, {colore: x.colore}, .25); return cv.toDataURL(); };
            const qui = disegno(t);
            return {secondo: t.toFixed(1).replace(".", ","), ferma: qui === disegno(t - .01) && qui === disegno(t + .01)}; }""", posto))
        if not r["copertina"]["ferma"]:
            note.append("la copertina scelta da Postilla non è un momento fermo: qualcosa si sta ancora scrivendo, o la matita è sul foglio")
        if self.copertina_detta and f"al secondo {r['copertina']['secondo']} " not in self.copertina_detta + " ":
            note.append(f"la raccolta e la pagina del reel non scelgono la stessa copertina: {r['copertina']['secondo']} contro «{self.copertina_detta}»")
        if r["scheda"]["stato"] != "Video pronto" or not re.fullmatch(r"\d+,\d s", r["scheda"]["durata"]):
            note.append("la scheda del reel non dice «Video pronto» con la sua durata")
        r["schede_in_alto"] = {"voci": [" ".join(t.split()) for t in self.page.locator(".dv-schede a").all_text_contents()],
                               "righe": self.page.evaluate(righe_di_schede)}
        if r["schede_in_alto"]["righe"] != 1 or not any(t == "Reel" for t in r["schede_in_alto"]["voci"]):
            note.append("le schede di Divulgazione non stanno in una riga, o manca «Reel»")
        r["schermata"] = self.scatta("5-raccolta")
        # i tre gruppi: questo reel ha il video, tra quelli «ancora senza» non deve esserci
        self.page.click('#rc-filtri [data-filtro="senza"]')
        nascosto = not self.page.locator(qui).is_visible()
        self.page.click('#rc-filtri [data-filtro="video"]')
        visibile = self.page.locator(qui).is_visible()
        self.page.click('#rc-filtri [data-filtro="tutti"]')
        r["gruppi"] = {"fuori_da_ancora_senza_video": nascosto, "dentro_con_il_video": visibile,
                       "tutti": self.page.locator(".rc-voce:visible").count()}
        if not (nascosto and visibile and r["gruppi"]["tutti"] == len(voci)):
            note.append("i gruppi «Con il video» / «Ancora senza video» non dividono bene i reel")
        # «Guarda»: il video esportato parte nel riquadro, con il suo audio
        self.page.click(qui + " .rc-schermo")
        self.page.wait_for_selector("dialog.rc-dialogo[open] video", timeout=10000)
        try:
            self.page.wait_for_function("""() => { const v = document.querySelector("dialog.rc-dialogo video");
                                                   return v.readyState >= 2 && v.currentTime > 0.5; }""", timeout=20000)
        except Exception:  # noqa: BLE001  (quello che non è partito lo dicono i numeri qui sotto)
            pass
        r["guarda"] = self.page.evaluate("""() => { const v = document.querySelector("dialog.rc-dialogo video");
            return {misure: v.videoWidth + "×" + v.videoHeight, durata: Math.round(v.duration * 100) / 100, tempo: Math.round(v.currentTime * 100) / 100,
                    fermo: v.paused, con_audio: !v.muted, errore: v.error ? v.error.code : null,
                    racconto: document.querySelector(".rc-g-racconto").textContent,
                    tasti: [...document.querySelectorAll(".rc-g-tasti .btn")].map(b => b.textContent.trim())}; }""")
        visto = r["guarda"]
        if visto["errore"] or not visto["misure"].startswith("1080") or visto["tempo"] <= 0.5:
            note.append("nel riquadro «Guarda» il video non è partito")
        elif not visto["con_audio"]:
            note.append("nel riquadro «Guarda» il video è partito senza audio")
        if not visto["racconto"].startswith("Video salvato il "):
            note.append("il riquadro «Guarda» non dice quando è stato salvato il video")
        r["schermata_guarda"] = self.scatta("5-raccolta-guarda")
        self.page.keyboard.press("Escape")
        self.page.wait_for_function("() => !document.querySelector('dialog.rc-dialogo')", timeout=5000)
        # il copione corretto dopo l'esportazione: la raccolta lo dice e fa scegliere tra il video e il copione di adesso
        adesso = self.stato()["reel"]
        cambiato = json.loads(json.dumps(adesso))
        con_titolo = next((x for x in cambiato["scene"] if x.get("titolo")), cambiato["scene"][0])    # la vignetta d'apertura non ne ha
        con_titolo["titolo"] = (con_titolo.get("titolo") or "Titolo") + " (corretto)"
        self.api(f"/api/ricava/{SID}/{self.pid}/reel/salva", {"reel": cambiato})
        self.page.reload(wait_until="networkidle")
        self.page.evaluate("() => window.Verticale.pronto.then(() => true)")
        self.page.wait_for_function("() => window.Suoni.pronto()", timeout=20000)
        posto = self.page.evaluate("p => window.RACCOLTA.voci.findIndex(x => x.pid === p)", self.pid)
        qui = f'.rc-voce[data-i="{posto}"]'
        r["dopo_una_correzione"] = {"stato": self.testo(qui + " .rc-stato")}
        self.page.click(qui + " .rc-schermo")
        self.page.wait_for_selector("dialog.rc-dialogo[open] .rc-g-scelte", timeout=10000)
        self.page.click('.rc-g-scelte [data-modo="copione"]')
        self.page.wait_for_selector("dialog.rc-dialogo canvas", timeout=10000)
        self.page.wait_for_timeout(1600)
        gira = self.page.evaluate("""() => { const a = window.Raccolta.aperto(), s = a.giro().stato(), audio = window.Suoni.orologio();
            return {gira: s.gira, secondi: Math.round(s.t * 100) / 100, audio: audio == null ? null : Math.round(audio * 100) / 100}; }""")
        r["dopo_una_correzione"]["copione_di_adesso"] = gira
        if r["dopo_una_correzione"]["stato"] != "Video da rifare":
            note.append("dopo una correzione al copione la raccolta non dice «Video da rifare»")
        if not gira["gira"] or gira["secondi"] < 1:
            note.append("«Copione di adesso» non fa girare il reel")
        elif gira["audio"] is None or abs(gira["audio"] - gira["secondi"]) > 0.15:
            note.append("nel riquadro «Guarda» i suoni del copione non stanno al passo delle immagini")
        self.page.keyboard.press("Escape")
        self.page.wait_for_function("() => !document.querySelector('dialog.rc-dialogo') && window.Suoni.orologio() == null", timeout=5000)
        self.api(f"/api/ricava/{SID}/{self.pid}/reel/salva", {"reel": adesso})          # com'era: il video torna quello buono
        # un reel rimasto con il solo video (il copione tolto dalla sua pagina): la sua immagine è la copertina salvata
        # accanto al video, non un video fermo (nel motore di Safari è un riquadro nero), e «Guarda» parte lo stesso
        self.api(f"/api/ricava/{SID}/{self.pid}/reel/togli", {})
        self.page.reload(wait_until="networkidle")
        posto = self.page.evaluate("p => window.RACCOLTA.voci.findIndex(x => x.pid === p)", self.pid)
        qui = f'.rc-voce[data-i="{posto}"]'
        solo = self.page.evaluate(VOCE_DELLA_RACCOLTA, qui)
        r["con_il_solo_video"] = solo
        if not solo["voce"] or solo["tela"] or solo["video_fermo"] or solo["copertina"] != "1080×1920" or solo["colori"] < 4 or not solo["riempie"]:
            note.append("un reel rimasto con il solo video non mostra nella raccolta la copertina salvata accanto al video")
        else:
            self.scatta("5-raccolta-solo-video")
            self.page.click(qui + " .rc-schermo")
            self.page.wait_for_selector("dialog.rc-dialogo[open] video", timeout=10000)
            try:
                self.page.wait_for_function("""() => { const v = document.querySelector("dialog.rc-dialogo video");
                                                       return v.readyState >= 2 && v.currentTime > 0.5; }""", timeout=20000)
            except Exception:  # noqa: BLE001  (quello che non è partito lo dicono i numeri qui sotto)
                pass
            solo["guarda"] = self.page.evaluate("""() => { const v = document.querySelector("dialog.rc-dialogo video");
                return {immagine_ferma: /\\/reel\\/copertina\\?v=/.test(v.getAttribute("poster") || ""), tempo: Math.round(v.currentTime * 100) / 100,
                        errore: v.error ? v.error.code : null}; }""")
            if not solo["guarda"]["immagine_ferma"] or solo["guarda"]["errore"] or solo["guarda"]["tempo"] <= 0.5:
                note.append("di un reel rimasto con il solo video «Guarda» non parte, o non tiene la copertina finché il video non parte")
            self.page.keyboard.press("Escape")
            self.page.wait_for_function("() => !document.querySelector('dialog.rc-dialogo')", timeout=5000)
        self.api(f"/api/ricava/{SID}/{self.pid}/reel/salva", {"reel": adesso})          # e il copione torna al suo posto
        # alle misure dell'iPad: niente esce di lato, le sei schede restano in una riga
        for nome in ("ipad-orizzontale", "ipad-verticale"):
            larghezza, altezza = MISURE[nome]
            self.page.set_viewport_size({"width": larghezza, "height": altezza})
            self.page.reload(wait_until="networkidle")
            self.page.evaluate("() => window.Verticale.pronto.then(() => true)")
            vista = self.page.evaluate("""() => ({pagina: document.documentElement.scrollWidth, finestra: window.innerWidth,
                colonne: getComputedStyle(document.querySelector("#rc-griglia")).gridTemplateColumns.split(" ").length})""")
            vista["righe_di_schede"] = self.page.evaluate(righe_di_schede)
            r[nome] = vista
            if vista["pagina"] > vista["finestra"] + 1:
                note.append(f"a {larghezza}×{altezza} la raccolta esce di lato ({vista['pagina']} punti su {vista['finestra']})")
            if vista["righe_di_schede"] != 1:
                note.append(f"a {larghezza}×{altezza} le schede di Divulgazione vanno su {vista['righe_di_schede']} righe")
            self.scatta(f"5-raccolta-{nome}")
        self.page.set_viewport_size({"width": MISURE["mac"][0], "height": MISURE["mac"][1]})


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
        if not scelto.get("disegno"):
            scelto["disegno"] = "ordine_pizza"               # e con una vignetta in copertina: le storie provano anche quella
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
                # i suoni si provano davvero (l'orologio dell'audio gira, la traccia si monta), ma a volume zero:
                # durante la prova dalle casse del computer non deve uscire niente
                contesto.add_init_script("""(() => {
                    const collega = AudioNode.prototype.connect;
                    AudioNode.prototype.connect = function (dove, ...altro) {
                      if (dove instanceof AudioDestinationNode && !(this.context instanceof OfflineAudioContext)) {
                        const zero = this.context.createGain(); zero.gain.value = 0;
                        collega.call(this, zero); return collega.call(zero, dove, ...altro);
                      }
                      return collega.call(this, dove, ...altro);
                    };
                    const parti = HTMLMediaElement.prototype.play;
                    HTMLMediaElement.prototype.play = function () { this.volume = 0; return parti.call(this); };
                    // e un video che un giorno partisse da solo, senza play(), è a volume zero da quando entra nella pagina
                    new MutationObserver(righe => { for (const r of righe) for (const n of r.addedNodes) {
                      if (n instanceof HTMLMediaElement) n.volume = 0;
                      else if (n.querySelectorAll) n.querySelectorAll("video, audio").forEach(m => { m.volume = 0; });
                    } }).observe(document, {childList: true, subtree: true});
                  })();""")
                page = contesto.new_page()
                page.on("console", lambda m: errori.append("console: " + m.text[:300]) if m.type == "error" else None)
                page.on("pageerror", lambda e: errori.append("errore nella pagina: " + str(e)[:400]))
                page.on("response", lambda x: errori.append(f"risposta {x.status} {x.url.replace(base, '')}") if x.status >= 400 else None)
                page.on("dialog", lambda d: d.accept())
                scrivi({"post": scelto["id"], "titolo": scelto.get("gancio"), "schede": len(scelto["slide"]), "motore": motore,
                        "versione": browser.version, "schermate_in": str(scatti)})
                p = Prove(page, base, scelto["id"], radice, scatti)
                for nome, prova in (("dal Banco alla pagina", p.dal_banco), ("scheletro e anteprima", p.scheletro),
                                    ("scritte e suoni", p.suoni),
                                    ("ritmo, durata a mano, Annulla", p.ritmo), ("esportazione del video", p.esporta),
                                    ("storie e loro immagini", p.storie), ("misure della finestra", p.misure),
                                    ("la raccolta dei reel", p.raccolta)):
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
