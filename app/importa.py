"""Importazione dei PDF: riconoscimento tramite DOI o titolo (Crossref) e copia nella libreria."""

from __future__ import annotations

import hashlib
import html
import re
import time
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path

import logging

import requests
from pypdf import PdfReader

import libreria as lib

CROSSREF = "https://api.crossref.org/works"
# User-Agent educato, senza dati personali
HEADERS = {"User-Agent": "ABA-Libreria/0.1 (archivio personale di articoli; python-requests)"}
SOGLIA_TITOLO = 0.90       # ricerca per titolo: deve essere quasi identico
SOGLIA_DOI = 0.55          # DOI trovato nel PDF: basta che il titolo sia compatibile

logging.getLogger("pypdf").setLevel(logging.ERROR)

DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s\"<>]+)", re.IGNORECASE)


@dataclass
class Esito:
    file: str
    stato: str             # "importato" | "da verificare" | "duplicato" | "errore"
    dettaglio: str = ""
    cartella: str = ""


# --------------------------------------------------------------------------- #
# Utilità
# --------------------------------------------------------------------------- #

def hash_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blocco in iter(lambda: f.read(1 << 20), b""):
            h.update(blocco)
    return h.hexdigest()


def normalizza(testo: str) -> str:
    testo = html.unescape(re.sub(r"<[^>]+>", " ", testo or "")).lower()
    testo = testo.replace("’", "'").replace("–", "-").replace("—", "-")
    testo = re.sub(r"[^a-z0-9 ]+", " ", testo)
    return re.sub(r"\s+", " ", testo).strip()


def somiglianza(a: str, b: str) -> float:
    a, b = normalizza(a), normalizza(b)
    if not a or not b:
        return 0.0
    r = SequenceMatcher(None, a, b).ratio()
    # nome file troncato (es. "...Intensive Care Uni"): accetta se è l'inizio del titolo vero
    corto, lungo = sorted((a, b), key=len)
    if len(corto) >= 30 and lungo.startswith(corto):
        r = max(r, 0.95)
    # titolo senza sottotitolo ("Titolo" vs "Titolo: sottotitolo")
    if len(corto) >= 25 and lungo.startswith(corto + " "):
        r = max(r, 0.92)
    return r


def titolo_da_nome_file(path: Path) -> str:
    t = path.stem.replace("_", " ")
    t = re.sub(r"\s*\(\d+\)$", "", t)  # "titolo (1).pdf"
    return t.strip()


def testo_prime_pagine(path: Path, pagine: int = 2) -> tuple[str, str]:
    """Ritorna (testo delle prime pagine, titolo nei metadati del PDF)."""
    try:
        reader = PdfReader(str(path))
        testo = "\n".join((reader.pages[i].extract_text() or "") for i in range(min(pagine, len(reader.pages))))
        titolo_meta = str((reader.metadata or {}).get("/Title") or "")
        return testo, titolo_meta
    except Exception:
        return "", ""


def estrai_doi(testo: str) -> list[str]:
    visti = []
    for m in DOI_RE.finditer(testo):
        doi = m.group(1).rstrip(".,;)]}").lower()
        if doi not in visti:
            visti.append(doi)
    return visti


# --------------------------------------------------------------------------- #
# Crossref
# --------------------------------------------------------------------------- #

def _get(url: str, **params) -> dict | None:
    for tentativo in range(3):
        try:
            r = requests.get(url, params=params or None, headers=HEADERS, timeout=20)
            if r.status_code == 404:
                return None
            if r.status_code == 429:
                time.sleep(2 + tentativo * 3)
                continue
            r.raise_for_status()
            return r.json().get("message")
        except requests.RequestException:
            time.sleep(1 + tentativo)
    return None


def crossref_doi(doi: str) -> dict | None:
    return _get(f"{CROSSREF}/{requests.utils.quote(doi, safe='/')}")


def crossref_titolo(titolo: str) -> list[dict]:
    msg = _get(CROSSREF, **{"query.bibliographic": titolo, "rows": 5,
                            "select": "DOI,title,author,issued,published,container-title,abstract,type"})
    return (msg or {}).get("items", []) if msg else []


def meta_da_crossref(item: dict) -> dict:
    anno = None
    for campo in ("issued", "published", "published-print", "published-online"):
        parti = (item.get(campo) or {}).get("date-parts") or [[None]]
        if parti and parti[0] and parti[0][0]:
            anno = int(parti[0][0])
            break
    abstract = item.get("abstract") or ""
    if abstract:
        abstract = html.unescape(re.sub(r"<[^>]+>", " ", abstract))
        abstract = re.sub(r"\s+", " ", abstract).strip()
        abstract = re.sub(r"^(abstract|summary)\s*", "", abstract, flags=re.I)
    autori = []
    for a in item.get("author") or []:
        autori.append({k: a[k] for k in ("given", "family", "name") if a.get(k)})
    titolo = html.unescape(re.sub(r"<[^>]+>", "", " ".join(item.get("title") or []))).strip()
    titolo = re.sub(r"\s+", " ", titolo)
    if titolo.isupper():   # vecchi articoli JABA: "FUNCTIONAL ANALYSIS..." -> "Functional analysis..."
        titolo = titolo.capitalize()
    return {
        "doi": (item.get("DOI") or "").lower(),
        "title": titolo,
        "authors": autori,
        "year": anno,
        "journal": html.unescape((item.get("container-title") or [""])[0]),
        "abstract": abstract,
    }


def riconosci(path: Path) -> tuple[dict | None, str]:
    """Cerca di identificare il PDF. Ritorna (metadati o None, spiegazione)."""
    titolo_rif = titolo_da_nome_file(path)
    testo, titolo_meta = testo_prime_pagine(path)
    if len(titolo_rif.split()) < 4 and len(titolo_meta.split()) >= 4:
        titolo_rif = titolo_meta            # nome file poco utile: usa il titolo interno
    nome_utile = len(titolo_rif.split()) >= 4

    # 1) DOI scritto nel PDF
    dois = estrai_doi(testo)
    for doi in dois[:5]:
        item = crossref_doi(doi)
        if not item:
            continue
        meta = meta_da_crossref(item)
        s = somiglianza(meta["title"], titolo_rif)
        if not nome_utile or s >= SOGLIA_DOI:
            return meta, f"DOI nel PDF ({doi}), titolo compatibile al {s:.0%}"
        # alcuni titoli nel nome file sono abbreviati: controlla se compare nel testo del PDF
        if normalizza(meta["title"])[:60] and normalizza(meta["title"])[:60] in normalizza(testo):
            return meta, f"DOI nel PDF ({doi}), titolo presente nella prima pagina"

    # 2) Ricerca per titolo
    if nome_utile:
        candidati = crossref_titolo(titolo_rif)
        migliore, punteggio = None, 0.0
        for item in candidati:
            t = " ".join(item.get("title") or [])
            s = somiglianza(t, titolo_rif)
            if s > punteggio:
                migliore, punteggio = item, s
        if migliore and punteggio >= SOGLIA_TITOLO:
            meta = meta_da_crossref(migliore)
            return meta, f"Trovato per titolo (somiglianza {punteggio:.0%})"
        if migliore:
            return None, f"Nessuna corrispondenza sicura (migliore: {punteggio:.0%})"

    motivo = "DOI trovato ma titolo non corrispondente" if dois else "Nessun DOI e nessuna corrispondenza per titolo"
    return None, motivo


# --------------------------------------------------------------------------- #
# Import
# --------------------------------------------------------------------------- #

def importa_pdf(path: Path, topic: str | None = None, tags: list[str] | None = None,
                fonte: str = "Importazione manuale", nome_originale: str | None = None) -> Esito:
    nome = nome_originale or path.name
    try:
        h = hash_file(path)
        if dup := lib.esiste_duplicato(None, h):
            return Esito(nome, "duplicato", "Stesso file già presente", dup)

        meta, spiegazione = riconosci(path)
        if meta and (dup := lib.esiste_duplicato(meta.get("doi"), None)):
            if lib.trova_pdf(lib.LIBRERIA / dup) is None:      # l'articolo c'era ma senza PDF: li metto insieme
                lib.allega_pdf(dup, path, h)
                return Esito(nome, "importato", f"PDF aggiunto all'articolo che non l'aveva ({meta['doi']})", dup)
            return Esito(nome, "duplicato", f"Stesso DOI già presente ({meta['doi']})", dup)

        base = {
            "topic": topic or lib.TOPIC_DEFAULT,
            "tags": tags or [],
            "source": fonte,
            "original_filename": nome,
            "file_hash": h,
            "match": spiegazione,
        }
        if meta:
            dest = lib.aggiungi_articolo(path, {**meta, **base}, da_verificare=False)
            return Esito(nome, "importato", spiegazione, dest.relative_to(lib.LIBRERIA).as_posix())

        # non riconosciuto: va in "Da classificare/_Da verificare" con il nome originale
        provvisori = {"doi": None, "title": titolo_da_nome_file(Path(nome)), "authors": [],
                      "year": None, "journal": "", "abstract": ""}
        base["topic"] = lib.TOPIC_DEFAULT
        if path.name != nome:   # file caricato dal browser: ripristina il nome originale
            tmp = path.with_name(nome)
            path.rename(tmp)
            path = tmp
        dest = lib.aggiungi_articolo(path, {**provvisori, **base}, da_verificare=True)
        return Esito(nome, "da verificare", spiegazione, dest.relative_to(lib.LIBRERIA).as_posix())
    except Exception as e:  # un PDF problematico non deve fermare gli altri
        return Esito(nome, "errore", f"{type(e).__name__}: {e}")


def importa_cartella(cartella: Path, fonte: str | None = None, avanzamento=None) -> list[Esito]:
    """Importa tutti i PDF di una cartella (solo copia: gli originali non vengono toccati)."""
    lib.allinea_catalogo()
    pdfs = sorted(p for p in cartella.iterdir() if p.suffix.lower() == ".pdf" and not p.name.startswith("."))
    esiti = []
    for i, p in enumerate(pdfs, 1):
        if avanzamento:
            avanzamento(i, len(pdfs), p.name)
        esiti.append(importa_pdf(p, fonte=fonte or f"Cartella {cartella.name}"))
        time.sleep(0.2)   # gentilezza verso Crossref
    return esiti
