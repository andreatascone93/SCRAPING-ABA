"""Server web locale di ABA Libreria (FastAPI + template Jinja + un po' di JavaScript).

Avvio di sviluppo:  uv run python app/server.py   → http://localhost:8510
Di solito parte dall'app "ABA Libreria.app" (vedi finestra.py).
"""

from __future__ import annotations

import hashlib
import logging
import shutil
import subprocess
import sys
import tempfile
import threading
import uuid
from dataclasses import asdict
from datetime import date, datetime
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

sys.path.insert(0, str(Path(__file__).resolve().parent))
import importa  # noqa: E402
import impostazioni  # noqa: E402
import libreria as lib  # noqa: E402
import report  # noqa: E402
import ricerca  # noqa: E402
import riviste  # noqa: E402

logging.getLogger("pypdf").setLevel(logging.ERROR)

QUI = Path(__file__).resolve().parent
PORTA = 8510

app = FastAPI(title="ABA Libreria", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=QUI / "static"), name="static")
T = Jinja2Templates(directory=QUI / "templates")

MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto",
        "settembre", "ottobre", "novembre", "dicembre"]
GIORNI = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]


def data_lunga(iso: str) -> str:
    d = date.fromisoformat(iso[:10])
    return f"{GIORNI[d.weekday()]} {d.day} {MESI[d.month - 1]} {d.year}"


def tinta(testo: str) -> int:
    """Colore stabile (tonalità 0-359) per un tag o una raccolta."""
    return int(hashlib.md5(testo.lower().encode()).hexdigest()[:4], 16) % 360


def autori_breve(autori: list, n: int = 3) -> str:
    nomi = lib.nomi_autori(autori) if autori and not isinstance(autori[0], str) else list(autori or [])
    return ", ".join(nomi[:n]) + (" et al." if len(nomi) > n else "")


T.env.globals.update(tinta=tinta, autori_breve=autori_breve, data_lunga=data_lunga)


def pagina(request: Request, nome: str, **ctx) -> HTMLResponse:
    filtri = lib.valori_filtri()
    topics = lib.elenco_topic()
    ctx.setdefault("attivo", "")
    return T.TemplateResponse(request, nome, {"filtri": filtri, "topics": topics, **ctx})


# --------------------------------------------------------------------------- #
# Lavori lunghi in background (import, ricerca, download, report)
# --------------------------------------------------------------------------- #

LAVORI: dict[str, dict] = {}


def lavoro(funzione, *args, **kwargs) -> str:
    jid = uuid.uuid4().hex[:10]
    stato = {"stato": "in corso", "progresso": 0.0, "messaggio": "Inizio…", "risultato": None}
    LAVORI[jid] = stato

    def avanzamento(frazione: float, messaggio: str) -> None:
        stato["progresso"], stato["messaggio"] = round(float(frazione), 3), messaggio

    def corri():
        try:
            stato["risultato"] = funzione(*args, avanzamento=avanzamento, **kwargs)
            stato["stato"] = "fatto"
        except Exception as e:  # mostrato all'utente in modo leggibile
            logging.exception("Lavoro fallito")
            stato["stato"], stato["messaggio"] = "errore", f"Qualcosa non ha funzionato: {e}"

    threading.Thread(target=corri, daemon=True).start()
    return jid


@app.get("/api/lavori/{jid}")
def stato_lavoro(jid: str):
    s = LAVORI.get(jid)
    if not s:
        raise HTTPException(404)
    return s


# --------------------------------------------------------------------------- #
# Pagine
# --------------------------------------------------------------------------- #

@app.get("/", response_class=HTMLResponse)
def oggi(request: Request):
    ultimo = None
    elenco = report.elenco_report()
    if elenco:
        ultimo = report.leggi_report(elenco[0]["data"])
        if ultimo:
            ultimo["in_evidenza"] = sorted(ultimo["articoli"], key=lambda a: -len(a.get("topic_affini") or []))[:4]
    ora = datetime.now().hour
    saluto = "Buongiorno" if 5 <= ora < 13 else ("Buon pomeriggio" if ora < 18 else "Buonasera")
    return pagina(request, "oggi.html", attivo="oggi", recenti=lib.recenti(6), ultimo=ultimo, saluto=saluto,
                  oggi=data_lunga(date.today().isoformat()))


@app.get("/libreria", response_class=HTMLResponse)
def libreria_pagina(request: Request, raccolta: str = "", stato: str = "", q: str = "", tag: list[str] | None = None,
                    rivista: str = "", anno_da: str = "", anno_a: str = ""):
    anni = None
    if anno_da.isdigit() or anno_a.isdigit():
        anni = (int(anno_da) if anno_da.isdigit() else 0, int(anno_a) if anno_a.isdigit() else 9999)
    articoli = lib.cerca_articoli(
        topic=raccolta or None, tags=tag or [], anni=anni, riviste=[rivista] if rivista else None, testo=q,
        solo_da_verificare=stato == "verificare", solo_da_procurare=stato == "procurare",
    )
    if stato == "verificare":
        titolo, sotto = "Da verificare", "Articoli che non ho riconosciuto con sicurezza: aprili per confermarli."
    elif stato == "procurare":
        titolo, sotto = "Da procurare", "Articoli di cui manca il PDF: aprili e trascina il file quando lo hai."
    elif raccolta:
        titolo, sotto = raccolta, "Raccolta"
    else:
        titolo, sotto = "Tutta la libreria", "Tutti gli articoli che hai salvato"
    filtri_attivi = bool(q or tag or rivista or anni)
    return pagina(request, "libreria.html", attivo=f"r:{raccolta}" if raccolta else (f"s:{stato}" if stato else "libreria"),
                  articoli=articoli, titolo=titolo, sotto=sotto, raccolta=raccolta, stato=stato, q=q,
                  tag_scelti=tag or [], rivista=rivista, anno_da=anno_da, anno_a=anno_a, filtri_attivi=filtri_attivi)


@app.get("/articolo/{uid}", response_class=HTMLResponse)
def articolo_pagina(request: Request, uid: str):
    a = lib.articolo(uid)
    if not a:
        return RedirectResponse("/libreria")
    cartella = lib.LIBRERIA / a["cartella"]
    meta = lib.leggi_meta(cartella)
    return pagina(request, "articolo.html", a=a, meta=meta, ha_pdf=bool(lib.trova_pdf(cartella)),
                  attivo=f"r:{a['topic']}")


@app.get("/importa", response_class=HTMLResponse)
def importa_pagina(request: Request):
    return pagina(request, "importa.html", attivo="importa")


@app.get("/cerca", response_class=HTMLResponse)
def cerca_pagina(request: Request):
    return pagina(request, "cerca.html", attivo="cerca", fonti=ricerca.FONTI, anno=date.today().year)


@app.get("/report", response_class=HTMLResponse)
@app.get("/report/{giorno}", response_class=HTMLResponse)
def report_pagina(request: Request, giorno: str = ""):
    elenco = report.elenco_report()
    if not giorno and elenco:
        giorno = elenco[0]["data"]
    r = report.leggi_report(giorno) if giorno else None
    gruppi: dict[str, list] = {}
    if r:
        for a in r["articoli"]:
            a["in_libreria"] = lib.esiste_duplicato(a["doi"], None) or ""
            gruppi.setdefault(a["rivista"], []).append(a)
    ultima = report.ultima_riuscita()
    return pagina(request, "report.html", attivo="report", elenco=elenco, r=r, giorno=giorno, gruppi=gruppi,
                  ultima=ultima.strftime("%d/%m/%Y alle %H:%M") if ultima else None)


@app.get("/impostazioni", response_class=HTMLResponse)
def impostazioni_pagina(request: Request):
    import pianifica
    return pagina(request, "impostazioni.html", attivo="impostazioni", imp=impostazioni.leggi(),
                  riviste=riviste.elenco(), agente=pianifica.caricato())


# --------------------------------------------------------------------------- #
# API: articoli
# --------------------------------------------------------------------------- #

def _art(uid: str) -> dict:
    a = lib.articolo(uid)
    if not a:
        raise HTTPException(404, "Articolo non trovato")
    return a


@app.get("/file/{uid}.pdf")
def pdf(uid: str):
    a = _art(uid)
    p = lib.trova_pdf(lib.LIBRERIA / a["cartella"])
    if not p:
        raise HTTPException(404)
    return FileResponse(p, media_type="application/pdf", content_disposition_type="inline")


@app.post("/api/articolo/{uid}/apri")
def apri(uid: str, modo: str = "anteprima"):
    a = _art(uid)
    cartella = lib.LIBRERIA / a["cartella"]
    p = lib.trova_pdf(cartella)
    if modo == "finder":
        subprocess.run(["open", "-R", str(p or cartella)], check=False)
    elif p:
        subprocess.run(["open", "-a", "Preview", str(p)], check=False)
    return {"ok": True}


@app.post("/api/articolo/{uid}")
async def modifica(uid: str, request: Request):
    a = _art(uid)
    dati = await request.json()
    modifiche = {}
    if "tags" in dati:
        modifiche["tags"] = sorted({t.strip() for t in dati["tags"] if t.strip()}, key=str.lower)
    if "topic" in dati and dati["topic"].strip():
        modifiche["topic"] = lib.crea_topic(dati["topic"])
    for campo in ("title", "journal", "doi"):
        if campo in dati:
            modifiche[campo] = (dati[campo] or "").strip() or None
    if "year" in dati:
        modifiche["year"] = int(dati["year"]) if str(dati["year"]).strip().isdigit() else None
    if "authors" in dati:
        modifiche["authors"] = [x.strip() for x in dati["authors"] if x.strip()]
    if dati.get("conferma"):
        modifiche["da_verificare"] = False
    lib.aggiorna_articolo(a["cartella"], modifiche)
    return {"ok": True, "uid": uid}


@app.get("/api/articolo/{uid}/candidati")
def candidati(uid: str, q: str = "", doi: str = ""):
    _art(uid)
    items = []
    if doi.strip():
        it = importa.crossref_doi(doi.strip().removeprefix("https://doi.org/"))
        items = [it] if it else []
    elif q.strip():
        items = importa.crossref_titolo(q)
    out = []
    for it in items[:5]:
        m = importa.meta_da_crossref(it)
        out.append({**m, "autori": autori_breve(m["authors"]), "somiglianza": round(importa.somiglianza(m["title"], q or m["title"]) * 100)})
    return out


@app.post("/api/articolo/{uid}/riconosci")
async def riconosci(uid: str, request: Request):
    a = _art(uid)
    m = await request.json()
    if m.get("doi") and (dup := lib.esiste_duplicato(m["doi"], None)):
        return JSONResponse({"errore": f"Questo articolo è già in libreria ({dup})."}, status_code=409)
    campi = {k: m.get(k) for k in ("doi", "title", "authors", "year", "journal", "abstract")}
    lib.aggiorna_articolo(a["cartella"], {**campi, "da_verificare": False, "match": "Confermato manualmente"})
    return {"ok": True}


@app.post("/api/articolo/{uid}/pdf")
async def allega(uid: str, file: UploadFile = File(...)):
    a = _art(uid)
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "allegato.pdf"
        with open(p, "wb") as f:
            shutil.copyfileobj(file.file, f)
        if b"%PDF-" not in p.read_bytes()[:1024]:
            return JSONResponse({"errore": "Il file non sembra un PDF."}, status_code=400)
        lib.allega_pdf(a["cartella"], p, importa.hash_file(p))
    return {"ok": True}


# --------------------------------------------------------------------------- #
# API: import, ricerca, report, impostazioni
# --------------------------------------------------------------------------- #

@app.post("/api/importa")
async def importa_file(files: list[UploadFile] = File(...), topic: str = Form(lib.TOPIC_DEFAULT),
                       tags: str = Form("")):
    tmp = Path(tempfile.mkdtemp(prefix="aba_import_"))
    salvati = []
    for i, f in enumerate(files):
        p = tmp / f"upload_{i}.pdf"
        with open(p, "wb") as out:
            shutil.copyfileobj(f.file, out)
        salvati.append((p, f.filename or p.name))
    lista_tag = [t.strip() for t in tags.split(",") if t.strip()]
    topic = lib.crea_topic(topic) or lib.TOPIC_DEFAULT

    def esegui(avanzamento):
        esiti = []
        for i, (p, nome) in enumerate(salvati):
            avanzamento(i / len(salvati), f"Analizzo {nome}…")
            e = importa.importa_pdf(p, topic=topic, tags=lista_tag, fonte="Caricato dall'app", nome_originale=nome)
            esiti.append(asdict(e))
        shutil.rmtree(tmp, ignore_errors=True)
        avanzamento(1, "Fatto")
        return esiti

    return {"lavoro": lavoro(esegui)}


RICERCHE: dict[str, list] = {}


@app.post("/api/cerca")
async def cerca(request: Request):
    d = await request.json()
    q = d.get("q", "").strip()
    if not q:
        return JSONResponse({"errore": "Scrivi cosa cercare."}, status_code=400)

    def esegui(avanzamento):
        risultati, errori = ricerca.cerca(q, (int(d.get("anno_da", 2000)), int(d.get("anno_a", date.today().year))),
                                          int(d.get("n", 50)), d.get("fonti") or ricerca.FONTI, bool(d.get("solo_aba")),
                                          avanzamento=avanzamento, filtro_pertinenza=bool(d.get("pertinenza", True)))
        rid = uuid.uuid4().hex[:8]
        RICERCHE[rid] = risultati
        return {"id": rid, "q": q, "errori": errori,
                "risultati": [{**asdict(r), "autori": autori_breve(r.authors)} for r in risultati]}

    return {"lavoro": lavoro(esegui)}


@app.post("/api/aggiungi")
async def aggiungi(request: Request):
    d = await request.json()
    risultati = RICERCHE.get(d.get("ricerca", ""))
    if risultati is None:
        return JSONResponse({"errore": "La ricerca è scaduta: rifalla."}, status_code=410)
    scelti = [risultati[i] for i in d.get("indici", []) if 0 <= i < len(risultati)]
    topic = lib.crea_topic(d.get("topic") or lib.TOPIC_DEFAULT)
    tags = [t for t in d.get("tags", []) if t.strip()]
    return {"lavoro": lavoro(ricerca.aggiungi_risultati, scelti, topic, tags, d.get("q", ""))}


@app.post("/api/report/aggiungi")
async def aggiungi_da_report(request: Request):
    d = await request.json()
    r = report.leggi_report(d.get("giorno", ""))
    art = next((a for a in (r or {}).get("articoli", []) if a["doi"] == d.get("doi")), None)
    if not art:
        raise HTTPException(404)
    ris = ricerca.Risultato(title=art["title"], authors=art["authors"], year=art.get("year"), journal=art["rivista"],
                            doi=art["doi"], abstract=art.get("abstract", ""), fonti=["Report riviste"],
                            pmcid=art.get("pmcid") or "")
    ricerca.arricchisci_europepmc([ris])
    # link PDF liberi da OpenAlex (per DOI)
    try:
        ris.pdf_urls = ricerca.pdf_openalex(ris.doi)
    except Exception:
        pass
    topic = lib.crea_topic(d.get("topic") or lib.TOPIC_DEFAULT)
    return {"lavoro": lavoro(ricerca.aggiungi_risultati, [ris], topic, d.get("tags", []), "Report " + d["giorno"])}


@app.post("/api/report/esegui")
def report_ora():
    def esegui(avanzamento):
        avanzamento(0.1, "Controllo le riviste…")
        return report.esegui(notifiche=True)
    return {"lavoro": lavoro(esegui)}


@app.post("/api/impostazioni")
async def salva_impostazioni(request: Request):
    import pianifica
    d = await request.json()
    prima = impostazioni.leggi()
    nuove = {k: d[k] for k in ("email_unpaywall", "openalex_api_key", "report_attivo", "report_ora") if k in d}
    impostazioni.salva(nuove)
    messaggio = "Impostazioni salvate"
    if any(k in nuove and nuove[k] != prima.get(k) for k in ("report_attivo", "report_ora")):
        try:
            pianifica.applica()
            messaggio += " e orario del report aggiornato"
        except Exception as e:
            return JSONResponse({"errore": f"Salvate, ma non sono riuscito ad aggiornare l'orario: {e}"}, status_code=500)
    return {"ok": True, "messaggio": messaggio}


@app.get("/api/riviste/cerca")
def cerca_riviste(q: str):
    return riviste.cerca_rivista(q)


@app.post("/api/riviste")
async def modifica_riviste(request: Request):
    d = await request.json()
    if d["azione"] == "attiva":
        riviste.attiva(d["issn"], bool(d["valore"]))
    elif d["azione"] == "rimuovi":
        riviste.rimuovi(d["issn"])
    elif d["azione"] == "aggiungi":
        riviste.aggiungi(d["nome"], d["issn_lista"])
    return {"ok": True}


@app.post("/api/raccolte")
async def nuova_raccolta(request: Request):
    d = await request.json()
    nome = lib.crea_topic(d.get("nome", ""))
    return {"ok": bool(nome), "nome": nome}


@app.post("/api/catalogo/ricostruisci")
def ricostruisci():
    return {"n": lib.ricostruisci_catalogo()}


@app.post("/api/apri-cartella")
def apri_cartella():
    subprocess.run(["open", str(lib.LIBRERIA)], check=False)
    return {"ok": True}


@app.get("/api/stato")
def stato():
    return {"ok": True, "app": "ABA Libreria"}


# --------------------------------------------------------------------------- #
# Avvio
# --------------------------------------------------------------------------- #

@app.on_event("startup")
def all_avvio():
    if not lib.DB_PATH.exists():
        lib.ricostruisci_catalogo()
    riviste.elenco()  # crea l'elenco predefinito al primo avvio
    # Recupero: se il report programmato è saltato (Mac spento), lo faccio ora in background
    if impostazioni.leggi().get("report_attivo", True) and report.serve_recupero(24):
        report.configura_log()
        lavoro(lambda avanzamento: report.esegui(notifiche=True))


def avvia(porta: int = PORTA) -> None:
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=porta, log_level="warning")


if __name__ == "__main__":
    avvia()
