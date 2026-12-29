"""Riviste seguite per il report giornaliero (salvate in dati/riviste.json)."""

from __future__ import annotations

import json
import logging
import socket
import time
from pathlib import Path

import requests

BASE_DIR = Path(__file__).resolve().parent.parent
DATI = BASE_DIR / "dati"
FILE = DATI / "riviste.json"
UA = {"User-Agent": "ABA-Libreria/1.0"}

# ISSN verificati su Crossref e OpenAlex (novembre 2026)
PREDEFINITE = [
    {"nome": "Journal of Applied Behavior Analysis", "issn": ["0021-8855", "1938-3703"]},
    {"nome": "Journal of the Experimental Analysis of Behavior", "issn": ["0022-5002", "1938-3711"]},
    {"nome": "Behavior Analysis in Practice", "issn": ["1998-1929", "2196-8934"]},
    {"nome": "The Analysis of Verbal Behavior", "issn": ["0889-9401", "2196-8926"]},
    {"nome": "Behavioral Interventions", "issn": ["1072-0847", "1099-078X"]},
    {"nome": "Perspectives on Behavior Science", "issn": ["2520-8969", "2520-8977"]},
    {"nome": "Behavior Modification", "issn": ["0145-4455", "1552-4167"]},
    {"nome": "Education and Treatment of Children", "issn": ["0748-8491", "1934-8924"]},
]


def elenco() -> list[dict]:
    if not FILE.exists():
        salva([{**r, "attiva": True} for r in PREDEFINITE])
    return json.loads(FILE.read_text(encoding="utf-8"))


def salva(riviste: list[dict]) -> None:
    DATI.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(riviste, ensure_ascii=False, indent=2), encoding="utf-8")


def attiva(issn: str, valore: bool) -> None:
    riviste = elenco()
    for r in riviste:
        if issn in r["issn"]:
            r["attiva"] = valore
    salva(riviste)


def rimuovi(issn: str) -> None:
    salva([r for r in elenco() if issn not in r["issn"]])


def aggiungi(nome: str, issn: list[str]) -> None:
    riviste = elenco()
    if any(set(issn) & set(r["issn"]) for r in riviste):
        return
    riviste.append({"nome": nome, "issn": issn, "attiva": True})
    salva(riviste)


# --------------------------------------------------------------------------- #
# Richieste a Crossref: con l'email di contatto (se c'è) e con nuovi tentativi
# --------------------------------------------------------------------------- #

CROSSREF_HOST = "api.crossref.org"
ATTESE = (5, 20, 60)          # secondi tra un tentativo e l'altro (4 tentativi in tutto)
log = logging.getLogger("report")


class CrossrefNonRisponde(Exception):
    """Crossref non ha risposto nemmeno dopo i nuovi tentativi. `motivo` è in parole semplici."""

    def __init__(self, motivo: str):
        super().__init__(motivo)
        self.motivo = motivo


def email_contatto() -> str:
    """Email da lasciare a Crossref (Impostazioni → «Email per Crossref»): con l'email risponde con limiti più larghi."""
    try:
        import impostazioni
        return (impostazioni.leggi().get("email_crossref") or "").strip()
    except Exception:
        return ""


def intestazioni_crossref() -> dict:
    email = email_contatto()
    return {"User-Agent": f"Postilla/1.0 (mailto:{email})" if email else "Postilla/1.0"}


def rete_pronta(host: str = CROSSREF_HOST) -> bool:
    try:
        socket.getaddrinfo(host, 443)
        return True
    except OSError:
        return False


def aspetta_rete(massimo_s: int = 300, ogni_s: int = 15, dormi=time.sleep) -> bool:
    """Dopo il risveglio il Mac impiega un po' a ricollegarsi: aspetto internet fino a `massimo_s` secondi."""
    attesa = 0
    while not rete_pronta():
        if attesa >= massimo_s:
            return False
        if attesa == 0:
            log.info("Internet non ancora pronto: aspetto fino a %d secondi", massimo_s)
        dormi(ogni_s)
        attesa += ogni_s
    if attesa:
        log.info("Internet pronto dopo circa %d secondi", attesa)
    return True


def _motivo(e: Exception | None, stato: int | None) -> str:
    if stato == 429:
        return "Crossref chiedeva di rallentare"
    if stato:
        return f"Crossref aveva un problema (errore {stato})"
    if isinstance(e, requests.Timeout):
        return "Crossref rispondeva troppo lentamente"
    if isinstance(e, requests.ConnectionError):
        return "il Mac non era collegato a internet" if not rete_pronta() else "Crossref non era raggiungibile"
    return "Crossref non ha risposto"


def chiedi_crossref(percorso: str, params: dict | None = None, dormi=time.sleep, get=None) -> dict:
    """GET su api.crossref.org con nuovi tentativi (rete assente, lentezza, «troppe richieste», errori 5xx).

    Ritorna il JSON. Se dopo 4 tentativi non va, solleva CrossrefNonRisponde con il motivo in italiano.
    """
    get = get or requests.get
    params = dict(params or {})
    if email := email_contatto():
        params["mailto"] = email
    url = f"https://{CROSSREF_HOST}/{percorso.lstrip('/')}"
    ultimo_errore, ultimo_stato = None, None
    for tentativo in range(len(ATTESE) + 1):
        attesa = ATTESE[tentativo] if tentativo < len(ATTESE) else 0
        try:
            r = get(url, params=params, headers=intestazioni_crossref(), timeout=(10, 60))
            if r.status_code == 200:
                return r.json()
            ultimo_errore, ultimo_stato = None, r.status_code
            if r.status_code == 429 or r.status_code >= 500:
                try:
                    attesa = max(attesa, min(120, int(r.headers.get("Retry-After") or 0)))
                except (TypeError, ValueError):
                    pass
            else:
                # 4xx diversi da 429: inutile riprovare
                raise requests.HTTPError(f"Crossref ha risposto {r.status_code} per {url}", response=r)
        except (requests.ConnectionError, requests.Timeout) as e:
            ultimo_errore, ultimo_stato = e, None
        if tentativo < len(ATTESE):
            log.info("Crossref: tentativo %d non riuscito (%s), riprovo tra %d s",
                     tentativo + 1, _motivo(ultimo_errore, ultimo_stato), attesa)
            dormi(attesa)
    raise CrossrefNonRisponde(_motivo(ultimo_errore, ultimo_stato))


def cerca_rivista(testo: str) -> list[dict]:
    """Cerca una rivista per nome su Crossref (gratuito, senza chiave)."""
    dati = chiedi_crossref("journals", {"query": testo, "rows": 10}, dormi=lambda s: time.sleep(min(s, 3)))
    out = []
    for j in dati["message"].get("items", []):
        if j.get("ISSN"):
            out.append({"nome": j.get("title", ""), "issn": j["ISSN"], "editore": j.get("publisher", ""),
                        "articoli": (j.get("counts") or {}).get("total-dois", 0)})
    return sorted(out, key=lambda x: -x["articoli"])
