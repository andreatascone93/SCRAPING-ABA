"""Prova dal vivo del riconoscimento della voce, fuori dalla pagina e senza Claude: che cosa c'è installato, se il
modello si carica, quanto ci mette ad ascoltare una frase e che cosa capisce. Non tocca i dati di Divulgazione.

    uv run python tests/dal_vivo_ascolto.py [scarico] [--senza-xet] [--modelli cartella]

Senza argomenti carica il modello scelto nelle impostazioni (se non c'è ancora lo scarica nella cartella dei dati di
Postilla: 1,6 GB «accurata», 0,5 GB «rapida») e ascolta due volte una frase detta dalla voce sintetica del computer
(`say` sul Mac, `espeak-ng` altrove: scritta su file, dalle casse non esce niente). `--modelli` indica un'altra
cartella dei modelli (serve quando la prova gira da una copia del programma che non ha i suoi dati).
Con `scarico` prova invece la prima volta, dall'inizio alla fine: scarica il modello più piccolo (75 MB) in una
cartella provvisoria che poi sparisce, lo carica e ascolta la stessa frase (la capisce male: è il modello minimo,
qui conta che arrivi in fondo). Dice dove finiscono i dati mentre arrivano e che cosa vedrebbe la pagina nel
frattempo. Con `--senza-xet` lo scarica con il trasferimento semplice (HTTP) al posto di quello nuovo (hf-xet).

Tutto gira in un thread che non è il principale, come i lavori di Postilla, e ogni errore viene scritto per intero
con la sua famiglia: anche quelli che `except Exception` non vede. Se resta fermo un quarto d'ora scrive dove sono i
thread ed esce.

Non è una prova automatica (il nome non comincia per `test`) e non fa richieste a Claude.
"""
from __future__ import annotations

import faulthandler
import importlib.metadata as md
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import wave
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RADICE / "app"))

import montaggio as mo  # noqa: E402
import trascrizione  # noqa: E402

FRASE = ("Il rinforzo negativo non è una punizione. Rinforzo vuol dire che il comportamento aumenta. "
         "Negativo, quindi, non significa cattivo: significa tolto.")
PACCHETTI = ("faster-whisper", "ctranslate2", "huggingface-hub", "hf-xet", "tokenizers", "onnxruntime", "av", "numpy")
CASA_HF = Path.home() / ".cache" / "huggingface"        # dove la libreria che scarica tiene le sue cose, se le tiene
INIZIO = time.monotonic()


def dico(*cose) -> None:
    print(f"[{time.monotonic() - INIZIO:7.1f}s]", *cose, flush=True)


def peso(p: Path) -> int:
    tot = 0
    for f in p.rglob("*") if p.exists() else []:
        try:
            if f.is_file() and not f.is_symlink():
                tot += f.stat().st_size
        except OSError:
            pass
    return tot


def albero(p: Path, quanti: int = 40) -> None:
    for f in sorted(p.rglob("*"))[:quanti] if p.exists() else []:
        try:
            tipo = "link" if f.is_symlink() else "cartella" if f.is_dir() else "file"
            dico("   ", tipo, f.relative_to(p), "" if tipo == "cartella" else f"{f.stat().st_size / 1e6:.1f} MB")
        except OSError as e:
            dico("    ?", f, e)


def in_un_thread(nome: str, f) -> dict:
    """Come fa Postilla: il lavoro gira in un thread che non è il principale. Dice che cosa ne esce, qualunque cosa sia."""
    esito: dict = {}

    def corri() -> None:
        try:
            esito["valore"] = f()
        except BaseException as e:  # noqa: BLE001  (anche quello che `except Exception` non vede)
            esito["errore"] = e
            dico(f"{nome}: ECCEZIONE {type(e).__module__}.{type(e).__name__}: {str(e)[:500]}")
            dico("    famiglia:", " > ".join(c.__name__ for c in type(e).__mro__))
            traceback.print_exc()

    t = threading.Thread(target=corri, daemon=True)
    t.start()
    t.join()
    return esito


def avanzamento_che_scrive():
    visti: list[str] = []

    def avanzamento(frazione: float, messaggio: str) -> None:
        if not visti or visti[-1] != messaggio:
            visti.append(messaggio)
            dico(f"    la pagina vedrebbe ({frazione:.3f}): {messaggio}")
    return avanzamento


def piu_grosso(p: Path) -> str:
    grossi = []
    for f in p.rglob("*") if p.exists() else []:
        try:
            if f.is_file() and not f.is_symlink():
                grossi.append((f.stat().st_size, str(f.relative_to(p))))
        except OSError:
            pass
    return f"{max(grossi)[1][-70:]} {max(grossi)[0] / 1e6:.1f} MB" if grossi else "niente"


def scarico_di_prova() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="postilla-scarico-"))
    trascrizione.MODELLI["prova"] = {"nome": "tiny", "deposito": "Systran/faster-whisper-tiny",
                                     "cartella": "models--Systran--faster-whisper-tiny", "peso": 0.075, "etichetta": "Prova"}
    trascrizione.cartella_modelli = lambda: tmp
    trascrizione.scelto = lambda: "prova"
    dico("LA PRIMA VOLTA, con il modello più piccolo (75 MB) in", tmp, "· trasferimento:",
         "semplice (HTTP)" if os.environ.get("HF_HUB_DISABLE_XET") else "quello di serie della libreria (hf-xet se c'è)")
    fine = threading.Event()

    def guarda() -> None:                                    # dove finiscono i dati mentre arrivano
        ultimo, quando = None, 0.0
        while not fine.wait(0.5):
            ora = (round(peso(tmp) / 1e6), round(peso(CASA_HF) / 1e6))
            if ora != ultimo and (time.monotonic() - quando > 3 or ultimo is None or abs(ora[0] - ultimo[0]) >= 15):
                ultimo, quando = ora, time.monotonic()
                dico(f"    cartella provvisoria {ora[0]} MB (il file più grosso: {piu_grosso(tmp)}) · {CASA_HF} {ora[1]} MB")

    threading.Thread(target=guarda, daemon=True).start()
    lavoro = Path(tempfile.mkdtemp(prefix="postilla-ascolto-"))
    try:
        wav = frase_di_prova(lavoro)
        avanzamento = avanzamento_che_scrive()
        t = time.monotonic()
        r = in_un_thread("scarico e carico", lambda: trascrizione._carica("prova", avanzamento))
        fine.set()
        dico("esito:", "ERRORE" if "errore" in r else f"scaricato e caricato in {time.monotonic() - t:.1f} s ({type(r.get('valore')).__name__})")
        dico("nella cartella provvisoria alla fine:", f"{peso(tmp) / 1e6:.0f} MB;", f"{CASA_HF}: {peso(CASA_HF) / 1e6:.0f} MB")
        albero(tmp)
        dico("scaricato, secondo Postilla:", trascrizione._scaricato("prova"))
        for giro in (1, 2) if "errore" not in r else ():
            t = time.monotonic()
            r = in_un_thread("ascolto", lambda: trascrizione.trascrivi(wav, None, FRASE, avanzamento))
            if "errore" in r:
                break
            dico(f"ascolto {giro}: {time.monotonic() - t:.1f} s, {len(r['valore'])} parole:", " ".join(p["w"] for p in r["valore"])[:300])
    finally:
        fine.set()
        shutil.rmtree(lavoro, ignore_errors=True)
        shutil.rmtree(tmp, ignore_errors=True)
    dico("cartella provvisoria cancellata:", not tmp.exists())
    dico("FINE:", "ERRORE" if "errore" in r else "tutto a posto")
    return 1 if "errore" in r else 0


def frase_di_prova(lavoro: Path) -> Path:
    """La frase detta dalla voce sintetica, come la vuole il riconoscimento (16 kHz, una voce)."""
    grezzo, wav = lavoro / "frase.aiff", lavoro / "frase.wav"
    if sys.platform == "darwin" and shutil.which("say"):
        subprocess.run(["say", "-v", "Alice", "-o", str(grezzo), FRASE], check=True)
    elif shutil.which("espeak-ng"):
        grezzo = grezzo.with_suffix(".wav").with_stem("grezzo")
        subprocess.run(["espeak-ng", "-v", "it", "-s", "150", "-w", str(grezzo), FRASE], check=True)
    else:
        raise SystemExit("Per la voce serve `say` (Mac) oppure `espeak-ng`.")
    mo.estrai_audio(grezzo, wav)
    with wave.open(str(wav), "rb") as w:
        dico(f"frase di prova: {w.getnframes() / w.getframerate():.1f} s, {w.getframerate()} Hz, canali {w.getnchannels()}")
    return wav


def ascolto() -> int:
    k = trascrizione.scelto()
    cartella = trascrizione.cartella_modelli()
    dico("modelli in", cartella, "· scelto:", k)
    dico("stato:", trascrizione.stato())
    for d in sorted(cartella.iterdir()) if cartella.exists() else []:
        dico("   ", d.name, f"{peso(d) / 1e6:.0f} MB")
    albero(cartella / trascrizione.MODELLI[k]["cartella"])
    lavoro = Path(tempfile.mkdtemp(prefix="postilla-ascolto-"))
    try:
        wav = frase_di_prova(lavoro)
        avanzamento = avanzamento_che_scrive()
        t = time.monotonic()
        r = in_un_thread("carico il modello", lambda: trascrizione._carica(k, avanzamento))
        dico("modello:", "ERRORE" if "errore" in r else f"caricato in {time.monotonic() - t:.1f} s ({type(r.get('valore')).__name__})")
        for giro in (1, 2) if "errore" not in r else ():   # la seconda volta il modello è già in memoria
            t = time.monotonic()
            r = in_un_thread("ascolto", lambda: trascrizione.trascrivi(wav, None, FRASE, avanzamento))
            if "errore" in r:
                break
            parole = r["valore"]
            dico(f"ascolto {giro}: {time.monotonic() - t:.1f} s, {len(parole)} parole")
            dico("    sentito:", " ".join(p["w"] for p in parole))
            sentite = [mo.norma(p["w"]) for p in parole]
            dico("    parole della frase non ritrovate:", [x for x in FRASE.split() if mo.norma(x) and mo.norma(x) not in sentite] or "nessuna")
            dico("    tempi delle prime cinque:", [(p["w"], p["t0"], p["t1"]) for p in parole[:5]])
    finally:
        shutil.rmtree(lavoro, ignore_errors=True)
    dico("stato alla fine:", trascrizione.stato())
    dico("FINE:", "ERRORE" if "errore" in r else "tutto a posto")
    return 1 if "errore" in r else 0


def main() -> int:
    faulthandler.enable()
    faulthandler.dump_traceback_later(900, exit=True)      # fermo da un quarto d'ora: dove sono i thread, e fuori
    if "--senza-xet" in sys.argv:                           # va detto prima che la libreria che scarica venga caricata
        os.environ["HF_HUB_DISABLE_XET"] = "1"
    if "--modelli" in sys.argv:
        altrove = Path(sys.argv[sys.argv.index("--modelli") + 1]).expanduser()
        trascrizione.cartella_modelli = lambda: altrove
    dico("sistema:", platform.platform(), platform.machine(), "· python", platform.python_version(), "· processori", os.cpu_count())
    dico("pacchetti:", ", ".join(f"{p} {md.version(p)}" for p in PACCHETTI))
    dico(f"{CASA_HF}:", f"{peso(CASA_HF) / 1e6:.0f} MB" if CASA_HF.exists() else "non c'è")
    return scarico_di_prova() if "scarico" in sys.argv[1:] else ascolto()


if __name__ == "__main__":
    sys.exit(main())
