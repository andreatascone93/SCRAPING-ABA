"""Dalla voce alle parole con i tempi: serve al montaggio di «Con te presente» per ritrovare il copione nel girato.

Lavora tutto sul computer, senza mandare niente fuori: faster-whisper (Whisper di OpenAI su CTranslate2) con il
modello scelto nelle impostazioni. Il modello si scarica una volta sola, la prima che serve, nella cartella dei
dati di Postilla. Con il motore simulato (le prove) legge invece le parole da un file accanto al video
(`nome.parole.json`), così il montaggio si prova senza modello e senza rete.
"""
from __future__ import annotations

import importlib.util
import json
import os
import threading
import time
import wave
from pathlib import Path

import impostazioni
import libreria as lib
from divulgazione import NonSiPuo

MODELLI = {
    "accurata": {"nome": "large-v3-turbo", "cartella": "models--mobiuslabsgmbh--faster-whisper-large-v3-turbo",
                 "peso": 1.6, "etichetta": "Accurata"},
    "rapida": {"nome": "small", "cartella": "models--Systran--faster-whisper-small", "peso": 0.5, "etichetta": "Rapida"},
}
PREDEFINITO = "accurata"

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


def _scaricato(k: str) -> bool:
    return any((cartella_modelli() / MODELLI[k]["cartella"]).glob("snapshots/*/model.bin"))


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


def _carica(k: str, avanzamento=None):
    """Il modello in memoria (resta lì: la seconda clip non lo ricarica). La prima volta lo scarica, e mentre
    scarica dice a che punto è guardando quanto pesa la cartella."""
    with _blocco:
        if _modello.get("k") == k:
            return _modello["m"]
        try:
            from faster_whisper import WhisperModel
        except Exception:
            raise NonSiPuo("Su questo computer manca il riconoscimento della voce (faster-whisper): si installa con "
                           "l'aggiornamento di Postilla.")
        cartella = cartella_modelli()
        cartella.mkdir(parents=True, exist_ok=True)
        m, fine = MODELLI[k], threading.Event()
        if avanzamento and not _scaricato(k):
            atteso = m["peso"] * 1e9

            def guarda():
                while not fine.wait(1.5):
                    fatto = _peso_cartella(cartella / m["cartella"])
                    avanzamento(min(.95, fatto / atteso),
                                f"Scarico il riconoscimento della voce: {fatto / 1e9:.1f} di {m['peso']:.1f} GB "
                                "(solo la prima volta)…".replace(".", ","))
            threading.Thread(target=guarda, daemon=True).start()
        try:
            modello = WhisperModel(m["nome"], device="cpu", compute_type="int8", download_root=str(cartella),
                                   cpu_threads=max(2, min(8, os.cpu_count() or 4)))
        except Exception as e:
            raise NonSiPuo("Non riesco a preparare il riconoscimento della voce: la prima volta va scaricato e serve "
                           f"la rete ({str(e)[:160]}).")
        finally:
            fine.set()
        _modello.update(k=k, m=modello)
        return modello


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
    with wave.open(str(wav), "rb") as w:
        durata = w.getnframes() / w.getframerate()
    if avanzamento:
        avanzamento(0, "Ascolto la voce…")
    inizio = time.monotonic()
    try:
        segmenti, _ = modello.transcribe(
            str(wav), language="it", word_timestamps=True, vad_filter=True,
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
        raise NonSiPuo(f"Il riconoscimento della voce si è fermato: {str(e)[:200]}")
    for a, b in zip(parole, parole[1:]):                       # i tempi non tornano mai indietro
        b["t0"] = max(b["t0"], a["t0"])
        b["t1"] = max(b["t1"], b["t0"])
        a["t1"] = min(a["t1"], b["t0"]) if a["t1"] > b["t0"] else a["t1"]
    _modello["ultimo"] = {"secondi": round(time.monotonic() - inizio, 1), "durata": round(durata, 1)}
    return parole
