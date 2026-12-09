"""Consumi del piano Claude: quanta parte della sessione di 5 ore e della settimana è già stata usata.

Da dove arrivano i numeri. A ogni risposta Claude Code, avviato con `--output-format stream-json`, scrive una riga
`rate_limit_event` con lo stato dei limiti dell'abbonamento. Sono le stesse percentuali di claude.ai → Impostazioni →
Utilizzo e del comando /usage di Claude Code: contano tutto quello che si fa con Claude (chat, Claude Code, questa app).
Anthropic comunica solo la percentuale usata e l'orario in cui si azzera, non un numero di token.

Qui non si leggono le credenziali e non si chiamano i server di Anthropic: si usa soltanto quello che il programma
`claude` dichiara da sé. Due occasioni di lettura:

- ogni richiesta fatta dall'app o dal report (riassunti, traduzioni, domande…): gratis, i numeri arrivano insieme;
- una richiesta di una sola parola (`motori.Claude.leggi_consumi`), quando l'ultima lettura è vecchia: costa
  pochissimo, e si può spegnere da Impostazioni (`consumi_auto`).

    dati/consumi.json    ultima lettura; la scrivono sia l'app sia il report giornaliero (processo separato)
"""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

import impostazioni

FILE = Path(__file__).resolve().parent.parent / "dati" / "consumi.json"

PRINCIPALI = ("five_hour", "seven_day")
NOMI = {"five_hour": "Sessione (5 ore)", "seven_day": "Settimana",
        "seven_day_opus": "Settimana, solo Opus", "seven_day_sonnet": "Settimana, solo Sonnet"}
MINUTI_PREDEFINITI = 15       # ogni quanto rileggere da soli, se l'app è aperta
PAUSA_TENTATIVI = 8           # secondi minimi fra due letture, anche chieste a mano
PAUSA_SENZA_DATI = 60 * 60    # se Claude Code non comunica i consumi, non insisto più di una volta l'ora
SOGLIA_ATTENZIONE, SOGLIA_CRITICO = 75, 90

_lock = threading.Lock()
_mem = {"in_corso": False, "tentativo": 0.0, "errore": None}   # stato dell'aggiornamento, in questo processo


# --------------------------------------------------------------------------- #
# Dall'uscita di Claude Code ai numeri
# --------------------------------------------------------------------------- #

def messaggi(uscita: str) -> list[dict]:
    """Gli oggetti JSON scritti da Claude Code, uno per riga (le righe che non sono JSON si ignorano)."""
    out = []
    for riga in (uscita or "").splitlines():
        riga = riga.strip()
        if not riga.startswith("{"):
            continue
        try:
            d = json.loads(riga)
        except json.JSONDecodeError:
            continue
        if isinstance(d, dict):
            out.append(d)
    return out


def estrai(uscita: str) -> list[dict]:
    """Le informazioni sui limiti (`rate_limit_info`) presenti nell'uscita, nell'ordine in cui sono arrivate."""
    return [m["rate_limit_info"] for m in messaggi(uscita)
            if m.get("type") == "rate_limit_event" and isinstance(m.get("rate_limit_info"), dict)]


def _numero(v) -> float | None:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return float(v)


def _percento(v) -> float | None:
    """Claude Code dà la quota usata come frazione (0,24 = 24%). Se un giorno arrivasse già in percentuale
    (valori ben oltre 2, cioè oltre il 200%), la tengo com'è."""
    n = _numero(v)
    if n is None or n < 0:
        return None
    return round(n * 100 if n <= 2 else n, 1)


def _istante(v) -> float | None:
    """Orario di azzeramento in secondi (se arrivasse in millisecondi lo riporto a secondi)."""
    n = _numero(v)
    if n is None or n <= 0:
        return None
    return n / 1000 if n > 1e11 else n


def _finestre(info: dict) -> dict[str, dict]:
    """Le finestre (sessione, settimana…) descritte da un evento: {nome: {"usato": percento|None, "azzera": secondi|None}}."""
    out: dict[str, dict] = {}
    gruppo = info.get("unifiedWindows")
    if isinstance(gruppo, dict):
        for nome, w in gruppo.items():
            if isinstance(w, dict):
                out[str(nome)] = {"usato": _percento(w.get("utilization")), "azzera": _istante(w.get("resetsAt"))}
    tipo = info.get("rateLimitType")
    if isinstance(tipo, str) and tipo != "overage":
        w = out.setdefault(tipo, {"usato": None, "azzera": None})
        if w["usato"] is None:
            w["usato"] = _percento(info.get("utilization"))
        if w["azzera"] is None:
            w["azzera"] = _istante(info.get("resetsAt"))
        if info.get("status") == "rejected":
            w["usato"] = max(w["usato"] or 0, 100.0)      # richiesta rifiutata: questa finestra è piena
    return {k: v for k, v in out.items() if v["usato"] is not None or v["azzera"] is not None}


# --------------------------------------------------------------------------- #
# Ultima lettura su disco
# --------------------------------------------------------------------------- #

def leggi() -> dict:
    try:
        d = json.loads(FILE.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) and isinstance(d.get("finestre"), dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _salva(d: dict) -> None:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = FILE.with_name(f"{FILE.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, FILE)        # scrittura in un colpo solo: l'altro processo non legge mai un file a metà


def registra(uscita: str, origine: str = "richiesta") -> bool:
    """Legge i limiti dall'uscita di Claude Code e aggiorna `dati/consumi.json`. True se c'era qualcosa da leggere."""
    eventi = estrai(uscita)
    if not eventi:
        return False
    ora = time.time()
    with _lock:
        prima = leggi()
        finestre = {k: v for k, v in (prima.get("finestre") or {}).items()
                    if isinstance(v, dict) and (not v.get("azzera") or v["azzera"] > ora)}
        nuovo = {"versione": 1, "letto": ora, "origine": origine, "stato": prima.get("stato"),
                 "extra": prima.get("extra") or {}, "finestre": finestre}
        trovato = False
        for info in eventi:
            lette = _finestre(info)
            for nome, w in lette.items():
                vecchia = finestre.get(nome) or {}
                if w["usato"] is None and vecchia.get("azzera") == w["azzera"]:
                    w["usato"] = vecchia.get("usato")      # stesso periodo, percentuale non ripetuta: tengo l'ultima
                finestre[nome] = {**w, "letto": ora}
            trovato = trovato or bool(lette)
            if isinstance(info.get("status"), str):
                nuovo["stato"] = info["status"]
            if "isUsingOverage" in info or "overageStatus" in info:
                nuovo["extra"] = {"in_uso": bool(info.get("isUsingOverage")), "stato": info.get("overageStatus"),
                                  "azzera": _istante(info.get("overageResetsAt"))}
        if not trovato:
            return False
        try:
            _salva(nuovo)
        except OSError:
            return False
        _mem["errore"] = None
    return True


# --------------------------------------------------------------------------- #
# Stato per l'interfaccia
# --------------------------------------------------------------------------- #

def _nome(chiave: str) -> str:
    if chiave in NOMI:
        return NOMI[chiave]
    if chiave.startswith("seven_day_"):
        return "Settimana, solo " + chiave[len("seven_day_"):].replace("_", " ").capitalize()
    return chiave.replace("_", " ").capitalize()


def _livello(usato: float | None) -> str:
    if usato is None:
        return "ignoto"
    if usato >= 100:
        return "pieno"
    if usato >= SOGLIA_CRITICO:
        return "critico"
    return "attenzione" if usato >= SOGLIA_ATTENZIONE else "ok"


def minuti() -> int:
    try:
        return max(2, int(impostazioni.leggi().get("consumi_minuti") or MINUTI_PREDEFINITI))
    except (TypeError, ValueError):
        return MINUTI_PREDEFINITI


def stato() -> dict:
    """Quello che serve alla barra: le finestre con percentuale e azzeramento, l'età della lettura, cosa sta succedendo."""
    ora = time.time()
    d = leggi()
    letto = _numero(d.get("letto"))
    grezze = d.get("finestre") or {}
    finestre = []
    ordine = [k for k in PRINCIPALI] + sorted(k for k in grezze if k not in PRINCIPALI)
    for chiave in ordine:
        w = grezze.get(chiave)
        if not isinstance(w, dict):
            if chiave in PRINCIPALI:      # le due principali ci sono sempre, anche se non ancora lette
                finestre.append({"id": chiave, "nome": _nome(chiave), "usato": None, "resta": None, "azzera": None,
                                 "azzerata": False, "livello": "ignoto"})
            continue
        usato, azzera = _numero(w.get("usato")), _numero(w.get("azzera"))
        azzerata = bool(azzera and azzera <= ora)
        if azzerata:                      # il periodo è finito: si riparte da zero al prossimo utilizzo
            usato, azzera = 0.0, None
        mostrato = None if usato is None else min(100, round(usato))
        finestre.append({"id": chiave, "nome": _nome(chiave), "usato": mostrato,
                         "resta": None if mostrato is None else 100 - mostrato, "azzera": azzera,
                         "azzerata": azzerata, "livello": _livello(usato)})
    piene = [f for f in finestre if f["livello"] == "pieno"]
    # Consumo extra a pagamento: vale finché nessun periodo si è azzerato dopo la lettura che lo ha segnalato
    extra_in_uso = bool((d.get("extra") or {}).get("in_uso")) and not any(f["azzerata"] for f in finestre)
    imp = impostazioni.leggi()
    automatico = bool(imp.get("consumi_auto", True))
    intervallo = minuti() * 60
    with _lock:
        in_corso, tentativo, errore = _mem["in_corso"], _mem["tentativo"], _mem["errore"]
    eta = None if letto is None else max(0, ora - letto)
    pausa = PAUSA_SENZA_DATI if (errore or {}).get("tipo") == "senza_dati" else intervallo
    # A limite raggiunto non serve chiedere ancora; con il consumo extra ogni richiesta si paga: aspetto l'azzeramento
    da_aggiornare = (automatico and not in_corso and not piene and not extra_in_uso
                     and (eta is None or eta > intervallo)
                     and (not errore or ora - tentativo > pausa))
    return {"letto": letto, "eta": None if eta is None else round(eta), "finestre": finestre,
            "limite_raggiunto": bool(piene), "extra_in_uso": extra_in_uso, "in_aggiornamento": in_corso,
            "errore": errore, "automatico": automatico, "ogni_minuti": minuti(), "da_aggiornare": da_aggiornare,
            "ora": ora}


# --------------------------------------------------------------------------- #
# Rilettura (una richiesta di una parola)
# --------------------------------------------------------------------------- #

def aggiorna(forza: bool = False) -> dict:
    """Avvia in background una rilettura dei consumi, se serve (o se è chiesta a mano con `forza`)."""
    s = stato()
    with _lock:
        if _mem["in_corso"] or time.time() - _mem["tentativo"] < PAUSA_TENTATIVI:
            return s
        if not forza and not s["da_aggiornare"]:
            return s
        _mem.update(in_corso=True, tentativo=time.time())
    threading.Thread(target=_rileggi, daemon=True, name="consumi").start()
    return stato()


def _rileggi() -> None:
    import motori      # qui e non in cima: motori importa già questo modulo
    errore = None
    try:
        motore = motori.attivo()
        if not hasattr(motore, "leggi_consumi"):
            errore = {"tipo": "senza_dati", "messaggio": f"{motore.nome} non comunica i consumi del piano."}
        elif not motore.leggi_consumi():
            errore = {"tipo": "senza_dati",
                      "messaggio": "Claude ha risposto, ma questa versione di Claude Code non comunica i consumi "
                                   "del piano. Di solito basta aggiornare Claude Code."}
    except motori.ErroreMotore as e:
        if e.tipo != "limite" or not stato()["limite_raggiunto"]:   # limite raggiunto e già registrato: non è un errore
            errore = {"tipo": e.tipo, "messaggio": e.messaggio}
    except Exception as e:      # una lettura non riuscita non deve mai far cadere l'app
        errore = {"tipo": "altro", "messaggio": f"Non sono riuscito a leggere i consumi: {e}"}
        motori.registro().exception("Consumi: errore inatteso durante la lettura")
    finally:
        with _lock:
            _mem.update(in_corso=False, errore=errore, tentativo=time.time())
