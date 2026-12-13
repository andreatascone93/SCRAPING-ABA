"""Temi monitorati: i pannelli tematici di «Novità dalle riviste».

Un tema nasce da una Nuova ricerca (o direttamente dalle Novità): ha un nome, le ricerche in inglese
preparate da Claude e le parole chiave per riconoscere gli articoli nuovi.

Ogni sera, insieme al report (report.esegui), per ogni tema:
- prendo dal report delle riviste seguite gli articoli che parlano del tema;
- cerco il tema in tutta la letteratura (PubMed, OpenAlex, ERIC, Crossref, anno scorso e quest'anno)
  e tengo i DOI che non avevo mai visto.
Andrea ha scelto «riviste seguite + tutta la letteratura» il 13/12/2026.

File: dati/temi.json.
"""

from __future__ import annotations

import copy
import json
import re
import threading
import uuid
from datetime import date, datetime
from pathlib import Path

import libreria as lib
import ricerca
from importa import normalizza

MAX_ARTICOLI = 400          # per tema: oltre, tolgo i più vecchi
N_PER_RICERCA = 20
MAX_RICERCHE = 4            # per tema, ogni sera
_lock = threading.RLock()


class NonSiPuo(Exception):
    pass


def file_temi() -> Path:
    return lib.DB_PATH.parent / "temi.json"


def _leggi() -> dict:
    try:
        return json.loads(file_temi().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"temi": []}


def _scrivi(d: dict) -> None:
    f = file_temi()
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(f)


def _ora() -> str:
    return datetime.now().isoformat(timespec="seconds")


def elenco() -> list[dict]:
    """Temi con il numero di articoli non ancora visti."""
    out = []
    for t in _leggi()["temi"]:
        visto = t.get("visto_il") or ""
        out.append({**{k: v for k, v in t.items() if k != "articoli"}, "n": len(t.get("articoli") or []),
                    "nuovi": sum(1 for a in t.get("articoli") or [] if a.get("trovato", "") > visto)})
    return out


def leggi(tid: str) -> dict | None:
    return next((copy.deepcopy(t) for t in _leggi()["temi"] if t["id"] == tid), None)


def _parole(x) -> list[str]:
    if isinstance(x, str):
        x = re.split(r"[,;\n]", x)
    out = []
    for p in x or []:
        p = re.sub(r"\s+", " ", str(p)).strip()[:80]
        if p and normalizza(p) not in {normalizza(q) for q in out}:
            out.append(p)
    return out[:15]


def crea(nome: str, parole, ricerche=None, descrizione: str = "", da_ricerca: str = "") -> dict:
    nome = re.sub(r"\s+", " ", nome or "").strip()[:60]
    parole = _parole(parole)
    if not nome or not parole:
        raise NonSiPuo("Servono un nome e almeno una parola chiave.")
    ric = _parole([r["q"] if isinstance(r, dict) else r for r in (ricerche or [])]) or parole[:6]
    with _lock:
        d = _leggi()
        if any(normalizza(t["nome"]) == normalizza(nome) for t in d["temi"]):
            raise NonSiPuo(f"Segui già un tema che si chiama «{nome}».")
        t = {"id": uuid.uuid4().hex[:8], "nome": nome, "descrizione": (descrizione or "").strip()[:400],
             "parole": parole, "ricerche": ric, "creato": _ora(), "ultimo": None, "visto_il": _ora(),
             "da_ricerca": da_ricerca or None, "visti": [], "articoli": []}
        d["temi"].append(t)
        _scrivi(d)
    return t


def modifica(tid: str, nome: str | None = None, parole=None, ricerche=None) -> dict:
    with _lock:
        d = _leggi()
        t = next((x for x in d["temi"] if x["id"] == tid), None)
        if not t:
            raise NonSiPuo("Questo tema non c'è più.")
        if nome is not None and nome.strip():
            t["nome"] = nome.strip()[:60]
        if parole is not None:
            p = _parole(parole)
            if not p:
                raise NonSiPuo("Serve almeno una parola chiave.")
            t["parole"] = p
        if ricerche is not None:
            t["ricerche"] = _parole(ricerche) or t["parole"][:6]
        _scrivi(d)
        return copy.deepcopy(t)


def togli(tid: str) -> None:
    with _lock:
        d = _leggi()
        d["temi"] = [t for t in d["temi"] if t["id"] != tid]
        _scrivi(d)


def segna_visto(tid: str) -> None:
    with _lock:
        d = _leggi()
        for t in d["temi"]:
            if t["id"] == tid:
                t["visto_il"] = _ora()
        _scrivi(d)


# --------------------------------------------------------------------------- #
# Riconoscere gli articoli del tema
# --------------------------------------------------------------------------- #

def corrisponde(testo: str, parole: list[str]) -> list[str]:
    """Le espressioni chiave presenti nel testo (ogni parola di un'espressione deve esserci)."""
    testo_n = normalizza(testo)
    trovate = []
    for p in parole:
        w = [x for x in normalizza(p).split() if len(x) > 2 and x not in ricerca.PAROLE_VUOTE]
        if w and all(re.search(ricerca._schema_parola(x), testo_n) for x in w):
            trovate.append(p)
    return trovate


def _voce(a: dict, fonte: str, quando: str, parole: list[str]) -> dict:
    return {
        "doi": (a.get("doi") or "").lower(), "title": a.get("title") or "", "authors": a.get("authors") or [],
        "year": a.get("year"), "journal": a.get("journal") or a.get("rivista") or "",
        "abstract": a.get("abstract") or "", "pmcid": a.get("pmcid") or "", "pdf_libero": bool(a.get("pdf_libero") or a.get("is_oa")),
        "pdf_urls": a.get("pdf_urls") or [], "eric_id": a.get("eric_id") or "",
        "fonte": fonte, "trovato": quando, "parole": parole, "sintesi_it": a.get("sintesi_it") or "",
    }


def _chiave(a: dict) -> str:
    return (a.get("doi") or "").lower() or "t:" + normalizza(a.get("title") or "")


def _aggiungi(t: dict, voci: list[dict]) -> int:
    visti = set(t.get("visti") or [])
    nuove = [v for v in voci if _chiave(v) not in visti]
    visti.update(_chiave(v) for v in nuove)
    t["visti"] = sorted(visti)
    t["articoli"] = (nuove + (t.get("articoli") or []))[:MAX_ARTICOLI]
    return len(nuove)


def _pertinenti(t: dict, voci: list[dict]) -> list[dict]:
    """Una parola chiave da sola non basta (es. «vocal stereotypy» compare anche in articoli sui tic):
    Claude legge titolo e abstract dei candidati mai visti e tiene quelli davvero sul tema."""
    visti = set(t.get("visti") or [])
    nuove = [v for v in voci if _chiave(v) not in visti]
    if not nuove:
        return []
    import agente
    return agente.filtra_pertinenti(t["nome"], t.get("descrizione") or "", nuove)


def _scarta(tid: str, voci: list[dict], tenute: list[dict]) -> None:
    """I candidati scartati restano tra i «visti»: non li faccio rileggere a Claude ogni sera."""
    tenuti = {_chiave(v) for v in tenute}
    with _lock:
        d = _leggi()
        t = next((x for x in d["temi"] if x["id"] == tid), None)
        if t:
            t["visti"] = sorted(set(t.get("visti") or []) | {_chiave(v) for v in voci if _chiave(v) not in tenuti})
            _scrivi(d)


def dal_report(articoli: list[dict], quando: str | None = None) -> dict[str, int]:
    """Gli articoli del report delle riviste seguite che parlano di ciascun tema. Ritorna tema → nuovi."""
    quando = quando or _ora()
    esito = {}
    for t in _leggi()["temi"]:
        voci = []
        for a in articoli:
            p = corrisponde(f"{a.get('title', '')} {a.get('abstract', '')}", t["parole"])
            if p:
                voci.append(_voce(a, "riviste", quando, p))
        tenute = _pertinenti(t, voci)
        _scarta(t["id"], voci, tenute)
        with _lock:
            d = _leggi()
            tt = next((x for x in d["temi"] if x["id"] == t["id"]), None)
            if tt:
                esito[t["id"]] = _aggiungi(tt, tenute)
                _scrivi(d)
    return esito


def cerca_letteratura(tid: str, primo_giro: bool = False, avanzamento=None) -> int:
    """Cerca il tema in tutta la letteratura (anno scorso e quest'anno) e tiene i DOI mai visti."""
    t = leggi(tid)
    if not t:
        raise NonSiPuo("Questo tema non c'è più.")
    anno = date.today().year
    quando = _ora()
    trovati: dict[str, dict] = {}
    ricerche = t["ricerche"][:MAX_RICERCHE]
    for i, q in enumerate(ricerche):
        if avanzamento:
            avanzamento(0.6 * i / max(len(ricerche), 1), f"Cerco «{q}»…")
        try:
            risultati, _ = ricerca.cerca(q, (anno - 1, anno), N_PER_RICERCA, ricerca.FONTI, copie_pmc=False)
        except Exception:
            continue
        for r in risultati:
            k = r.chiave()
            if k in trovati:
                continue
            testo = f"{r.title} {r.abstract}"
            trovati[k] = _voce({**r.__dict__, "pdf_libero": r.is_oa}, "letteratura", quando,
                               corrisponde(testo, t["parole"]) or [q])
    # i più recenti per primi
    voci = sorted(trovati.values(), key=lambda v: -(v.get("year") or 0))
    if avanzamento:
        avanzamento(0.65, f"Claude controlla quali dei {len(voci)} articoli trovati sono davvero sul tema…")
    tenute = _pertinenti(t, voci)
    _scarta(tid, voci, tenute)
    voci = tenute
    with _lock:
        d = _leggi()
        tt = next((x for x in d["temi"] if x["id"] == tid), None)
        if not tt:
            return 0
        n = _aggiungi(tt, voci)
        tt["ultimo"] = quando
        if primo_giro:        # quello che c'era già quando hai iniziato a seguirlo non è «nuovo»
            tt["visto_il"] = _ora()
        _scrivi(d)
    if avanzamento:
        avanzamento(1, "Fatto")
    return n


def aggiorna_tutti(articoli_report: list[dict] | None = None, log=None) -> dict[str, int]:
    """Per il report della sera: riviste seguite + tutta la letteratura, per ogni tema."""
    esito = dal_report(articoli_report or []) if articoli_report else {}
    for t in elenco():
        try:
            esito[t["id"]] = esito.get(t["id"], 0) + cerca_letteratura(t["id"])
        except Exception:
            if log:
                log.exception("Tema %s: ricerca non riuscita", t["nome"])
    return esito


def con_stato(t: dict) -> dict:
    """Aggiunge a ogni articolo se è già in libreria e se è nuovo (dopo l'ultima visita)."""
    titoli = {normalizza(k): v for k, v in lib.titoli_in_libreria().items()}
    visto = t.get("visto_il") or ""
    for a in t.get("articoli") or []:
        a["in_libreria"] = (lib.esiste_duplicato(a["doi"], None) if a.get("doi") else "") or \
            titoli.get(normalizza(a["title"]), "")
        a["nuovo"] = a.get("trovato", "") > visto
        a["chiave"] = _chiave(a)
    return t
