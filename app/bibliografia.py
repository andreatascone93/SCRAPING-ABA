"""La bibliografia di un articolo come lista di controllo, nello Studio.

Per ogni lavoro citato dico se è già in libreria, se ha il PDF e se l'ho letto (Focus), e c'è un tasto
per aggiungerlo: il PDF lo cerca da solo con le fonti legali di scaricatore.py; se non lo trova
l'articolo resta in libreria «senza PDF», da procurare a mano.

Da dove prendo la bibliografia, in ordine:
1. Crossref, dal DOI dell'articolo: molte riviste (Wiley/JABA compresa) depositano l'elenco dei
   riferimenti già diviso, spesso con il DOI di ogni lavoro citato.
2. Il testo del PDF: dalla riga «References» in fondo, divisa in voci con qualche regola (stile APA o
   numerato). Ogni voce poi la riconosco su Crossref (ricerca bibliografica) per avere titolo e DOI.
3. Solo se le regole non riescono a dividere le voci, chiedo a Claude di farlo.

Il risultato resta in `Studio/bibliografia.json` nella cartella dell'articolo; lo stato (in libreria,
letto…) lo calcolo ogni volta, così è sempre aggiornato.
"""

from __future__ import annotations

import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

import importa
import libreria as lib
import liste
import testo as tx
from importa import normalizza

FILE = "bibliografia.json"
CARTELLA = "Studio"
VERSIONE = 1
MIN_TITOLO = 15             # sotto questi caratteri un titolo non basta per riconoscere una voce

_in_corso: dict[str, str] = {}      # uid -> lavoro che sta preparando la bibliografia
_blocco = threading.Lock()


def file_bibliografia(a: dict) -> Path:
    return lib.LIBRERIA / a["cartella"] / CARTELLA / FILE


# --------------------------------------------------------------------------- #
# Voci
# --------------------------------------------------------------------------- #

def _voce(**k) -> dict:
    v = {"testo": "", "titolo": "", "autori": [], "anno": None, "rivista": "", "doi": "", "tipo": "",
         "riconosciuta": False}
    v.update({x: y for x, y in k.items() if y not in (None, "")})
    return v


def _autori_crossref(item: dict) -> list[str]:
    out = []
    for x in item.get("author") or []:
        nome = " ".join(p for p in (x.get("given"), x.get("family")) if p) or x.get("name") or ""
        if nome:
            out.append(nome)
    return out


def _da_crossref(item: dict, testo: str = "") -> dict:
    m = importa.meta_da_crossref(item)
    tipo = {"book": "libro", "book-chapter": "capitolo", "monograph": "libro", "edited-book": "libro",
            "dissertation": "tesi", "proceedings-article": "atti"}.get(item.get("type", ""), "")
    return _voce(testo=testo, titolo=m["title"], autori=_autori_crossref(item), anno=m["year"], rivista=m["journal"],
                 doi=m["doi"], tipo=tipo, riconosciuta=bool(m["title"]))


RE_DOI = re.compile(r"(10\.\d{4,9}/[^\s\"<>]+)", re.I)
RE_ANNO = re.compile(r"\(((?:19|20)\d{2})[a-z]?\)|\b((?:19|20)\d{2})[a-z]?\.|\((in press|n\.d\.)\)", re.I)


def _doi_nel_testo(t: str) -> str:
    """Il DOI scritto in una voce (se il PDF l'ha spezzato male, poi non si trova e cerco per testo)."""
    m = RE_DOI.search(re.sub(r"(doi\.org/|doi:)\s+", r"\1", t, flags=re.I))
    return m.group(1).rstrip(".,;)]").lower() if m else ""


def _anno_nel_testo(t: str) -> int | None:
    m = RE_ANNO.search(t)
    if m and (m.group(1) or m.group(2)):
        return int(m.group(1) or m.group(2))
    return None


def titolo_apa(t: str) -> str:
    """Il titolo di una voce in stile APA: quello che viene dopo «(anno).» fino al punto successivo."""
    m = re.search(r"\((?:(?:19|20)\d{2}[a-z]?|in press|n\.d\.)\)\.\s*(.+?[.?!])(?:\s|$)", t, re.I)
    if not m:
        return ""
    titolo = m.group(1).strip().rstrip(".")
    return titolo if len(titolo) >= MIN_TITOLO else ""


# --------------------------------------------------------------------------- #
# 1) Crossref
# --------------------------------------------------------------------------- #

def da_crossref(doi: str) -> list[dict]:
    """I riferimenti depositati su Crossref per questo DOI (vuoto se la rivista non li deposita)."""
    item = importa.crossref_doi(doi) if doi else None
    voci = []
    for r in (item or {}).get("reference") or []:
        testo = (r.get("unstructured") or "").strip()
        if not testo:
            parti = [r.get("author"), f"({r['year']})" if r.get("year") else "", r.get("article-title"),
                     r.get("journal-title") or r.get("volume-title") or r.get("series-title")]
            testo = ". ".join(str(p).strip().rstrip(".") for p in parti if p)
        testo = re.sub(r"\s+", " ", testo)
        titolo = (r.get("article-title") or r.get("volume-title") or "").strip()
        anno = int(r["year"][:4]) if str(r.get("year") or "")[:4].isdigit() else _anno_nel_testo(testo)
        voci.append(_voce(testo=testo, titolo=titolo, anno=anno, doi=(r.get("DOI") or "").lower() or _doi_nel_testo(testo),
                          rivista=r.get("journal-title") or "", autori=[r["author"]] if r.get("author") else [],
                          tipo="libro" if r.get("volume-title") and not r.get("journal-title") else ""))
    return [v for v in voci if v["testo"] or v["doi"]]


# --------------------------------------------------------------------------- #
# 2) Il testo del PDF
# --------------------------------------------------------------------------- #

RE_INIZIO_APA = re.compile(
    r"^(?:van |von |de |der |den |la |le |di |da |del |mc)?[A-ZÀ-ÝŁŚŽ][\w'’\-À-ÿ]+(?:[ -](?:[A-ZÀ-Ý][\w'’\-À-ÿ]+|van|von|de|der|den|la|le|di))*"
    r",\s+(?:[A-ZÀ-Ý]\.|[A-ZÀ-Ý]-[A-Z]\.|[A-ZÀ-Ý][a-zà-ÿ]+[ ,])")
RE_INIZIO_ORG = re.compile(r"^[A-Z][A-Za-z&.,' \-]{2,80}\.\s*\((?:19|20)\d{2}")    # «American Psychiatric Association. (2013)»
RE_NUMERO = re.compile(r"^\s*(?:\[(\d{1,3})\]|(\d{1,3})\.\s+(?=[A-ZÀ-Ý]))")
RE_FINE_SEZIONE = re.compile(r"^\s*(received|accepted|action editor|appendix|supporting information|"
                             r"supplementary material|author note|footnotes?|how to cite)\b", re.I)
RE_DA_SALTARE = re.compile(r"^\s*(\d{1,4}|page \d+.*|.*\bvolume \d+.*\bissue\b.*|.*©.*|\d{1,4}\s+[A-Z][A-Z .&]+|[A-Z][A-Z .&]+\s+\d{1,4})\s*$")


def testo_bibliografia(pagine: list[dict]) -> str:
    """Il testo dalla riga «References» (l'ultima, nella seconda metà del testo) alla fine."""
    totale = sum(len(p["testo"]) for p in pagine) or 1
    letti, inizio = 0, None
    for i, p in enumerate(pagine):
        for m in tx.RE_BIBLIO.finditer(p["testo"]):
            if (letti + m.start()) / totale > 0.4:
                inizio = (i, m.end())
        letti += len(p["testo"])
    if inizio is None:
        return ""
    i, pos = inizio
    return "\n".join([pagine[i]["testo"][pos:]] + [p["testo"] for p in pagine[i + 1:]]).strip()


def _chiusa(voce: str) -> bool:
    """Una voce sembra completa se ha già l'anno (o è numerata) ed è lunga abbastanza."""
    return len(voce) > 40 and bool(RE_ANNO.search(voce))


def dividi_voci(testo: str) -> list[str]:
    """Divide il testo della bibliografia in voci (stile APA, «Cognome, N.» a inizio riga, o numerato)."""
    righe = [r.strip() for r in testo.splitlines()]
    numerate = sum(1 for r in righe if RE_NUMERO.match(r)) >= 5
    voci: list[str] = []
    corrente = ""
    for r in righe:
        if not r:
            continue
        if RE_FINE_SEZIONE.match(r):
            break
        if RE_DA_SALTARE.match(r) and len(r) < 70:
            continue
        if numerate:
            nuova = bool(RE_NUMERO.match(r))
        else:
            nuova = bool(RE_INIZIO_APA.match(r) or RE_INIZIO_ORG.match(r)) and _chiusa(corrente)
        if nuova and corrente:
            voci.append(corrente)
            corrente = ""
        ultima = corrente.rsplit(" ", 1)[-1]
        if corrente.endswith("-") and not corrente.endswith(" -"):
            corrente = corrente + r          # parola spezzata
        elif ("doi.org/" in ultima or RE_DOI.match(ultima) or ultima.endswith("doi.org")) and ultima[-1] in "./-_" \
                and " " not in r:
            corrente += r                    # DOI andato a capo
        else:
            corrente = f"{corrente} {r}".strip()
    if corrente:
        voci.append(corrente)
    if numerate:
        voci = [RE_NUMERO.sub("", v, count=1).strip() for v in voci]
    return [re.sub(r"\s+", " ", v) for v in voci if len(v) > 25]


def dividi_con_claude(testo: str) -> list[str]:
    """Ultima risorsa, quando le regole non bastano: Claude divide la bibliografia in voci."""
    import motori
    prompt = ("Qui sotto c'è la bibliografia di un articolo scientifico, copiata da un PDF (può avere righe spezzate, "
              "intestazioni di pagina o numeri di pagina in mezzo). Dividila in voci, una per ogni lavoro citato, "
              "copiando il testo di ogni voce così com'è (togli solo intestazioni e numeri di pagina).\n"
              "Rispondi SOLO con un array JSON di stringhe, senza altro testo.\n\n<bibliografia>\n"
              f"{testo[:60000]}\n</bibliografia>")
    risposta = motori.attivo().chiedi(prompt, timeout=600, etichetta="bibliografia")
    m = re.search(r"\[.*\]", risposta, re.S)
    try:
        voci = json.loads(m.group(0)) if m else []
    except json.JSONDecodeError:
        return []
    return [re.sub(r"\s+", " ", v).strip() for v in voci if isinstance(v, str) and len(v.strip()) > 25]


def da_pdf(a: dict, avanzamento=None) -> tuple[list[dict], str]:
    d = tx.estrai(lib.LIBRERIA / a["cartella"])
    if not d.get("pagine"):
        return [], ""
    testo = testo_bibliografia(d["pagine"])
    if not testo:
        return [], ""
    voci = dividi_voci(testo)
    fonte = "pdf"
    if len(voci) < 3 and len(testo) > 600:
        if avanzamento:
            avanzamento(0.15, "Le voci sono difficili da separare: chiedo a Claude di dividerle…")
        try:
            con_claude = dividi_con_claude(testo)
        except Exception:
            con_claude = []
        if len(con_claude) > len(voci):
            voci, fonte = con_claude, "pdf+claude"
    return [_voce(testo=v, titolo=titolo_apa(v), anno=_anno_nel_testo(v), doi=_doi_nel_testo(v)) for v in voci], fonte


# --------------------------------------------------------------------------- #
# Riconoscimento su Crossref
# --------------------------------------------------------------------------- #

def _compatibile(item: dict, v: dict) -> bool:
    """La voce trovata su Crossref è proprio quella citata? Il titolo deve comparire nel testo citato."""
    titolo = normalizza(" ".join(item.get("title") or []))
    if len(titolo) < MIN_TITOLO:
        return False
    citato = normalizza(v["testo"] + " " + v["titolo"])
    if titolo[:90] not in citato and importa.somiglianza(titolo, v["titolo"] or "") < 0.9:
        return False
    anno = importa.meta_da_crossref(item)["year"]
    return not (v["anno"] and anno and abs(int(anno) - int(v["anno"])) > 1)


def _per_doi(dois: list[str]) -> dict[str, dict]:
    """Metadati Crossref di molti DOI, a gruppi di 20."""
    out: dict[str, dict] = {}
    for i in range(0, len(dois), 20):
        gruppo = dois[i:i + 20]
        msg = importa._get(importa.CROSSREF, filter=",".join(f"doi:{d}" for d in gruppo), rows=len(gruppo),
                           select="DOI,title,author,issued,published,container-title,type")
        for item in (msg or {}).get("items", []):
            out[(item.get("DOI") or "").lower()] = item
    return out


def _cerca_voce(v: dict) -> dict:
    domanda = v["testo"] if len(v["testo"]) > 30 else " ".join(str(x) for x in (v["autori"][:1] + [v["anno"], v["titolo"]]) if x)
    try:
        for item in importa.crossref_titolo(domanda[:600])[:3]:
            if _compatibile(item, v):
                return _da_crossref(item, v["testo"])
    except Exception:
        pass
    return v


def riconosci(voci: list[dict], avanzamento=None) -> list[dict]:
    """Completa titolo, autori, anno, rivista e DOI di ogni voce."""
    con_doi = [v["doi"] for v in voci if v["doi"]]
    if avanzamento and con_doi:
        avanzamento(0.25, f"Leggo i dati di {len(con_doi)} articoli citati con il DOI…")
    trovati = _per_doi(con_doi) if con_doi else {}
    out = list(voci)
    da_cercare = []
    for i, v in enumerate(voci):
        item = trovati.get(v["doi"]) if v["doi"] else None
        if item and (" ".join(item.get("title") or [])).strip():
            out[i] = _da_crossref(item, v["testo"])
        else:
            if v["doi"] and not item:
                v["doi"] = ""         # DOI letto male dal PDF: meglio cercare per testo
            da_cercare.append(i)
    if da_cercare:
        fatte = 0
        with ThreadPoolExecutor(max_workers=4) as pool:
            for i, nuova in zip(da_cercare, pool.map(lambda i: _cerca_voce(out[i]), da_cercare)):
                out[i] = nuova
                fatte += 1
                if avanzamento:
                    avanzamento(0.3 + 0.65 * fatte / len(da_cercare), f"Riconosco le voci: {fatte} di {len(da_cercare)}")
    for v in out:
        if not v["titolo"]:
            v["titolo"] = titolo_apa(v["testo"])
    return out


# --------------------------------------------------------------------------- #
# Preparazione, lettura, stato
# --------------------------------------------------------------------------- #

def prepara(uid: str, avanzamento=None) -> dict:
    a = lib.articolo(uid)
    if not a:
        raise ValueError("Articolo non trovato")
    if avanzamento:
        avanzamento(0.02, "Cerco la bibliografia su Crossref…")
    voci, fonte = [], ""
    try:
        voci = da_crossref(a.get("doi") or "")
        fonte = "crossref" if voci else ""
    except Exception:
        voci = []
    if len(voci) < 3:
        if avanzamento:
            avanzamento(0.1, "Leggo la bibliografia nel PDF…")
        dal_pdf, f = da_pdf(a, avanzamento)
        if len(dal_pdf) > len(voci):
            voci, fonte = dal_pdf, f
    voci = riconosci(voci, avanzamento) if voci else []
    for n, v in enumerate(voci, 1):
        v["n"] = n
    d = {"versione": VERSIONE, "creata": datetime.now().isoformat(timespec="seconds"), "fonte": fonte, "voci": voci}
    f = file_bibliografia(a)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    if avanzamento:
        avanzamento(1.0, "Fatto")
    return {"n": len(voci), "fonte": fonte}


def leggi(a: dict) -> dict | None:
    f = file_bibliografia(a)
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return d if d.get("versione") == VERSIONE else None


def _indici_libreria() -> tuple[dict[str, str], dict[str, str]]:
    with lib.connetti() as con:
        righe = con.execute("SELECT doi, title, cartella FROM articoli").fetchall()
    per_doi = {r[0].lower(): r[2] for r in righe if r[0]}
    per_titolo = {normalizza(r[1]): r[2] for r in righe if r[1]}
    return per_doi, per_titolo


def con_stato(voci: list[dict], escludi_uid: str = "") -> list[dict]:
    """Aggiunge a ogni voce: se è in libreria (uid), se ha il PDF, se l'ho letta, se è da studiare."""
    per_doi, per_titolo = _indici_libreria()
    letti = {x["uid"] for x in liste.letti()}
    out = []
    for v in voci:
        cartella = (per_doi.get(v["doi"]) if v.get("doi") else None) or \
                   (per_titolo.get(normalizza(v["titolo"])) if len(v.get("titolo") or "") >= MIN_TITOLO else None)
        a = None
        if cartella and (uid := lib.uid_da_cartella(cartella)) and uid != escludi_uid:
            a = lib.articolo(uid)
        out.append({**v, "uid": a["uid"] if a else None, "ha_pdf": bool(a and not a.get("da_procurare")),
                    "letto": bool(a and a["uid"] in letti), "da_studiare": bool(a and a.get("da_studiare")),
                    "si_puo_aggiungere": not a and len(v.get("titolo") or "") >= MIN_TITOLO})
    return out


def riepilogo(voci: list[dict]) -> dict:
    return {"tutte": len(voci),
            "mancano": sum(1 for v in voci if not v["uid"]),
            "in_libreria": sum(1 for v in voci if v["uid"]),
            "letti": sum(1 for v in voci if v["letto"]),
            "senza_pdf": sum(1 for v in voci if v["uid"] and not v["ha_pdf"]),
            "aggiungibili": sum(1 for v in voci if v["si_puo_aggiungere"])}


def aggiungi(uid: str, indici: list[int], avanzamento=None) -> dict:
    """Aggiunge alla libreria le voci scelte; il PDF lo cerca lo scaricatore (solo fonti legali)."""
    import ricerca
    import tag as tg
    a = lib.articolo(uid)
    d = leggi(a) if a else None
    if not d:
        raise ValueError("La bibliografia non è ancora pronta")
    voci = con_stato(d["voci"], uid)
    scelte = [voci[i] for i in indici if 0 <= i < len(voci) and voci[i]["si_puo_aggiungere"]]
    risultati = [ricerca.Risultato(title=v["titolo"], authors=v["autori"], year=v["anno"], journal=v["rivista"],
                                   doi=v["doi"], fonti=["Bibliografia"]) for v in scelte]
    primo = lib.cognome(a["authors"][0]) if a.get("authors") else ""
    citato_da = f"Bibliografia di {primo}{' et al.' if len(a.get('authors') or []) > 1 else ''} ({a.get('year') or 's.d.'})"
    esiti = ricerca.aggiungi_risultati(risultati, a.get("topic") or lib.TOPIC_DEFAULT, [], citato_da,
                                       avanzamento=avanzamento) if risultati else []
    tg.dopo_aggiunta()
    ok = [e for e in esiti if e.get("stato") in ("scaricato", "da procurare", "già in libreria")]
    return {"esiti": esiti, "scaricati": sum(1 for e in ok if e["stato"] == "scaricato"),
            "senza_pdf": sum(1 for e in ok if e["stato"] == "da procurare"),
            "errori": sum(1 for e in esiti if e.get("stato") == "errore")}


# --------------------------------------------------------------------------- #
# Pagine e API
# --------------------------------------------------------------------------- #

def info_attivita(tipo: str, etichetta: str, a: dict) -> dict:
    """Per il riquadro giallo delle operazioni in corso e il registro dell'agente (come riassunti e traduzioni)."""
    return {"tipo": tipo, "etichetta": etichetta, "uid": a["uid"], "titolo": a.get("title") or "", "motore": "Postilla"}


def esito_attivita(tipo: str, uid: str, risultato) -> dict:
    """Messaggio e collegamento quando l'operazione è finita."""
    r = risultato or {}
    link = f"/studio/{uid}/bibliografia"
    if tipo == "bibliografia":
        n = r.get("n") or 0
        return {"messaggio": f"Bibliografia pronta: {n} articoli citati" if n else "Bibliografia non trovata", "link": link}
    parti = []
    if r.get("scaricati"):
        parti.append(f"{r['scaricati']} con il PDF")
    if r.get("senza_pdf"):
        parti.append(f"{r['senza_pdf']} senza PDF")
    if r.get("errori"):
        parti.append(f"{r['errori']} non riusciti")
    return {"messaggio": "In libreria: " + (", ".join(parti) or "niente di nuovo"), "link": link}


def crea_router(templates, lavoro) -> APIRouter:
    """`lavoro` è la funzione di server.py che fa girare i lavori lunghi in un thread."""
    r = APIRouter()

    def articolo_o_404(uid: str) -> dict:
        a = lib.articolo(uid)
        if not a:
            raise HTTPException(404, "Articolo non trovato")
        return a

    @r.get("/studio/{uid}/bibliografia", response_class=HTMLResponse)
    def pagina(request: Request, uid: str):
        a = lib.articolo(uid)
        if not a:
            return RedirectResponse("/studio")
        info = {"uid": uid, "titolo": a.get("title") or "Senza titolo", "anno": a.get("year"),
                "rivista": a.get("journal") or "", "autori": a.get("authors") or [],
                "ha_pdf": bool(lib.trova_pdf(lib.LIBRERIA / a["cartella"]))}
        return templates.TemplateResponse(request, "studio_bibliografia.html", {"a": info})

    @r.get("/api/bibliografia/{uid}")
    def dati(uid: str):
        a = articolo_o_404(uid)
        d = leggi(a)
        if not d:
            return {"pronta": False, "lavoro": _in_corso.get(uid)}
        voci = con_stato(d["voci"], uid)
        return {"pronta": True, "fonte": d["fonte"], "creata": d["creata"], "voci": voci, "conta": riepilogo(voci)}

    @r.post("/api/bibliografia/{uid}/prepara")
    def avvia(uid: str):
        a = articolo_o_404(uid)
        with _blocco:
            if uid in _in_corso:
                return {"lavoro": _in_corso[uid]}

            def esegui(avanzamento=None):
                try:
                    return prepara(uid, avanzamento)
                finally:
                    _in_corso.pop(uid, None)
            _in_corso[uid] = jid = lavoro(esegui, ia_info=info_attivita("bibliografia", "Lettura della bibliografia", a))
        return {"lavoro": jid}

    @r.post("/api/bibliografia/{uid}/aggiungi")
    async def aggiungi_voci(uid: str, request: Request):
        a = articolo_o_404(uid)
        if not leggi(a):
            raise HTTPException(409, "La bibliografia non è ancora pronta")
        corpo = await request.json()
        indici = [int(i) for i in corpo.get("indici", []) if str(i).isdigit()]
        if not indici:
            raise HTTPException(400, "Nessun articolo scelto")
        etichetta = "Aggiunta alla libreria di 1 articolo citato" if len(indici) == 1 else \
            f"Aggiunta alla libreria di {len(indici)} articoli citati"
        return {"lavoro": lavoro(aggiungi, uid, indici, ia_info=info_attivita("bibliografia_aggiungi", etichetta, a))}

    return r
