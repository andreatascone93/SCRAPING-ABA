"""Registro delle operazioni dell'agente (riassunti, traduzioni, schede, domande, coda, report).

Serve a far vedere ad Andrea che cosa sta facendo Claude e com'è andata ogni richiesta, anche dopo aver
cambiato pagina o riaperto l'app.

    logs/attivita_ia.jsonl   una riga JSON all'inizio e una alla fine di ogni operazione (l'ultima vince)

Le operazioni in corso hanno anche il messaggio di avanzamento, tenuto in memoria. Un'operazione rimasta
"in corso" nel file ma il cui processo non esiste più (app chiusa a metà) diventa "interrotta".
Il file lo scrivono sia l'app sia il report giornaliero (processo separato): si aggiunge solo in fondo.
"""

from __future__ import annotations

import json
import os
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path

LOG = Path(__file__).resolve().parent.parent / "logs"
FILE = LOG / "attivita_ia.jsonl"
MAX_RIGHE = 2000            # oltre, il file si accorcia tenendo le operazioni più recenti
MAX_RISPOSTA = 20_000       # caratteri di risposta conservati per le domande

_lock = threading.Lock()
_attivi: dict[str, dict] = {}   # operazioni in corso in questo processo


def _ora() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _scrivi(voce: dict) -> None:
    try:
        LOG.mkdir(exist_ok=True)
        with _lock, open(FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(voce, ensure_ascii=False) + "\n")
    except OSError:
        pass


def _vivo(pid: int | None) -> bool:
    if not pid:
        return False
    if pid == os.getpid():
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True   # esiste ma è di un altro utente
    return True


def inizia(tipo: str, etichetta: str, uid: str | None = None, titolo: str = "", motore: str = "",
           id: str | None = None, **extra) -> str:
    """Registra l'inizio di un'operazione. `tipo`: riassunto | traduzione | scheda | domanda | coda | report | prova."""
    voce = {"id": id or uuid.uuid4().hex[:10], "tipo": tipo, "etichetta": etichetta, "uid": uid, "titolo": titolo,
            "motore": motore, "inizio": _ora(), "t0": time.time(), "fine": None, "stato": "in corso",
            "messaggio": "Inizio…", "dettaglio": "", "link": "", "pid": os.getpid(), **extra}
    with _lock:
        _attivi[voce["id"]] = voce
    _scrivi({k: v for k, v in voce.items() if k != "messaggio"})
    return voce["id"]


def progresso(id: str, messaggio: str) -> None:
    v = _attivi.get(id)
    if v:
        v["messaggio"] = messaggio


def concludi(id: str, stato: str, messaggio: str = "", dettaglio: str = "", link: str = "",
             risposta: str = "") -> None:
    """`stato`: fatto | errore | annullato."""
    with _lock:
        v = _attivi.pop(id, None)
    if not v:
        return
    v.update(stato=stato, fine=_ora(), durata=round(time.time() - v["t0"], 1), messaggio=messaggio,
             dettaglio=dettaglio[:2000], link=link)
    if risposta:
        v["risposta"] = risposta[:MAX_RISPOSTA]
    _scrivi(v)
    _accorcia()


def _accorcia() -> None:
    try:
        if FILE.stat().st_size < 600_000:
            return
        with _lock:
            righe = FILE.read_text(encoding="utf-8").splitlines()[-MAX_RIGHE // 2:]
            FILE.write_text("\n".join(righe) + "\n", encoding="utf-8")
    except OSError:
        pass


def _leggi() -> list[dict]:
    """Tutte le operazioni del file, una per id (l'ultima riga vince), dalla più recente."""
    try:
        righe = FILE.read_text(encoding="utf-8").splitlines()[-MAX_RIGHE:]
    except OSError:
        righe = []
    per_id: dict[str, dict] = {}
    for r in righe:
        try:
            v = json.loads(r)
        except json.JSONDecodeError:
            continue
        if isinstance(v, dict) and v.get("id"):
            per_id.pop(v["id"], None)          # così l'ordine segue l'ultima scrittura
            per_id[v["id"]] = v
    out = []
    for v in reversed(list(per_id.values())):
        if v.get("stato") == "in corso":
            mio = _attivi.get(v["id"])
            if mio:
                v = {**v, "messaggio": mio.get("messaggio", "")}
            elif not _vivo(v.get("pid")):
                v = {**v, "stato": "interrotto",
                     "messaggio": "Interrotto: l'app è stata chiusa prima che finisse. Puoi rifarlo."}
        v.setdefault("messaggio", "")
        out.append(v)
    out.sort(key=lambda x: x.get("inizio") or "", reverse=True)
    return out


def _pubblica(v: dict) -> dict:
    """La voce come la vede l'interfaccia (secondi trascorsi per quelle in corso)."""
    v = {k: x for k, x in v.items() if k not in ("pid",)}
    if v.get("stato") == "in corso" and v.get("t0"):
        v["trascorsi"] = round(time.time() - v["t0"])
    return v


def elenco(uid: str | None = None, n: int = 30, tipi: tuple[str, ...] | None = None) -> list[dict]:
    voci = [v for v in _leggi() if (uid is None or v.get("uid") == uid) and (tipi is None or v.get("tipo") in tipi)]
    return [_pubblica(v) for v in voci[:n]]


def in_corso() -> list[dict]:
    """Le operazioni in corso (di questo processo e del report, se sta girando)."""
    return [v for v in elenco(n=50) if v["stato"] == "in corso"]
