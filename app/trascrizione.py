"""Dalla voce alle parole con i tempi: serve al montaggio di «Con te presente» per ritrovare il copione nel girato.

Lavora tutto sul computer, senza mandare niente fuori: faster-whisper (Whisper di OpenAI su CTranslate2) con il
modello scelto nelle impostazioni. Il modello si scarica una volta sola, la prima che serve, nella cartella dei
dati di Postilla; da lì in poi si carica dal disco senza passare dalla rete. Con il motore simulato (le prove)
legge invece le parole da un file accanto al video (`nome.parole.json`), così il montaggio si prova senza modello
e senza rete.
"""
from __future__ import annotations

import importlib.util
import json
import logging
import os
import threading
import time
import wave
from pathlib import Path

import impostazioni
import libreria as lib
from divulgazione import NonSiPuo

# `deposito` è dove sta il modello su Hugging Face, `cartella` il nome che la libreria gli dà sul disco
MODELLI = {
    "accurata": {"nome": "large-v3-turbo", "deposito": "mobiuslabsgmbh/faster-whisper-large-v3-turbo",
                 "cartella": "models--mobiuslabsgmbh--faster-whisper-large-v3-turbo", "peso": 1.6, "etichetta": "Accurata"},
    "rapida": {"nome": "small", "deposito": "Systran/faster-whisper-small",
               "cartella": "models--Systran--faster-whisper-small", "peso": 0.5, "etichetta": "Rapida"},
}
PREDEFINITO = "accurata"
FILE_DEL_MODELLO = ["config.json", "preprocessor_config.json", "model.bin", "tokenizer.json", "vocabulary.*"]
INDISPENSABILI = ("model.bin", "config.json", "tokenizer.json")
OGNI = 1.0                                               # ogni quanti secondi lo scaricamento dice a che punto è
FREQUENZA = 16000                                        # i campioni al secondo che il riconoscimento si aspetta

_modello: dict = {}
_blocco = threading.Lock()


def cartella_modelli() -> Path:
    return lib.DB_PATH.parent / "modelli"


def scelto() -> str:
    k = impostazioni.leggi().get("presenza_trascrizione")
    return k if k in MODELLI else PREDEFINITO


def simulata() -> bool:
    """Con il motore simulato non si ascolta davvero, a meno che la prova non lo chieda (`ABA_ASCOLTO_VERO=1`: Claude
    finto, riconoscimento della voce vero)."""
    return os.environ.get("ABA_MOTORE_SIMULATO") == "1" and os.environ.get("ABA_ASCOLTO_VERO") != "1"


def _dove(k: str) -> Path | None:
    """La cartella del modello già scaricato per intero (quella che si dà al riconoscimento), se c'è."""
    try:
        versioni = sorted((cartella_modelli() / MODELLI[k]["cartella"]).glob("snapshots/*"),
                          key=lambda d: d.stat().st_mtime, reverse=True)
        return next((d for d in versioni if all((d / n).is_file() for n in INDISPENSABILI)), None)
    except OSError:
        return None


def _scaricato(k: str) -> bool:
    return _dove(k) is not None


def stato() -> dict:
    """Se il riconoscimento della voce c'è, con che modello, e se il modello è già sul computer."""
    k = scelto()
    try:                                                 # si guarda solo se c'è: caricarlo costa un secondo e molta memoria
        installato = importlib.util.find_spec("faster_whisper") is not None
    except (ImportError, ValueError):
        installato = False
    return {"installato": installato or simulata(), "modello": k, "etichetta": MODELLI[k]["etichetta"],
            "peso": MODELLI[k]["peso"], "scaricato": simulata() or _scaricato(k),
            "modelli": [{"id": x, "etichetta": m["etichetta"], "peso": m["peso"], "scaricato": _scaricato(x)}
                        for x, m in MODELLI.items()]}


def _peso_cartella(p: Path) -> int:
    try:
        return sum(f.stat().st_size for f in p.rglob("*") if f.is_file() and not f.is_symlink())
    except OSError:
        return 0


def _barra_che_conta(barre: list):
    """La barra di avanzamento da dare alla libreria che scarica: non disegna niente, tiene il conto. La libreria
    ne fa due in byte: quelli arrivati dalla rete e quelli scritti sul disco. I secondi possono restare a zero
    fino alla fine (i dati aspettano in memoria), per questo si guardano tutte e due."""
    from tqdm.auto import tqdm

    class Barra(tqdm):
        def __init__(self, *args, **kwargs):
            self.scritti = str(kwargs.get("desc") or "").lower().startswith("reconstruct")
            kwargs["disable"] = True
            super().__init__(*args, **kwargs)
            if kwargs.get("unit") == "B":
                barre.append(self)

        def update(self, n=1):                               # spenta, la barra vera non conterebbe: si conta qui
            if n:
                self.n = (self.n or 0) + n

    return Barra


def _a_che_punto(barre: list, cartella: Path, peso: float) -> tuple[float, float]:
    """Byte fatti e byte attesi: il più avanti tra quelli arrivati, quelli scritti e il peso della cartella.
    Il totale della libreria cresce man mano che scopre i file (prima i piccoli, poi il modello): finché è lontano
    dal peso che si conosce vale quello, altrimenti la barra salterebbe in fondo per poi tornare indietro."""
    noto = peso * 1e9
    totale = max((float(b.total or 0) for b in barre if b.scritti), default=0)
    atteso = totale if totale >= .9 * noto else noto
    fatto = max([float(b.n or 0) for b in barre] + [float(_peso_cartella(cartella))])
    return min(fatto, atteso), atteso


def _scarica(k: str, avanzamento=None) -> Path:
    """Scarica il modello nella cartella dei dati e rende dove sta. Mentre scarica dice a che punto è: il più
    avanti tra i byte arrivati, quelli scritti e il peso della cartella."""
    m = MODELLI[k]
    cartella = cartella_modelli()
    cartella.mkdir(parents=True, exist_ok=True)
    _togli_avanzi(cartella / m["cartella"])
    barre: list = []
    fine, chi_guarda = threading.Event(), None

    def guarda():
        while not fine.wait(OGNI):
            fatto, atteso = _a_che_punto(barre, cartella / m["cartella"], m["peso"])
            avanzamento(min(.95, fatto / atteso),
                        f"Scarico il riconoscimento della voce: {fatto / 1e9:.1f} di {m['peso']:.1f} GB "
                        "(solo la prima volta)…".replace(".", ","))

    if avanzamento:
        avanzamento(0, "Scarico il riconoscimento della voce (solo la prima volta)…")
        chi_guarda = threading.Thread(target=guarda, daemon=True)
        chi_guarda.start()
    try:
        from huggingface_hub import snapshot_download
        snapshot_download(m["deposito"], cache_dir=str(cartella), allow_patterns=FILE_DEL_MODELLO,
                          tqdm_class=_barra_che_conta(barre))
    except BaseException as e:  # noqa: BLE001  (anche un'interruzione che non è un errore qualunque: il lavoro
        # finirebbe senza dire niente e la pagina resterebbe ad aspettare)
        logging.exception("Riconoscimento della voce: lo scaricamento del modello «%s» si è interrotto", k)
        raise NonSiPuo("Non sono riuscito a scaricare il riconoscimento della voce: serve la rete, e si scarica una "
                       f"volta sola. Riprova tra poco ({type(e).__name__}: {str(e)[:160]}).") from None
    finally:
        fine.set()
        if chi_guarda:                                       # che non dica «scarico» quando si è già oltre
            chi_guarda.join(timeout=3)
    dove = _dove(k)
    if not dove:
        raise NonSiPuo("Il riconoscimento della voce si è scaricato a metà: riprova, riparte da solo.")
    return dove


def _togli_avanzi(cartella: Path) -> None:
    """Uno scaricamento interrotto di colpo può lasciare un file a metà che nessuno riprende: dopo sei ore si toglie."""
    for f in cartella.glob("blobs/*.incomplete"):
        try:
            if time.time() - f.stat().st_mtime > 6 * 3600:
                f.unlink()
        except OSError:
            pass


def _carica(k: str, avanzamento=None):
    """Il modello in memoria (resta lì: la seconda clip non lo ricarica). La prima volta lo scarica; poi lo
    prende dal disco, senza rete."""
    with _blocco:
        if _modello.get("k") == k:
            return _modello["m"]
        try:
            from faster_whisper import WhisperModel
        except Exception:
            raise NonSiPuo("Su questo computer manca il riconoscimento della voce (faster-whisper): si installa con "
                           "l'aggiornamento di Postilla.")
        dove = _dove(k) or _scarica(k, avanzamento)
        if avanzamento:
            avanzamento(0, "Preparo il riconoscimento della voce…")
        try:
            modello = WhisperModel(str(dove), device="cpu", compute_type="int8",
                                   cpu_threads=max(2, min(8, os.cpu_count() or 4)))
        except Exception as e:
            logging.exception("Riconoscimento della voce: il modello «%s» non si carica", k)
            raise NonSiPuo(f"Non riesco a preparare il riconoscimento della voce ({str(e)[:160]}). Se continua, "
                           f"cancella la cartella {cartella_modelli()}: il modello si riscarica da solo.")
        _modello.update(k=k, m=modello)
        return modello


def _audio(wav: Path):
    """L'audio come lo vuole il riconoscimento: numeri tra −1 e 1, una voce, 16000 campioni al secondo. Lo si legge
    qui, dal WAV che ha fatto ffmpeg, invece di dargli il nome del file: per aprirlo da sé passerebbe da un'altra
    libreria (PyAV), e basta una sua versione che non gli va a genio perché l'ascolto si fermi prima di cominciare."""
    import numpy as np
    with wave.open(str(wav), "rb") as w:
        canali, larghezza, frequenza = w.getnchannels(), w.getsampwidth(), w.getframerate()
        grezzo = w.readframes(w.getnframes())
    if larghezza != 2 or not frequenza:
        raise NonSiPuo("L'audio estratto dal video non è nel formato atteso: riprova a indicare il video.")
    audio = np.frombuffer(grezzo, dtype="<i2").astype(np.float32) / 32768.0
    if canali > 1:
        audio = audio[:len(audio) // canali * canali].reshape(-1, canali).mean(axis=1, dtype=np.float32)
    if frequenza != FREQUENZA:
        quanti = int(len(audio) * FREQUENZA / frequenza)
        audio = np.interp(np.arange(quanti) / FREQUENZA, np.arange(len(audio)) / frequenza, audio).astype(np.float32)
    return audio


def trascrivi(wav: Path, origine: Path | None = None, suggerimento: str = "", avanzamento=None) -> list[dict]:
    """Le parole dette nel file audio (16 kHz, una voce): [{w, t0, t1}] in secondi. `suggerimento` è il testo del
    copione: aiuta a scrivere giusti i termini tecnici, non obbliga a sentirli."""
    if simulata():
        accanto = Path(origine).with_suffix(".parole.json") if origine else None
        if accanto and accanto.exists():
            return [{"w": str(p["w"]), "t0": float(p["t0"]), "t1": float(p["t1"])}
                    for p in json.loads(accanto.read_text(encoding="utf-8"))]
        return []
    modello = _carica(scelto(), avanzamento)
    if avanzamento:
        avanzamento(0, "Ascolto la voce…")
    inizio = time.monotonic()
    try:
        audio = _audio(wav)
        durata = len(audio) / FREQUENZA
        segmenti, _ = modello.transcribe(
            audio, language="it", word_timestamps=True, vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 250}, beam_size=5, condition_on_previous_text=False,
            initial_prompt=(suggerimento or "").strip()[-900:] or None)
        parole = []
        for s in segmenti:
            for p in s.words or []:
                testo = (p.word or "").strip()
                if testo:
                    parole.append({"w": testo, "t0": round(float(p.start), 3), "t1": round(float(max(p.end, p.start)), 3)})
            if avanzamento and durata > 0:
                avanzamento(min(1.0, s.end / durata), "Ascolto la voce…")
    except NonSiPuo:
        raise
    except Exception as e:
        logging.exception("Riconoscimento della voce: l'ascolto si è fermato")
        raise NonSiPuo(f"Il riconoscimento della voce si è fermato: {str(e)[:200]}")
    for a, b in zip(parole, parole[1:]):                       # i tempi non tornano mai indietro
        b["t0"] = max(b["t0"], a["t0"])
        b["t1"] = max(b["t1"], b["t0"])
        a["t1"] = min(a["t1"], b["t0"]) if a["t1"] > b["t0"] else a["t1"]
    _modello["ultimo"] = {"secondi": round(time.monotonic() - inizio, 1), "durata": round(durata, 1)}
    return parole
