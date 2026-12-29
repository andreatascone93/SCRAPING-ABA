"""Prova dal vivo di «Con te presente» in un browser vero (di serie il motore di Safari), su dati provvisori: niente
di quello che c'è in Postilla viene toccato, video e immagini finiscono in una cartella che poi sparisce.

    uv run --with playwright python tests/dal_vivo_presenza_pagina.py [--motore webkit|chromium|firefox] [--scatti cartella]
                                    [--voce] [--ascolto vero] [--modello rapida|accurata|prova] [--modelli cartella]
                                    [--attesa secondi] [--eseguibile browser]

La prima volta il motore va scaricato: `uv run --with playwright python -m playwright install webkit`.

Avvia una seconda Postilla su una porta libera (solo le pagine, Claude simulato) e fa quello che si fa a mano: dal
calendario «Con te presente», lo script da zero, il gobbo, «Video registrato» con due video di prova (una figura
disegnata che "parla", fatti sul momento da `clip_di_prova.py`), il montaggio, la revisione comando per comando,
il reel esportato e riguardato nella pagina, la pagina alle misure dell'iPad, e alla fine la scheda «Reel» di
Divulgazione, dove il reel si ritrova con la sua copertina e si guarda. Per ogni passo scrive che cosa ha
visto; alla fine gli errori comparsi nella pagina. Le schermate restano in `--scatti`. Nella pagina i video
partono senza voce: dal computer non esce niente.

Di serie la voce dei video è fatta di toni e le parole si leggono dal file accanto al video: si prova tutto tranne
il riconoscimento della voce, in un paio di minuti. Con `--voce --ascolto vero` i video parlano con una voce
sintetica (`say` sul Mac) e li ascolta il riconoscimento vero: la prima volta scarica il modello nella cartella dei
dati di Postilla (0,5 GB «rapida», 1,6 GB «accurata»), dove poi resta per l'uso di tutti i giorni. `--modelli` indica
un'altra cartella dei modelli (serve quando la prova gira da una copia del programma che non ha i suoi dati);
`--attesa` quanti secondi aspettare il montaggio (di serie 7 minuti, 40 con l'ascolto vero, che la prima volta scarica).
`--modello prova` usa il modello minimo (75 MB) in una cartella provvisoria che poi sparisce: serve a provare nella
pagina la prima volta per intero, scaricamento compreso, in un paio di minuti. Capisce male l'italiano: qualche
battuta non ritrovata è normale, conta che il lavoro arrivi in fondo e che la pagina dica a che punto è.

Quello che la seconda Postilla scrive (anche gli errori dei suoi lavori) resta in `seconda-postilla.txt` accanto alle
schermate; se un passo non riesce le ultime righe finiscono nel resoconto. Se il montaggio si ferma senza dire
niente, la prova non aspetta la fine del tempo: guarda se la seconda Postilla risponde ancora e le fa scrivere dove
sono i suoi thread.

Non è una prova automatica (il nome non comincia per `test`) e non fa richieste a Claude.
"""
from __future__ import annotations

import json
import os
import re
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RADICE / "app"))
sys.path.insert(0, str(RADICE / "tests"))

MISURE = {"mac": (1440, 900), "ipad-orizzontale": (1180, 820), "ipad-verticale": (820, 1180)}
# che cosa mostra lo schermo di una voce della scheda «Reel»: l'immagine salvata accanto al video, quanto è grande, se
# riempie lo schermo e se dentro c'è un disegno (una copertina vuota avrebbe un colore solo)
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


# --------------------------------------------------------------------------- #
# La seconda Postilla: stesse pagine, dati in una cartella provvisoria
# --------------------------------------------------------------------------- #

def servi(radice: Path, porta: int, modelli: str = "") -> None:
    import faulthandler
    faulthandler.enable()
    if hasattr(signal, "SIGUSR1"):               # a richiesta della prova scrive dove sono i suoi thread
        faulthandler.register(signal.SIGUSR1, all_threads=True)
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
    sistema.apri = lambda *_a, **_k: None        # a video finito la pagina può aprire il Finder: qui no
    sistema.mostra = lambda *_a, **_k: None
    if modelli:                                  # l'ascolto vero: il modello sta (e resta) nei dati veri di Postilla
        import trascrizione
        os.environ["ABA_ASCOLTO_VERO"] = "1"
        trascrizione.cartella_modelli = lambda: Path(modelli)
        trascrizione.MODELLI["prova"] = {"nome": "tiny", "deposito": "Systran/faster-whisper-tiny",
                                         "cartella": "models--Systran--faster-whisper-tiny", "peso": 0.075, "etichetta": "Prova"}
    import uvicorn

    import server
    server.app.router.on_startup.clear()        # solo le pagine: niente report, sorveglianze, aggiornamenti
    lib.allinea_catalogo()
    uvicorn.run(server.app, host="127.0.0.1", port=porta, log_level="warning")


def prepara(radice: Path, modello: str) -> None:
    (radice / "Libreria").mkdir(parents=True)
    (radice / "dati").mkdir()
    (radice / "impostazioni.json").write_text(json.dumps(
        {"report_attivo": False, "divulgazione_profilo": "variabile.indipendente", "presenza_trascrizione": modello},
        ensure_ascii=False), encoding="utf-8")


def porta_libera() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def avvia(radice: Path, porta: int, scatti: Path, modelli: str = "") -> tuple[subprocess.Popen, Path]:
    """La seconda Postilla. Quello che scrive finisce in un file accanto alle schermate: in un tubo che nessuno legge
    i suoi errori andrebbero persi, e a tubo pieno si fermerebbe."""
    registro = scatti / "seconda-postilla.txt"
    with open(registro, "w", encoding="utf-8") as f:
        processo = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--server", str(radice), str(porta), modelli],
                                    stdout=f, stderr=subprocess.STDOUT, env={**os.environ, "PYTHONUNBUFFERED": "1"})
    return processo, registro


def coda(registro: Path, righe: int = 260) -> str:
    try:
        return "\n".join(registro.read_text(encoding="utf-8", errors="replace").splitlines()[-righe:])
    except OSError:
        return ""


def ferma(processo: subprocess.Popen) -> None:
    processo.terminate()
    try:
        processo.wait(timeout=10)
    except subprocess.TimeoutExpired:
        processo.kill()


def aspetta_server(base: str, processo: subprocess.Popen, secondi: int = 60) -> bool:
    for _ in range(secondi * 2):
        if processo.poll() is not None:
            return False
        try:
            with urllib.request.urlopen(base + "/divulgazione/presente", timeout=3) as r:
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


# quanti colori diversi ci sono in una tela (una tela vuota ne ha uno) e un'impronta di quello che mostra
TELA = """sel => { const c = document.querySelector(sel), x = c.getContext("2d");
    const d = x.getImageData(0, 0, c.width, c.height).data, visti = new Set(); let somma = 0;
    for (let i = 0; i < d.length; i += 4 * 97) { visti.add(d[i] + "," + d[i + 1] + "," + d[i + 2]); somma = (somma * 31 + d[i] + d[i + 1] * 3 + d[i + 2] * 7) % 1000000007; }
    return {misure: c.width + "×" + c.height, colori: visti.size, impronta: somma}; }"""
# i video della pagina partono senza voce: dal computer non deve uscire niente (la voce si controlla nel file)
SENZA_VOCE = """(() => { const parti = HTMLMediaElement.prototype.play;
    HTMLMediaElement.prototype.play = function () { this.muted = true; return parti.apply(this, arguments); }; })()"""
MUOVI = """([sel, v]) => { const el = document.querySelector(sel); el.value = String(v);
    el.dispatchEvent(new Event("input", {bubbles: true})); el.dispatchEvent(new Event("change", {bubbles: true})); }"""


class Prove:
    def __init__(self, page, base: str, radice: Path, scatti: Path, clip: list[dict], ascolto_vero: bool):
        self.page, self.base, self.radice, self.scatti, self.clip, self.ascolto_vero = page, base, radice, scatti, clip, ascolto_vero
        self.pid = ""
        self.esiti: list[dict] = []
        self.processo: subprocess.Popen | None = None        # la seconda Postilla, per chiederle dove si è fermata
        self.attesa = 2400 if ascolto_vero else 420          # con l'ascolto vero c'è anche il modello da scaricare

    # --- attrezzi
    def api(self, percorso: str, dati=None) -> dict:
        return self.page.evaluate(
            """async ([u, d]) => { const r = await fetch(u, d === null ? {} : {method: "POST",
                   headers: {"Content-Type": "application/json"}, body: JSON.stringify(d)});
                 return {stato: r.status, corpo: await r.json().catch(() => null)}; }""", [percorso, dati])

    def stato(self) -> dict:
        return self.api(f"/api/presente/{self.pid}")["corpo"] or {}

    def testo(self, selettore: str) -> str:
        return " ".join((self.page.text_content(selettore) or "").split())

    def scatta(self, nome: str) -> str:
        self.page.screenshot(path=str(self.scatti / f"{nome}.png"))
        return f"{nome}.png"

    def vai(self, secondi: float) -> None:
        self.page.evaluate(MUOVI, ["#p-cursore", secondi])
        self.page.wait_for_timeout(500)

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
    def dal_calendario(self, r: dict, note: list[str]) -> None:
        self.page.goto(f"{self.base}/divulgazione", wait_until="networkidle")
        tasti = [" ".join(t.split()) for t in self.page.locator(".azioni-testa a").all_text_contents()]
        r["tasti_in_testa"] = tasti
        if not any("Con te presente" in t for t in tasti) or not any("Nuovo contenuto" in t for t in tasti):
            note.append("in testa al calendario mancano i due tasti, uno accanto all'altro")
        with self.page.expect_navigation(wait_until="networkidle"):
            self.page.locator(".azioni-testa a", has_text="Con te presente").first.click()
        r["arriva_a"] = self.page.url.replace(self.base, "")
        r["che_cosa"] = [" ".join(t.split())[:40] for t in self.page.locator("#p-tipo [data-tipo] b").all_text_contents()]
        r["da_dove"] = [" ".join(t.split())[:40] for t in self.page.locator("#p-origine [data-origine] b").all_text_contents()]
        if len(r["che_cosa"]) != 4 or len(r["da_dove"]) != 3:
            note.append("le due scelte (che cosa, da dove) non hanno quattro e tre voci")
        r["schermata"] = self.scatta("1-con-te-presente")

    def script(self, r: dict, note: list[str]) -> None:
        self.page.fill("#p-argomento", "Perché il rinforzo negativo non è una punizione")
        self.page.fill("#p-note", "Parto dall'equivoco, poi l'esempio della cintura di sicurezza.")
        inizio = time.monotonic()
        self.page.click("#p-crea")
        self.page.wait_for_url(re.compile(r"/divulgazione/presente/[0-9a-f]{8}"), timeout=90000)
        self.page.wait_for_selector("#p-scene [data-scena]", timeout=30000)
        self.page.wait_for_timeout(900)
        self.pid = re.search(r"presente/([0-9a-f]{8})", self.page.url).group(1)
        r.update(secondi_per_lo_script=round(time.monotonic() - inizio, 1), misura=self.testo("#p-misura"),
                 scene=self.page.locator("#p-scene [data-scena]").count(), risposta=self.testo("#p-risposta")[:160])
        self.vai(13)
        r["tela"] = self.page.evaluate(TELA, "#p-tela")
        if r["tela"]["colori"] < 8:
            note.append("la tela dell'anteprima sembra vuota")
        prima = self.testo("#p-orologio")
        self.page.click("#p-play")
        self.page.wait_for_timeout(1600)
        dopo = self.testo("#p-orologio")
        self.page.click("#p-play")
        r["anteprima_gira"] = f"{prima} → {dopo}"
        if prima == dopo:
            note.append("l'anteprima dello script non si muove")
        # una battuta corretta a mano resta
        campo = self.page.locator("#p-scene textarea").first
        testo = campo.input_value()
        campo.fill(testo + " Davvero.")
        self.page.wait_for_timeout(1800)                     # il salvataggio automatico
        salvate = [b["testo"] for s in self.stato().get("copione", {}).get("scene", []) for b in s["battute"]]
        r["correzione_salvata"] = bool(salvate) and any(x.endswith("Davvero.") for x in salvate)
        if not r["correzione_salvata"]:
            note.append("la battuta corretta a mano non è stata salvata")
        campo.fill(testo)
        self.page.wait_for_timeout(1800)
        r["schermata"] = self.scatta("2-script")
        # il gobbo
        self.page.click("#p-gobbo")
        self.page.wait_for_selector("#p-gobbo-velo:not(.nascosto)", timeout=5000)
        r["gobbo"] = self.testo("#p-gobbo-testo")[:90]
        if not r["gobbo"]:
            note.append("il gobbo è vuoto")
        r["schermata_gobbo"] = self.scatta("3-gobbo")
        self.page.click("#p-gobbo-chiudi")

    def aspetta_il_montaggio(self, secondi: int) -> str:
        """Aspetta la vista del montaggio. Rende "" quando arriva, altrimenti che cosa è andato storto: anche un lavoro
        che si ferma senza dirlo (nella pagina il tempo trascorso smette di avanzare)."""
        fine, visto, da_quando, scattata = time.monotonic() + secondi, None, time.monotonic(), False
        while time.monotonic() < fine:
            if self.page.locator('.p-vista[data-vista="montaggio"]:not(.nascosto)').count():
                return ""
            if self.page.locator("#p-esito-girato.non-riuscito:not(.nascosto)").count():
                return "il montaggio non è riuscito, e la pagina lo dice"
            ora = self.testo("#p-monta-av .tempo") if self.page.locator("#p-monta-av:not(.nascosto) .tempo").count() else None
            if ora and not scattata:                         # com'è la pagina mentre lavora
                scattata = bool(self.scatta("4b-montaggio-in-corso"))
            if ora != visto:
                visto, da_quando = ora, time.monotonic()
            elif ora is None and time.monotonic() - da_quando > 20:
                return "il montaggio non è partito o si è chiuso con un errore"
            elif ora is not None and time.monotonic() - da_quando > 120:
                return f"il lavoro si è fermato senza dire niente (il tempo nella pagina è fermo a «{ora}»)"
            self.page.wait_for_timeout(2000)
        return "il montaggio non arriva"

    def dove_e_ferma(self) -> str:
        """Quando il lavoro si ferma: se la seconda Postilla risponde ancora, e le fa scrivere nel suo registro dove
        sono i suoi thread (lo fa anche se è bloccata del tutto)."""
        try:
            urllib.request.urlopen(self.base + "/api/lavori/nessuno", timeout=5).close()
            risponde = True
        except urllib.error.HTTPError:
            risponde = True                                  # ha risposto che quel lavoro non c'è: è viva
        except OSError:
            risponde = False
        if self.processo is not None and hasattr(signal, "SIGUSR1") and self.processo.poll() is None:
            os.kill(self.processo.pid, signal.SIGUSR1)
            time.sleep(1.5)
        return "la seconda Postilla risponde ancora" if risponde else "la seconda Postilla non risponde più"

    def girato(self, r: dict, note: list[str]) -> None:
        self.page.click("#p-registrato")
        self.page.wait_for_timeout(500)
        risposta = self.api(f"/api/presente/{self.pid}/clip/percorsi", {"percorsi": [c["file"] for c in self.clip]})
        if risposta["stato"] != 200:
            r["errore"] = f"i video non entrano: {risposta['corpo']}"
            return
        self.page.reload(wait_until="networkidle")
        self.page.wait_for_timeout(900)
        r["video"] = [" ".join(t.split())[:80] for t in self.page.locator("#p-clip > *").all_text_contents()]
        r["voce"] = self.testo("#p-voce")[:200]
        if len(r["video"]) != len(self.clip):
            note.append("nell'elenco non ci sono tutti i video indicati")
        r["schermata"] = self.scatta("4-girato")
        inizio = time.monotonic()
        self.page.click("#p-monta")
        fermo = self.aspetta_il_montaggio(self.attesa)
        if fermo:                                            # quello che la pagina dice adesso, non la barra di prima
            dice = self.testo("#p-esito-girato" if self.page.locator("#p-esito-girato:not(.nascosto)").count() else "#p-monta-av")
            r["errore"] = f"{fermo}: {dice[:400]}"
            r["ultimo_avviso"] = self.testo("#toast")[:400]
            r["seconda_postilla"] = self.dove_e_ferma()
            if "risponde ancora" in r["seconda_postilla"]:
                r["produzione"] = json.dumps({k: v for k, v in self.stato().items() if k in ("stato", "clip", "montaggio")},
                                             ensure_ascii=False)[:1200]
            return
        r["secondi_per_montare"] = round(time.monotonic() - inizio, 1)
        self.page.wait_for_timeout(2500)
        m = self.stato().get("montaggio") or {}
        battute = m.get("battute") or {}
        r["battute_ritrovate"] = f"{sum(1 for b in battute.values() if b.get('prese'))} di {len(battute)}"
        r["riprese_per_battuta"] = [len(b.get("prese") or []) for b in battute.values()]
        r["detto_ma_non_usato"] = [a.get("testo", "")[:70] for a in m.get("avanzi") or []]
        if any(not b.get("prese") for b in battute.values()):
            note.append("non tutte le battute sono state ritrovate nel girato")
        if self.ascolto_vero:                                # quello che il riconoscimento ha sentito, da confrontare a occhio
            piano = self.api(f"/api/presente/{self.pid}/piano")["corpo"] or {}
            r["sentito"] = [" ".join(p["w"] for p in b.get("parole") or []) for b in piano.get("battute") or []]

    def revisione(self, r: dict, note: list[str]) -> None:
        r["video_montato"] = self.page.evaluate("""() => { const v = document.querySelector("#p-video");
            return {misure: v.videoWidth + "×" + v.videoHeight, durata: Math.round(v.duration * 100) / 100, pronto: v.readyState,
                    errore: v.error ? v.error.code : null}; }""")
        if r["video_montato"]["errore"] or r["video_montato"]["pronto"] < 2:
            note.append("questo browser non riesce a far vedere il video montato nell'anteprima")
        r.update(tagli=self.page.locator(".p-taglio").count(), orologio=self.testo("#p-orologio"))
        prima = self.testo("#p-orologio")
        self.page.click("#p-play")
        self.page.wait_for_timeout(2000)
        dopo = self.testo("#p-orologio")
        self.page.click("#p-play")
        r["anteprima_gira"] = f"{prima} → {dopo}"
        if prima == dopo:
            note.append("l'anteprima del montaggio non si muove")
        self.vai(9)
        r["schermata_tagli"] = self.scatta("5-tagli")
        # le grafiche: il cursore di titolo e parola chiave sposta il cartellino, senza rimontare
        self.page.click('#p-pannelli [data-pannello="grafiche"]')
        self.vai(1.5)
        in_alto = self.page.evaluate(TELA, "#p-tela")["impronta"]
        self.page.evaluate(MUOVI, ["#p-alto", 1])
        self.page.wait_for_timeout(700)
        in_basso = self.page.evaluate(TELA, "#p-tela")["impronta"]
        r["titolo_spostato"] = in_alto != in_basso
        if not r["titolo_spostato"]:
            note.append("il cursore «Titolo e parola chiave» non sposta niente nell'anteprima")
        r["schermata_titolo_in_basso"] = self.scatta("6-titolo-in-basso")
        self.page.evaluate(MUOVI, ["#p-alto", 0])
        schema = next((s for s in self.page.evaluate("() => [...document.querySelectorAll('#p-scene-barra [data-vai]')].map(b => +b.dataset.vai)")[1:2]), 9)
        self.vai(schema + 3)
        r["schermata_grafiche"] = self.scatta("7-grafiche")
        # il colore: una resa diversa chiede di rimontare, quella di prima no
        self.page.click('#p-pannelli [data-pannello="colore"]')
        self.page.wait_for_timeout(3500)
        rese = self.page.locator("#p-rese [data-resa]")
        r["rese"] = [" ".join(t.split())[:24] for t in rese.all_text_contents()]
        r["provini_caricati"] = self.page.evaluate("() => [...document.querySelectorAll('#p-rese img')].filter(i => i.complete && i.naturalWidth > 0).length")
        if r["provini_caricati"] < 4:
            note.append("non tutti i provini delle rese si vedono")
        scelta = self.page.evaluate("() => (document.querySelector('#p-rese .accesa, #p-rese .acceso') || {dataset: {}}).dataset.resa || ''")
        altra = "inchiostro" if scelta != "inchiostro" else "pastello"
        self.page.click(f'#p-rese [data-resa="{altra}"]')
        self.page.wait_for_timeout(2500)
        r["chiede_di_rimontare"] = self.page.evaluate("() => !document.querySelector('#p-rimonta').classList.contains('nascosto')")
        if not r["chiede_di_rimontare"]:
            note.append("dopo il cambio di resa la pagina non chiede di rimontare")
        inizio = time.monotonic()
        self.page.click("#p-rimonta-ora")
        self.page.wait_for_selector("#p-rimonta.nascosto", state="attached", timeout=420000)
        r["secondi_per_rimontare"] = round(time.monotonic() - inizio, 1)
        self.page.wait_for_timeout(1500)
        self.vai(17)
        r["schermata_colore"] = self.scatta("8-colore")
        # l'inquadratura di un video
        r["inquadrature"] = self.page.locator("#p-inquadrature input[type=range]").count()
        if r["inquadrature"] < 3 * len(self.clip):
            note.append("mancano i cursori dell'inquadratura video per video")

    def esporta(self, r: dict, note: list[str]) -> None:
        import ricava
        self.page.click('#p-pannelli [data-pannello="esporta"]')
        self.page.wait_for_timeout(400)
        self.vai(1.5)
        self.page.click("#p-copertina")
        self.page.wait_for_timeout(400)
        inizio = time.monotonic()
        self.page.click("#p-esporta")
        try:
            self.page.wait_for_selector("#p-finito:not(.nascosto)", timeout=900000)
        except Exception:  # noqa: BLE001
            r["errore"] = "dopo un quarto d'ora il video non c'è: " + self.testo("#p-esporta-av")[:200]
            return
        r["secondi_per_esportare"] = round(time.monotonic() - inizio, 1)
        self.page.wait_for_timeout(1000)
        r["riquadro"] = self.testo("#p-finito")[:260]
        video = self.stato().get("video") or {}
        file = Path(video.get("cartella") or "") / "reel.mp4"
        if not file.exists():
            r["errore"] = f"il file non c'è: {file}"
            return
        if self.radice not in file.parents:
            note.append(f"il video è finito fuori dalla cartella provvisoria: {file}")
        letto = subprocess.run([ricava.ffmpeg()["exe"], "-hide_banner", "-i", str(file)], capture_output=True, text=True, timeout=60).stderr
        r["nel_file"] = [x.strip() for x in letto.splitlines() if re.search(r"Duration:|Stream #", x)]
        r["accanto"] = sorted(x.name for x in file.parent.iterdir())
        r["megabyte"] = round(file.stat().st_size / 1e6, 1)
        riga = next((x for x in r["nel_file"] if "Video:" in x), "")
        note += [cosa for pezzo, cosa in (("h264", "il video non è H.264"), ("1080x1920", "non è 1080×1920"), ("30 fps", "non è a 30 al secondo"),
                                          ("yuv420p(tv, bt709", "i colori non sono dichiarati (tv, bt709)")) if pezzo not in riga]
        if not any("Audio:" in x for x in r["nel_file"]):
            note.append("nel reel manca la voce")
        # il riquadro del reel pronto, prima del «play»: la copertina, non un rettangolo nero (com'era nel motore di Safari)
        r["immagine_ferma"] = self.page.evaluate("""async () => {
            const v = document.querySelector("#p-finito video"), dove = v && v.getAttribute("poster");
            if (!dove) return {manca: true};
            const r = await fetch(dove), dati = new Uint8Array(await r.arrayBuffer());
            const img = await new Promise(fatto => { const i = new Image(); i.onload = () => fatto(i.naturalWidth + "×" + i.naturalHeight);
                                                     i.onerror = () => fatto(""); i.src = dove; });
            return {stato: r.status, tipo: r.headers.get("content-type") || "", kB: Math.round(dati.length / 1000), misure: img}; }""")
        ferma = r["immagine_ferma"]
        if ferma.get("manca") or ferma.get("stato") != 200 or not ferma.get("misure"):
            note.append("il reel pronto non ha la copertina come immagine ferma")
        elif ferma["misure"] != "1080×1920":
            note.append(f"la copertina del reel pronto non è 1080×1920: {ferma['misure']}")
        copia = self.scatti / "reel-di-prova.mp4"
        copia.write_bytes(file.read_bytes())
        r["copia_da_guardare"] = str(copia)
        self.page.evaluate("() => window.scrollTo(0, 0)")
        r["schermata"] = self.scatta("9-reel-pronto")

    def misure(self, r: dict, note: list[str]) -> None:
        r["schermate"] = []
        for nome, (larghezza, altezza) in MISURE.items():
            self.page.set_viewport_size({"width": larghezza, "height": altezza})
            self.page.wait_for_timeout(600)
            vista = self.page.evaluate("""() => { const t = document.querySelector("#p-tela").getBoundingClientRect();
                return {pagina: document.documentElement.scrollWidth, finestra: window.innerWidth,
                        tela: Math.round(t.width) + "×" + Math.round(t.height), tela_da: Math.round(t.left)}; }""")
            r[nome] = vista
            if vista["pagina"] > vista["finestra"] + 1:
                note.append(f"a {larghezza}×{altezza} la pagina esce di lato ({vista['pagina']} punti su {vista['finestra']})")
            r["schermate"].append(self.scatta(f"10-{nome}"))

    def nella_raccolta(self, r: dict, note: list[str]) -> None:
        """La scheda «Reel» di Divulgazione (raccolta.js): il reel appena esportato è lì, con la copertina salvata accanto
        al video (non un video fermo: nel motore di Safari è un riquadro nero), e «Guarda» lo fa partire."""
        self.page.set_viewport_size({"width": MISURE["mac"][0], "height": MISURE["mac"][1]})
        self.page.goto(f"{self.base}/divulgazione/reel", wait_until="networkidle")
        posto = self.page.evaluate("p => window.RACCOLTA.voci.findIndex(x => x.tipo === 'presente' && x.id === p)", self.pid)
        if posto < 0:
            r["errore"] = "il reel di prova non è nella scheda «Reel»"
            return
        qui = f'.rc-voce[data-i="{posto}"]'
        r["voce"] = voce = self.page.evaluate(VOCE_DELLA_RACCOLTA, qui)
        r["testata"] = self.testo(qui + " .rc-tipo")
        if voce["tela"] or voce["video_fermo"] or voce["copertina"] != "1080×1920" or voce["colori"] < 4 or not voce["riempie"]:
            note.append("nella scheda «Reel» il reel non ha come immagine la copertina salvata accanto al video")
        if voce["stato"] != "Video pronto" or not re.fullmatch(r"\d+,\d s", voce["durata"]) or r["testata"] != "Con te presente":
            note.append("nella scheda «Reel» la voce non dice «Con te presente», «Video pronto» e la durata")
        r["schermata"] = self.scatta("11-nella-scheda-reel")
        self.page.click(qui + " .rc-schermo")
        self.page.wait_for_selector("dialog.rc-dialogo[open] video", timeout=10000)
        try:
            self.page.wait_for_function("""() => { const v = document.querySelector("dialog.rc-dialogo video");
                                                   return v.readyState >= 2 && v.currentTime > 0.5; }""", timeout=20000)
        except Exception:  # noqa: BLE001  (quello che non è partito lo dicono i numeri qui sotto)
            pass
        r["guarda"] = visto = self.page.evaluate("""() => { const v = document.querySelector("dialog.rc-dialogo video");
            return {misure: v.videoWidth + "×" + v.videoHeight, durata: Math.round(v.duration * 100) / 100, tempo: Math.round(v.currentTime * 100) / 100,
                    fermo: v.paused, errore: v.error ? v.error.code : null,
                    immagine_ferma: /\\/reel-copertina\\.jpg\\?v=/.test(v.getAttribute("poster") || ""),
                    racconto: document.querySelector(".rc-g-racconto").textContent,
                    tasti: [...document.querySelectorAll(".rc-g-tasti .btn")].map(b => b.textContent.trim())}; }""")
        if visto["errore"] or visto["misure"] != "1080×1920" or visto["tempo"] <= 0.5:
            note.append("nel riquadro «Guarda» della scheda «Reel» il video non è partito")
        if not visto["immagine_ferma"]:
            note.append("nel riquadro «Guarda» il video non tiene la copertina finché non parte")
        if not visto["racconto"].startswith("Video salvato il "):
            note.append("il riquadro «Guarda» non dice quando è stato salvato il video")
        r["schermata_guarda"] = self.scatta("11-nella-scheda-reel-guarda")
        self.page.keyboard.press("Escape")
        self.page.wait_for_function("() => !document.querySelector('dialog.rc-dialogo')", timeout=5000)


def main() -> int:
    if "--server" in sys.argv:
        k = sys.argv.index("--server")
        servi(Path(sys.argv[k + 1]), int(sys.argv[k + 2]), sys.argv[k + 3] if len(sys.argv) > k + 3 else "")
        return 0

    def opzione(nome: str, altrimenti: str = "") -> str:
        return sys.argv[sys.argv.index(nome) + 1] if nome in sys.argv else altrimenti

    motore = opzione("--motore", "webkit")
    ascolto_vero = opzione("--ascolto") == "vero"
    voce = "--voce" in sys.argv or ascolto_vero             # i toni non si riconoscono: con l'ascolto vero serve la voce
    modello = opzione("--modello", "rapida" if ascolto_vero else "accurata")
    scatti = Path(opzione("--scatti") or tempfile.mkdtemp(prefix="postilla-presente-")).expanduser()
    scatti.mkdir(parents=True, exist_ok=True)
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Manca Playwright: lancia la prova con `uv run --with playwright python tests/dal_vivo_presenza_pagina.py`.")
        return 2
    import clip_di_prova
    import libreria as lib
    dei_modelli = opzione("--modelli") or ("" if modello == "prova" else str(lib.DB_PATH.parent / "modelli"))

    with tempfile.TemporaryDirectory() as tmp:
        radice = Path(tmp).resolve()
        prepara(radice, modello)
        # il modello di prova, se non è detto altro, sta nella cartella provvisoria e sparisce con lei
        modelli_veri = str(Path(dei_modelli or radice / "modelli-di-prova").expanduser()) if ascolto_vero else ""
        inizio = time.monotonic()
        clip = clip_di_prova.crea(radice / "girato", voce=voce)
        print(f"Video di prova: {len(clip)} ({', '.join(str(c['durata']) + ' s' for c in clip)}), fatti in {time.monotonic() - inizio:.0f} s; "
              f"voce {'sintetica' if voce else 'a toni'}, ascolto {'vero (modello «' + modello + '»)' if ascolto_vero else 'simulato'}.", flush=True)
        porta = porta_libera()
        base = f"http://127.0.0.1:{porta}"
        processo, registro = avvia(radice, porta, scatti, modelli_veri)
        try:
            if not aspetta_server(base, processo):
                print("La seconda Postilla non parte:\n" + coda(registro))
                return 1
            errori: list[str] = []
            with sync_playwright() as pw:
                eseguibile = opzione("--eseguibile")
                browser = getattr(pw, motore).launch(**({"executable_path": eseguibile} if eseguibile else {}))
                page = browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=2)
                page.on("pageerror", lambda e: errori.append(f"errore nella pagina: {str(e)[:300]}"))
                page.on("console", lambda m: errori.append(f"console: {m.text[:300]}") if m.type == "error" else None)
                page.on("dialog", lambda d: d.accept())
                page.add_init_script(SENZA_VOCE)
                print(f"Browser: {motore} {browser.version}; schermate in {scatti}", flush=True)
                prove = Prove(page, base, radice, scatti, clip, ascolto_vero)
                prove.processo = processo
                prove.attesa = int(opzione("--attesa") or prove.attesa)
                for nome, passo in (("Dal calendario a «Con te presente»", prove.dal_calendario), ("Lo script e il gobbo", prove.script),
                                    ("«Video registrato»: i video e il montaggio", prove.girato), ("La revisione", prove.revisione),
                                    ("Il reel", prove.esporta), ("La pagina su Mac e iPad", prove.misure),
                                    ("Nella scheda «Reel»", prove.nella_raccolta)):
                    prove.fai(nome, passo)
                browser.close()
            print("\nErrori comparsi nella pagina: " + (json.dumps(errori, ensure_ascii=False, indent=1) if errori else "nessuno"))
            riuscite = sum(1 for e in prove.esiti if e["esito"] == "ok")
            if riuscite != len(prove.esiti):
                print(f"\nLe ultime righe scritte dalla seconda Postilla (tutte in {registro}):\n{coda(registro)}")
            print(f"\n{riuscite} passi su {len(prove.esiti)} senza note." + ("" if riuscite == len(prove.esiti) else " Gli altri: "
                  + "; ".join(f"{e['prova']} ({e['esito']})" for e in prove.esiti if e["esito"] != "ok")))
            return 0 if riuscite == len(prove.esiti) and not errori else 1
        finally:
            ferma(processo)


if __name__ == "__main__":
    raise SystemExit(main())
