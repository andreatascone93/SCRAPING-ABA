"""Ricerca di nuovi articoli su fonti ufficiali e gratuite, e download dei soli PDF open access.

Fonti: PubMed (NCBI E-utilities), OpenAlex, ERIC, Crossref. Per i PDF vedi scaricatore.py
(PubMed Central, OpenAlex, Unpaywall, Semantic Scholar, ERIC, editore, Europe PMC).
Nessun aggiramento di paywall: se non esiste una copia libera e legale, l'articolo
viene salvato come "da procurare".
"""

from __future__ import annotations

import html
import re
import tempfile
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

import requests

import impostazioni
import libreria as lib
from importa import normalizza

UA = "ABA-Libreria/1.0"
TIMEOUT = 25

# Riviste ABA: ISSN (verificati su OpenAlex) e nomi per filtrare le altre fonti
RIVISTE_ABA = {
    "Journal of Applied Behavior Analysis": ["0021-8855", "1938-3703"],
    "Journal of the Experimental Analysis of Behavior": ["0022-5002", "1938-3711"],
    "Behavior Analysis in Practice": ["1998-1929", "2196-8934"],
    "The Analysis of Verbal Behavior": ["0889-9401", "2196-8926"],
    "Behavioral Interventions": ["1072-0847", "1099-078X"],
    "Perspectives on Behavior Science": ["2520-8969", "2520-8977"],
    "The Behavior Analyst": ["0738-6729", "2196-8918"],
    "Behavior Modification": ["0145-4455", "1552-4167"],
    "Education and Treatment of Children": ["0748-8491", "1934-8924"],
}
ISSN_ABA = [i for v in RIVISTE_ABA.values() for i in v]
# nomi normalizzati (con e senza "The") + abbreviazioni NLM usate da PubMed
NOMI_ABA = {normalizza(n) for n in RIVISTE_ABA} | {normalizza(n.removeprefix("The ")) for n in RIVISTE_ABA} | {
    "j appl behav anal", "j exp anal behav", "behav anal pract", "anal verbal behav",
    "behav interv", "perspect behav sci", "behav anal", "behav modif", "educ treat children",
}

FONTI = ["PubMed", "OpenAlex", "ERIC", "Crossref"]


@dataclass
class Risultato:
    title: str
    authors: list = field(default_factory=list)   # lista di nomi "Nome Cognome" o dict Crossref
    year: int | None = None
    journal: str = ""
    doi: str = ""
    abstract: str = ""
    fonti: list = field(default_factory=list)
    pdf_urls: list = field(default_factory=list)  # link a PDF liberi già noti
    pmcid: str = ""
    pmc_oa: bool = False                          # nel sottoinsieme Open Access di PMC
    eric_id: str = ""
    is_oa: bool = False
    in_libreria: str = ""                         # cartella se già presente
    citazioni: int | None = None                  # quante volte è citato (OpenAlex)
    tipi: list = field(default_factory=list)      # tipo di pubblicazione dichiarato (es. "Review")

    def chiave(self) -> str:
        return self.doi.lower() if self.doi else "t:" + normalizza(self.title)

    def meta(self) -> dict:
        return {
            "doi": self.doi.lower() or None,
            "title": self.title,
            "authors": self.authors,
            "year": self.year,
            "journal": self.journal,
            "abstract": self.abstract,
            "pmcid": self.pmcid or None,
        }


def _sessione() -> requests.Session:
    s = requests.Session()
    s.headers["User-Agent"] = UA
    return s


S = _sessione()


def _pulisci(testo: str) -> str:
    testo = html.unescape(re.sub(r"<[^>]+>", " ", testo or ""))
    return re.sub(r"\s+", " ", testo).strip()


PAROLE_MINUSCOLE = {"of", "and", "the", "in", "on", "for", "to", "a", "an", "&"}


def _rivista(nome: str) -> str:
    """PubMed scrive "Journal of applied behavior analysis : JABA" -> "Journal of Applied Behavior Analysis"."""
    nome = _pulisci(nome).split(" : ")[0].strip()
    if nome:
        parole = nome.split()
        nome = " ".join(w if (i and w in PAROLE_MINUSCOLE) else w[:1].upper() + w[1:] for i, w in enumerate(parole))
    return nome


def _doi(x: str | None) -> str:
    if not x:
        return ""
    return re.sub(r"^https?://(dx\.)?doi\.org/", "", x.strip(), flags=re.I).lower()


# --------------------------------------------------------------------------- #
# Fonti
# --------------------------------------------------------------------------- #

def cerca_pubmed(q: str, anni: tuple[int, int], n: int, solo_aba: bool) -> list[Risultato]:
    base = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
    term = f"({q}) AND {anni[0]}:{anni[1]}[dp]"
    if solo_aba:
        term += " AND (" + " OR ".join(f'"{i}"[is]' for i in ISSN_ABA) + ")"
    r = S.get(f"{base}/esearch.fcgi", params={"db": "pubmed", "term": term, "retmax": n,
                                               "retmode": "json", "tool": "aba-libreria"}, timeout=TIMEOUT)
    r.raise_for_status()
    ids = r.json()["esearchresult"].get("idlist", [])
    if not ids:
        return []
    time.sleep(0.4)
    r = S.get(f"{base}/efetch.fcgi", params={"db": "pubmed", "id": ",".join(ids), "retmode": "xml",
                                              "tool": "aba-libreria"}, timeout=60)
    r.raise_for_status()
    out = []
    for art in ET.fromstring(r.content).iter("PubmedArticle"):
        a = art.find("MedlineCitation/Article")
        if a is None:
            continue
        titolo = _pulisci("".join(a.find("ArticleTitle").itertext()) if a.find("ArticleTitle") is not None else "")
        abstract = " ".join(_pulisci("".join(t.itertext())) for t in a.findall("Abstract/AbstractText"))
        autori = []
        for au in a.findall("AuthorList/Author"):
            cogn, nome = au.findtext("LastName"), au.findtext("ForeName")
            if cogn:
                autori.append({"given": nome or "", "family": cogn})
            elif au.findtext("CollectiveName"):
                autori.append({"name": au.findtext("CollectiveName")})
        anno = a.findtext("Journal/JournalIssue/PubDate/Year") or (a.findtext("Journal/JournalIssue/PubDate/MedlineDate") or "")[:4]
        ids_art = {i.get("IdType"): (i.text or "") for i in art.findall("PubmedData/ArticleIdList/ArticleId")}
        tipi = [t.text for t in a.findall("PublicationTypeList/PublicationType")
                if t.text in ("Review", "Systematic Review", "Meta-Analysis", "Comparative Study",
                              "Randomized Controlled Trial", "Clinical Trial")]
        res = Risultato(
            title=titolo.rstrip("."), authors=autori, year=int(anno) if anno.isdigit() else None,
            journal=_rivista(a.findtext("Journal/Title") or ""), doi=_doi(ids_art.get("doi")), abstract=abstract,
            fonti=["PubMed"], pmcid=ids_art.get("pmc", ""), tipi=tipi,
        )
        out.append(res)
    return out


def _abstract_openalex(inv: dict | None) -> str:
    if not inv:
        return ""
    pos = {}
    for parola, idx in inv.items():
        for i in idx:
            pos[i] = parola
    return " ".join(pos[i] for i in sorted(pos))


def cerca_openalex(q: str, anni: tuple[int, int], n: int, solo_aba: bool) -> list[Risultato]:
    filtri = [f"from_publication_date:{anni[0]}-01-01", f"to_publication_date:{anni[1]}-12-31", "type:article|review"]
    if solo_aba:
        filtri.append("primary_location.source.issn:" + "|".join(ISSN_ABA))
    params = {"search": q, "filter": ",".join(filtri), "per-page": min(n, 200)}
    chiave = impostazioni.leggi().get("openalex_api_key", "").strip()
    if chiave:
        params["api_key"] = chiave
    for tentativo in range(2):
        r = S.get("https://api.openalex.org/works", params=params, timeout=TIMEOUT)
        if r.status_code == 429 and tentativo == 0:
            attesa = min(int((r.json() or {}).get("retryAfter", 20)), 45)
            time.sleep(attesa)
            continue
        break
    if r.status_code == 429:
        raise RuntimeError("OpenAlex limita le ricerche senza chiave: riprova tra poco o inserisci una chiave gratuita nelle Impostazioni")
    r.raise_for_status()
    out = []
    for w in r.json().get("results", []):
        src = ((w.get("primary_location") or {}).get("source") or {})
        pdfs = []
        best = w.get("best_oa_location") or {}
        if best.get("pdf_url"):
            pdfs.append(best["pdf_url"])
        for loc in w.get("locations") or []:
            if loc.get("pdf_url") and loc["pdf_url"] not in pdfs and loc.get("is_oa"):
                pdfs.append(loc["pdf_url"])
        pmcid = ((w.get("ids") or {}).get("pmcid") or "").rstrip("/").split("/")[-1]
        out.append(Risultato(
            title=_pulisci(w.get("title") or w.get("display_name") or ""),
            authors=[a["author"]["display_name"] for a in w.get("authorships") or [] if a.get("author")],
            year=w.get("publication_year"),
            journal=src.get("display_name") or "",
            doi=_doi(w.get("doi")),
            abstract=_abstract_openalex(w.get("abstract_inverted_index")),
            fonti=["OpenAlex"], pdf_urls=pdfs, pmcid=pmcid if pmcid.upper().startswith("PMC") else "",
            is_oa=bool((w.get("open_access") or {}).get("is_oa")) and bool(pdfs or pmcid),
            citazioni=w.get("cited_by_count"), tipi=["Review"] if w.get("type") == "review" else [],
        ))
    return out


def cerca_eric(q: str, anni: tuple[int, int], n: int, solo_aba: bool) -> list[Risultato]:
    search = f"({q}) AND publicationdateyear:[{anni[0]} TO {anni[1]}]"
    r = S.get("https://api.ies.ed.gov/eric/", params={
        "search": search, "format": "json", "rows": n,
        "fields": "id,title,author,description,publicationdateyear,source,e_fulltextauth,url",
    }, timeout=TIMEOUT)
    r.raise_for_status()
    out = []
    for d in r.json().get("response", {}).get("docs", []):
        eric_id = d.get("id", "")
        full = str(d.get("e_fulltextauth", "")) == "1"
        url = d.get("url") or ""
        res = Risultato(
            title=_pulisci(d.get("title", "")),
            authors=[{"family": a.split(",")[0].strip(), "given": a.split(",", 1)[1].strip() if "," in a else ""}
                     for a in d.get("author", [])],
            year=d.get("publicationdateyear"),
            journal=d.get("source", ""),
            doi=_doi(url) if "doi.org" in url else "",
            abstract=_pulisci(d.get("description", "")),
            fonti=["ERIC"], eric_id=eric_id,
            pdf_urls=[f"https://files.eric.ed.gov/fulltext/{eric_id}.pdf"] if full else [],
            is_oa=full,
        )
        if solo_aba and normalizza(res.journal) not in NOMI_ABA:
            continue
        out.append(res)
    return out


def cerca_crossref(q: str, anni: tuple[int, int], n: int, solo_aba: bool) -> list[Risultato]:
    filtri = [f"from-pub-date:{anni[0]}", f"until-pub-date:{anni[1]}", "type:journal-article"]
    if solo_aba:
        filtri += [f"issn:{i}" for i in ISSN_ABA]
    r = S.get("https://api.crossref.org/works", params={
        "query.bibliographic": q, "filter": ",".join(filtri), "rows": min(n, 100),
        "select": "DOI,title,author,issued,container-title,abstract",
    }, timeout=TIMEOUT)
    r.raise_for_status()
    from importa import meta_da_crossref
    out = []
    for item in r.json()["message"].get("items", []):
        m = meta_da_crossref(item)
        if not m["title"]:
            continue
        out.append(Risultato(title=m["title"], authors=m["authors"], year=m["year"], journal=m["journal"],
                             doi=m["doi"], abstract=m["abstract"], fonti=["Crossref"]))
    return out


PAROLE_VUOTE = {"and", "or", "not", "the", "of", "in", "on", "for", "to", "with", "a", "an", "by", "at"}


def _schema_parola(w: str) -> str:
    """Parola esatta con plurale inglese: stereotypy -> stereotypy|stereotypies."""
    if w.endswith("ies"):
        base, suff = w[:-3], "(y|ies)"
    elif w.endswith("y") and len(w) > 3:
        base, suff = w[:-1], "(y|ies)"
    elif w.endswith("s") and not w.endswith("ss") and len(w) > 3:
        base, suff = w[:-1], "(s|es)?"
    else:
        base, suff = w, "(s|es)?"
    return rf"\b{re.escape(base)}{suff}\b"


def pertinente(r: "Risultato", q: str) -> bool:
    """Vero se tutte le parole della ricerca compaiono nel titolo o nell'abstract."""
    parole = [w for w in normalizza(q).split() if len(w) > 2 and w not in PAROLE_VUOTE]
    testo = normalizza(f"{r.title} {r.abstract}")
    return all(re.search(_schema_parola(w), testo) for w in parole)


def arricchisci_europepmc(risultati: list["Risultato"]) -> None:
    """Cerca su Europe PMC (per DOI) la copia gratuita su PubMed Central."""
    senza = [r for r in risultati if r.doi]
    for i in range(0, len(senza), 50):
        gruppo = {r.doi.lower(): r for r in senza[i:i + 50]}
        query = " OR ".join(f'DOI:"{d}"' for d in gruppo)
        try:
            resp = S.get("https://www.ebi.ac.uk/europepmc/webservices/rest/search",
                         params={"query": query, "format": "json", "pageSize": 100, "resultType": "lite"},
                         timeout=TIMEOUT)
            resp.raise_for_status()
            for d in resp.json().get("resultList", {}).get("result", []):
                r = gruppo.get((d.get("doi") or "").lower())
                if r and d.get("pmcid"):
                    r.pmcid = d["pmcid"]
                    if d.get("isOpenAccess") == "Y":
                        r.pmc_oa = True
                        r.is_oa = True
        except Exception:
            continue
        time.sleep(0.3)


def titoli_libreria() -> dict[str, str]:
    """Titoli normalizzati già presenti in libreria -> cartella."""
    return {normalizza(t): c for t, c in lib.titoli_in_libreria().items()}


CERCATORI = {"PubMed": cerca_pubmed, "OpenAlex": cerca_openalex, "ERIC": cerca_eric, "Crossref": cerca_crossref}


# --------------------------------------------------------------------------- #
# Unione e deduplicazione
# --------------------------------------------------------------------------- #

def _unisci(a: Risultato, b: Risultato) -> Risultato:
    for campo in ("doi", "abstract", "journal", "pmcid", "eric_id"):
        if not getattr(a, campo) and getattr(b, campo):
            setattr(a, campo, getattr(b, campo))
    if len(b.abstract) > len(a.abstract):
        a.abstract = b.abstract
    if not a.year and b.year:
        a.year = b.year
    if not a.authors and b.authors:
        a.authors = b.authors
    a.fonti = sorted(set(a.fonti) | set(b.fonti), key=FONTI.index)
    a.pdf_urls += [u for u in b.pdf_urls if u not in a.pdf_urls]
    a.is_oa = a.is_oa or b.is_oa
    if b.citazioni is not None and (a.citazioni is None or b.citazioni > a.citazioni):
        a.citazioni = b.citazioni
    a.tipi += [t for t in b.tipi if t not in a.tipi]
    return a


def cerca(q: str, anni: tuple[int, int], n: int, fonti: list[str], solo_aba: bool = False,
          avanzamento=None, filtro_pertinenza: bool = True,
          copie_pmc: bool = True) -> tuple[list[Risultato], dict[str, str]]:
    """Interroga le fonti scelte. Ritorna (risultati unificati, errori per fonte)."""
    tutti: list[Risultato] = []
    errori: dict[str, str] = {}
    # ordine di unione: le fonti con metadati più puliti per prime
    fonti = sorted(fonti, key=["OpenAlex", "Crossref", "PubMed", "ERIC"].index)
    for i, nome in enumerate(fonti):
        if avanzamento:
            avanzamento(i / max(len(fonti), 1), f"Cerco su {nome}…")
        try:
            tutti += CERCATORI[nome](q, anni, n, solo_aba)
        except Exception as e:  # una fonte che non risponde non blocca le altre
            errori[nome] = f"{type(e).__name__}: {e}"[:300]
    if avanzamento:
        avanzamento(1.0, "Unisco i risultati…")

    per_doi: dict[str, Risultato] = {}
    per_titolo: dict[str, Risultato] = {}
    unici: list[Risultato] = []
    for r in tutti:
        if not r.title:
            continue
        t = normalizza(r.title)
        esistente = (per_doi.get(r.doi) if r.doi else None) or per_titolo.get(t)
        if esistente:
            _unisci(esistente, r)
            if esistente.doi:
                per_doi[esistente.doi] = esistente
            continue
        unici.append(r)
        per_titolo[t] = r
        if r.doi:
            per_doi[r.doi] = r

    n_prima = len(unici)
    if filtro_pertinenza:
        unici = [r for r in unici if pertinente(r, q)]
    if n_prima - len(unici):
        errori["_filtrati"] = str(n_prima - len(unici))
    if copie_pmc:   # chi fa più ricerche di fila lo fa una volta sola alla fine (agente.py, temi.py)
        if avanzamento:
            avanzamento(1.0, "Cerco copie gratuite su PubMed Central…")
        arricchisci_europepmc(unici)
    for r in unici:
        if r.title.isupper():
            r.title = r.title.capitalize()
    titoli_lib = titoli_libreria()
    for r in unici:
        r.in_libreria = lib.esiste_duplicato(r.doi, None) or titoli_lib.get(normalizza(r.title), "")
    unici.sort(key=lambda r: (-(r.year or 0), r.title.lower()))
    return unici, errori


# --------------------------------------------------------------------------- #
# Download dei PDF open access (il lavoro vero è in scaricatore.py)
# --------------------------------------------------------------------------- #

def info_download(r: Risultato) -> dict:
    return {"doi": r.doi, "title": r.title, "pmcid": r.pmcid, "eric_id": r.eric_id, "pdf_urls": r.pdf_urls}


def aggiungi_risultati(risultati: list[Risultato], topic: str, tags: list[str], query: str,
                       avanzamento=None) -> list[dict]:
    """Scarica (se possibile) e salva in libreria i risultati scelti."""
    import scaricatore
    from importa import hash_file
    esiti = []
    with tempfile.TemporaryDirectory() as tmp:
        for i, r in enumerate(risultati):
            etichetta = f"{i + 1} di {len(risultati)} · {r.title[:60]}{'…' if len(r.title) > 60 else ''}"
            if avanzamento:
                avanzamento(i / max(len(risultati), 1), etichetta)
            try:
                if dup := (lib.esiste_duplicato(r.doi, None) or titoli_libreria().get(normalizza(r.title))):
                    esiti.append({"titolo": r.title, "stato": "già in libreria", "cartella": dup})
                    continue
                messaggio = (lambda m, i=i, e=etichetta: avanzamento(i / max(len(risultati), 1), f"{e} — {m}")) if avanzamento else None
                esito = scaricatore.trova_e_scarica(info_download(r), Path(tmp), messaggio)
                meta = {
                    **r.meta(),
                    "pmcid": r.pmcid or esito.pmcid or None,
                    "eric_id": r.eric_id or None,
                    "topic": topic, "tags": tags,
                    "source": "Ricerca: " + ", ".join(r.fonti),
                    "search_query": query,
                    "oa_url": esito.url or None,
                    "pdf_fonte": esito.fonte or None,
                    "ricerca_pdf": esito.riepilogo(),
                }
                if esito.pdf:
                    meta["file_hash"] = hash_file(esito.pdf)
                dest = lib.aggiungi_articolo(esito.pdf, meta)
                esiti.append({"titolo": r.title, "stato": "scaricato" if esito.pdf else "da procurare",
                              "gratis_a_mano": bool(esito.link_gratuito) and not esito.pdf,
                              "fonte": esito.fonte, "uid": meta.get("id") or lib.leggi_meta(dest).get("id"),
                              "cartella": dest.relative_to(lib.LIBRERIA).as_posix()})
            except Exception as e:
                esiti.append({"titolo": r.title, "stato": "errore", "cartella": f"{type(e).__name__}: {e}"})
            time.sleep(0.3)
    if avanzamento:
        avanzamento(1.0, "Fatto")
    return esiti


def oa_per_doi(dois: list[str]) -> set[str]:
    """DOI che OpenAlex segnala con un PDF libero (filtro per DOI, a gruppi di 50)."""
    liberi: set[str] = set()
    chiave = impostazioni.leggi().get("openalex_api_key", "").strip()
    for i in range(0, len(dois), 50):
        gruppo = dois[i:i + 50]
        params = {"filter": "doi:" + "|".join(gruppo), "per-page": 50, "select": "doi,open_access,best_oa_location"}
        if chiave:
            params["api_key"] = chiave
        try:
            r = S.get("https://api.openalex.org/works", params=params, timeout=TIMEOUT)
            if r.status_code != 200:
                continue
            for w in r.json().get("results", []):
                best = w.get("best_oa_location") or {}
                if (w.get("open_access") or {}).get("is_oa") and best.get("pdf_url"):
                    liberi.add(_doi(w.get("doi")))
        except requests.RequestException:
            continue
        time.sleep(0.3)
    return liberi


def citazioni_per_doi(dois: list[str]) -> dict[str, int]:
    """Quante citazioni ha ogni DOI secondo OpenAlex (a gruppi di 50). I DOI che non conosce mancano."""
    out: dict[str, int] = {}
    chiave = impostazioni.leggi().get("openalex_api_key", "").strip()
    for i in range(0, len(dois), 50):
        params = {"filter": "doi:" + "|".join(dois[i:i + 50]), "per-page": 50, "select": "doi,cited_by_count"}
        if chiave:
            params["api_key"] = chiave
        try:
            r = S.get("https://api.openalex.org/works", params=params, timeout=TIMEOUT)
            if r.status_code != 200:
                continue
            for w in r.json().get("results", []):
                if w.get("doi") and w.get("cited_by_count") is not None:
                    out[_doi(w["doi"])] = int(w["cited_by_count"])
        except (requests.RequestException, ValueError):
            continue
        time.sleep(0.3)
    return out


def pdf_openalex(doi: str) -> list[str]:
    """Link a PDF liberi segnalati da OpenAlex per un singolo DOI."""
    params = {}
    if chiave := impostazioni.leggi().get("openalex_api_key", "").strip():
        params["api_key"] = chiave
    r = S.get(f"https://api.openalex.org/works/doi:{doi}", params=params, timeout=TIMEOUT)
    if r.status_code != 200:
        return []
    w = r.json()
    urls = []
    for loc in [w.get("best_oa_location")] + (w.get("locations") or []):
        if loc and loc.get("is_oa") and loc.get("pdf_url") and loc["pdf_url"] not in urls:
            urls.append(loc["pdf_url"])
    return urls
