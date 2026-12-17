"""Sezione Studio: leggere i PDF a schermo intero e scriverci sopra con la Apple Pencil, con il taccuino
di testo accanto (vedi taccuino.py). Il vecchio foglio a mano di ogni pagina (superfici s:N) resta leggibile.

Il lettore (static/studio.js) disegna i segni da solo, sull'iPad o sul Mac: al server arrivano solo i
salvataggi, in sottofondo. Per ogni articolo i dati stanno nella sottocartella `Studio/`:

    Studio/appunti.json    i segni e i fogli (vedi sotto)
    Studio/italiano.pdf    la versione tradotta con lo stesso impaginato, quando c'è

`Studio/` è una sottocartella apposta: `libreria.trova_pdf` guarda solo i PDF in cima alla cartella
dell'articolo, quindi la traduzione non può mai essere scambiata per l'originale.

Formato di appunti.json:

    {"v": 1, "aggiornato": "2026-12-12T16:05:00",
     "superfici": {"p:or:0": {"t": 1765551900000, "tratti": [...]},    # segni sulla pagina 1 dell'originale
                   "p:it:0": {...},                                   # ... della versione italiana
                   "s:0":    {...}},                                  # foglio degli appunti della pagina 1
     "fogli":     {"0": {"carta": "righe", "lunghezza": 2, "t": ...}},
     "ultima":    {"pagina": 3, "versione": "or", "t": ...},
     "postit":    {"k3x9q2": {"pagina": 0, "x": 120.5, "y": 300, "c": "#ffe57f", "w": 260, "h": 220, "t": ...}}}

Un post-it nasce da un asterisco messo sulla pagina (x e y in punti PDF, uguali per originale e italiano);
quello che ci si scrive sopra è la superficie "n:<id>" (coordinate in pixel del post-it, partendo dall'angolo
in alto a sinistra). Un post-it eliminato resta come {"via": true, "t": ...}, così l'eliminazione vince anche
su un dispositivo che lo aveva ancora.

Un tratto è {"t": "pen"|"hl", "c": "#rrggbb", "w": spessore, "p": [[x, y, pressione], ...]}: sulle pagine
x e y sono in punti PDF, sul foglio in unità di una pagina larga 600. Ogni superficie porta l'ora
(millisecondi) dell'ultima modifica: quando l'iPad torna in rete dopo aver scritto senza collegamento,
per ogni superficie vince la versione più recente.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response

import ia
import lettura
import liste
import libreria as lib
import scheda as sk
import taccuino as tac
import tag as tg
import motori

QUI = Path(__file__).resolve().parent
CARTELLA = "Studio"
FILE_APPUNTI = "appunti.json"
FILE_ITALIANO = "italiano.pdf"

MAX_CORPO = 30 * 1024 * 1024          # un salvataggio non supera i 30 MB
MAX_TRATTI = 20000                    # per superficie
MAX_PUNTI = 20000                     # per tratto
CARTE = {"bianco", "righe", "quad", "punti"}
RE_SUPERFICIE = re.compile(r"^(p:(or|it):\d{1,4}|s:\d{1,4}|n:[a-z0-9]{4,20})$")
RE_POSTIT = re.compile(r"^[a-z0-9]{4,20}$")
MAX_POSTIT = 2000
RE_COLORE = re.compile(r"^#[0-9a-fA-F]{6}$")
RE_PAGINA = re.compile(r"^\d{1,4}$")

_scrittura = threading.Lock()
_semafori: dict = {}
SF_DATALESS = 0x40000000              # macOS: file di iCloud Drive non ancora scaricato su questo Mac


# --------------------------------------------------------------------------- #
# Dove stanno le cose
# --------------------------------------------------------------------------- #

def cartella_articolo(a: dict) -> Path:
    return lib.LIBRERIA / a["cartella"]


def file_appunti(a: dict) -> Path:
    return cartella_articolo(a) / CARTELLA / FILE_APPUNTI


def file_italiano(a: dict) -> Path:
    return cartella_articolo(a) / CARTELLA / FILE_ITALIANO


def file_recenti() -> Path:
    return lib.DB_PATH.parent / "studio_recenti.json"


def cartella_miniature() -> Path:
    return lib.DB_PATH.parent / "miniature"


# --------------------------------------------------------------------------- #
# Appunti: lettura, controllo, unione
# --------------------------------------------------------------------------- #

def vuoto() -> dict:
    return {"v": 1, "aggiornato": None, "superfici": {}, "fogli": {}, "ultima": None, "postit": {}}


def leggi(a: dict) -> dict:
    f = file_appunti(a)
    try:
        dati = json.loads(f.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return vuoto()
    except (OSError, ValueError):
        # file rovinato: lo teniamo da parte invece di perderlo, e si riparte puliti
        try:
            f.replace(f.with_name(f"appunti-rovinato-{int(time.time())}.json"))
        except OSError:
            pass
        return vuoto()
    base = vuoto()
    base.update({k: dati.get(k, base[k]) for k in base})
    return base


class AppuntiNonValidi(ValueError):
    pass


def _numero(x, minimo: float, massimo: float) -> float:
    if isinstance(x, bool) or not isinstance(x, (int, float)) or x != x or not (minimo <= x <= massimo):
        raise AppuntiNonValidi("numero fuori dai limiti")
    return x


def _ora(x) -> int:
    return int(_numero(x, 0, 10 ** 14))


def _tratto(t) -> dict:
    if not isinstance(t, dict):
        raise AppuntiNonValidi("tratto non valido")
    tipo, colore, punti = t.get("t"), t.get("c"), t.get("p")
    if tipo not in ("pen", "hl"):
        raise AppuntiNonValidi("strumento sconosciuto")
    if not isinstance(colore, str) or not RE_COLORE.match(colore):
        raise AppuntiNonValidi("colore non valido")
    if not isinstance(punti, list) or not punti or len(punti) > MAX_PUNTI:
        raise AppuntiNonValidi("punti non validi")
    puliti = []
    for p in punti:
        if not isinstance(p, list) or len(p) != 3:
            raise AppuntiNonValidi("punto non valido")
        puliti.append([_numero(p[0], -10000, 100000), _numero(p[1], -10000, 100000), _numero(p[2], 0, 1)])
    return {"t": tipo, "c": colore.lower(), "w": _numero(t.get("w"), 0.1, 60), "p": puliti}


def controlla(corpo) -> dict:
    """Controlla un salvataggio arrivato dal lettore. Tiene solo le chiavi conosciute."""
    if not isinstance(corpo, dict):
        raise AppuntiNonValidi("formato non valido")
    out: dict = {"superfici": {}, "fogli": {}, "ultima": None, "postit": {}}
    sup = corpo.get("superfici") or {}
    fog = corpo.get("fogli") or {}
    pit = corpo.get("postit") or {}
    if not isinstance(sup, dict) or not isinstance(fog, dict) or not isinstance(pit, dict) or len(pit) > MAX_POSTIT:
        raise AppuntiNonValidi("formato non valido")
    for chiave, s in sup.items():
        if not isinstance(chiave, str) or not RE_SUPERFICIE.match(chiave) or not isinstance(s, dict):
            raise AppuntiNonValidi(f"superficie non valida: {str(chiave)[:20]}")
        tratti = s.get("tratti")
        if not isinstance(tratti, list) or len(tratti) > MAX_TRATTI:
            raise AppuntiNonValidi("troppi tratti")
        out["superfici"][chiave] = {"t": _ora(s.get("t")), "tratti": [_tratto(t) for t in tratti]}
    for chiave, f in fog.items():
        if not isinstance(chiave, str) or not RE_PAGINA.match(chiave) or not isinstance(f, dict):
            raise AppuntiNonValidi("foglio non valido")
        carta = f.get("carta", "bianco")
        if carta not in CARTE:
            raise AppuntiNonValidi("carta sconosciuta")
        out["fogli"][chiave] = {"carta": carta, "lunghezza": int(_numero(f.get("lunghezza", 1), 1, 8)),
                                "t": _ora(f.get("t"))}
    for chiave, n in pit.items():
        if not isinstance(chiave, str) or not RE_POSTIT.match(chiave) or not isinstance(n, dict):
            raise AppuntiNonValidi("post-it non valido")
        if n.get("via"):
            out["postit"][chiave] = {"via": True, "t": _ora(n.get("t"))}
            continue
        colore = n.get("c")
        if not isinstance(colore, str) or not RE_COLORE.match(colore):
            raise AppuntiNonValidi("colore del post-it non valido")
        out["postit"][chiave] = {"pagina": int(_numero(n.get("pagina"), 0, 9999)),
                                 "x": _numero(n.get("x"), -1000, 100000), "y": _numero(n.get("y"), -1000, 100000),
                                 "c": colore.lower(), "w": _numero(n.get("w"), 80, 3000), "h": _numero(n.get("h"), 80, 3000),
                                 "t": _ora(n.get("t"))}
    u = corpo.get("ultima")
    if u is not None:
        if not isinstance(u, dict) or u.get("versione") not in ("or", "it"):
            raise AppuntiNonValidi("ultima pagina non valida")
        out["ultima"] = {"pagina": int(_numero(u.get("pagina"), 0, 9999)), "versione": u["versione"],
                         "t": _ora(u.get("t"))}
    return out


def unisci(salvati: dict, arrivati: dict) -> dict:
    """Per ogni superficie, foglio e 'ultima pagina' vince la versione con l'ora più recente."""
    out = {**salvati, "superfici": dict(salvati.get("superfici") or {}), "fogli": dict(salvati.get("fogli") or {}),
           "postit": dict(salvati.get("postit") or {})}
    for gruppo in ("superfici", "fogli", "postit"):
        for k, v in arrivati[gruppo].items():
            vecchio = out[gruppo].get(k)
            if not vecchio or v["t"] >= vecchio.get("t", 0):
                out[gruppo][k] = v
    u = arrivati.get("ultima")
    if u and (not out.get("ultima") or u["t"] >= out["ultima"].get("t", 0)):
        out["ultima"] = u
    return out


def scrivi(a: dict, dati: dict) -> None:
    f = file_appunti(a)
    f.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".appunti-", suffix=".json", dir=f.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as h:
            json.dump(dati, h, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, f)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def salva(a: dict, corpo) -> dict:
    arrivati = controlla(corpo)
    with _scrittura:
        dati = unisci(leggi(a), arrivati)
        dati["aggiornato"] = datetime.now().isoformat(timespec="seconds")
        scrivi(a, dati)
    if arrivati.get("ultima"):
        segna_recente(a["uid"], arrivati["ultima"])
    return dati


def ha_appunti(a: dict) -> bool:
    """Vero se l'articolo ha almeno un segno (sul PDF o su un foglio) o un post-it."""
    return _riassunto_appunti(a)[0]


def conta_postit(dati: dict) -> int:
    return sum(1 for n in (dati.get("postit") or {}).values() if not n.get("via"))


def _riassunto_appunti(a: dict) -> tuple[bool, int]:
    """(ha appunti, quanti post-it) leggendo appunti.json una volta sola."""
    if not file_appunti(a).exists():
        return False, 0
    dati = leggi(a)
    n = conta_postit(dati)
    return n > 0 or any(s.get("tratti") for s in (dati.get("superfici") or {}).values()), n


# --------------------------------------------------------------------------- #
# Il materiale dell'agente accanto al PDF (il «mazzetto»): riassunto, schede procedura, risposte salvate
# --------------------------------------------------------------------------- #

RE_MATERIALE = re.compile(r"^(riassunto|risposte|scheda-\d{1,2}|nota-[0-9a-f]{1,16})$")


def _anteprima(testo_md: str, n: int = 260) -> str:
    """Un pezzetto di testo semplice, per le righe che si vedono sulla tesserina."""
    tutte = (testo_md or "").splitlines()
    i = 0                                   # titolo, riga dell'articolo e «Generato da»: li dice già la tesserina
    while i < len(tutte) and (not tutte[i].strip() or tutte[i].startswith(("# ", "**", "*", "> "))):
        i += 1
    righe = []
    for r in tutte[i:]:
        r = r.strip()
        if not r or r.startswith(("# ", "> ", "---", "|")):
            continue
        r = re.sub(r"^#{2,6}\s*|^[-*+]\s+|^\d+[.)]\s+", "", r)
        r = re.sub(r"[*_`]+|\[([^\]]*)\]\([^)]*\)", lambda m: m.group(1) or "", r)
        righe.append(r)
        if sum(len(x) for x in righe) > n:
            break
    t = " ".join(righe)
    return t[:n].rstrip() + ("…" if len(t) > n else "")


def _e_procedura(nota: dict) -> bool:
    return (nota.get("domanda") or "").strip() == ia.PRESET["procedura"]


def materiali(a: dict) -> list[dict]:
    """Il materiale scritto dall'agente per questo articolo, nell'ordine del mazzetto (il PDF escluso).

    Ogni voce: {"chiave", "tipo": riassunto|scheda|procedura|risposte, "nome", "breve" (sulla linguetta), "sotto", "anteprima"}.
    La vecchia traduzione in testo (traduzione.md) non c'è: nello Studio la traduzione è il PDF in italiano."""
    cartella = cartella_articolo(a)
    out: list[dict] = []
    meta = None
    f = cartella / "riassunto.md"
    if f.exists():
        meta = lib.leggi_meta(cartella)
        info = meta.get("riassunto") or {}
        try:
            corpo = f.read_text(encoding="utf-8")
        except OSError:
            corpo = ""
        out.append({"chiave": "riassunto", "tipo": "riassunto", "nome": "Riassunto", "breve": "Riassunto",
                    "sotto": "", "anteprima": _anteprima(corpo), "lunghezza": info.get("lunghezza") or ""})
    for i, fs in enumerate(sk.file_schede(cartella), 1):
        try:
            _, corpo = sk.leggi_file(fs.read_text(encoding="utf-8"))
        except OSError:
            continue
        tit = re.search(r"^# (.+)$", corpo, re.MULTILINE)
        out.append({"chiave": f"scheda-{i}", "tipo": "scheda", "nome": "Scheda procedura", "breve": "Scheda",
                    "sotto": tit.group(1).strip() if tit else "", "anteprima": _anteprima(corpo[corpo.find("## "):] if "## " in corpo else corpo)})
    if meta is None and (cartella / lib.META_FILE).exists():
        meta = lib.leggi_meta(cartella)
    note = [n for n in (meta or {}).get("note") or [] if isinstance(n, dict) and n.get("id")]
    for n in note:
        if _e_procedura(n):
            out.append({"chiave": f"nota-{n['id']}", "tipo": "procedura", "nome": "Procedura passo passo", "breve": "Procedura",
                        "sotto": "", "anteprima": _anteprima(n.get("risposta") or "")})
    altre = [n for n in note if not _e_procedura(n)]
    if altre:
        out.append({"chiave": "risposte", "tipo": "risposte", "nome": "Domande all'IA", "breve": "Domande",
                    "sotto": f"{len(altre)} {'risposta salvata' if len(altre) == 1 else 'risposte salvate'}",
                    "anteprima": _anteprima(altre[-1].get("domanda", "") + ". " + (altre[-1].get("risposta") or ""))})
    return out


def contenuto_materiale(a: dict, chiave: str) -> dict | None:
    """Il testo (markdown) di una voce del mazzetto, con le sue informazioni. None se non c'è."""
    if not RE_MATERIALE.match(chiave or ""):
        return None
    voce = next((m for m in materiali(a) if m["chiave"] == chiave), None)
    if not voce:
        return None
    cartella = cartella_articolo(a)
    meta = lib.leggi_meta(cartella)
    if voce["tipo"] == "riassunto":
        info = meta.get("riassunto") or {}
        return {**voce, "md": (cartella / "riassunto.md").read_text(encoding="utf-8"), "motore": info.get("motore"),
                "creato": info.get("creato"), "togli_intestazione": True}
    if voce["tipo"] == "scheda":
        fs = sk.file_schede(cartella)[int(chiave.split("-")[1]) - 1]
        _, corpo = sk.leggi_file(fs.read_text(encoding="utf-8"))
        info = meta.get("scheda_procedura") or {}
        return {**voce, "md": corpo[corpo.find("## "):] if "## " in corpo else corpo, "motore": info.get("motore"),
                "creato": info.get("creato"), "n": int(chiave.split("-")[1])}
    note = [n for n in meta.get("note") or [] if isinstance(n, dict) and n.get("id")]
    if voce["tipo"] == "procedura":
        n = next(n for n in note if f"nota-{n['id']}" == chiave)
        return {**voce, "md": n.get("risposta") or "", "motore": n.get("motore"), "creato": n.get("data")}
    altre = [n for n in note if not _e_procedura(n)]
    return {**voce, "domande": list(reversed(altre)), "md": ""}


# --------------------------------------------------------------------------- #
# Articoli aperti di recente ("Continua da dove eri")
# --------------------------------------------------------------------------- #

def recenti() -> list[dict]:
    try:
        lista = json.loads(file_recenti().read_text(encoding="utf-8"))
        return [x for x in lista if isinstance(x, dict) and isinstance(x.get("uid"), str)]
    except (OSError, ValueError):
        return []


def segna_recente(uid: str, ultima: dict | None = None) -> None:
    with _scrittura:
        prima = recenti()
        voce = {"uid": uid, "quando": datetime.now().isoformat(timespec="seconds")}
        vecchia = next((x for x in prima if x["uid"] == uid), {})
        voce.update({k: vecchia[k] for k in ("pagina", "versione") if k in vecchia})
        lista = [x for x in prima if x["uid"] != uid]
        if ultima:
            voce.update(pagina=ultima["pagina"], versione=ultima["versione"])
        lista.insert(0, voce)
        f = file_recenti()
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(lista[:30], ensure_ascii=False), encoding="utf-8")


# --------------------------------------------------------------------------- #
# Miniature della prima pagina (Quick Look del Mac; altrove si mostra una copertina disegnata)
# --------------------------------------------------------------------------- #

def non_scaricato(f: Path) -> bool:
    """Vero per un file di iCloud Drive che sul Mac c'è solo come segnaposto: leggerlo vorrebbe dire scaricarlo."""
    try:
        return bool(getattr(f.stat(), "st_flags", 0) & SF_DATALESS)
    except OSError:
        return False


def _quicklook() -> asyncio.Semaphore:
    """Due Quick Look alla volta. Asincrono apposta: chi aspetta la sua miniatura non occupa i fili del server,
    che servono ai PDF e agli appunti (prima, 60 miniature in coda bloccavano tutto il resto)."""
    return _semafori.setdefault(id(asyncio.get_running_loop()), asyncio.Semaphore(2))


async def miniatura(a: dict) -> Path | None:
    pdf = lib.trova_pdf(cartella_articolo(a))
    if not pdf:
        return None
    dest = cartella_miniature() / f"{a['uid']}.png"

    def pronta() -> bool:
        try:
            return dest.exists() and dest.stat().st_mtime >= pdf.stat().st_mtime
        except OSError:
            return False

    if pronta():
        return dest
    ql = shutil.which("qlmanage")
    if not ql or non_scaricato(pdf):
        return None
    async with _quicklook():
        if pronta():
            return dest
        dest.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as tmp:
            try:
                proc = await asyncio.create_subprocess_exec(ql, "-t", "-s", "420", "-o", tmp, str(pdf),
                                                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError:
                return None
            try:
                await asyncio.wait_for(proc.wait(), 20)
            except asyncio.TimeoutError:
                proc.kill()
                await proc.wait()
                return None
            fatti = list(Path(tmp).glob("*.png"))
            if not fatti:
                return None
            shutil.move(str(fatti[0]), dest)
    return dest


# --------------------------------------------------------------------------- #
# Registro del lettore: quello che succede sull'iPad, per capire i problemi da qui
# --------------------------------------------------------------------------- #

MAX_REGISTRO = 2 * 1024 * 1024


def registra(voce: dict, da_fuori: bool, ua: str) -> None:
    riga = {"ora": datetime.now().isoformat(timespec="seconds"), "da": "fuori" if da_fuori else "mac", "ua": ua[:160]}
    for k, v in list(voce.items())[:24]:
        if isinstance(k, str) and isinstance(v, (str, int, float, bool)) or v is None:
            riga[str(k)[:40]] = v[:600] if isinstance(v, str) else v
    f = motori.LOG / "studio.log"
    f.parent.mkdir(parents=True, exist_ok=True)
    with _scrittura:
        try:
            if f.stat().st_size > MAX_REGISTRO:
                f.replace(f.with_suffix(".log.1"))
        except OSError:
            pass
        with f.open("a", encoding="utf-8") as h:
            h.write(json.dumps(riga, ensure_ascii=False) + "\n")


# --------------------------------------------------------------------------- #
# Pagine e API
# --------------------------------------------------------------------------- #

def _versione(f: Path | None) -> str:
    """Cambia quando il file cambia: il lettore la mette nell'indirizzo del PDF, così l'iPad sa quando
    la copia che tiene per studiare senza rete è vecchia."""
    try:
        st = f.stat() if f else None
    except OSError:
        st = None
    return f"{int(st.st_mtime)}-{st.st_size}" if st else ""


def _info(a: dict) -> dict:
    """Quello che serve allo scaffale e al lettore, senza leggere i PDF."""
    it = file_italiano(a)
    ha, n_postit = _riassunto_appunti(a)
    return {"uid": a["uid"], "titolo": a.get("title") or "Senza titolo", "anno": a.get("year"),
            "rivista": a.get("journal") or "", "raccolta": a.get("topic") or "", "autori": a.get("authors") or [],
            "ha_it": it.exists(), "ha_appunti": ha, "n_postit": n_postit, "n_note": tac.conta(a),
            "v_or": _versione(lib.trova_pdf(cartella_articolo(a))), "v_it": _versione(it)}


def crea_router(pagina, templates) -> APIRouter:
    """`pagina` è la funzione di server.py che riempie i modelli con la colonna di sinistra."""
    r = APIRouter()
    templates.env.globals.update(tempo=lettura.tempo, numero=lettura.numero, giorno_breve=lettura.giorno_breve)

    def articolo_o_404(uid: str) -> dict:
        a = lib.articolo(uid)
        if not a:
            raise HTTPException(404, "Articolo non trovato")
        return a

    @r.get("/studio", response_class=HTMLResponse)
    def scaffale(request: Request, raccolta: str = "", tag: str = ""):
        letti = {x["uid"]: x for x in liste.letti()}
        idx = tg.indice()
        scelti = tg.interessi()["tag"]

        def gruppo(tags):  # per dividere «Da studiare»: l'argomento, se no l'area
            for fam in ("argomento", "area"):
                for t in tg.ordina(tags, idx):
                    if (v := idx.get(tg._chiave(t))) and v["famiglia"] == fam:
                        return v["nome"]
            return "Senza argomento"
        articoli = [{**_info(a), "da_studiare": bool(a.get("da_studiare")), "letto": letti.get(a["uid"]),
                     "tags": tg.ordina(a["tags"], idx), "gruppo": gruppo(a["tags"]),
                     "interessi": tg.corrisponde(a["tags"], scelti),
                     "materiali": materiali(a)}
                    for a in lib.cerca_articoli(topic=raccolta or None, tags=[tag] if tag else None)
                    if not a.get("da_procurare")]
        per_uid = {x["uid"]: x for x in articoli}
        continua = None
        for v in recenti():
            if v["uid"] in per_uid:
                continua = {**per_uid[v["uid"]], "pagina": v.get("pagina"), "versione": v.get("versione"),
                            "quando": v.get("quando")}
                break
        return pagina(request, "studio.html", attivo="studio", articoli=articoli, continua=continua,
                      raccolta=raccolta, tag_scelto=tag, focus=lettura.breve(), interessi=scelti,
                      interessi_frase=tg.descrizione(scelti), interessi_testo=tg.interessi()["testo"])

    # Modalità Focus: i dati di lettura (prima di /studio/{uid}, che altrimenti la prenderebbe per un articolo)
    @r.get("/studio/dati", response_class=HTMLResponse)
    def dati_lettura(request: Request, lingua: str = ""):
        return pagina(request, "studio_dati.html", attivo="studio", r=lettura.riepilogo(lingua=lingua or None))

    # Il taccuino: tutte le note di testo, da cercare e filtrare (prima di /studio/{uid})
    @r.get("/studio/taccuino", response_class=HTMLResponse)
    def pagina_taccuino(request: Request, q: str = "", argomento: str = "", tipo: str = "", articolo: str = "", t: str = ""):
        tutte = tac.tutte()
        trovate = tac.cerca(q=q, argomento=argomento, tipo=tipo if tipo in tac.TIPI else "", uid=articolo, note=tutte)
        taccuino_arg = None
        if t:
            try:
                d = tac.leggi_argomento(t)
            except tac.NoteNonValide:
                d = None
            if d is not None:
                taccuino_arg = {"slug": t, "nome": d.get("nome") or t}
                trovate = [n for n in trovate if n.get("slug") == t]
        elif argomento:
            s = tac.slug(argomento)
            gia = next((x for x in tac.argomenti() if x["slug"] == s), None)
            taccuino_arg = {"slug": s, "nome": gia["nome"] if gia else argomento, "nuovo": not gia}
        art = lib.articolo(articolo) if articolo else None
        gruppi: dict = {}                       # una scatola per articolo o taccuino di argomento, dalla nota più recente
        for n in trovate:
            k = n.get("uid") or "arg:" + n.get("slug", "")
            g = gruppi.setdefault(k, {k2: n.get(k2) for k2 in ("fonte", "uid", "slug", "titolo", "anno", "autori")} | {"note": []})
            g["note"].append(n)
        for g in gruppi.values():
            g["note"].sort(key=lambda n: (n.get("pagina") if n.get("pagina") is not None else -1, n.get("creata", 0)))
        return pagina(request, "studio_taccuino.html", attivo="studio", note=trovate, gruppi=list(gruppi.values()), n_tutte=len(tutte),
                      q=q, argomento=argomento, tipo=tipo, articolo=art, tipi=tac.TIPI,
                      argomenti=tac.elenco_argomenti(tutte)[:40], taccuini=tac.argomenti(), taccuino_arg=taccuino_arg,
                      filtrato=bool(q or argomento or tipo or articolo or t))

    @r.get("/api/taccuino/{uid}")
    def leggi_taccuino(uid: str):
        a = articolo_o_404(uid)
        dati = tac.leggi(a)
        return JSONResponse({"note": dati.get("note") or {}, "argomenti": tg.ordina(a.get("tags") or []), "tipi": tac.TIPI},
                            headers={"Cache-Control": "no-store"})

    @r.put("/api/taccuino/{uid}")
    async def salva_taccuino(uid: str, request: Request):
        a = articolo_o_404(uid)
        grezzo = await request.body()
        if len(grezzo) > 5_000_000:
            raise HTTPException(413, "Note troppo grandi")
        try:
            corpo = json.loads(grezzo)
        except ValueError:
            return JSONResponse({"errore": "Note non leggibili"}, status_code=400)
        try:
            dati = await run_in_threadpool(tac.salva, a, corpo)
        except tac.NoteNonValide as e:
            return JSONResponse({"errore": f"Note non valide: {e}"}, status_code=400)
        return {"ok": True, "aggiornato": dati["aggiornato"]}

    @r.get("/api/taccuini")
    def elenco_taccuini():
        return {"taccuini": tac.argomenti()}

    @r.post("/api/taccuini")
    async def nuovo_taccuino(request: Request):
        try:
            corpo = json.loads(await request.body())
            x = tac.crea_argomento(corpo.get("nome") if isinstance(corpo, dict) else "")
        except ValueError as e:
            return JSONResponse({"errore": str(e) or "Richiesta non leggibile"}, status_code=400)
        return x

    @r.get("/api/taccuini/{slug}")
    def leggi_taccuino_arg(slug: str):
        try:
            d = tac.leggi_argomento(slug)
        except tac.NoteNonValide:
            d = None
        if d is None:
            raise HTTPException(404, "Taccuino non trovato")
        return JSONResponse({"nome": d.get("nome") or slug, "note": d.get("note") or {}}, headers={"Cache-Control": "no-store"})

    @r.put("/api/taccuini/{slug}")
    async def salva_taccuino_arg(slug: str, request: Request):
        grezzo = await request.body()
        if len(grezzo) > 5_000_000:
            raise HTTPException(413, "Note troppo grandi")
        try:
            corpo = json.loads(grezzo)
            dati = await run_in_threadpool(tac.salva_argomento, slug, corpo)
        except FileNotFoundError:
            raise HTTPException(404, "Taccuino non trovato")
        except ValueError as e:      # anche NoteNonValide
            return JSONResponse({"errore": f"Note non valide: {e}"}, status_code=400)
        return {"ok": True, "aggiornato": dati["aggiornato"]}

    # «Da studiare» e «Letti» sono filtri dello scaffale (indirizzi della versione precedente)
    @r.get("/studio/da-studiare")
    def da_studiare():
        return RedirectResponse("/studio?f=studiare")

    @r.get("/studio/letti")
    def letti():
        return RedirectResponse("/studio?f=letti")

    @r.get("/api/lettura/copertura/{uid}")
    def copertura_lettura(uid: str):
        articolo_o_404(uid)
        return JSONResponse(lettura.copertura(uid), headers={"Cache-Control": "no-store"})

    @r.put("/api/lettura")
    async def salva_lettura(request: Request):
        grezzo = await request.body()
        if len(grezzo) > 200_000:
            raise HTTPException(413, "Sessione troppo grande")
        try:
            corpo = json.loads(grezzo)
        except ValueError:
            return JSONResponse({"errore": "Sessione non leggibile"}, status_code=400)
        try:
            s = await run_in_threadpool(lettura.salva, corpo)
        except lettura.SessioneNonValida as e:
            return JSONResponse({"errore": f"Sessione non valida: {e}"}, status_code=400)
        return {"ok": True, "t": s["t"]}

    @r.get("/studio/{uid}", response_class=HTMLResponse)
    def lettore(request: Request, uid: str):
        a = lib.articolo(uid)
        if not a or not lib.trova_pdf(cartella_articolo(a)):
            return RedirectResponse("/studio")
        segna_recente(uid)
        return templates.TemplateResponse(request, "studio_lettore.html", {"a": _info(a), "materiali": materiali(a)})

    @r.get("/studio/{uid}/m/{chiave}", response_class=HTMLResponse)
    def materiale(request: Request, uid: str, chiave: str):
        a = lib.articolo(uid)
        if not a or not lib.trova_pdf(cartella_articolo(a)):
            return RedirectResponse("/studio")
        m = contenuto_materiale(a, chiave)
        if not m:
            return RedirectResponse(f"/studio/{uid}")
        return templates.TemplateResponse(request, "studio_materiale.html",
                                          {"a": _info(a), "m": m, "materiali": materiali(a)})

    @r.get("/studio/miniatura/{uid}.png")
    async def miniatura_png(uid: str):
        f = await miniatura(articolo_o_404(uid))
        if not f:
            raise HTTPException(404)
        return FileResponse(f, media_type="image/png", headers={"Cache-Control": "private, max-age=86400"})

    @r.get("/studio/file/{uid}/italiano.pdf")
    def pdf_italiano(uid: str):
        f = file_italiano(articolo_o_404(uid))
        if not f.exists():
            raise HTTPException(404, "Questo articolo non ha ancora la versione italiana con lo stesso impaginato")
        return FileResponse(f, media_type="application/pdf", content_disposition_type="inline")

    @r.get("/api/studio/{uid}")
    def appunti(uid: str):
        return JSONResponse(leggi(articolo_o_404(uid)), headers={"Cache-Control": "no-store"})

    @r.post("/api/studio/registro")
    async def registro(request: Request):
        try:
            voce = json.loads((await request.body())[:16000])
        except ValueError:
            raise HTTPException(400, "Registro non leggibile")
        if not isinstance(voce, dict):
            raise HTTPException(400, "Registro non valido")
        await run_in_threadpool(registra, voce, getattr(request.state, "da_fuori", False), request.headers.get("user-agent", ""))
        return {"ok": True}

    @r.put("/api/studio/{uid}")
    async def salva_appunti(uid: str, request: Request):
        a = articolo_o_404(uid)
        try:
            if int(request.headers.get("content-length") or 0) > MAX_CORPO:
                raise HTTPException(413, "Appunti troppo grandi")
        except ValueError:
            raise HTTPException(400, "Richiesta non valida")
        grezzo = await request.body()
        if len(grezzo) > MAX_CORPO:
            raise HTTPException(413, "Appunti troppo grandi")
        try:
            corpo = json.loads(grezzo)
        except ValueError:
            return JSONResponse({"errore": "Appunti non leggibili"}, status_code=400)
        try:
            dati = salva(a, corpo)
        except AppuntiNonValidi as e:
            return JSONResponse({"errore": f"Appunti non validi: {e}"}, status_code=400)
        return {"ok": True, "aggiornato": dati["aggiornato"]}

    # L'operaio (service worker) deve stare alla radice per poter servire tutte le pagine anche senza rete
    @r.get("/sw.js")
    def operaio():
        return FileResponse(QUI / "static" / "studio-sw.js", media_type="text/javascript",
                            headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"})

    @r.get("/manifest.webmanifest")
    def manifesto():
        corpo = {
            "name": "Postilla", "short_name": "Postilla", "lang": "it",
            "start_url": "/studio", "scope": "/", "display": "standalone",
            "background_color": "#f6f5f2", "theme_color": "#2f7d6d",
            "icons": [{"src": "/static/icona_1024.png?v=2", "sizes": "1024x1024", "type": "image/png"}],
        }
        return Response(json.dumps(corpo, ensure_ascii=False), media_type="application/manifest+json")

    return r
