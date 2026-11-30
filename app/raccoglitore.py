"""Prende dalla cartella Download il PDF che Andrea scarica a mano dal browser.

Alcuni siti offrono l'articolo gratis ma non permettono il download ai programmi (per esempio
PubMed Central, che mostra prima una verifica nel browser). Dalla scheda dell'articolo Andrea apre
la copia gratuita con un clic; da quel momento, per 15 minuti, controllo la cartella Download:
appena compare un PDF nuovo che corrisponde all'articolo lo copio nella sua cartella della libreria.
Il file in Download resta dov'è (copio, non sposto).
"""

from __future__ import annotations

import logging
import threading
import time
from datetime import datetime
from pathlib import Path

import libreria as lib
from importa import hash_file
from scaricatore import corrisponde_al_titolo

log = logging.getLogger("raccoglitore")

DOWNLOAD = Path.home() / "Downloads"
DURATA = 15 * 60          # secondi di attesa dopo l'apertura della copia gratuita
GIRO = 2                  # secondi tra un controllo e l'altro

ATTESE: dict[str, dict] = {}
_lock = threading.Lock()
_thread: threading.Thread | None = None
_dimensioni: dict[Path, int] = {}     # per capire quando un download è finito (dimensione stabile)
_scartati: set[tuple[Path, float]] = set()


def attendi(uid: str) -> dict:
    """Comincia ad aspettare il PDF di `uid` nella cartella Download."""
    global _thread
    ora = time.time()
    with _lock:
        ATTESE[uid] = {"dal": ora - 5, "fino": ora + DURATA, "stato": "in attesa",
                       "messaggio": "Aspetto che il PDF compaia nella cartella Download…"}
        if not _thread or not _thread.is_alive():
            _thread = threading.Thread(target=_ciclo, daemon=True)
            _thread.start()
    return stato(uid)


def stato(uid: str) -> dict:
    with _lock:
        a = dict(ATTESE.get(uid) or {"stato": "nessuna"})
    if a.get("stato") == "in attesa":
        a["secondi_rimasti"] = max(0, int(a["fino"] - time.time()))
    return a


def annulla(uid: str) -> None:
    with _lock:
        ATTESE.pop(uid, None)


def _pdf_nuovi(dal: float) -> list[Path]:
    """PDF in Download modificati dopo `dal` e con la dimensione ferma da un giro (download finito)."""
    pronti = []
    for p in DOWNLOAD.iterdir():                     # PermissionError se macOS non dà il permesso
        if p.suffix.lower() != ".pdf" or p.name.startswith(".") or not p.is_file():
            continue
        st = p.stat()
        if st.st_mtime < dal or (p, st.st_mtime) in _scartati:
            continue
        if _dimensioni.get(p) == st.st_size and st.st_size > 0:
            pronti.append(p)
        _dimensioni[p] = st.st_size
    return sorted(pronti, key=lambda x: x.stat().st_mtime, reverse=True)


def _allega(uid: str, pdf: Path) -> None:
    a = lib.articolo(uid)
    cartella = lib.LIBRERIA / a["cartella"]
    lib.allega_pdf(a["cartella"], pdf, hash_file(pdf))
    meta = lib.leggi_meta(cartella)
    meta["pdf_fonte"] = "Scaricato dal browser (cartella Download)"
    meta["ricerca_pdf"] = {**(meta.get("ricerca_pdf") or {}), "stato": "scaricato",
                           "data": datetime.now().isoformat(timespec="seconds"),
                           "fonte": "Scaricato dal browser", "file_originale": pdf.name}
    lib.scrivi_meta(cartella, meta)
    lib.registra(cartella, meta)


def _ciclo() -> None:
    while True:
        time.sleep(GIRO)
        with _lock:
            in_attesa = {u: dict(v) for u, v in ATTESE.items() if v["stato"] == "in attesa"}
        if not in_attesa:
            return
        ora = time.time()
        for uid, v in in_attesa.items():
            if ora > v["fino"]:
                _aggiorna(uid, "scaduto", "Non ho visto arrivare il PDF. Se l'hai scaricato, trascinalo qui sotto.")
        try:
            nuovi = _pdf_nuovi(min(v["dal"] for v in in_attesa.values()))
        except PermissionError:
            for uid in in_attesa:
                _aggiorna(uid, "permesso", "macOS non mi permette di guardare nella cartella Download. "
                                           "Trascina il PDF qui sotto quando l'hai scaricato.")
            continue
        except OSError as e:
            log.warning("Cartella Download non leggibile: %s", e)
            continue
        for pdf in nuovi:
            preso = False
            # il PDF più recente va all'articolo aperto più di recente che gli corrisponde
            for uid, v in sorted(in_attesa.items(), key=lambda x: -x[1]["dal"]):
                if pdf.stat().st_mtime < v["dal"] or stato(uid).get("stato") != "in attesa":
                    continue
                a = lib.articolo(uid)
                if not a:
                    continue
                try:
                    if b"%PDF-" not in pdf.read_bytes()[:1024]:
                        break
                    ok, _ = corrisponde_al_titolo(pdf, a["title"] or "")
                    if not ok:
                        continue
                    _allega(uid, pdf)
                    _aggiorna(uid, "allegato", f"Ho preso «{pdf.name}» dalla cartella Download e l'ho messo nella libreria.",
                              file=pdf.name)
                    preso = True
                    break
                except Exception as e:  # mostrato nella scheda dell'articolo
                    log.exception("Allegato dal Download non riuscito")
                    _aggiorna(uid, "errore", f"Non sono riuscito ad allegare «{pdf.name}»: {e}")
                    preso = True
                    break
            if not preso:   # non corrisponde a nessun articolo in attesa: non lo riguardo più
                _scartati.add((pdf, pdf.stat().st_mtime))


def _aggiorna(uid: str, stato_: str, messaggio: str, **extra) -> None:
    with _lock:
        if uid in ATTESE:
            ATTESE[uid].update({"stato": stato_, "messaggio": messaggio, **extra})
