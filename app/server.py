"""Server web locale di ABA Libreria (FastAPI + template Jinja + un po' di JavaScript).

Avvio di sviluppo:  uv run python app/server.py   → http://localhost:8510
Di solito parte dall'app "ABA Libreria.app" (vedi finestra.py).
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from dataclasses import asdict
from datetime import date, datetime
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aggiornamenti  # noqa: E402
import accesso  # noqa: E402
import articoli  # noqa: E402
import attivita  # noqa: E402
import consumi  # noqa: E402
import ia  # noqa: E402
import importa  # noqa: E402
import impostazioni  # noqa: E402
import motori  # noqa: E402
import sistema  # noqa: E402
import testo as tx  # noqa: E402
import traduzione_pdf  # noqa: E402
import libreria as lib  # noqa: E402
import liste  # noqa: E402
import report  # noqa: E402
import ricerca  # noqa: E402
import scheda  # noqa: E402
import riviste  # noqa: E402
import raccoglitore  # noqa: E402
import scaricatore  # noqa: E402
import tag as tg  # noqa: E402
import agente  # noqa: E402
import temi  # noqa: E402

logging.getLogger("pypdf").setLevel(logging.ERROR)

QUI = Path(__file__).resolve().parent
PORTA = 8510

app = FastAPI(title="ABA Libreria", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=QUI / "static"), name="static")
T = Jinja2Templates(directory=QUI / "templates")



# --------------------------------------------------------------------------- #
# Portineria: dal Mac si entra liberamente, da fuori solo con il login di Cloudflare (vedi accesso.py)
# --------------------------------------------------------------------------- #

@app.middleware("http")
async def portineria(request: Request, call_next):
    porta = (request.scope.get("server") or (None, None))[1]
    try:
        fuori, utente = await run_in_threadpool(accesso.controlla, porta, request.headers, request.method)
    except accesso.AccessoNegato as e:
        logging.getLogger("aba.accesso").warning("Rifiutata %s %s: %s", request.method, request.url.path, e)
        if request.url.path.startswith("/api/"):
            return JSONResponse({"errore": str(e), "app": "ABA Libreria"}, status_code=403)
        con_login = "cf-access-jwt-assertion" in request.headers
        return HTMLResponse(accesso.pagina_rifiuto(str(e), con_uscita=con_login), status_code=403)
    request.state.da_fuori, request.state.utente = fuori, utente
    risposta = await call_next(request)
    if fuori:
        if not request.url.path.startswith("/static/"):
            risposta.headers["Cache-Control"] = "private, no-store"   # niente copie degli articoli fuori dal Mac
        risposta.headers.setdefault("X-Content-Type-Options", "nosniff")
        risposta.headers.setdefault("Referrer-Policy", "same-origin")
        risposta.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    return risposta


def solo_mac(request: Request) -> None:
    """Per le azioni che aprono finestre o programmi sul Mac: da fuori non hanno senso."""
    if getattr(request.state, "da_fuori", False):
        raise HTTPException(409, accesso.SOLO_MAC)


SOLO_MAC = [Depends(solo_mac)]


def nome_utente() -> str:
    """Il nome per il saluto: quello scelto nelle impostazioni, altrimenti il nome dell'account del Mac."""
    nome = str(impostazioni.leggi().get("nome") or "").strip()
    if not nome:
        nome = sistema.nome_account()
    return nome[:40]


MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto",
        "settembre", "ottobre", "novembre", "dicembre"]
GIORNI = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]


def data_lunga(iso: str) -> str:
    d = date.fromisoformat(iso[:10])
    return f"{GIORNI[d.weekday()]} {d.day} {MESI[d.month - 1]} {d.year}"


def tinta(testo: str) -> int:
    """Colore stabile (tonalità 0-359) per un tag o una raccolta. I tag dell'elenco hanno il colore della famiglia."""
    h = tg.tinta_tag(testo or "")
    if h is not None:
        return h
    return int(hashlib.md5(testo.lower().encode()).hexdigest()[:4], 16) % 360


def autori_breve(autori: list, n: int = 3) -> str:
    nomi = lib.nomi_autori(autori) if autori and not isinstance(autori[0], str) else list(autori or [])
    return ", ".join(nomi[:n]) + (" et al." if len(nomi) > n else "")


def md(testo_md: str) -> str:
    import markdown
    from markupsafe import Markup
    return Markup(markdown.markdown(testo_md or "", extensions=["extra", "sane_lists"]))


def senza_intestazione(testo_md: str) -> str:
    """Toglie titolo, riga autori e nota "Generato da" (mostrati a parte nell'interfaccia)."""
    righe = (testo_md or "").splitlines()
    i = 0
    while i < len(righe) and (not righe[i].strip() or righe[i].startswith(("# ", "**", "*", "> "))):
        i += 1
    return "\n".join(righe[i:])


def durata(secondi) -> str:
    """'45 s', '3 min 05 s', '1 h 02 min'."""
    try:
        s = max(0, int(round(float(secondi))))
    except (TypeError, ValueError):
        return ""
    if s < 60:
        return f"{s} s"
    if s < 3600:
        return f"{s // 60} min {s % 60:02d} s"
    return f"{s // 3600} h {s % 3600 // 60:02d} min"


def quando(iso: str | None) -> str:
    """'oggi 20:35', 'ieri 18:02', '05/12 09:14'."""
    if not iso:
        return ""
    try:
        d = datetime.fromisoformat(iso)
    except ValueError:
        return iso
    giorni = (date.today() - d.date()).days
    giorno = "oggi" if giorni == 0 else "ieri" if giorni == 1 else d.strftime("%d/%m")
    return f"{giorno} {d:%H:%M}"


def quando_ts(secondi) -> str:
    """Come `quando`, a partire da un istante in secondi (time.time())."""
    try:
        return quando(datetime.fromtimestamp(float(secondi)).isoformat())
    except (TypeError, ValueError, OSError):
        return ""


def data_breve(iso: str | None) -> str:
    """'oggi', 'ieri', '3 dic', '3 dic 2025'."""
    try:
        d = date.fromisoformat((iso or "")[:10])
    except ValueError:
        return ""
    giorni = (date.today() - d).days
    if giorni == 0:
        return "oggi"
    if giorni == 1:
        return "ieri"
    return f"{d.day} {MESI[d.month - 1][:3]}" + (f" {d.year}" if d.year != date.today().year else "")


T.env.globals.update(tinta=tinta, autori_breve=autori_breve, data_lunga=data_lunga, durata=durata, quando=quando,
                     quando_ts=quando_ts, data_breve=data_breve)
T.env.filters.update(md=md, senza_intestazione=senza_intestazione, ordina_tag=tg.ordina)


def pagina(request: Request, nome: str, **ctx) -> HTMLResponse:
    filtri = lib.valori_filtri()
    topics = lib.elenco_topic()
    conta_tag = tg.conteggi()
    ctx.setdefault("albero_tag", tg.albero(conta_tag))
    ctx.setdefault("altri_tag", tg.altri_tag(conta_tag))
    ctx.setdefault("nomi_tag", [v["nome"] for v in tg.indice().values()] + [k for k, _ in ctx["altri_tag"]])
    ctx.setdefault("tinte_tag", {k: tg.TINTE[v["famiglia"]] for k, v in tg.indice().items()})
    ctx.setdefault("attivo", "")
    ctx.setdefault("libreria_assente", None if lib.disponibile() else str(lib.LIBRERIA))
    ctx.setdefault("ia_in_corso", attivita.in_corso())
    ctx.setdefault("da_fuori", getattr(request.state, "da_fuori", False))
    ctx.setdefault("utente", getattr(request.state, "utente", ""))
    ctx.setdefault("modo_fuori", accesso.configurazione()["modo"] if ctx["da_fuori"] else "")
    ctx.setdefault("consumi", consumi.stato())
    ctx.setdefault("aggiornamento", aggiornamenti.stato())
    return T.TemplateResponse(request, nome, {"filtri": filtri, "topics": topics, **ctx})


import studio  # noqa: E402  (la sezione Studio usa pagina() qui sopra)
app.include_router(studio.crea_router(pagina, T))
import bibliografia  # noqa: E402  (bibliografia come lista di controllo, nello Studio)
app.include_router(bibliografia.crea_router(T, lambda *x, **k: lavoro(*x, **k)))
import redazione  # noqa: E402  (Divulgazione: calendario, nuovo contenuto, impostazioni; prima delle altre)
app.include_router(redazione.crea_router(pagina, lambda *x, **k: lavoro(*x, **k), solo_mac))
import divulgazione  # noqa: E402  (post per Instagram: tre caroselli a settimana)
app.include_router(divulgazione.crea_router(pagina, lambda *x, **k: lavoro(*x, **k), solo_mac))
import bozze  # noqa: E402  (Divulgazione: bozze senza data, banco del post, ritagli, cestino)
app.include_router(bozze.crea_router(pagina, lambda *x, **k: lavoro(*x, **k)))
import schede  # noqa: E402  (Divulgazione: le schede del carosello e le proposte di Claude da accettare o scartare)
app.include_router(schede.crea_router(lambda *x, **k: lavoro(*x, **k)))
import metricool  # noqa: E402  (Divulgazione: i post approvati e con una data vanno programmati su Metricool)
app.include_router(metricool.crea_router(pagina, lambda *x, **k: lavoro(*x, **k), solo_mac))
import ricava  # noqa: E402  (Divulgazione: reel e storie ricavati da un post, con il video montato da ffmpeg)
app.include_router(ricava.crea_router(pagina, lambda *x, **k: lavoro(*x, **k), solo_mac))
import presenza  # noqa: E402  (Divulgazione: i contenuti «con te presente», dallo script al reel montato)
app.include_router(presenza.crea_router(pagina, lambda *x, **k: lavoro(*x, **k), solo_mac))
import presenza_foto  # noqa: E402  (…e i post singoli e i caroselli con le sue foto)
app.include_router(presenza_foto.crea_router(pagina, lambda *x, **k: lavoro(*x, **k), solo_mac))
import blog  # noqa: E402  (blog «Variabile indipendente»: gli approfondimenti dei caroselli, su Cloudflare Pages)
app.include_router(blog.crea_router(pagina, lambda *x, **k: lavoro(*x, **k), solo_mac))


# --------------------------------------------------------------------------- #
# Lavori lunghi in background (import, ricerca, download, report)
# --------------------------------------------------------------------------- #

LAVORI: dict[str, dict] = {}


def _esito_ia(info: dict, risultato) -> dict:
    """Messaggio e collegamento da mostrare quando un'operazione dell'agente è finita bene."""
    uid, tipo = info.get("uid"), info["tipo"]
    if tipo == "riassunto":
        return {"messaggio": "Riassunto pronto", "link": f"/lettura/{uid}/riassunto"}
    if tipo == "traduzione_pdf":
        nome = (risultato or {}).get("articoli")
        return {"messaggio": f"PDF in italiano pronto{' (in ARTICOLI: ' + nome + ')' if nome else ''}",
                "link": f"/articolo/{uid}#agente"}
    if tipo == "scheda":
        n = (risultato or {}).get("schede") or 0
        if n:
            return {"messaggio": "Scheda procedura pronta" if n == 1 else f"{n} schede procedura pronte",
                    "link": f"/scheda/{uid}"}
        return {"messaggio": "Nessuna procedura da trascrivere: " + ((risultato or {}).get("motivo") or
                "l'articolo non ne descrive una."), "link": f"/articolo/{uid}"}
    if tipo == "domanda":
        return {"messaggio": "Risposta pronta", "link": f"/articolo/{uid}#attivita",
                "risposta": (risultato or {}).get("risposta", "")}
    if tipo == "divulgazione":
        r = risultato if isinstance(risultato, dict) else {}
        if r.get("ricava"):                  # reel o storie proposti da un post: si rivedono nella loro pagina
            return ricava.esito_attivita(r)
        if r.get("presente"):                # lo script di un reel «con te presente»
            return presenza.esito_attivita(r)
        if r.get("fotopost"):                # testi e scaletta delle foto di un post «con te presente»
            return presenza_foto.esito_attivita(r)
        if isinstance(r.get("post"), str) and r.get("settimana") == "bozze":
            return {"messaggio": "Post per Instagram pronto da rivedere", "link": f"/divulgazione/post/bozze/{r['post']}"}
        if isinstance(r.get("post"), str) and r.get("settimana"):
            return {"messaggio": "Post per Instagram pronto da rivedere", "link": f"/divulgazione/post/{r['settimana']}/{r['post']}"}
        if isinstance(r.get("serie"), str):
            return {"messaggio": "Serie pronta nelle bozze", "link": "/divulgazione/bozze"}
        return {"messaggio": "Post per Instagram pronti da rivedere", "link": "/divulgazione/bozze"}
    if tipo == "blog":
        return blog.esito_attivita(risultato)
    if tipo in ("bibliografia", "bibliografia_aggiungi"):
        return bibliografia.esito_attivita(tipo, uid, risultato)
    return {"messaggio": "Fatto"}


def lavoro(funzione, *args, ia_info: dict | None = None, **kwargs) -> str:
    """Esegue `funzione` in un thread. Con `ia_info` l'operazione finisce anche nel registro dell'agente."""
    jid = uuid.uuid4().hex[:10]
    stato = {"stato": "in corso", "progresso": 0.0, "messaggio": "Inizio…", "risultato": None, "dettaglio": "",
             "inizio": time.time(), "ia": bool(ia_info)}
    LAVORI[jid] = stato
    if ia_info:
        attivita.inizia(id=jid, **ia_info)

    def avanzamento(frazione: float, messaggio: str) -> None:
        stato["progresso"], stato["messaggio"] = round(float(frazione), 3), messaggio
        if ia_info:
            attivita.progresso(jid, messaggio)

    def corri():
        try:
            risultato = funzione(*args, avanzamento=avanzamento, **kwargs)
            if ia_info:
                attivita.concludi(jid, "fatto", **_esito_ia(ia_info, risultato))
            stato["risultato"], stato["stato"] = risultato, "fatto"
        except motori.ErroreMotore as e:
            if ia_info:
                motori.registro().warning("%s non riuscito (%s): %s", ia_info["etichetta"], ia_info.get("titolo", "")[:70],
                                          e.messaggio)
                attivita.concludi(jid, "errore", e.messaggio, e.dettaglio)
            stato["dettaglio"] = e.dettaglio
            stato["stato"], stato["messaggio"] = "errore", e.messaggio
        except divulgazione.NonSiPuo as e:   # un limite spiegato ad Andrea, non un guasto (anche quelli del blog)
            if ia_info:
                attivita.concludi(jid, "errore", str(e))
            stato["stato"], stato["messaggio"] = "errore", str(e)
        except aggiornamenti.ErroreAggiornamento as e:
            logging.warning("Aggiornamento non riuscito: %s (%r)", e, e.__cause__)
            stato["dettaglio"] = repr(e.__cause__)[:2000] if e.__cause__ else ""
            stato["stato"], stato["messaggio"] = "errore", str(e)
        except Exception as e:  # mostrato all'utente in modo leggibile
            logging.exception("Lavoro fallito")
            messaggio = f"Qualcosa non ha funzionato: {e}"
            if ia_info:
                motori.registro().exception("%s: errore inatteso", ia_info["etichetta"])
                attivita.concludi(jid, "errore", messaggio, repr(e))
            stato["dettaglio"] = repr(e)[:2000]
            stato["stato"], stato["messaggio"] = "errore", messaggio
        except BaseException as e:  # noqa: BLE001  (un'interruzione che non passa da Exception, per esempio di una
            # libreria: senza questo il lavoro finirebbe restando «in corso» e la pagina aspetterebbe per sempre)
            logging.exception("Lavoro interrotto")
            messaggio = f"Il lavoro si è interrotto prima di finire ({type(e).__name__}). Riprova."
            if ia_info:
                attivita.concludi(jid, "errore", messaggio, repr(e))
            stato["dettaglio"] = repr(e)[:2000]
            stato["stato"], stato["messaggio"] = "errore", messaggio
        finally:
            stato["fine"] = time.time()

    threading.Thread(target=corri, daemon=True).start()
    return jid


def lavori_in_corso() -> bool:
    return any(x["stato"] == "in corso" for x in LAVORI.values()) or ia.CODA.stato == "in corso"


@app.exception_handler(lib.LibreriaNonTrovata)
def libreria_non_trovata(request: Request, e: lib.LibreriaNonTrovata):
    return JSONResponse({"errore": str(e)}, status_code=409)


@app.get("/api/lavori/{jid}")
def stato_lavoro(jid: str):
    s = LAVORI.get(jid)
    if not s:
        raise HTTPException(404, "Questo lavoro non c'è più: forse l'app è stata riaperta nel frattempo.")
    return {**s, "trascorsi": round((s.get("fine") or time.time()) - s["inizio"])}


# --------------------------------------------------------------------------- #
# Pagine
# --------------------------------------------------------------------------- #

@app.get("/", response_class=HTMLResponse)
def dashboard(request: Request):
    """La Dashboard: pochi riquadri di sintesi. Il dettaglio sta nelle altre pagine, a cui ogni riquadro porta."""
    import lettura
    import studio
    # Sto studiando: l'ultimo articolo aperto nello Studio (che abbia ancora il PDF)
    continua = None
    for v in studio.recenti():
        a = lib.articolo(v["uid"])
        if a and not a.get("da_procurare"):
            continua = {**studio._info(a), "pagina": v.get("pagina"), "quando": v.get("quando")}
            break
    tutti_da_studiare = [a for a in lib.cerca_articoli() if a.get("da_studiare") and not a.get("da_procurare")]
    da_studiare = sorted((a for a in tutti_da_studiare if not continua or a["uid"] != continua["uid"]),
                         key=lambda a: a["da_studiare"], reverse=True)
    # Lettura (modalità Focus): questa settimana e le ultime 8
    r = lettura.riepilogo(settimane=8)
    lett = {"n": r["n"], "minuti": r["questa"]["minuti"], "articoli": r["questa"]["articoli"], "ppm": r["ppm"],
            "di_fila": r["di_fila"], "settimane": r["settimane"], "max_minuti": r["max_minuti"],
            "media_minuti": r["media_minuti_sett"]}
    # Novità dalle riviste: l'ultimo report
    ultimo = None
    elenco = report.elenco_report()
    if elenco:
        ultimo = report.leggi_report(elenco[0]["data"])
        if ultimo:
            scelti = tg.interessi()["tag"]
            for x in ultimo["articoli"]:
                x["interessi"] = tg.corrisponde_testo(f"{x['title']} {x.get('abstract') or ''}", scelti)
            ultimo["n_interessi"] = sum(bool(x["interessi"]) for x in ultimo["articoli"])
            ultimo["in_evidenza"] = sorted(ultimo["articoli"], key=lambda x: (not x["interessi"], -len(x.get("topic_affini") or [])))[:2]
    ora = datetime.now().hour
    saluto = "Buongiorno" if 5 <= ora < 13 else ("Buon pomeriggio" if ora < 18 else "Buonasera")
    lavori_ia = attivita.elenco(n=3)
    interessi = tg.interessi()["tag"]
    return pagina(request, "dashboard.html", attivo="dashboard", saluto=saluto, chi=nome_utente(),
                  oggi=data_lunga(date.today().isoformat()), continua=continua, da_studiare=da_studiare[:3],
                  n_da_studiare=len(tutti_da_studiare),
                  lett=lett, ultimo=ultimo, lavori_ia=lavori_ia, interessi=interessi)


# Filtri «Fatti dall'agente» della Libreria: valore nell'indirizzo -> (nome, colonna del catalogo)
AGENTE_FILTRI = {"riassunto": ("Con riassunto", "con_riassunto"), "traduzione": ("In italiano", "con_traduzione"),
                 "procedura": ("Con procedura", "con_scheda")}


@app.get("/libreria", response_class=HTMLResponse)
def libreria_pagina(request: Request, raccolta: str = "", stato: str = "", q: str = "", tag: list[str] | None = Query(None),
                    rivista: str = "", anno_da: str = "", anno_a: str = "", pdf: str = "",
                    agente: list[str] | None = Query(None)):
    anni = None
    if anno_da.isdigit() or anno_a.isdigit():
        anni = (int(anno_da) if anno_da.isdigit() else 0, int(anno_a) if anno_a.isdigit() else 9999)
    # «Da procurare» e «Da verificare» sono voci della stessa fila di «Con PDF / Senza PDF»
    if stato == "procurare":
        pdf = "no"
    elif stato == "verificare":
        pdf = "verificare"
    pdf = pdf if pdf in ("si", "no", "verificare") else ""
    agente = [x for x in dict.fromkeys(agente or []) if x in AGENTE_FILTRI]
    base = lib.cerca_articoli(
        topic=raccolta or None, tags=tag or [], anni=anni, riviste=[rivista] if rivista else None, testo=q,
        **{AGENTE_FILTRI[x][1]: True for x in agente},
    )
    # i conteggi della fila valgono per gli altri filtri già scelti
    conta_pdf = {"tutti": len(base), "si": sum(not x["da_procurare"] for x in base),
                 "no": sum(bool(x["da_procurare"]) for x in base), "verificare": sum(bool(x["da_verificare"]) for x in base)}
    if pdf == "verificare":
        articoli = [x for x in base if x["da_verificare"]]
    elif pdf:
        articoli = [x for x in base if bool(x["da_procurare"]) == (pdf == "no")]
    else:
        articoli = base
    if raccolta:
        titolo, sotto = raccolta, "Cartella"
    elif tag and len(tag) == 1 and not (q or rivista or anni):
        fam = {f["id"]: f["nome"] for f in tg.elenco()["famiglie"]}.get(tg.famiglia_di(tag[0]) or "", "")
        titolo, sotto = tag[0], f"Raccolta · {fam}" if fam else "Raccolta"
    else:
        titolo, sotto = "Libreria", "Tutti gli articoli che hai salvato"
    raccolta_tag = tag[0] if tag and len(tag) == 1 and not (raccolta or q or rivista or anni) else ""
    filtri_attivi = bool(q or (tag and not raccolta_tag) or rivista or anni or pdf or agente)
    if pdf == "no":
        for x in articoli:
            try:
                x["ricerca_pdf"] = lib.leggi_meta(lib.LIBRERIA / x["cartella"]).get("ricerca_pdf") or {}
            except (OSError, ValueError):
                x["ricerca_pdf"] = {}
    # quanti articoli hanno ciascun lavoro dell'agente, con gli altri filtri (tranne questi) già scelti
    campi = {"riassunto": "ha_riassunto", "traduzione": "ha_traduzione", "procedura": "ha_scheda"}
    conta_agente = {k: sum(bool(x.get(c)) for x in articoli) for k, c in campi.items()}
    return pagina(request, "libreria.html", attivo=f"r:{raccolta}" if raccolta else (f"t:{raccolta_tag}" if raccolta_tag else "libreria"),
                  raccolta_tag=raccolta_tag,
                  articoli=articoli, titolo=titolo, sotto=sotto, raccolta=raccolta, q=q,
                  tag_scelti=tag or [], rivista=rivista, anno_da=anno_da, anno_a=anno_a, filtri_attivi=filtri_attivi,
                  pdf=pdf, conta_pdf=conta_pdf, agente=agente, agente_filtri=AGENTE_FILTRI, conta_agente=conta_agente)


@app.get("/articolo/{uid}", response_class=HTMLResponse)
def articolo_pagina(request: Request, uid: str):
    a = lib.articolo(uid)
    if not a:
        return RedirectResponse("/libreria")
    cartella = lib.LIBRERIA / a["cartella"]
    meta = lib.leggi_meta(cartella)
    info_testo = tx.estrai(cartella)
    return pagina(request, "articolo.html", a=a, meta=meta, ha_pdf=bool(lib.trova_pdf(cartella)),
                  ricerca_pdf=meta.get("ricerca_pdf") or {}, attesa=raccoglitore.stato(uid),
                  attivo="libreria", scansionato=info_testo.get("scansionato"),
                  n_pagine=info_testo.get("n_pagine"),
                  motore=motori.attivo().nome, preset=ia.PRESET, traduttore=traduzione_pdf.stato(),
                  articoli_stato=articoli.stato(),
                  attivita_articolo=attivita.elenco(uid, n=8, tipi=("riassunto", "traduzione_pdf", "scheda",
                                                                     "domanda", "coda")),
                  lavoro_in_corso=next((v for v in attivita.in_corso()
                                        if v.get("uid") == uid and v["id"] in LAVORI), None))


@app.get("/agente", response_class=HTMLResponse)
def agente_pagina(request: Request):
    """Pannello utilizzo agente: consumi del piano, lavori in coda (riassunti di una raccolta) e registro."""
    return pagina(request, "agente.html", attivo="agente", coda=ia.CODA.istantanea(), motore=motori.attivo().nome,
                  registro=attivita.elenco(n=40))


# «Riassunti e traduzioni» non c'è più: riassunti e traduzioni si vedono articolo per articolo in Libreria
@app.get("/elaborazioni")
def elaborazioni_vecchio():
    return RedirectResponse("/libreria?agente=riassunto")


@app.get("/lettura/{uid}/{tipo}", response_class=HTMLResponse)
def lettura(request: Request, uid: str, tipo: str):
    a = lib.articolo(uid)
    if not a or tipo != "riassunto":   # la vecchia traduzione in testo non c'è più: resta quella del PDF
        return RedirectResponse(f"/articolo/{uid}" if a else "/libreria")
    cartella = lib.LIBRERIA / a["cartella"]
    f = cartella / f"{tipo}.md"
    if not f.exists():
        return RedirectResponse(f"/articolo/{uid}")
    meta = lib.leggi_meta(cartella)
    return pagina(request, "lettura.html", attivo="libreria", a=a, meta=meta, tipo=tipo,
                  testo_md=f.read_text(encoding="utf-8"), info=meta.get(tipo) or {})


@app.get("/scheda/{uid}", response_class=HTMLResponse)
def scheda_pagina(request: Request, uid: str, n: int = 1):
    a = lib.articolo(uid)
    if not a:
        return RedirectResponse("/libreria")
    cartella = lib.LIBRERIA / a["cartella"]
    files = scheda.file_schede(cartella)
    if not files:
        return RedirectResponse(f"/articolo/{uid}")
    n = min(max(n, 1), len(files))
    testo_md = files[n - 1].read_text(encoding="utf-8")
    dati, corpo = scheda.leggi_file(testo_md)
    titolo = re.search(r"^# (.+)$", corpo, re.MULTILINE)
    corpo = corpo[corpo.find("## "):] if "## " in corpo else corpo   # titolo e fonte li dice già la pagina
    meta = lib.leggi_meta(cartella)
    return pagina(request, "scheda.html", attivo="libreria", a=a, meta=meta, info=meta.get("scheda_procedura") or {},
                  files=[f.name for f in files], n=n, dati=dati, corpo=corpo, testo_md=testo_md,
                  titolo=titolo.group(1) if titolo else "Scheda procedura")


# «Da studiare» e «Letti» sono filtri dello scaffale dello Studio: i vecchi indirizzi ci portano lì
@app.get("/da-studiare")
def da_studiare_vecchio():
    return RedirectResponse("/studio?f=studiare")


@app.get("/letti")
def letti_vecchio():
    return RedirectResponse("/studio?f=letti")


@app.post("/api/da-studiare")
async def da_studiare_imposta(request: Request):
    d = await request.json()
    try:
        return await run_in_threadpool(liste.imposta_da_studiare, str(d.get("uid", "")), bool(d.get("si")))
    except liste.NonSiPuo as e:
        return JSONResponse({"errore": str(e)}, status_code=400)


@app.get("/importa", response_class=HTMLResponse)
def importa_pagina(request: Request):
    return pagina(request, "importa.html", attivo="libreria")


@app.get("/cerca", response_class=HTMLResponse)
def cerca_pagina(request: Request, tag: str = "", tema: str = ""):
    voce = tg.indice().get(tg._chiave(tag)) if tag else None
    t = temi.leggi(tema) if tema else None
    return pagina(request, "cerca.html", attivo="cerca", fonti=ricerca.FONTI, anno=date.today().year,
                  tag_ricerca=voce["nome"] if voce else "", q_iniziale=(voce["parole"] or [""])[0] if voce else "",
                  recenti=agente.recenti(), liste={**agente.LISTE, **agente.LISTE_CALCOLATE},
                  tema_iniziale={k: t[k] for k in ("id", "nome", "parole", "ricerche", "descrizione")} if t else None,
                  temi_seguiti={normalizza_nome(x["nome"]): x["id"] for x in temi.elenco()})


def normalizza_nome(s: str) -> str:
    return importa.normalizza(s or "")


@app.get("/report/tema/{tid}", response_class=HTMLResponse)
def report_tema(request: Request, tid: str):
    t = temi.leggi(tid)
    if not t:
        return RedirectResponse("/report", status_code=303)
    t = temi.con_stato(t)
    temi.segna_visto(tid)
    scelti = tg.interessi()["tag"]
    for a in t["articoli"]:
        a["interessi"] = tg.corrisponde_testo(f"{a['title']} {a.get('abstract') or ''}", scelti)
    gruppi: dict[str, list] = {}
    for a in t["articoli"]:
        gruppi.setdefault((a.get("trovato") or "")[:10], []).append(a)
    return pagina(request, "report.html", attivo="report", elenco=report.elenco_report(), r=None, giorno="",
                  gruppi={}, ultima=None, temi=temi.elenco(), tema=t, gruppi_tema=gruppi)


@app.get("/report", response_class=HTMLResponse)
@app.get("/report/{giorno}", response_class=HTMLResponse)
def report_pagina(request: Request, giorno: str = ""):
    elenco = report.elenco_report()
    if not giorno and elenco:
        giorno = elenco[0]["data"]
    r = report.leggi_report(giorno) if giorno else None
    gruppi: dict[str, list] = {}
    if r:
        scelti = tg.interessi()["tag"]   # gli interessi di adesso, anche sui report dei giorni passati
        for a in r["articoli"]:
            a["in_libreria"] = lib.esiste_duplicato(a["doi"], None) or ""
            a["interessi"] = tg.corrisponde_testo(f"{a['title']} {a.get('abstract') or ''}", scelti)
        for a in sorted(r["articoli"], key=lambda x: not x["interessi"]):
            gruppi.setdefault(a["rivista"], []).append(a)
    ultima = report.ultima_riuscita()
    return pagina(request, "report.html", attivo="report", elenco=elenco, r=r, giorno=giorno, gruppi=gruppi,
                  temi=temi.elenco(), tema=None, ultima=ultima.strftime("%d/%m/%Y alle %H:%M") if ultima else None)


@app.get("/impostazioni", response_class=HTMLResponse)
def impostazioni_pagina(request: Request):
    import pianifica
    return pagina(request, "impostazioni.html", attivo="impostazioni", imp=impostazioni.leggi(),
                  riviste=riviste.elenco(), agente=pianifica.caricato(), motori_stato=motori.stati(),
                  cartella=str(lib.LIBRERIA), cartella_leggibile=lib.percorso_leggibile(lib.LIBRERIA),
                  predefinita=lib.LIBRERIA == lib.LIBRERIA_PREDEFINITA, fuori=_stato_fuori(),
                  articoli_stato=articoli.stato(), traduttore=traduzione_pdf.stato())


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


@app.post("/api/articolo/{uid}/apri", dependencies=SOLO_MAC)
def apri(uid: str, modo: str = "anteprima"):
    a = _art(uid)
    cartella = lib.LIBRERIA / a["cartella"]
    p = lib.trova_pdf(cartella)
    if modo == "italiano":
        p = studio.file_italiano(a)
        if not p.exists():
            return JSONResponse({"errore": "Il PDF in italiano non c'è ancora."}, status_code=404)
    if modo == "finder":
        # il file nella cartella ARTICOLI, se c'è: è quello che Andrea usa fuori dall'app
        meta = lib.leggi_meta(cartella)
        a_dir, nome = articoli.cartella(), meta.get("articoli_file") or ""
        if a_dir is not None and nome and "/" not in nome and (a_dir / nome).exists():
            p = a_dir / nome
        sistema.mostra(p or cartella)
    elif p:
        sistema.apri_pdf(p)
    return {"ok": True}


@app.post("/api/articolo/{uid}")
async def modifica(uid: str, request: Request):
    a = _art(uid)
    dati = await request.json()
    modifiche = {}
    if "tags" in dati:
        modifiche["tags"] = tg.normalizza([t for t in dati["tags"] if str(t).strip()])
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
    lista_tag = tg.normalizza([t.strip() for t in tags.split(",") if t.strip()])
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
        # quelli che rientrano nei miei interessi vanno in cima, con la stellina
        scelti = tg.interessi()["tag"]
        segnati = [(r, tg.corrisponde_testo(f"{r.title} {r.abstract}", scelti)) for r in risultati]
        segnati.sort(key=lambda x: not x[1])
        risultati = [r for r, _ in segnati]
        rid = uuid.uuid4().hex[:8]
        RICERCHE[rid] = risultati
        return {"id": rid, "q": q, "errori": errori, "interessi": tg.descrizione(scelti),
                "risultati": [{**asdict(r), "autori": autori_breve(r.authors), **_in_libreria(r.in_libreria),
                               "interessi": ok} for r, ok in segnati]}

    return {"lavoro": lavoro(esegui)}


def _in_libreria(cartella_rel: str) -> dict:
    """Per un risultato già in libreria: il suo id, se ha il PDF e se è già da studiare."""
    uid = lib.uid_da_cartella(cartella_rel) if cartella_rel else None
    a = lib.articolo(uid) if uid else None
    if not a:
        return {"uid": None, "ha_pdf": False, "da_studiare": False}
    return {"uid": uid, "ha_pdf": not a.get("da_procurare"), "da_studiare": bool(a.get("da_studiare"))}


def _aggiungi_e_segna(scelti, topic, tags, q, da_studiare, avanzamento=None):
    """Aggiunge i risultati alla libreria e, se chiesto, mette da studiare quelli che hanno il PDF."""
    esiti = ricerca.aggiungi_risultati(scelti, topic, tags, q, avanzamento=avanzamento)
    for e in esiti:
        if e.get("stato") == "errore":
            continue
        info = _in_libreria(e.get("cartella") or "")
        if da_studiare and info["ha_pdf"] and not info["da_studiare"]:
            try:
                liste.imposta_da_studiare(info["uid"], True)
                info["da_studiare"] = True
            except liste.NonSiPuo:
                pass
        e.update(info)
    tg.dopo_aggiunta()
    return esiti


@app.post("/api/aggiungi")
async def aggiungi(request: Request):
    d = await request.json()
    risultati = RICERCHE.get(d.get("ricerca", ""))
    if risultati is None:
        return JSONResponse({"errore": "La ricerca è scaduta: rifalla."}, status_code=410)
    scelti = [risultati[i] for i in d.get("indici", []) if 0 <= i < len(risultati)]
    topic = lib.crea_topic(d.get("topic") or lib.TOPIC_DEFAULT)
    tags = tg.normalizza([t for t in d.get("tags", []) if t.strip()])
    return {"lavoro": lavoro(_aggiungi_e_segna, scelti, topic, tags, d.get("q", ""), bool(d.get("da_studiare")))}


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
    topic = lib.crea_topic(d.get("topic") or lib.TOPIC_DEFAULT)

    def esegui(avanzamento=None):
        esiti = ricerca.aggiungi_risultati([ris], topic, d.get("tags", []), "Report " + d["giorno"], avanzamento=avanzamento)
        tg.dopo_aggiunta()
        return esiti
    return {"lavoro": lavoro(esegui)}


# --------------------------------------------------------------------------- #
# Nuova ricerca con l'agente e temi monitorati
# --------------------------------------------------------------------------- #

def _per_pagina(dati: list[dict]) -> list[dict]:
    """Aggiunge ai risultati salvati lo stato di adesso: in libreria, da studiare, nei miei interessi."""
    scelti = tg.interessi()["tag"]
    titoli = ricerca.titoli_libreria()
    out = []
    for d in dati:
        cart = (lib.esiste_duplicato(d.get("doi"), None) if d.get("doi") else "") or \
            titoli.get(importa.normalizza(d.get("title") or ""), "")
        out.append({**d, "in_libreria": cart, "autori": autori_breve(d.get("authors") or []), **_in_libreria(cart),
                    "interessi": tg.corrisponde_testo(f"{d.get('title', '')} {d.get('abstract', '')}", scelti)})
    return out


def _risposta_agente(salvata: dict, risultati: list) -> dict:
    RICERCHE[salvata["id"]] = risultati
    seguito = next((t["id"] for t in temi.elenco()
                    if importa.normalizza(t["nome"]) == importa.normalizza(salvata["analisi"]["tema"])), None)
    return {**salvata, "risultati": _per_pagina(salvata["risultati"]), "tema_seguito": seguito,
            "interessi": tg.descrizione(tg.interessi()["tag"])}


@app.post("/api/agente/analizza")
async def agente_analizza(request: Request):
    d = await request.json()
    testo = str(d.get("testo") or "").strip()
    if not testo:
        return JSONResponse({"errore": "Scrivi prima cosa cerchi."}, status_code=400)

    def esegui(avanzamento):
        avanzamento(0.2, "Claude legge la tua richiesta…")
        return agente.analizza(testo)
    return {"lavoro": lavoro(esegui)}


@app.post("/api/agente/cerca")
async def agente_cerca(request: Request):
    d = await request.json()
    testo = str(d.get("testo") or "").strip()
    analisi = d.get("analisi") if isinstance(d.get("analisi"), dict) else None
    if analisi is not None:
        ric = [{"q": str(r.get("q") if isinstance(r, dict) else r), "scopo": (r.get("scopo") if isinstance(r, dict) else None) or "generale"}
               for r in analisi.get("ricerche") or []]
        ric = [r for r in ric if r["q"].strip()]
        if not ric:
            return JSONResponse({"errore": "Serve almeno una parola chiave."}, status_code=400)
        analisi = {"tema": str(analisi.get("tema") or ric[0]["q"])[:60], "comprensione": str(analisi.get("comprensione") or ""),
                   "aspetti": [str(x) for x in analisi.get("aspetti") or []][:6], "ricerche": ric,
                   "parole": [str(x) for x in analisi.get("parole") or []][:8] or [r["q"] for r in ric[:5]]}
    elif not testo:
        return JSONResponse({"errore": "Scrivi prima cosa cerchi."}, status_code=400)
    anni = (int(d.get("anno_da") or 1960), int(d.get("anno_a") or date.today().year))

    def esegui(avanzamento):
        salvata, risultati = agente.esegui(testo, analisi, anni, int(d.get("n") or 25), d.get("fonti") or ricerca.FONTI,
                                           bool(d.get("solo_aba")), avanzamento=avanzamento)
        return _risposta_agente(salvata, risultati)
    return {"lavoro": lavoro(esegui)}


@app.get("/api/agente/ricerca/{rid}")
def agente_ricerca(rid: str):
    salvata = agente.leggi(rid)
    if not salvata:
        raise HTTPException(404, "Questa ricerca non c'è più.")
    return _risposta_agente(salvata, agente.risultati_da_salvata(salvata))


@app.post("/api/temi")
async def temi_crea(request: Request):
    d = await request.json()
    try:
        t = temi.crea(str(d.get("nome") or ""), d.get("parole") or [], d.get("ricerche") or [],
                      str(d.get("descrizione") or ""), str(d.get("da_ricerca") or ""))
    except temi.NonSiPuo as e:
        return JSONResponse({"errore": str(e)}, status_code=400)
    # primo giro subito: le uscite recenti del tema, così il pannello non è vuoto
    return {"tema": {k: v for k, v in t.items() if k not in ("articoli", "visti")},
            "lavoro": lavoro(lambda avanzamento: temi.cerca_letteratura(t["id"], primo_giro=True, avanzamento=avanzamento))}


@app.post("/api/temi/{tid}")
async def temi_modifica(tid: str, request: Request):
    d = await request.json()
    try:
        t = temi.modifica(tid, d.get("nome"), d.get("parole"), d.get("ricerche"))
    except temi.NonSiPuo as e:
        return JSONResponse({"errore": str(e)}, status_code=400)
    return {"ok": True, "parole": t["parole"], "ricerche": t["ricerche"], "nome": t["nome"]}


@app.post("/api/temi/{tid}/togli")
def temi_togli(tid: str):
    temi.togli(tid)
    return {"ok": True}


@app.post("/api/temi/{tid}/controlla")
def temi_controlla(tid: str):
    if not temi.leggi(tid):
        raise HTTPException(404)
    return {"lavoro": lavoro(lambda avanzamento: {"nuovi": temi.cerca_letteratura(tid, avanzamento=avanzamento)})}


@app.post("/api/temi/{tid}/aggiungi")
async def temi_aggiungi(tid: str, request: Request):
    d = await request.json()
    t = temi.leggi(tid)
    art = next((a for a in (t or {}).get("articoli", []) if temi._chiave(a) == d.get("chiave")), None)
    if not art:
        raise HTTPException(404)
    ris = ricerca.Risultato(title=art["title"], authors=art["authors"], year=art.get("year"), journal=art["journal"],
                            doi=art["doi"], abstract=art.get("abstract", ""), fonti=["Tema: " + t["nome"]],
                            pmcid=art.get("pmcid") or "", pdf_urls=art.get("pdf_urls") or [],
                            eric_id=art.get("eric_id") or "", is_oa=bool(art.get("pdf_libero")))
    topic = lib.crea_topic(lib.TOPIC_DEFAULT)

    def esegui(avanzamento=None):
        esiti = ricerca.aggiungi_risultati([ris], topic, [], "Tema " + t["nome"], avanzamento=avanzamento)
        tg.dopo_aggiunta()
        return esiti
    return {"lavoro": lavoro(esegui)}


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
    nuove = {k: d[k] for k in ("email_unpaywall", "email_crossref", "openalex_api_key", "report_attivo", "report_ora", "motore_ia",
                               "riprova_pdf", "claude_modo", "consumi_auto") if k in d}
    if "consumi_auto" in nuove:
        nuove["consumi_auto"] = bool(nuove["consumi_auto"])
    if "claude_modo" in nuove and nuove["claude_modo"] not in motori.MODI_CLAUDE:
        return JSONResponse({"errore": "Scelta non valida."}, status_code=400)
    impostazioni.salva(nuove)
    messaggio = "Impostazioni salvate"
    cambiato = any(k in nuove and nuove[k] != prima.get(k) for k in ("report_attivo", "report_ora"))
    da_installare = "report_attivo" in nuove and nuove["report_attivo"] and not pianifica.caricato()
    if cambiato or da_installare:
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


@app.post("/api/apri-cartella", dependencies=SOLO_MAC)
def apri_cartella():
    sistema.apri(lib.LIBRERIA)
    return {"ok": True}


@app.post("/api/articoli/apri", dependencies=SOLO_MAC)
async def articoli_apri(request: Request):
    """Apre ARTICOLI nel Finder; con un uid, mostra il file di quell'articolo (o la sua traduzione) selezionato."""
    d = await request.json()
    a_dir = articoli.cartella()
    if a_dir is None:
        return JSONResponse({"errore": "La cartella ARTICOLI non è attiva."}, status_code=404)
    nome = ""
    if d.get("uid") and (a := lib.articolo(str(d["uid"]))):
        meta = lib.leggi_meta(lib.LIBRERIA / a["cartella"])
        nome = ((meta.get("traduzione_pdf") or {}).get("articoli") if d.get("ita") else meta.get("articoli_file")) or ""
    f = a_dir / nome if nome and "/" not in nome else None
    sistema.mostra(f) if f and f.exists() else sistema.apri(a_dir)
    return {"ok": True}


# --------------------------------------------------------------------------- #
# API: PDF gratuiti (nuovo tentativo, copia da aprire nel browser)
# --------------------------------------------------------------------------- #

@app.post("/api/pdf/cerca")
async def pdf_cerca(request: Request):
    """Cerca di nuovo i PDF: di tutti gli articoli da procurare, o solo di quelli indicati."""
    try:
        d = await request.json()
    except Exception:
        d = {}
    lib.richiedi_disponibile()
    return {"lavoro": lavoro(scaricatore.cerca_mancanti, d.get("uids"))}


@app.post("/api/articolo/{uid}/cerca-pdf")
def articolo_cerca_pdf(uid: str):
    _art(uid)
    return {"lavoro": lavoro(scaricatore.cerca_per_articolo, uid)}


@app.post("/api/articolo/{uid}/apri-copia", dependencies=SOLO_MAC)
def apri_copia_gratuita(uid: str):
    """Apre nel browser la copia gratuita e aspetta il PDF nella cartella Download."""
    a = _art(uid)
    meta = lib.leggi_meta(lib.LIBRERIA / a["cartella"])
    url = (meta.get("ricerca_pdf") or {}).get("link_gratuito")
    if not url and meta.get("pmcid"):
        url = f"https://pmc.ncbi.nlm.nih.gov/articles/{meta['pmcid']}/"
    if not url:
        return JSONResponse({"errore": "Non conosco una copia gratuita di questo articolo."}, status_code=404)
    sistema.apri(url)
    return raccoglitore.attendi(uid)


@app.get("/api/articolo/{uid}/attesa")
def attesa_download(uid: str):
    return raccoglitore.stato(uid)


@app.post("/api/articolo/{uid}/attesa/annulla")
def annulla_attesa(uid: str):
    raccoglitore.annulla(uid)
    return {"ok": True}


# --------------------------------------------------------------------------- #
# API: cartella della libreria
# --------------------------------------------------------------------------- #

def _dialogo_cartella(iniziale: str) -> str | None:
    """Finestra del sistema per scegliere una cartella (si possono anche creare cartelle nuove)."""
    try:
        import webview
        if webview.windows:   # dentro ABA Libreria.app: finestra nativa della app
            scelta = webview.windows[0].create_file_dialog(webview.FileDialog.FOLDER, directory=iniziale)
            return scelta[0] if scelta else None
    except Exception:
        logging.exception("Finestra di scelta cartella non disponibile, uso quella del sistema")
    # avvio di riserva nel browser: finestra del sistema (AppleScript sul Mac, PowerShell su Windows)
    return sistema.scegli_cartella(iniziale)


@app.post("/api/libreria/scegli", dependencies=SOLO_MAC)
def scegli_cartella_libreria():
    iniziale = str(lib.LIBRERIA.parent if lib.LIBRERIA.parent.is_dir() else Path.home())
    scelta = _dialogo_cartella(iniziale)
    if not scelta:
        return {"annullato": True}
    return {**lib.valuta_cartella(scelta), "n_attuali": lib.valori_filtri()["totale"]}


@app.post("/api/libreria/cambia", dependencies=SOLO_MAC)
async def cambia_cartella_libreria(request: Request):
    d = await request.json()
    modo = d.get("modo")                       # "sposta" | "usa"
    p = Path(d.get("percorso") or "").expanduser()
    if not p.is_absolute() or modo not in ("sposta", "usa"):
        return JSONResponse({"errore": "Cartella non valida."}, status_code=400)
    if lavori_in_corso():
        return JSONResponse({"errore": "Sto ancora lavorando (download, ricerca o riassunti): riprova quando ho finito."},
                            status_code=409)
    if not p.exists():                         # sottocartella proposta da me: la creo
        if not p.parent.is_dir() or lib.valuta_cartella(str(p.parent))["tipo"] == "errore":
            return JSONResponse({"errore": "Non posso creare la cartella lì."}, status_code=400)
        p.mkdir()
    v = lib.valuta_cartella(str(p))
    if v["tipo"] == "errore":
        return JSONResponse({"errore": v["motivo"]}, status_code=400)
    if v["tipo"] == "attuale":
        return {"lavoro": lavoro(lambda avanzamento: {"articoli": lib.valori_filtri()["totale"], "nuova": str(p)})}
    if v["tipo"] == "altro":
        return JSONResponse({"errore": "La cartella contiene altri file: scegline una vuota."}, status_code=400)
    if modo == "sposta" and lib.disponibile():
        return {"lavoro": lavoro(lib.sposta_libreria, p)}
    return {"lavoro": lavoro(lambda avanzamento: {"articoli": lib.imposta_cartella(p), "nuova": str(p)})}


# --------------------------------------------------------------------------- #
# API: accesso da fuori casa (Cloudflare). Si configura solo dal Mac.
# --------------------------------------------------------------------------- #

def _stato_fuori() -> dict:
    import pianifica
    conf = accesso.configurazione()
    return {**conf, "manca": accesso.cosa_manca(conf), "token": accesso.token_salvato(), **pianifica.stato_fuori()}


@app.post("/api/accesso", dependencies=SOLO_MAC)
async def salva_accesso(request: Request):
    import pianifica
    d = await request.json()
    if not isinstance(d, dict):
        return JSONResponse({"errore": "Dati non validi."}, status_code=400)
    for campo in ("modo", "indirizzo", "squadra", "aud", "token"):
        if campo in d:
            d[campo] = str(d[campo] or "")
    nuove = {}
    if "modo" in d:
        if d["modo"] not in accesso.MODI:
            return JSONResponse({"errore": "Modo di accesso sconosciuto."}, status_code=400)
        nuove["fuori_modo"] = d["modo"]
    if "indirizzo" in d:
        nuove["fuori_indirizzo"] = accesso.pulisci_indirizzo(d["indirizzo"])
        if d["indirizzo"].strip() and not nuove["fuori_indirizzo"]:
            return JSONResponse({"errore": "L'indirizzo non sembra giusto: deve essere del tipo libreria.tuodominio.it"},
                                status_code=400)
    if "squadra" in d:
        nuove["fuori_squadra"] = accesso.dominio_squadra(d["squadra"])
        if d["squadra"].strip() and not nuove["fuori_squadra"]:
            return JSONResponse({"errore": "Il nome della squadra Cloudflare non sembra giusto: è la parola che viene "
                                           "prima di .cloudflareaccess.com"}, status_code=400)
    if "aud" in d:
        nuove["fuori_aud"] = d["aud"].strip().lower()
    if "email" in d:
        nuove["fuori_email"] = accesso.pulisci_email(d["email"])
    if "sveglio" in d:
        nuove["fuori_sveglio"] = bool(d["sveglio"])
    if d.get("token", "").strip():
        try:
            accesso.salva_token(d["token"])
        except ValueError as e:
            return JSONResponse({"errore": str(e)}, status_code=400)
    accendi = bool(d["attivo"]) if "attivo" in d else impostazioni.leggi().get("fuori_attivo", False)
    impostazioni.salva({**nuove, "fuori_attivo": False})      # prima salvo i dati, poi accendo solo se è tutto in ordine
    if accendi:
        conf = accesso.configurazione()
        if conf["modo"] == "tailscale":        # indirizzo e account li conosce già Tailscale: li riempio io se mancano
            ts = accesso.stato_tailscale()
            completa = {}
            if not conf["indirizzo"] and ts["indirizzo"]:
                completa["fuori_indirizzo"] = ts["indirizzo"]
            if not conf["email"] and ts["account"]:
                completa["fuori_email"] = [ts["account"]]
            if completa:
                impostazioni.salva(completa)
                conf = accesso.configurazione()
        manca = accesso.cosa_manca(conf)
        if conf["modo"] == "cloudflare" and not accesso.token_salvato():
            manca.append("il token del tunnel")
        if manca:
            pianifica.applica_fuori()
            return JSONResponse({"errore": "Ho salvato, ma per accendere manca ancora: " + ", ".join(manca) + ".",
                                 "stato": _stato_fuori()}, status_code=400)
        impostazioni.salva({"fuori_attivo": True})
    try:
        pianifica.applica_fuori()
    except Exception as e:
        impostazioni.salva({"fuori_attivo": False})
        try:
            pianifica.applica_fuori()
        except Exception:
            logging.exception("Spegnimento dell'accesso da fuori non riuscito")
        accesso.tieni_sveglio()
        if isinstance(e, accesso.ServeDaAbilitare):
            return JSONResponse({"errore": str(e), "link": e.link, "stato": _stato_fuori()}, status_code=409)
        return JSONResponse({"errore": f"Ho salvato, ma non sono riuscito ad accendere l'accesso da fuori: {e}",
                             "stato": _stato_fuori()}, status_code=500)
    accesso.svuota_chiavi()
    accesso.tieni_sveglio()
    stato = _stato_fuori()
    return {"ok": True, "stato": stato,
            "messaggio": "Accesso da fuori casa acceso" if stato["attivo"] else "Salvato: accesso da fuori casa spento"}


@app.post("/api/accesso/prova", dependencies=SOLO_MAC)
def prova_accesso():
    return accesso.prova()


# --------------------------------------------------------------------------- #
# API: intelligenza artificiale
# --------------------------------------------------------------------------- #

def _info_ia(tipo: str, etichetta: str, uid: str, **extra) -> dict:
    a = lib.articolo(uid) or {}
    return {"tipo": tipo, "etichetta": etichetta, "uid": uid, "titolo": a.get("title") or "",
            "motore": motori.attivo().nome, **extra}


@app.post("/api/ia/{uid}/riassunto")
async def ia_riassunto(uid: str, request: Request):
    _art(uid)
    d = await request.json()
    lunghezza = d.get("lunghezza", "dettagliato")
    return {"lavoro": lavoro(ia.riassumi, uid, lunghezza, ia_info=_info_ia("riassunto", f"Riassunto {lunghezza}", uid))}


@app.post("/api/ia/{uid}/traduzione-pdf")
async def ia_traduzione_pdf(uid: str):
    a = _art(uid)
    if not lib.trova_pdf(lib.LIBRERIA / a["cartella"]):
        return JSONResponse({"errore": "Manca il PDF di questo articolo."}, status_code=400)
    if not traduzione_pdf.programma():
        return JSONResponse({"errore": "Il traduttore dei PDF non è ancora installato."}, status_code=409)
    if traduzione_pdf.in_corso:
        return JSONResponse({"errore": "Sto già traducendo un altro PDF: aspetta che finisca, poi riprova."},
                            status_code=409)
    return {"lavoro": lavoro(traduzione_pdf.traduci, uid,
                             ia_info=_info_ia("traduzione_pdf", "PDF in italiano con l'impaginato originale", uid))}


@app.post("/api/traduttore/installa", dependencies=SOLO_MAC)
def installa_traduttore():
    if traduzione_pdf.installazione_in_corso():
        return JSONResponse({"errore": "Lo sto già installando."}, status_code=409)
    return {"lavoro": lavoro(traduzione_pdf.installa)}


@app.post("/api/articoli/controlla", dependencies=SOLO_MAC)
def articoli_controlla():
    def esegui(avanzamento):
        copiati = articoli.allinea(avanzamento)
        avanzamento(0.95, "Guardo se in ARTICOLI ci sono PDF nuovi…")
        return {**copiati, "nuovi": articoli.controlla(attesa=0)}
    return {"lavoro": lavoro(esegui)}


@app.post("/api/articoli/cartella", dependencies=SOLO_MAC)
async def articoli_cartella(request: Request):
    d = await request.json()
    if d.get("spegni"):
        impostazioni.salva({"cartella_articoli": ""})
        return articoli.stato()
    if d.get("predefinita"):
        impostazioni.salva({"cartella_articoli": None})
        return articoli.stato()
    iniziale = articoli.cartella() or (articoli.PREDEFINITA.parent if articoli.PREDEFINITA.parent.is_dir()
                                       else Path.home())
    scelta = _dialogo_cartella(str(iniziale))
    if not scelta:
        return {"annullato": True, **articoli.stato()}
    impostazioni.salva({"cartella_articoli": scelta})
    return articoli.stato()


@app.post("/api/ia/{uid}/scheda")
async def ia_scheda(uid: str):
    _art(uid)
    return {"lavoro": lavoro(scheda.compila, uid, ia_info=_info_ia("scheda", "Scheda procedura per Misurazioni", uid))}


@app.get("/scarica/{uid}/{nome}")
def scarica_scheda(uid: str, nome: str):
    a = _art(uid)
    cartella = lib.LIBRERIA / a["cartella"]
    f = next((x for x in scheda.file_schede(cartella) if x.name == nome), None)
    if not f:
        raise HTTPException(404)
    base = lib.pulisci_nome(f"Scheda procedura - {a.get('year') or ''} {a['title']}", 90)
    return FileResponse(f, filename=f"{base}{nome[len(scheda.FILE_BASE):]}", media_type="text/markdown")


@app.post("/api/ia/{uid}/chiedi")
async def ia_chiedi(uid: str, request: Request):
    _art(uid)
    d = await request.json()
    preset = d.get("preset", "")
    domanda = ia.PRESET.get(preset, "") or (d.get("domanda") or "").strip()
    if not domanda:
        return JSONResponse({"errore": "Scrivi una domanda."}, status_code=400)
    etichetta = ia.PRESET_NOMI.get(preset) or "Domanda: " + (domanda[:80] + ("…" if len(domanda) > 80 else ""))
    return {"lavoro": lavoro(ia.chiedi, uid, domanda, ia_info=_info_ia("domanda", etichetta, uid, domanda=domanda))}


@app.post("/api/ia/{uid}/nota")
async def ia_nota(uid: str, request: Request):
    _art(uid)
    d = await request.json()
    if d.get("togli"):
        ia.togli_nota(uid, d["togli"])
        return {"ok": True}
    return ia.salva_nota(uid, d["domanda"], d["risposta"], d.get("motore", ""))


@app.post("/api/ia/{uid}/tag")
async def ia_tag(uid: str, request: Request):
    d = await request.json()
    a = _art(uid)
    if d.get("accetta"):
        ia.accetta_tag(uid, d["accetta"])
    elif d.get("scarta"):
        cartella = lib.LIBRERIA / a["cartella"]
        meta = lib.leggi_meta(cartella)
        meta["tag_proposti"] = [t for t in meta.get("tag_proposti") or [] if t != d["scarta"]]
        lib.scrivi_meta(cartella, meta)
    return {"ok": True}


@app.get("/api/ia/attivita")
def ia_attivita(uid: str = "", n: int = 20):
    """Le operazioni dell'agente: quelle in corso e le ultime concluse (di un articolo o di tutti)."""
    voci = attivita.elenco(uid or None, n=min(max(n, 1), 200))
    return {"in_corso": attivita.in_corso(), "voci": voci}


@app.post("/api/ia/registro/apri", dependencies=SOLO_MAC)
def ia_registro_apri():
    """Apre il registro tecnico (logs/ia.log) in TextEdit."""
    f = motori.LOG / "ia.log"
    if not f.exists():
        motori.registro().info("Registro creato: qui compaiono le richieste a Claude (inizio, fine, errori).")
    sistema.apri_testo(f)
    return {"ok": True}


# --------------------------------------------------------------------------- #
# Tag a famiglie e «I miei interessi»
# --------------------------------------------------------------------------- #

@app.get("/tag", response_class=HTMLResponse)
def tag_pagina(request: Request):
    d = tg.elenco()
    return pagina(request, "tag.html", attivo="tag", proposti=d["proposti"], stato_tag=tg.ETICHETTATORE.istantanea(),
                  da_fare=len(tg.ETICHETTATORE.da_fare()), automatici=tg.automatico(),
                  aree=[t["nome"] for f in d["famiglie"] if f["id"] == "area" for t in f["tag"]])


@app.post("/api/tag")
async def tag_azione(request: Request):
    d = await request.json()
    azione = d.get("azione")
    try:
        if azione == "aggiungi":
            nome = tg.aggiungi(d.get("famiglia", ""), d.get("nome", ""), d.get("area"), d.get("parole"))
        elif azione == "modifica":
            nome = await run_in_threadpool(tg.modifica, d.get("nome", ""), d.get("nuovo_nome"), d.get("parole"),
                                           d.get("area"))
        elif azione == "togli":
            await run_in_threadpool(tg.togli, d.get("nome", ""))
            nome = ""
        elif azione == "accetta":
            nome = await run_in_threadpool(tg.accetta_proposto, d.get("nome", ""), d.get("area"))
        elif azione == "scarta":
            tg.scarta_proposto(d.get("nome", ""))
            nome = ""
        elif azione == "automatici":
            impostazioni.salva({**impostazioni.leggi(), "tag_automatici": bool(d.get("si"))})
            nome = ""
        else:
            return JSONResponse({"errore": "Azione sconosciuta."}, status_code=400)
    except tg.NonSiPuo as e:
        return JSONResponse({"errore": str(e)}, status_code=400)
    return {"ok": True, "nome": nome}


@app.get("/api/tag/stato")
def tag_stato():
    return {**tg.ETICHETTATORE.istantanea(), "da_fare": len(tg.ETICHETTATORE.da_fare())}


@app.post("/api/tag/avvia")
async def tag_avvia(request: Request):
    d = await request.json()
    if not motori.qualcuno_collegato():
        return JSONResponse({"errore": "Claude non è collegato: collegalo dalle Impostazioni."}, status_code=400)
    n = await run_in_threadpool(tg.ETICHETTATORE.avvia, bool(d.get("tutti")))
    return {"avviati": n, **tg.ETICHETTATORE.istantanea()}


@app.post("/api/interessi")
async def interessi_salva(request: Request):
    d = await request.json()
    i = tg.salva_interessi([str(x) for x in d.get("tag") or []], str(d.get("testo") or ""))
    return {**i, "descrizione": tg.descrizione(i["tag"])}


@app.post("/api/interessi/da-testo")
async def interessi_da_testo(request: Request):
    d = await request.json()
    testo = str(d.get("testo") or "").strip()
    if not testo:
        return JSONResponse({"errore": "Scrivi prima i tuoi interessi."}, status_code=400)

    def esegui(avanzamento):
        avanzamento(0.2, "Claude legge cosa hai scritto…")
        return {"tag": tg.interessi_da_testo(testo)}
    return {"lavoro": lavoro(esegui)}


@app.get("/api/ia/coda")
def coda_stato():
    return ia.CODA.istantanea()


@app.post("/api/ia/coda")
async def coda_azione(request: Request):
    d = await request.json()
    azione = d.get("azione")
    if azione == "aggiungi":
        arts = lib.cerca_articoli(topic=d.get("raccolta") or None, tags=[str(d["tag"])] if d.get("tag") else None)
        if d.get("solo_mancanti", True):
            arts = [x for x in arts if not x["ha_riassunto"]]
        arts = [x for x in arts if not x["da_procurare"] or x.get("abstract")]
        n = ia.CODA.aggiungi([x["uid"] for x in arts], d.get("lunghezza", "breve"))
        return {"aggiunti": n}
    if azione == "pausa":
        ia.CODA.pausa()
    elif azione == "riprendi":
        ia.CODA.avvia()
    elif azione == "ferma":
        ia.CODA.ferma()
    elif azione == "pulisci":
        ia.CODA.svuota_finiti()
    return ia.CODA.istantanea()


@app.get("/api/consumi")
def consumi_stato():
    """Consumi del piano Claude (sessione di 5 ore e settimana) per la barra in basso."""
    return consumi.stato()


@app.post("/api/consumi/aggiorna")
async def consumi_aggiorna(request: Request):
    """Rilegge i consumi con una richiesta di una parola. `forza`: chiesto a mano, anche se la lettura è recente."""
    try:
        d = await request.json()
    except Exception:
        d = {}
    return consumi.aggiorna(forza=bool(isinstance(d, dict) and d.get("forza")))


@app.get("/api/motori")
def motori_stato():
    return {"scelto": impostazioni.leggi().get("motore_ia", "claude"), "motori": motori.stati()}


@app.post("/api/motori/{mid}/collega", dependencies=SOLO_MAC)
def motori_collega(mid: str, finestra: bool = False):
    m = motori.MOTORI.get(mid)
    if not m or not getattr(m, "disponibile", True):
        return JSONResponse({"errore": "Questo motore non è disponibile."}, status_code=400)
    if not m.eseguibile():
        if mid == "claude":           # su un Mac nuovo: installazione ufficiale e poi accesso, nella stessa finestra
            m.installa_con_finestra()
            return {"avviato": True, "installazione": True}
        return JSONResponse({"errore": "Questo motore non è installato sul Mac."}, status_code=400)
    if finestra:
        m.collega_con_finestra()
        return {"ok": True}
    return m.collega()


@app.post("/api/motori/{mid}/prova")
def motori_prova(mid: str):
    m = motori.MOTORI.get(mid)
    if not m:
        raise HTTPException(404)
    voce = attivita.inizia("prova", f"Prova di {m.nome}", motore=m.nome)
    inizio = time.time()
    try:
        r = m.chiedi("<documento>\nprova\n</documento>\n\nRispondi solo con la parola: funziona", timeout=180,
                     etichetta="prova di collegamento")
    except motori.ErroreMotore as e:
        attivita.concludi(voce, "errore", e.messaggio, e.dettaglio)
        return JSONResponse({"errore": e.messaggio, "dettaglio": e.dettaglio}, status_code=400)
    secondi = round(time.time() - inizio, 1)
    attivita.concludi(voce, "fatto", f"Ha risposto in {secondi} secondi")
    return {"ok": True, "risposta": r[:80], "secondi": secondi}


@app.get("/esporta/{uid}/{tipo}.docx")
def esporta_word(uid: str, tipo: str):
    a = _art(uid)
    f = lib.LIBRERIA / a["cartella"] / f"{tipo}.md"
    if tipo != "riassunto" or not f.exists():
        raise HTTPException(404)
    tmp = Path(tempfile.mkdtemp(prefix="aba_export_"))
    html_file = tmp / "documento.html"
    html_file.write_text(f"<html><head><meta charset='utf-8'></head><body style='font-family:Georgia'>{md(f.read_text(encoding='utf-8'))}</body></html>",
                         encoding="utf-8")
    nome = lib.pulisci_nome(f"{tipo.capitalize()} - {a['title']}", 90) + ".docx"
    sistema.html_in_docx(html_file, tmp / "out.docx")
    return FileResponse(tmp / "out.docx", filename=nome,
                        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document")


@app.post("/api/esporta/{uid}/{tipo}", dependencies=SOLO_MAC)
def esporta_apri(uid: str, tipo: str):
    """Crea il .docx accanto all'articolo e lo apre (Word o Pages)."""
    a = _art(uid)
    cartella = lib.LIBRERIA / a["cartella"]
    f = cartella / f"{tipo}.md"
    if tipo != "riassunto" or not f.exists():
        raise HTTPException(404)
    with tempfile.TemporaryDirectory() as tmp:
        h = Path(tmp) / "documento.html"
        h.write_text(f"<html><head><meta charset='utf-8'></head><body style='font-family:Georgia'>{md(f.read_text(encoding='utf-8'))}</body></html>",
                     encoding="utf-8")
        dest = cartella / f"{tipo}.docx"
        sistema.html_in_docx(h, dest)
    sistema.apri(dest)
    return {"ok": True}


@app.get("/api/stato")
def stato():
    return {"ok": True, "app": "ABA Libreria"}


# --------------------------------------------------------------------------- #
# API: versione e aggiornamenti (copie installate dal sito; vedi aggiornamenti.py)
# --------------------------------------------------------------------------- #

@app.get("/api/aggiornamenti")
def aggiornamenti_stato():
    return aggiornamenti.stato()


@app.post("/api/aggiornamenti/controlla")
def aggiornamenti_controlla():
    try:
        return aggiornamenti.controlla()
    except aggiornamenti.ErroreAggiornamento as e:
        return JSONResponse({"errore": str(e)}, status_code=502)


@app.post("/api/aggiornamenti/installa", dependencies=SOLO_MAC)
def aggiornamenti_installa():
    if aggiornamenti.sviluppo():
        return JSONResponse({"errore": "Questa è la copia di sviluppo: si aggiorna da GitHub."}, status_code=409)
    if lavori_in_corso():
        return JSONResponse({"errore": "Sto ancora lavorando (download, ricerca o riassunti): aggiorna quando ho finito."},
                            status_code=409)
    return {"lavoro": lavoro(aggiornamenti.installa)}


@app.post("/api/aggiornamenti/riavvia", dependencies=SOLO_MAC)
def aggiornamenti_riavvia():
    if lavori_in_corso():
        return JSONResponse({"errore": "Sto ancora lavorando: riavvia quando ho finito."}, status_code=409)
    aggiornamenti.riavvia()
    return {"ok": True}


# --------------------------------------------------------------------------- #
# Avvio
# --------------------------------------------------------------------------- #

@app.on_event("startup")
def all_avvio():
    lib.allinea_catalogo()   # catalogo mancante o di un'altra cartella: lo ricostruisco
    aggiornamenti.controlla_in_sottofondo()   # solo nelle copie installate dal sito, al massimo ogni 12 ore
    try:
        accesso.tieni_sveglio()
    except Exception:
        logging.exception("Non riesco a tenere sveglio il Mac")
    riviste.elenco()  # crea l'elenco predefinito al primo avvio
    tg.sorveglia()  # tag con Claude agli articoli nuovi che non li hanno
    articoli.sorveglia()  # cartella ARTICOLI di iCloud: ci copio i PDF nuovi e importo quelli che ci trascini
    if not articoli.prova_automatica():
        traduzione_pdf.ripara_in_sottofondo()  # una volta sola: a capo giusti nelle traduzioni fatte prima
    # Recupero: se il report programmato è saltato (Mac spento), lo faccio ora in background
    if impostazioni.leggi().get("report_attivo", True) and report.serve_recupero(24):
        report.configura_log()
        lavoro(lambda avanzamento: report.esegui(notifiche=True))


def _presa(porta: int):
    """Mi metto in ascolto su una porta di questo Mac (mai sulla rete: solo 127.0.0.1)."""
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        s.bind(("127.0.0.1", porta))
    except OSError:
        s.close()
        raise
    return s


def avvia(porta: int = PORTA, attendi: bool = False) -> None:
    """Avvia l'app sulla porta di casa (8510) e su quella riservata al tunnel di Cloudflare (8511).

    Con `attendi` (app tenuta in sottofondo da launchd): se la porta è occupata dalla finestra dell'app,
    aspetto che si liberi invece di fermarmi.
    """
    import uvicorn
    while True:
        try:
            prese = [_presa(porta)]
            break
        except OSError:
            if not attendi:
                raise
            time.sleep(5)
    try:
        prese.append(_presa(accesso.PORTA_FUORI))
    except OSError:
        logging.warning("La porta %s è occupata: l'accesso da fuori casa non funzionerà.", accesso.PORTA_FUORI)
    uvicorn.Server(uvicorn.Config(app, log_level="warning")).run(sockets=prese)


if __name__ == "__main__":
    if "--agente" in sys.argv[1:]:       # Windows: l'app in sottofondo avviata dall'Utilità di pianificazione
        os.environ["ABA_AGENTE"] = "1"
    sistema.prepara_uscite("server.log")
    avvia(attendi="--attendi" in sys.argv[1:])
