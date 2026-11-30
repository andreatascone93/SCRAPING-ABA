"""Trova e scarica i PDF degli articoli quando ne esiste una copia gratuita e legale (open access).

Per ogni articolo provo, in quest'ordine, le fonti ufficiali:

 1. PubMed Central Open Access: dataset ufficiale NCBI su AWS (solo il PDF dell'articolo, mai i supplementi)
 2. i link già trovati durante la ricerca (OpenAlex, ERIC)
 3. OpenAlex per DOI: tutte le copie aperte note (editore, archivi istituzionali, preprint)
 4. Unpaywall (solo se nelle Impostazioni c'è un'email)
 5. Semantic Scholar (campo openAccessPdf)
 6. ERIC full text (manoscritti degli autori depositati in ERIC), cercato per titolo
 7. editore: link diretto al PDF di Springer (BAP, PoBS, TAVB, The Behavior Analyst) quando è aperto
 8. Europe PMC e PubMed Central: la copia gratuita di un articolo che si legge gratis su PMC

Ogni file deve essere davvero un PDF e corrispondere al titolo dell'articolo (così evito materiali
supplementari, copertine e pagine di accesso). Se un sito blocca i programmi (pagina di verifica,
accesso richiesto) non provo ad aggirarlo: salvo il link alla copia gratuita, che Andrea può aprire
con un clic dalla scheda dell'articolo, e l'app prende il PDF dalla cartella Download.

Mai Sci-Hub, LibGen o simili.
"""

from __future__ import annotations

import logging
import re
import shutil
import tempfile
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from io import BytesIO
from pathlib import Path

import requests
from pypdf import PdfReader

import impostazioni
import libreria as lib
from importa import hash_file, normalizza, somiglianza

log = logging.getLogger("scaricatore")
logging.getLogger("pypdf").setLevel(logging.ERROR)

UA = "ABA-Libreria/1.0"
TIMEOUT = 25
MAX_BYTES = 150 * 1024 * 1024
MIN_BYTES = 8 * 1024          # sotto questa dimensione non è un articolo

S = requests.Session()
S.headers["User-Agent"] = UA

# nomi di file tipici dei materiali supplementari (non sono l'articolo)
RE_SUPPLEMENTO = re.compile(r"(supp|suppl|supplement|mmc\d|sj-pdf|moesm|media-\d|appendix|esm\d)", re.IGNORECASE)
PAROLE_VUOTE = {"the", "and", "for", "with", "from", "into", "that", "this", "their", "over", "under",
                "using", "use", "via", "effects", "effect", "evaluation", "analysis", "study"}

PMC_S3 = "https://pmc-oa-opendata.s3.amazonaws.com/"


@dataclass
class Tentativo:
    fonte: str
    url: str
    esito: str = ""


@dataclass
class Esito:
    pdf: Path | None = None
    url: str = ""
    fonte: str = ""
    link_gratuito: str = ""            # copia gratuita da aprire a mano (sito che blocca i programmi)
    fonte_link: str = ""
    pmcid: str = ""
    tentativi: list[Tentativo] = field(default_factory=list)

    @property
    def trovato(self) -> bool:
        return self.pdf is not None

    def riepilogo(self) -> dict:
        """Cosa salvo in metadati.json → "ricerca_pdf"."""
        if self.trovato:
            stato = "scaricato"
        elif self.link_gratuito:
            stato = "gratis da scaricare a mano"
        else:
            stato = "nessuna copia gratuita"
        return {
            "data": datetime.now().isoformat(timespec="seconds"),
            "stato": stato,
            "fonte": self.fonte or None,
            "url": self.url or None,
            "link_gratuito": self.link_gratuito or None,
            "fonte_link": self.fonte_link or None,
            "tentativi": [{"fonte": t.fonte, "url": t.url, "esito": t.esito} for t in self.tentativi][-20:],
        }


# --------------------------------------------------------------------------- #
# Controlli sul file scaricato
# --------------------------------------------------------------------------- #

def parole_titolo(titolo: str) -> list[str]:
    return [w for w in normalizza(titolo).split() if len(w) > 3 and w not in PAROLE_VUOTE]


def corrisponde_al_titolo(dati: bytes | Path, titolo: str) -> tuple[bool, str]:
    """Il PDF sembra l'articolo giusto? Controllo che le parole del titolo compaiano nelle prime pagine.

    Ritorna (ok, motivo). Un PDF senza testo (scansione) viene accettato: non posso controllarlo.
    """
    parole = parole_titolo(titolo)
    if len(parole) < 2:
        return True, "titolo troppo corto per il controllo"
    grezzo = bytes(dati) if isinstance(dati, (bytes, bytearray)) else Path(dati).read_bytes()
    try:
        reader = PdfReader(BytesIO(grezzo))
        if reader.is_encrypted:
            try:
                reader.decrypt("")        # molti PDF degli editori sono "protetti" senza password
            except Exception:
                return True, "PDF protetto dall'editore: non verificabile"
        testo = " ".join((reader.pages[i].extract_text() or "") for i in range(min(3, len(reader.pages))))
        meta_titolo = str((reader.metadata or {}).get("/Title") or "")
    except Exception:
        # PDF che la libreria di lettura non capisce (es. protezione AES): se il file è completo lo tengo
        if b"%%EOF" in grezzo[-4096:]:
            return True, "PDF non leggibile dal controllo ma completo: non verificabile"
        return False, "PDF incompleto o danneggiato"
    testo_n = normalizza(testo + " " + meta_titolo)
    if len(testo_n) < 300:
        return True, "PDF senza testo (scansione): non verificabile"
    compatto = testo_n.replace(" ", "")       # alcuni PDF estraggono il testo senza spazi
    trovate = sum(1 for w in parole if w in testo_n or w in compatto)
    quota = trovate / len(parole)
    if quota >= 0.6 or somiglianza(meta_titolo, titolo) >= 0.85:
        return True, f"titolo ritrovato nel PDF ({round(quota * 100)}%)"
    return False, f"non sembra l'articolo giusto (solo {round(quota * 100)}% delle parole del titolo)"


def _scarica(url: str, titolo: str) -> tuple[bytes | None, str]:
    """Scarica un URL e controlla che sia il PDF dell'articolo. Ritorna (dati, esito leggibile)."""
    if RE_SUPPLEMENTO.search(url.rsplit("/", 1)[-1]):
        return None, "è un materiale supplementare, non l'articolo"
    try:
        with S.get(url, timeout=(10, 40), stream=True, allow_redirects=True,
                   headers={"Accept": "application/pdf,*/*;q=0.8"}) as r:
            if r.status_code in (401, 403):
                return None, f"il sito non permette il download automatico (HTTP {r.status_code})"
            if r.status_code == 404:
                return None, "link non più valido (HTTP 404)"
            if r.status_code == 429:
                return None, "il sito chiede di riprovare più tardi (HTTP 429)"
            if r.status_code != 200:
                return None, f"il sito ha risposto con un errore (HTTP {r.status_code})"
            if RE_SUPPLEMENTO.search(r.url.rsplit("/", 1)[-1].split("?")[0]):
                return None, "è un materiale supplementare, non l'articolo"
            dati = bytearray()
            for blocco in r.iter_content(1 << 16):
                dati += blocco
                if len(dati) > MAX_BYTES:
                    return None, "file troppo grande"
                if len(dati) >= 2048 and b"%PDF-" not in bytes(dati[:1024]):
                    break  # non è un PDF: non serve scaricare il resto
    except requests.RequestException as e:
        return None, f"il sito non risponde ({type(e).__name__})"
    testa = bytes(dati[:1024])
    if b"%PDF-" not in testa:
        t = testa.lower()
        if b"<html" in t or b"<!doctype" in t:
            return None, "il sito mostra una pagina web (accesso o verifica) invece del PDF"
        return None, "non è un PDF"
    if len(dati) < MIN_BYTES:
        return None, "PDF troppo piccolo per essere l'articolo"
    ok, motivo = corrisponde_al_titolo(bytes(dati), titolo)
    if not ok:
        return None, motivo
    return bytes(dati), "scaricato · " + motivo


# --------------------------------------------------------------------------- #
# Fonti di link
# --------------------------------------------------------------------------- #

def _json(url: str, **params) -> dict | None:
    try:
        r = S.get(url, params=params or None, timeout=TIMEOUT)
        if r.status_code != 200:
            return None
        return r.json()
    except (requests.RequestException, ValueError):
        return None


def info_europepmc(doi: str = "", titolo: str = "", pmcid: str = "") -> dict:
    """Europe PMC: PMCID, copia Open Access, PDF disponibile. Cerca per PMCID, DOI o titolo esatto."""
    if pmcid:
        query = f"PMCID:{pmcid}"
    elif doi:
        query = f'DOI:"{doi}"'
    elif titolo:
        query = f'TITLE:"{titolo[:200]}"'
    else:
        return {}
    d = _json("https://www.ebi.ac.uk/europepmc/webservices/rest/search",
              query=query, format="json", pageSize=5, resultType="lite")
    for r in ((d or {}).get("resultList") or {}).get("result", []):
        if doi and (r.get("doi") or "").lower() != doi.lower():
            continue
        if not doi and titolo and somiglianza(r.get("title") or "", titolo) < 0.9:
            continue
        return r
    return {}


def pdf_pmc_open_access(pmcid: str) -> str:
    """URL del PDF principale nel dataset PMC Open Access (https://registry.opendata.aws/ncbi-pmc/)."""
    try:
        r = S.get(PMC_S3, params={"list-type": "2", "prefix": f"{pmcid}.", "max-keys": "200"}, timeout=TIMEOUT)
        chiavi = re.findall(r"<Key>([^<]+)</Key>", r.text)
    except requests.RequestException:
        return ""
    principali = []
    for k in chiavi:
        m = re.fullmatch(rf"({re.escape(pmcid)})\.(\d+)/\1\.\2\.pdf", k)
        if m:
            principali.append((int(m.group(2)), k))
    return PMC_S3 + max(principali)[1] if principali else ""


def link_openalex(doi: str) -> tuple[list[tuple[str, str]], str]:
    """(PDF aperti segnalati da OpenAlex, pagina della copia gratuita)."""
    params = {}
    if chiave := impostazioni.leggi().get("openalex_api_key", "").strip():
        params["api_key"] = chiave
    w = _json(f"https://api.openalex.org/works/doi:{doi}", **params)
    if not w:
        return [], ""
    out: list[tuple[str, str]] = []
    pagina = ""
    for loc in [w.get("best_oa_location")] + (w.get("locations") or []):
        if not loc or not loc.get("is_oa"):
            continue
        src = (loc.get("source") or {}).get("display_name") or "archivio aperto"
        if loc.get("pdf_url") and all(u != loc["pdf_url"] for u, _ in out):
            out.append((loc["pdf_url"], f"OpenAlex · {src}"))
        if not pagina and loc.get("landing_page_url"):
            pagina = loc["landing_page_url"]
    return out, pagina


def link_unpaywall(doi: str) -> tuple[list[tuple[str, str]], str]:
    email = impostazioni.leggi().get("email_unpaywall", "").strip()
    if not email:
        return [], ""
    d = _json(f"https://api.unpaywall.org/v2/{doi}", email=email)
    if not d:
        return [], ""
    out, pagina = [], ""
    for loc in [d.get("best_oa_location")] + (d.get("oa_locations") or []):
        if not loc:
            continue
        if loc.get("url_for_pdf") and all(u != loc["url_for_pdf"] for u, _ in out):
            out.append((loc["url_for_pdf"], f"Unpaywall · {loc.get('host_type') or 'copia aperta'}"))
        if not pagina and loc.get("url_for_landing_page"):
            pagina = loc["url_for_landing_page"]
    return out, pagina


def link_semantic_scholar(doi: str) -> list[tuple[str, str]]:
    d = _json(f"https://api.semanticscholar.org/graph/v1/paper/DOI:{doi}", fields="openAccessPdf")
    url = ((d or {}).get("openAccessPdf") or {}).get("url") or ""
    return [(url, "Semantic Scholar")] if url.startswith("http") else []


def link_eric(titolo: str, eric_id: str = "") -> list[tuple[str, str]]:
    if eric_id:
        return [(f"https://files.eric.ed.gov/fulltext/{eric_id}.pdf", "ERIC")]
    pulito = re.sub(r'["\\:()\[\]]', " ", titolo)[:200]
    d = _json("https://api.ies.ed.gov/eric/", search=f'title:"{pulito}"', format="json", rows=5,
              fields="id,title,e_fulltextauth")
    for doc in ((d or {}).get("response") or {}).get("docs", []):
        if str(doc.get("e_fulltextauth", "")) == "1" and somiglianza(doc.get("title", ""), titolo) >= 0.9:
            return [(f"https://files.eric.ed.gov/fulltext/{doc['id']}.pdf", "ERIC")]
    return []


def link_editore(doi: str) -> list[tuple[str, str]]:
    """Link diretti al PDF dell'editore, per gli editori che li servono quando l'articolo è aperto."""
    if doi.startswith("10.1007/"):   # Springer: BAP, PoBS, TAVB, The Behavior Analyst
        return [(f"https://link.springer.com/content/pdf/{doi}.pdf", "Springer (editore)")]
    return []


def link_pmc_gratuito(pmcid: str) -> list[tuple[str, str]]:
    """Copia gratuita di un articolo che si legge gratis su PubMed Central (anche se non Open Access)."""
    return [
        (f"https://europepmc.org/articles/{pmcid}?pdf=render", "Europe PMC"),
        (f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/pdf/", "PubMed Central"),
    ]


# --------------------------------------------------------------------------- #
# Il motore: prova le fonti una dopo l'altra
# --------------------------------------------------------------------------- #

def trova_e_scarica(info: dict, cartella_tmp: Path, messaggio=None) -> Esito:
    """`info`: doi, title, pmcid, eric_id, pdf_urls (link già noti). Scarica il primo PDF valido in `cartella_tmp`.

    `messaggio(testo)` riceve la fonte che sto provando (per la barra di avanzamento).
    """
    doi = (info.get("doi") or "").lower().strip()
    titolo = info.get("title") or ""
    pmcid = (info.get("pmcid") or "").upper().strip()
    esito = Esito()
    provati: set[str] = set()

    def prova(candidati: list[tuple[str, str]]) -> bool:
        for url, fonte in candidati:
            if not url or url in provati:
                continue
            provati.add(url)
            if messaggio:
                messaggio(f"provo {fonte}…")
            dati, spiegazione = _scarica(url, titolo)
            esito.tentativi.append(Tentativo(fonte, url, spiegazione))
            if dati:
                dest = cartella_tmp / f"pdf_{len(esito.tentativi)}.pdf"
                dest.write_bytes(dati)
                esito.pdf, esito.url, esito.fonte = dest, url, fonte
                return True
            time.sleep(0.3)
        return False

    def fonte(nome: str, cerca, se_vuoto: str) -> bool:
        """Chiede i link a una fonte e li prova; se non ne ha, lo annoto (per "Dove ho cercato")."""
        if messaggio:
            messaggio(f"cerco su {nome}…")
        candidati = cerca()
        if not any(u for u, _ in candidati):
            esito.tentativi.append(Tentativo(nome, "", se_vuoto))
            return False
        return prova(candidati)

    # Europe PMC: PMCID, Open Access e PDF disponibile (anche senza DOI, per titolo)
    if messaggio:
        messaggio("cerco su PubMed Central…")
    epmc = info_europepmc(doi=doi, titolo=titolo if not doi else "", pmcid=pmcid if not doi else "")
    pmcid = pmcid or (epmc.get("pmcid") or "").upper()
    esito.pmcid = pmcid

    # 1. PubMed Central Open Access (dataset ufficiale)
    if not pmcid:
        esito.tentativi.append(Tentativo("PubMed Central", "", "l'articolo non è su PubMed Central"))
    elif fonte("PubMed Central Open Access", lambda: [(pdf_pmc_open_access(pmcid), "PubMed Central Open Access")],
               "è su PubMed Central ma non nella raccolta Open Access scaricabile"):
        return esito
    # 2. link già noti dalla ricerca
    if prova([(u, "link della ricerca") for u in info.get("pdf_urls") or []]):
        return esito
    pagine: list[tuple[str, str]] = []
    if doi:
        # 3. OpenAlex
        def _openalex():
            oa, pagina = link_openalex(doi)
            if pagina:
                pagine.append((pagina, "OpenAlex"))
            return oa
        if fonte("OpenAlex", _openalex, "nessuna copia aperta segnalata"):
            return esito
        # 4. Unpaywall
        if not impostazioni.leggi().get("email_unpaywall", "").strip():
            esito.tentativi.append(Tentativo("Unpaywall", "", "saltato: manca l'email nelle Impostazioni"))
        else:
            def _unpaywall():
                up, pagina = link_unpaywall(doi)
                if pagina:
                    pagine.append((pagina, "Unpaywall"))
                return up
            if fonte("Unpaywall", _unpaywall, "nessuna copia aperta segnalata"):
                return esito
        # 5. Semantic Scholar
        if fonte("Semantic Scholar", lambda: link_semantic_scholar(doi), "nessuna copia aperta segnalata"):
            return esito
    else:
        esito.tentativi.append(Tentativo("OpenAlex, Unpaywall, Semantic Scholar", "", "saltati: manca il DOI"))
    # 6. ERIC
    if titolo and fonte("ERIC", lambda: link_eric(titolo, info.get("eric_id") or ""), "nessun testo completo"):
        return esito
    # 7. editore
    if doi and link_editore(doi) and fonte("sito dell'editore", lambda: link_editore(doi), ""):
        return esito
    # 8. copia gratuita su PubMed Central / Europe PMC
    if pmcid:
        if prova(link_pmc_gratuito(pmcid)):
            return esito
        pagine.insert(0, (f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/", "PubMed Central"))

    # Nessun download automatico: se c'è una copia gratuita da leggere, la segnalo
    if pagine:
        esito.link_gratuito, esito.fonte_link = pagine[0]
    return esito


# --------------------------------------------------------------------------- #
# Articoli già in libreria
# --------------------------------------------------------------------------- #

def pdf_sospetto(meta: dict) -> bool:
    """PDF scaricato da una versione precedente che in realtà è un materiale supplementare."""
    url = meta.get("oa_url") or ""
    return bool(url) and RE_SUPPLEMENTO.search(url.rsplit("/", 1)[-1]) is not None


def da_cercare(giorni: int | None = None) -> list[dict]:
    """Articoli senza PDF (o con un supplemento al posto dell'articolo) da cercare di nuovo.

    Con `giorni`: solo quelli mai cercati o cercati più di `giorni` giorni fa.
    """
    limite = datetime.now() - timedelta(days=giorni) if giorni else None
    out = []
    for a in lib.cerca_articoli():
        if a.get("da_verificare"):
            continue
        cartella = lib.LIBRERIA / a["cartella"]
        try:
            meta = lib.leggi_meta(cartella)
        except (OSError, ValueError):
            continue
        sospetto = not a["da_procurare"] and pdf_sospetto(meta)
        if not (a["da_procurare"] or sospetto):
            continue
        ultima = (meta.get("ricerca_pdf") or {}).get("data")
        if limite and ultima and datetime.fromisoformat(ultima) > limite and not sospetto:
            continue
        out.append({**a, "_sospetto": sospetto})
    return out


def _metti_da_parte_supplemento(cartella: Path, meta: dict) -> None:
    """Sposta il vecchio PDF (un supplemento) in "Materiale supplementare/" invece di cancellarlo."""
    pdf = lib.trova_pdf(cartella)
    if pdf:
        dest_dir = cartella / "Materiale supplementare"
        dest_dir.mkdir(exist_ok=True)
        shutil.move(str(pdf), str(lib.percorso_libero(dest_dir / pdf.name)))
    (cartella / "testo.json").unlink(missing_ok=True)   # il testo estratto era del supplemento
    meta["supplemento_url"] = meta.pop("oa_url", None)
    meta.pop("file_hash", None)
    meta["da_procurare"] = True
    lib.scrivi_meta(cartella, meta)


def cerca_per_articolo(uid: str, avanzamento=None) -> dict:
    """Cerca di nuovo il PDF di un articolo della libreria. Se lo trova lo allega."""
    a = lib.articolo(uid)
    if not a:
        return {"uid": uid, "stato": "errore", "messaggio": "Articolo non trovato"}
    cartella = lib.LIBRERIA / a["cartella"]
    meta = lib.leggi_meta(cartella)
    sospetto = not a["da_procurare"] and pdf_sospetto(meta)
    if not a["da_procurare"] and not sospetto:
        return {"uid": uid, "titolo": a["title"], "stato": "già presente"}
    if sospetto:
        _metti_da_parte_supplemento(cartella, meta)
    info = {"doi": a.get("doi"), "title": a.get("title"), "pmcid": meta.get("pmcid"),
            "eric_id": meta.get("eric_id"), "pdf_urls": [u for u in [meta.get("oa_url")] if u]}
    messaggio = (lambda m: avanzamento(0.5, m[:1].upper() + m[1:])) if avanzamento else None
    with tempfile.TemporaryDirectory() as tmp:
        esito = trova_e_scarica(info, Path(tmp), messaggio)
        if esito.trovato:
            lib.allega_pdf(a["cartella"], esito.pdf, hash_file(esito.pdf))
    meta = lib.leggi_meta(cartella)
    meta["ricerca_pdf"] = esito.riepilogo()
    if esito.pmcid and not meta.get("pmcid"):
        meta["pmcid"] = esito.pmcid
    if esito.trovato:
        meta["oa_url"] = esito.url
        meta["pdf_fonte"] = esito.fonte
    lib.scrivi_meta(cartella, meta)
    lib.registra(cartella, meta)
    r = meta["ricerca_pdf"]
    if avanzamento:
        avanzamento(1.0, "Fatto")
    return {"uid": uid, "titolo": a["title"], "stato": r["stato"], "fonte": r["fonte"],
            "link_gratuito": r["link_gratuito"], "fonte_link": r["fonte_link"], "era_supplemento": sospetto}


def cerca_mancanti(uids: list[str] | None = None, giorni: int | None = None, limite: int | None = None,
                   avanzamento=None) -> list[dict]:
    """Cerca i PDF di tutti gli articoli "da procurare" (o solo di quelli indicati)."""
    if uids is None:
        uids = [a["uid"] for a in da_cercare(giorni)]
    if limite:
        uids = uids[:limite]
    esiti = []
    for i, uid in enumerate(uids):
        a = lib.articolo(uid)
        titolo = (a or {}).get("title") or ""
        etichetta = f"{i + 1} di {len(uids)} · {titolo[:60]}{'…' if len(titolo) > 60 else ''}"
        if avanzamento:
            avanzamento(i / max(len(uids), 1), etichetta)
        sotto = (lambda f, m, i=i, e=etichetta: avanzamento(i / max(len(uids), 1), f"{e} — {m.lower()}")) if avanzamento else None
        try:
            esiti.append(cerca_per_articolo(uid, sotto))
        except Exception as e:  # un articolo che non va non blocca gli altri
            log.exception("Ricerca PDF fallita per %s", uid)
            esiti.append({"uid": uid, "titolo": titolo, "stato": "errore", "messaggio": f"{type(e).__name__}: {e}"})
        time.sleep(0.5)
    if avanzamento:
        avanzamento(1.0, "Fatto")
    return esiti
