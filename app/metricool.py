"""Metricool: un post approvato e con una data nel calendario viene programmato su Instagram (22/12/2026).

Come funziona, in breve:

- Postilla parla con Metricool attraverso il suo «connettore» (MCP, https://ai.metricool.com/mcp): è la strada che
  Metricool apre anche al piano gratuito. L'API classica (quella col gettone) richiede il piano Advanced.
- Il collegamento si fa una volta sola dal Mac: «Collega Metricool» apre il browser sulla pagina di Metricool,
  Andrea dà il permesso e Metricool rimanda a Postilla (http://127.0.0.1:<porta>/metricool/ritorno). Il permesso
  resta in `dati/metricool.json` (solo su questo computer) e si rinnova da solo.
- Le slide le disegna il browser (static/carosello.js), come per «Immagini». Metricool però accetta le immagini
  solo da un indirizzo pubblico: Postilla le appoggia per un'ora su un sito di passaggio (Litterbox, e se non
  risponde tmpfiles.org), Metricool se le copia subito nel suo archivio, e da lì in poi usa le sue copie.
- Niente parte da solo: si manda un post alla volta, col tasto «Manda a Metricool», e solo se è approvato e ha
  giorno e ora nel calendario. Da quel momento Metricool lo pubblica all'ora scelta.
- Sul post resta scritto cosa è stato mandato (`p["metricool"]`): così il calendario dice se è programmato, se il
  testo è cambiato dopo l'invio, se va fermato. Spostare il post nel calendario sposta anche quello su Metricool;
  toglierlo dal calendario lo ferma (su Metricool diventa una bozza: il connettore non sa cancellare).
"""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import secrets
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import requests
from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, JSONResponse

import divulgazione as dv
import libreria as lib
from divulgazione import BOZZE, NonSiPuo

MCP = "https://ai.metricool.com/mcp"
# Se la scoperta automatica non risponde, questi sono gli indirizzi che Metricool dichiara (letti il 22/12/2026).
PREDEFINITI = {"authorization_endpoint": "https://app.metricool.com/oauth/authorize",
               "token_endpoint": "https://app.metricool.com/oauth/token",
               "registration_endpoint": "https://app.metricool.com/oauth/register"}
PERMESSI = "mcp:read mcp:write"
VERSIONE_MCP = "2025-06-18"
ATTESA = 60                      # secondi per ogni chiamata a Metricool
MAX_IMMAGINI = 20                # il limite di Instagram per un carosello
MAX_JPEG = 8 * 1024 * 1024
MAX_TESTO = 2200                 # il limite di Instagram per la didascalia
MARGINE_MINUTI = 3               # non si programma un post che dovrebbe uscire tra meno di così
OGNI_QUANTO_CONTROLLO = 600      # secondi tra due controlli dei post pubblicati
# Quello che finisce nelle slide e nella didascalia: se cambia dopo l'invio, il post su Metricool è vecchio.
CAMPI_IMPRONTA = ("gancio", "sottotitolo", "slide", "in_pratica", "didascalia", "hashtag", "colore", "layout", "numero",
                  "rubrica", "serie", "chiusura_scura", "simbolo", "simbolo_pratica", "visivo", "tipo", "articolo", "articoli")
NOMI_STATO = {"programmato": "Su Metricool", "da_aggiornare": "Cambiato dopo l'invio", "data_diversa": "Data diversa su Metricool",
              "da_fermare": "Ancora programmato su Metricool", "fermo": "Fermo su Metricool", "pubblicato": "Pubblicato da Metricool",
              "errore": "Metricool non l'ha pubblicato", "sparito": "Non più su Metricool"}

_blocco = threading.Lock()       # un'operazione alla volta sul file e sulla sessione
_sessione: dict = {}             # la sessione MCP di questo avvio: {"id": ..., "token": ...}
_ultimo_controllo = 0.0


class NonCollegato(NonSiPuo):
    pass


def registro() -> logging.Logger:
    return logging.getLogger("metricool")


# --------------------------------------------------------------------------- #
# Il file con il permesso (solo su questo computer, mai in git)
# --------------------------------------------------------------------------- #

def _file() -> Path:
    return lib.DB_PATH.parent / "metricool.json"


def _leggi() -> dict:
    try:
        return json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _scrivi(d: dict) -> None:
    f = _file()
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    tmp.replace(f)


def stato() -> dict:
    """Per le pagine: collegato o no, e a quale profilo."""
    d = _leggi()
    m = d.get("marca") or {}
    return {"collegato": bool((d.get("token") or {}).get("access_token") and m.get("id")),
            "da_scegliere": bool((d.get("token") or {}).get("access_token")) and not m.get("id"),
            "marca": m.get("nome") or "", "instagram": m.get("instagram") or "", "fuso": m.get("fuso") or "",
            "marche": d.get("marche") or [], "collegato_il": d.get("collegato_il") or ""}


def scollega() -> None:
    """Dimentica il permesso su questo computer. I post già programmati su Metricool restano dove sono."""
    with _blocco:
        _sessione.clear()
        try:
            _file().unlink()
        except OSError:
            pass


# --------------------------------------------------------------------------- #
# Il permesso (OAuth 2.1 con PKCE, cliente pubblico registrato al volo)
# --------------------------------------------------------------------------- #

def _rete(metodo: str, url: str, **kw) -> requests.Response:
    try:
        return requests.request(metodo, url, timeout=kw.pop("timeout", ATTESA), **kw)
    except requests.RequestException as e:
        registro().warning("Metricool non raggiungibile (%s %s): %r", metodo, url.split("?")[0], e)
        raise NonSiPuo("Non riesco a raggiungere Metricool: controlla la connessione e riprova.") from e


def _indirizzi() -> dict:
    """Dove chiedere il permesso: lo dice Metricool stesso; se non risponde uso gli indirizzi noti."""
    try:
        r = requests.get("https://ai.metricool.com/.well-known/oauth-protected-resource", timeout=15)
        emittente = (r.json().get("authorization_servers") or ["https://ai.metricool.com"])[0].rstrip("/")
        r = requests.get(emittente + "/.well-known/oauth-authorization-server", timeout=15)
        d = r.json()
        if all(str(d.get(k) or "").startswith("https://") for k in PREDEFINITI):
            return {k: d[k] for k in PREDEFINITI}
    except (requests.RequestException, ValueError, AttributeError, IndexError):
        pass
    return dict(PREDEFINITI)


def inizia_collegamento(ritorno: str) -> str:
    """Prepara la richiesta di permesso e dà l'indirizzo da aprire nel browser. `ritorno` è l'indirizzo di Postilla
    a cui Metricool rimanda (http://127.0.0.1:<porta>/metricool/ritorno)."""
    with _blocco:
        d = _leggi()
        ind = _indirizzi()
        cliente = d.get("cliente") or {}
        if not cliente.get("client_id") or cliente.get("ritorno") != ritorno:
            r = _rete("POST", ind["registration_endpoint"], json={
                "client_name": "Postilla", "redirect_uris": [ritorno], "grant_types": ["authorization_code", "refresh_token"],
                "response_types": ["code"], "token_endpoint_auth_method": "none", "scope": PERMESSI})
            try:
                dati = r.json()
            except ValueError:
                dati = {}
            if r.status_code >= 400 or not dati.get("client_id"):
                registro().warning("Registrazione su Metricool rifiutata: %s %s", r.status_code, r.text[:300])
                raise NonSiPuo("Metricool non ha accettato la richiesta di collegamento. Riprova tra poco.")
            cliente = {"client_id": dati["client_id"], "client_secret": dati.get("client_secret") or "", "ritorno": ritorno}
        verifica = secrets.token_urlsafe(48)
        sfida = base64.urlsafe_b64encode(hashlib.sha256(verifica.encode()).digest()).decode().rstrip("=")
        attesa = {"state": secrets.token_urlsafe(24), "verifica": verifica, "quando": time.time()}
        _scrivi({**d, "cliente": cliente, "indirizzi": ind, "attesa": attesa})
        return ind["authorization_endpoint"] + "?" + urlencode({
            "response_type": "code", "client_id": cliente["client_id"], "redirect_uri": ritorno, "scope": PERMESSI,
            "state": attesa["state"], "code_challenge": sfida, "code_challenge_method": "S256", "resource": MCP})


def _chiedi_token(d: dict, campi: dict) -> dict:
    cliente = d.get("cliente") or {}
    corpo = {**campi, "client_id": cliente.get("client_id") or "", "resource": MCP}
    if cliente.get("client_secret"):
        corpo["client_secret"] = cliente["client_secret"]
    r = _rete("POST", (d.get("indirizzi") or PREDEFINITI)["token_endpoint"], data=corpo, headers={"Accept": "application/json"})
    try:
        t = r.json()
    except ValueError:
        t = {}
    if r.status_code >= 400 or not t.get("access_token"):
        registro().warning("Metricool non ha dato il permesso: %s %s", r.status_code, r.text[:300])
        raise NonCollegato("Metricool non ha confermato il permesso. Rifai «Collega Metricool».")
    vecchio = d.get("token") or {}
    return {"access_token": t["access_token"], "refresh_token": t.get("refresh_token") or vecchio.get("refresh_token") or "",
            "scade": time.time() + float(t.get("expires_in") or 3600)}


def concludi_collegamento(codice: str, state: str) -> dict:
    """Il ritorno da Metricool: scambia il codice con il permesso e sceglie il profilo."""
    with _blocco:
        d = _leggi()
        a = d.get("attesa") or {}
        if not codice or not a.get("state") or not secrets.compare_digest(str(state or ""), a["state"]) \
                or time.time() - float(a.get("quando") or 0) > 1800:
            raise NonSiPuo("Questo collegamento è scaduto. Torna in Postilla e premi di nuovo «Collega Metricool».")
        d["token"] = _chiedi_token(d, {"grant_type": "authorization_code", "code": codice,
                                       "redirect_uri": (d.get("cliente") or {}).get("ritorno") or "", "code_verifier": a["verifica"]})
        d.pop("attesa", None)
        d["collegato_il"] = datetime.now().isoformat(timespec="seconds")
        _sessione.clear()
        _scrivi(d)
    return aggiorna_marche()


def _token() -> str:
    """Il permesso valido in questo momento (rinnovato se sta per scadere). Va chiamata con `_blocco` preso."""
    d = _leggi()
    t = d.get("token") or {}
    if not t.get("access_token"):
        raise NonCollegato("Metricool non è collegato: vai in Divulgazione → Stile e impostazioni → Metricool.")
    if float(t.get("scade") or 0) - time.time() < 90:
        t = _rinnova(d)
    return t["access_token"]


def _rinnova(d: dict) -> dict:
    t = d.get("token") or {}
    if not t.get("refresh_token"):
        raise NonCollegato("Il permesso di Metricool è scaduto: rifai «Collega Metricool» dalle impostazioni della Divulgazione.")
    d["token"] = _chiedi_token(d, {"grant_type": "refresh_token", "refresh_token": t["refresh_token"]})
    _scrivi(d)
    _sessione.clear()
    return d["token"]


# --------------------------------------------------------------------------- #
# Il connettore (MCP su HTTP): una chiamata = uno strumento di Metricool
# --------------------------------------------------------------------------- #

def _leggi_risposta(r: requests.Response, rid: int) -> dict:
    """La risposta arriva come JSON oppure come flusso di eventi: in tutti e due i casi cerco quella con il mio id."""
    testo = r.text or ""
    candidati = []
    if "text/event-stream" in (r.headers.get("Content-Type") or ""):
        blocco: list[str] = []
        for riga in testo.splitlines() + [""]:
            if riga.startswith("data:"):
                blocco.append(riga[5:].lstrip())
            elif not riga.strip() and blocco:
                candidati.append("\n".join(blocco))
                blocco = []
    else:
        candidati.append(testo)
    for c in candidati:
        try:
            m = json.loads(c)
        except ValueError:
            continue
        for x in m if isinstance(m, list) else [m]:
            if isinstance(x, dict) and x.get("id") == rid and ("result" in x or "error" in x):
                return x
    raise NonSiPuo("Metricool ha risposto in un modo che non capisco. Riprova tra poco.")


def _posta(token: str, corpo: dict, sessione: str = "") -> requests.Response:
    intestazioni = {"Authorization": f"Bearer {token}", "Content-Type": "application/json",
                    "Accept": "application/json, text/event-stream", "MCP-Protocol-Version": VERSIONE_MCP}
    if sessione:
        intestazioni["Mcp-Session-Id"] = sessione
    return _rete("POST", MCP, json=corpo, headers=intestazioni)


def _apri_sessione(token: str) -> str:
    r = _posta(token, {"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {
        "protocolVersion": VERSIONE_MCP, "capabilities": {}, "clientInfo": {"name": "Postilla", "version": "1"}}})
    if r.status_code == 401:
        raise PermissionError
    if r.status_code >= 400:
        registro().warning("Metricool: apertura rifiutata %s %s", r.status_code, r.text[:300])
        raise NonSiPuo(f"Metricool non risponde come dovrebbe (errore {r.status_code}). Riprova tra poco.")
    _leggi_risposta(r, 0)
    sid = r.headers.get("Mcp-Session-Id") or ""
    _posta(token, {"jsonrpc": "2.0", "method": "notifications/initialized"}, sid)
    _sessione.update({"id": sid, "token": token, "aperta": True})
    return sid


def chiama(strumento: str, argomenti: dict | None = None):
    """Chiama uno strumento del connettore di Metricool e ne dà la risposta (di solito un dizionario).
    Un rifiuto di Metricool diventa un NonSiPuo con le sue parole."""
    with _blocco:
        for giro in range(2):
            token = _token()
            try:
                if not _sessione.get("aperta") or _sessione.get("token") != token:
                    _apri_sessione(token)
                r = _posta(token, {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                   "params": {"name": strumento, "arguments": argomenti or {}}}, _sessione.get("id") or "")
                if r.status_code == 401:
                    raise PermissionError
            except PermissionError:
                if giro:
                    raise NonCollegato("Metricool non riconosce più il permesso: rifai «Collega Metricool».")
                _rinnova(_leggi())
                continue
            if r.status_code in (400, 404) and giro == 0:       # la sessione è scaduta dal lato loro: ne apro una nuova
                _sessione.clear()
                continue
            if r.status_code >= 400:
                registro().warning("Metricool: %s rifiutato %s %s", strumento, r.status_code, r.text[:300])
                raise NonSiPuo(f"Metricool non risponde come dovrebbe (errore {r.status_code}). Riprova tra poco.")
            m = _leggi_risposta(r, 1)
            break
    if "error" in m:
        registro().warning("Metricool: %s → %s", strumento, str(m["error"])[:300])
        raise NonSiPuo("Metricool dice: " + str((m["error"] or {}).get("message") or m["error"])[:400])
    ris = m.get("result") or {}
    testo = "\n".join(str(x.get("text") or "") for x in ris.get("content") or [] if x.get("type") == "text").strip()
    if ris.get("isError"):
        registro().warning("Metricool: %s → %s", strumento, testo[:300])
        raise NonSiPuo("Metricool dice: " + (testo[:600] or "richiesta non accettata"))
    if isinstance(ris.get("structuredContent"), dict) and not testo:
        return ris["structuredContent"]
    try:
        return json.loads(testo)
    except ValueError:
        return {"testo": testo}


def aggiorna_marche() -> dict:
    """Legge da Metricool i profili dell'account; se ce n'è uno solo con Instagram lo sceglie."""
    dati = chiama("getBrandSettings")
    marche = []
    for b in (dati.get("data") if isinstance(dati, dict) else dati) or []:
        if not isinstance(b, dict) or not b.get("id"):
            continue
        marche.append({"id": str(b["id"]), "nome": str(b.get("label") or b["id"]),
                       "instagram": str((b.get("networksData") or {}).get("instagramData") or ""),
                       "fuso": str(b.get("timezone") or "Europe/Rome")})
    with _blocco:
        d = _leggi()
        d["marche"] = marche
        con_ig = [m for m in marche if m["instagram"]]
        attuale = (d.get("marca") or {}).get("id")
        if attuale and any(m["id"] == attuale for m in marche):
            d["marca"] = next(m for m in marche if m["id"] == attuale)
        elif len(con_ig) == 1:
            d["marca"] = con_ig[0]
        else:
            d.pop("marca", None)
        _scrivi(d)
    return stato()


def scegli_marca(mid: str) -> dict:
    with _blocco:
        d = _leggi()
        m = next((x for x in d.get("marche") or [] if x["id"] == str(mid)), None)
        if not m:
            raise NonSiPuo("Profilo non trovato")
        if not m["instagram"]:
            raise NonSiPuo("A questo profilo di Metricool non è collegato Instagram: collegalo dal sito di Metricool.")
        d["marca"] = m
        _scrivi(d)
    return stato()


def _marca() -> dict:
    m = _leggi().get("marca") or {}
    if not m.get("id"):
        raise NonCollegato("Metricool non è collegato: vai in Divulgazione → Stile e impostazioni → Metricool.")
    return m


# --------------------------------------------------------------------------- #
# Le immagini: un indirizzo pubblico per il tempo che serve a Metricool per copiarle
# --------------------------------------------------------------------------- #

def _litterbox(nome: str, b: bytes) -> str:
    r = requests.post("https://litterbox.catbox.moe/resources/internals/api.php", timeout=ATTESA,
                      data={"reqtype": "fileupload", "time": "1h"}, files={"fileToUpload": (nome, b, "image/jpeg")})
    url = (r.text or "").strip()
    if r.status_code != 200 or not url.startswith("https://"):
        raise ValueError(f"{r.status_code} {url[:120]}")
    return url


def _tmpfiles(nome: str, b: bytes) -> str:
    r = requests.post("https://tmpfiles.org/api/v1/upload", timeout=ATTESA, files={"file": (nome, b, "image/jpeg")})
    url = str(((r.json() or {}).get("data") or {}).get("url") or "")
    if r.status_code != 200 or "tmpfiles.org/" not in url:
        raise ValueError(f"{r.status_code} {url[:120]}")
    return url.replace("http://", "https://").replace("tmpfiles.org/", "tmpfiles.org/dl/", 1)


APPOGGI = (("Litterbox", _litterbox), ("tmpfiles.org", _tmpfiles))


def appoggia(immagini: list[bytes], avanzamento=None) -> list[str]:
    """Mette le slide su un sito di passaggio e dà i loro indirizzi, nell'ordine. Tutte sullo stesso sito."""
    ultimo = None
    for nome_sito, carica in APPOGGI:
        urls = []
        try:
            for i, b in enumerate(immagini, 1):
                if avanzamento:
                    avanzamento(0.1 + 0.6 * (i - 1) / len(immagini), f"Carico la slide {i} di {len(immagini)}…")
                urls.append(carica(f"slide-{i:02d}.jpg", b))
            return urls
        except (requests.RequestException, ValueError) as e:
            ultimo = e
            registro().warning("Appoggio delle immagini su %s non riuscito: %r", nome_sito, e)
    raise NonSiPuo("Non riesco a caricare le immagini sul sito di passaggio (serve per darle a Metricool). "
                   "Controlla la connessione e riprova tra poco.") from ultimo


# --------------------------------------------------------------------------- #
# Il post: cosa si manda, e cosa resta scritto in Postilla
# --------------------------------------------------------------------------- #

def impronta(p: dict) -> str:
    """Un riassunto di tutto quello che finisce nelle slide e nella didascalia."""
    campi = {k: p.get(k) for k in CAMPI_IMPRONTA}
    if (p.get("foto") or {}).get("posti"):       # le foto di «Con te presente»: contano solo se ci sono, così le
        campi["foto"] = p["foto"]                # impronte dei post già mandati restano quelle
    if p.get("solo_copertina"):
        campi["solo_copertina"] = True
    return hashlib.sha1(json.dumps(campi, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:16]


def quando_esce(sid: str, p: dict) -> str:
    """Giorno e ora del calendario, come «2026-12-24T13:00»; vuoto se manca uno dei due."""
    if not dv._valido(sid) or not isinstance(p.get("giorno"), int) or not p.get("ora"):
        return ""
    return f"{dv.data_slot(sid, p['giorno']).isoformat()}T{p['ora']}"


def stato_post(p: dict, sid: str) -> dict | None:
    """Come sta questo post rispetto a Metricool, senza chiamare la rete. None = mai mandato."""
    m = p.get("metricool")
    if not isinstance(m, dict) or not m.get("uuid"):
        return None
    if m.get("pubblicato"):
        k = "pubblicato"
    elif m.get("fermato"):
        k = "fermo"
    elif m.get("sparito"):
        k = "sparito"
    elif m.get("errore"):
        k = "errore"
    elif sid == BOZZE or p.get("stato") != "approvato" or not quando_esce(sid, p):
        k = "da_fermare"
    elif quando_esce(sid, p) != m.get("quando"):
        k = "data_diversa"
    elif impronta(p) != m.get("impronta"):
        k = "da_aggiornare"
    else:
        k = "programmato"
    return {"stato": k, "nome": NOMI_STATO[k], "quando": m.get("quando") or "", "link": m.get("link") or "",
            "a_parole": _a_parole(m["quando"]) if m.get("quando") else "",
            "pubblico": m.get("pubblico") or "", "errore": m.get("errore") or "", "inviato": m.get("inviato") or ""}


def _fuso(marca: dict) -> ZoneInfo:
    try:
        return ZoneInfo(marca.get("fuso") or "Europe/Rome")
    except Exception:
        return ZoneInfo("Europe/Rome")


def _istante(quando: str, marca: dict) -> datetime:
    return datetime.fromisoformat(quando).replace(tzinfo=_fuso(marca))


def _info(testo: str, media: list[str], quando: str, marca: dict, bozza: bool = False) -> str:
    return json.dumps({"autoPublish": True, "descendants": [], "draft": bozza, "firstCommentText": "", "hasNotReadNotes": False,
                       "media": media, "mediaAltText": [], "providers": [{"network": "instagram"}],
                       "publicationDate": {"dateTime": quando + ":00", "timezone": marca.get("fuso") or "Europe/Rome"},
                       "shortener": False, "text": testo, "instagramData": {"type": "POST"}}, ensure_ascii=False)


def _trova_dentro(x, chiave: str):
    """Il primo dizionario, dentro una risposta di forma qualsiasi, che ha quella chiave."""
    if isinstance(x, dict):
        if x.get(chiave) not in (None, ""):
            return x
        x = list(x.values())
    if isinstance(x, list):
        for y in x:
            t = _trova_dentro(y, chiave)
            if t:
                return t
    return None


def programmati(dal: date, al: date, marca: dict | None = None) -> list[dict]:
    """I post che Metricool ha in programma (o ha pubblicato) tra due date."""
    marca = marca or _marca()
    z = _fuso(marca)
    dati = chiama("getScheduledPosts", {
        "brandId": marca["id"], "timezone": marca.get("fuso") or "Europe/Rome",
        "fromDate": datetime(dal.year, dal.month, dal.day, tzinfo=z).isoformat(timespec="seconds"),
        "toDate": datetime(al.year, al.month, al.day, 23, 59, 59, tzinfo=z).isoformat(timespec="seconds")})
    voci = dati.get("data") if isinstance(dati, dict) else dati
    return [x for x in voci or [] if isinstance(x, dict)]


def _cerca(quando: str, marca: dict, uuid: str = "", testo: str = "") -> dict | None:
    """Ritrova un post su Metricool: per uuid, oppure per ora di uscita e inizio del testo."""
    g = date.fromisoformat(quando[:10])
    for x in programmati(g - timedelta(days=1), g + timedelta(days=1), marca):
        if uuid and str(x.get("uuid")) == str(uuid):
            return x
        if not uuid and str((x.get("publicationDate") or {}).get("dateTime") or "")[:16] == quando \
                and (x.get("text") or "")[:60] == testo[:60]:
            return x
    return None


def _segna(sid: str, pid: str, cambia) -> dict:
    """Scrive sul post quello che riguarda Metricool. `cambia(p)` modifica il post sul posto."""
    with dv._blocco:
        s = dv.leggi(sid)
        if not s:
            raise NonSiPuo("Post non trovato")
        p = dv._trova(s, pid)
        cambia(p)
        dv._scrivi(s)
        return p


def _post(sid: str, pid: str) -> dict:
    s = dv.leggi(sid) if dv.modificabile(sid) else None
    if not s:
        raise NonSiPuo("Post non trovato")
    return dv._trova(s, pid)


def controlla_prima(sid: str, pid: str, ora: str = "", serve_ora: bool = True) -> dict:
    """Le condizioni per mandare un post: approvato, con giorno e ora, non nel passato. Dà quello che serve alla
    pagina per chiedere conferma. Con `ora` la scrive prima sul post; senza `serve_ora` l'ora può ancora mancare
    (la pagina la chiede nel riquadro di conferma)."""
    marca = _marca()
    p = _post(sid, pid)
    if sid == BOZZE or not dv._valido(sid) or not isinstance(p.get("giorno"), int):
        raise NonSiPuo("Prima metti il post in calendario: Metricool ha bisogno del giorno e dell'ora.")
    if p.get("stato") == "pubblicato":
        raise NonSiPuo("Questo post è già segnato come pubblicato.")
    if p.get("stato") != "approvato":
        raise NonSiPuo("Prima approvalo: a Metricool vanno solo i post approvati.")
    if ora and ora != p.get("ora"):
        import bozze
        if not bozze._ora_valida(ora):
            raise NonSiPuo("Scrivi l'ora così: 13:00")
        bozze.imposta_ora(sid, pid, ora)
        p = _post(sid, pid)
    q = quando_esce(sid, p)
    giorno = dv.data_slot(sid, p["giorno"])
    if not q and serve_ora:
        raise NonSiPuo("Manca l'ora di uscita: sceglila e riprova.")
    adesso = datetime.now(_fuso(marca))
    if (q and _istante(q, marca) < adesso + timedelta(minutes=MARGINE_MINUTI)) or giorno < adesso.date():
        raise NonSiPuo("Il giorno e l'ora scelti sono già passati (o quasi): sposta il post nel calendario e riprova.")
    testo = dv.testo_da_copiare(dv.arricchisci(json.loads(json.dumps(p)), sid))
    if len(testo) > MAX_TESTO:
        raise NonSiPuo(f"La didascalia con fonte e hashtag è di {len(testo)} caratteri: Instagram ne accetta {MAX_TESTO}. Accorciala.")
    return {"quando": q, "giorno": f"{dv.GIORNI[giorno.weekday()]} {giorno.day}/{giorno.month:02d}", "ora": p.get("ora") or "",
            "testo": testo, "instagram": marca.get("instagram") or "", "gia": bool((p.get("metricool") or {}).get("uuid"))}


def manda(sid: str, pid: str, immagini: list[bytes], avanzamento=None) -> dict:
    """Programma il post su Metricool (o aggiorna quello già mandato) con le slide disegnate dal browser."""
    av = avanzamento or (lambda *_: None)
    av(0.03, "Controllo il post…")
    marca = _marca()
    c = controlla_prima(sid, pid)
    if not immagini or len(immagini) > MAX_IMMAGINI:
        raise NonSiPuo(f"Un carosello di Instagram ha da 1 a {MAX_IMMAGINI} immagini: questo ne ha {len(immagini)}.")
    for b in immagini:
        if not b.startswith(b"\xff\xd8\xff") or len(b) > MAX_JPEG:
            raise NonSiPuo("Immagine non valida")
    p = _post(sid, pid)
    prima = impronta(p)
    vecchio = p.get("metricool") if isinstance(p.get("metricool"), dict) else {}
    urls = appoggia(immagini, av)
    info = _info(c["testo"], urls, c["quando"], marca)
    istante = _istante(c["quando"], marca).isoformat(timespec="seconds")
    av(0.75, "Lo programmo su Metricool…")
    risposta = None
    if vecchio.get("uuid") and not vecchio.get("pubblicato"):
        remoto = _cerca(vecchio.get("quando") or c["quando"], marca, uuid=vecchio["uuid"])
        if remoto and not _uscito(remoto):
            risposta = chiama("updateScheduledPost", {"id": str(remoto["id"]), "uuid": str(remoto["uuid"]),
                                                      "blogId": marca["id"], "info": info})
    if risposta is None:
        risposta = chiama("createScheduledPost", {"date": istante, "blogId": marca["id"], "info": info})
    av(0.92, "Controllo che sia in programma…")
    trovato = _trova_dentro(risposta, "uuid") or {}
    remoto = None
    try:
        remoto = _cerca(c["quando"], marca, uuid=str(trovato.get("uuid") or ""), testo=c["testo"])
    except NonSiPuo:
        pass
    remoto = remoto or trovato
    if not remoto.get("uuid"):
        registro().warning("Metricool: post mandato ma non ritrovato. Risposta: %s", str(risposta)[:400])
        raise NonSiPuo("Metricool ha accettato il post ma non lo ritrovo nel suo calendario: controlla su Metricool prima di rimandarlo.")
    link = str((_trova_dentro(risposta, "plannerUrl") or {}).get("plannerUrl") or "")
    scheda = {"uuid": str(remoto["uuid"]), "id": str(remoto.get("id") or ""), "quando": c["quando"], "impronta": prima,
              "inviato": datetime.now().isoformat(timespec="seconds"), "slide": len(immagini), "link": link,
              "media": [u for u in remoto.get("media") or [] if isinstance(u, str)]}
    _segna(sid, pid, lambda q: q.__setitem__("metricool", scheda))
    registro().info("Metricool: post %s/%s programmato per %s (%d slide)", sid, pid, c["quando"], len(immagini))
    return {"messaggio": f"Programmato su Instagram per {_a_parole(c['quando'])}", "quando": c["quando"], "link": link}


def _uscito(remoto: dict) -> bool:
    return any(str(x.get("status") or "").upper() == "PUBLISHED" for x in remoto.get("providers") or [])


def _a_parole(quando: str) -> str:
    d = datetime.fromisoformat(quando)
    return f"{dv.GIORNI[d.weekday()]} {d.day}/{d.month:02d} alle {d:%H:%M}"


def _riscrivi_remoto(sid: str, pid: str, bozza: bool) -> tuple[dict, dict, str]:
    """Riscrive su Metricool il post già mandato, con le immagini che Metricool ha già: cambia solo data o stato."""
    marca = _marca()
    p = _post(sid, pid)
    m = p.get("metricool") or {}
    remoto = _cerca(m.get("quando") or "", marca, uuid=m.get("uuid") or "") if m.get("quando") else None
    if not remoto:
        _segna(sid, pid, lambda q: q["metricool"].__setitem__("sparito", True))
        raise NonSiPuo("Su Metricool questo post non c'è più (forse è stato tolto da lì).")
    if _uscito(remoto):
        _segna_pubblicato(sid, pid, remoto)
        raise NonSiPuo("Metricool lo ha già pubblicato.")
    q = m["quando"] if bozza else quando_esce(sid, p)
    if not q:
        raise NonSiPuo("Manca l'ora di uscita.")
    if not bozza and _istante(q, marca) < datetime.now(_fuso(marca)) + timedelta(minutes=MARGINE_MINUTI):
        raise NonSiPuo("Il nuovo giorno è già passato.")
    media = [u for u in remoto.get("media") or [] if isinstance(u, str)]
    chiama("updateScheduledPost", {"id": str(remoto["id"]), "uuid": str(remoto["uuid"]), "blogId": marca["id"],
                                   "info": _info(remoto.get("text") or "", media, q, marca, bozza=bozza)})
    return p, m, q


def segui_data(sid: str, pid: str) -> dict | None:
    """Dopo uno spostamento nel calendario: sposta anche il post su Metricool. Non fa mai fallire lo spostamento:
    se non riesce, il post resta segnato «Data diversa su Metricool» e la pagina lo dice."""
    try:
        p = _post(sid, pid)
    except NonSiPuo:
        return None
    st = stato_post(p, sid)
    if not st or st["stato"] not in ("data_diversa", "da_aggiornare"):
        return None
    if not quando_esce(sid, p) or quando_esce(sid, p) == (p.get("metricool") or {}).get("quando"):
        return None
    try:
        _, _, q = _riscrivi_remoto(sid, pid, bozza=False)
    except NonSiPuo as e:
        return {"ok": False, "messaggio": f"Spostato in Postilla, ma non su Metricool: {e}"}
    _segna(sid, pid, lambda x: x["metricool"].update({"quando": q}))
    return {"ok": True, "messaggio": f"Spostato anche su Metricool: {_a_parole(q)}"}


def ferma(sid: str, pid: str) -> dict:
    """Ferma il post su Metricool: diventa una bozza e non esce. (Il connettore non sa cancellare.)"""
    p = _post(sid, pid)
    m = p.get("metricool") or {}
    if not m.get("uuid") or m.get("fermato") or m.get("pubblicato"):
        return {"messaggio": "Niente da fermare"}
    try:
        _riscrivi_remoto(sid, pid, bozza=True)
    except NonSiPuo as e:
        if "non c'è più" in str(e):
            return {"messaggio": "Su Metricool non c'era più"}
        raise
    _segna(sid, pid, lambda x: x["metricool"].update({"fermato": True}))
    return {"messaggio": "Fermato: su Metricool ora è una bozza e non esce"}


def dimentica(sid: str, pid: str) -> None:
    """Toglie dal post il ricordo di Metricool, senza toccare niente là (per quando lo si è sistemato a mano)."""
    _segna(sid, pid, lambda x: x.pop("metricool", None))


def serve_fermare(sid: str, pid: str) -> bool:
    try:
        st = stato_post(_post(sid, pid), sid)
    except NonSiPuo:
        return False
    return bool(st) and st["stato"] in ("programmato", "da_aggiornare", "data_diversa", "da_fermare", "errore")


def _segna_pubblicato(sid: str, pid: str, remoto: dict) -> None:
    pubblico = next((str(x.get("publicUrl") or "") for x in remoto.get("providers") or [] if x.get("publicUrl")), "")

    def cambia(p):
        p["metricool"].update({"pubblicato": True, "pubblico": pubblico})
        p["metricool"].pop("errore", None)
        if p.get("stato") == "approvato":
            p["stato"], p["pubblicato_il"] = "pubblicato", dv._ora()
    _segna(sid, pid, cambia)


def controlla(forza: bool = False) -> dict:
    """Chiede a Metricool com'è andata con i post mandati: quelli usciti diventano «Pubblicato» anche in Postilla."""
    global _ultimo_controllo
    if not stato()["collegato"] or (not forza and time.time() - _ultimo_controllo < OGNI_QUANTO_CONTROLLO):
        return {"cambiati": 0}
    aperti = []
    for sid in dv._file_con_post():
        for p in (dv.leggi(sid) or {}).get("post") or []:
            m = p.get("metricool")
            if isinstance(m, dict) and m.get("uuid") and not m.get("pubblicato") and not m.get("fermato") and m.get("quando"):
                aperti.append((sid, p["id"], m))
    _ultimo_controllo = time.time()
    if not aperti:
        return {"cambiati": 0}
    giorni = [date.fromisoformat(m["quando"][:10]) for _, _, m in aperti]
    remoti = {str(x.get("uuid")): x for x in programmati(min(giorni) - timedelta(days=1), max(giorni) + timedelta(days=1))}
    cambiati = 0
    adesso = datetime.now()
    for sid, pid, m in aperti:
        x = remoti.get(m["uuid"])
        if x and _uscito(x):
            _segna_pubblicato(sid, pid, x)
            cambiati += 1
        elif x:
            guasto = next((str(pr.get("detailedStatus") or pr.get("status") or "") for pr in x.get("providers") or []
                           if str(pr.get("status") or "").upper() in ("ERROR", "FAILED")), "")
            if guasto != (m.get("errore") or "") or m.get("sparito"):
                _segna(sid, pid, lambda q, g=guasto: (q["metricool"].update({"errore": g}) if g else q["metricool"].pop("errore", None),
                                                    q["metricool"].pop("sparito", None)))
                cambiati += 1
        elif not m.get("sparito") and datetime.fromisoformat(m["quando"]) > adesso:
            _segna(sid, pid, lambda q: q["metricool"].update({"sparito": True}))
            cambiati += 1
    return {"cambiati": cambiati}


# --------------------------------------------------------------------------- #
# Pagine e API
# --------------------------------------------------------------------------- #

def crea_router(pagina, lavoro, solo_mac):
    import sistema

    r = APIRouter()

    def errore(e: Exception):
        return JSONResponse({"errore": str(e)}, status_code=400)

    async def corpo(request: Request) -> dict:
        return await request.json() if (await request.body()) else {}

    @r.get("/api/metricool/stato")
    def api_stato():
        return stato()

    @r.post("/api/metricool/collega", dependencies=[Depends(solo_mac)])
    def api_collega(request: Request):
        porta = request.url.port or 8510
        try:
            url = inizia_collegamento(f"http://127.0.0.1:{porta}/metricool/ritorno")
        except NonSiPuo as e:
            return errore(e)
        sistema.apri(url)
        return {"ok": True, "url": url}

    @r.get("/metricool/ritorno", response_class=HTMLResponse, dependencies=[Depends(solo_mac)])
    def ritorno(request: Request, code: str = "", state: str = "", error: str = "", error_description: str = ""):
        esito, ok = "", False
        if error:
            esito = "Il permesso non è stato dato." + (f" ({error_description[:200]})" if error_description else "")
        else:
            try:
                st = concludi_collegamento(code, state)
                ok = True
                esito = (f"Collegato al profilo Instagram @{st['instagram']}." if st["collegato"] else
                         "Collegato. Ora scegli il profilo nelle impostazioni della Divulgazione.")
            except NonSiPuo as e:
                esito = str(e)
        return pagina(request, "metricool_ritorno.html", attivo="divulgazione", esito=esito, ok=ok)

    @r.post("/api/metricool/scollega")
    def api_scollega():
        scollega()
        return stato()

    @r.post("/api/metricool/marca")
    async def api_marca(request: Request):
        try:
            return scegli_marca(str((await corpo(request)).get("id") or ""))
        except NonSiPuo as e:
            return errore(e)

    @r.post("/api/metricool/prova")
    def api_prova():
        try:
            return aggiorna_marche()
        except NonSiPuo as e:
            return errore(e)

    @r.post("/api/metricool/controlla")
    async def api_controlla(request: Request):
        try:
            return controlla(bool((await corpo(request)).get("forza")))
        except NonSiPuo as e:
            return {"cambiati": 0, "avviso": str(e)}

    @r.post("/api/metricool/{sid}/{pid}/prima")
    def api_prima(sid: str, pid: str):
        """Prima di mandare: controlla le condizioni e dà il post da disegnare e il riepilogo da confermare."""
        import bozze
        try:
            c = controlla_prima(sid, pid, serve_ora=False)
            # gli stessi dati con cui il banco disegna le slide (nome della rubrica e della serie compresi):
            # dai dati grezzi verrebbe la scritta di riserva al posto di «Glossario ABA · Principi del comportamento»
            p = bozze._per_pagina(json.loads(json.dumps(_post(sid, pid))), sid)
        except NonSiPuo as e:
            return errore(e)
        return {**c, "post": bozze._per_js(p)}

    @r.post("/api/metricool/{sid}/{pid}/manda")
    async def api_manda(sid: str, pid: str, request: Request):
        modulo = await request.form()
        immagini = [await f.read() for f in modulo.getlist("slide") if hasattr(f, "read")]
        try:
            controlla_prima(sid, pid, str(modulo.get("ora") or ""))
        except NonSiPuo as e:
            return errore(e)
        return {"lavoro": lavoro(manda, sid, pid, immagini)}

    @r.post("/api/metricool/{sid}/{pid}/ferma")
    def api_ferma(sid: str, pid: str):
        try:
            return ferma(sid, pid)
        except NonSiPuo as e:
            return errore(e)

    @r.post("/api/metricool/{sid}/{pid}/sposta")
    def api_segui(sid: str, pid: str):
        e = segui_data(sid, pid)
        if e and not e["ok"]:
            return errore(NonSiPuo(e["messaggio"]))
        return e or {"ok": True, "messaggio": "Già allineato"}

    @r.post("/api/metricool/{sid}/{pid}/dimentica")
    def api_dimentica(sid: str, pid: str):
        try:
            dimentica(sid, pid)
        except NonSiPuo as e:
            return errore(e)
        return {"ok": True}

    return r
