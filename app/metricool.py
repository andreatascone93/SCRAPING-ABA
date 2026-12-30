"""Metricool: un post approvato e con una data nel calendario viene programmato su Instagram (22/12/2026).

Come funziona, in breve:

- Postilla parla con Metricool attraverso il suo «connettore» (MCP, https://ai.metricool.com/mcp): è la strada che
  Metricool apre anche al piano gratuito. L'API classica (quella col gettone) richiede il piano Advanced.
- Il collegamento si fa una volta sola dal Mac: «Collega Metricool» apre il browser sulla pagina di Metricool,
  Andrea dà il permesso e Metricool rimanda a Postilla (http://127.0.0.1:<porta>/metricool/ritorno). Il permesso
  resta in `dati/metricool.json` (solo su questo computer) e si rinnova da solo.
- Le slide le disegna il browser (static/carosello.js), come per «Immagini». Metricool però accetta le immagini
  solo da un indirizzo pubblico: Postilla le appoggia per un'ora su un sito di passaggio (Litterbox, e se non
  risponde Catbox, dove però non scadono), Metricool se le copia subito nel suo archivio, e da lì in poi usa le sue copie.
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
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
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
ATTESA_FILE = 300                # secondi per caricare un file sul sito di passaggio (un reel pesa qualche MB)
MAX_VIDEO = 95 * 1024 * 1024     # i siti di passaggio accettano file più grandi; un reel di Postilla pesa pochi MB
MAX_STORIE_INSIEME = 6
MAX_IMMAGINI = 20                # il limite di Instagram per un carosello
MAX_JPEG = 8 * 1024 * 1024
MAX_TESTO = 2200                 # il limite di Instagram per la didascalia
MARGINE_MINUTI = 3               # non si programma un post che dovrebbe uscire tra meno di così
OGNI_QUANTO_CONTROLLO = 600      # secondi tra due controlli dei post pubblicati
# Quello che finisce nelle slide e nella didascalia: se cambia dopo l'invio, il post su Metricool è vecchio.
CAMPI_IMPRONTA = ("gancio", "sottotitolo", "slide", "in_pratica", "didascalia", "hashtag", "colore", "layout", "numero",
                  "rubrica", "serie", "chiusura_scura", "simbolo", "simbolo_pratica", "visivo", "tipo", "articolo", "articoli",
                  "disegno", "fondo_pieno", "etichetta_copertina")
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
            "marche": d.get("marche") or [], "collegato_il": d.get("collegato_il") or "",
            "funnel_da_accendere": _dal_mac["link"]}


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

def _tipo_file(nome: str) -> str:
    return "video/mp4" if nome.endswith(".mp4") else "image/jpeg"


# Litterbox rifiuta (412) chi si presenta con il nome predefinito della libreria: Postilla si presenta col suo.
CHI_SONO = {"User-Agent": "Postilla/1.0"}


def _litterbox(nome: str, b: bytes) -> str:
    r = requests.post("https://litterbox.catbox.moe/resources/internals/api.php", timeout=ATTESA_FILE, headers=CHI_SONO,
                      data={"reqtype": "fileupload", "time": "1h"}, files={"fileToUpload": (nome, b, _tipo_file(nome))})
    url = (r.text or "").strip()
    if r.status_code != 200 or not url.startswith("https://"):
        raise ValueError(f"{r.status_code} {url[:120]}")
    return url


def _catbox(nome: str, b: bytes) -> str:
    """La riserva: stesso gestore di Litterbox, ma i file non scadono (restano a un indirizzo che non si indovina)."""
    r = requests.post("https://catbox.moe/user/api.php", timeout=ATTESA_FILE, headers=CHI_SONO,
                      data={"reqtype": "fileupload"}, files={"fileToUpload": (nome, b, _tipo_file(nome))})
    url = (r.text or "").strip()
    if r.status_code != 200 or not url.startswith("https://files.catbox.moe/"):
        raise ValueError(f"{r.status_code} {url[:120]}")
    return url


# nome, come si carica un file, come si ricava (alla fine) l'indirizzo diretto da dare a Metricool, se serve.
# tmpfiles.org non c'è più: i suoi indirizzi rimandano sempre a una pagina, e Metricool i rimandi li rifiuta.
APPOGGI = (("Litterbox", _litterbox, None), ("Catbox", _catbox, None))


RIPROVE = 3                      # tentativi per un caricamento, e per un invio che Metricool chiede di ripetere
PAUSA_RIPROVA = 4                # secondi tra un tentativo e l'altro
PAUSA_FUNNEL = 8                 # secondi di margine dopo che il nome pubblico del Mac è comparso


def _controlla_arrivato(url: str, peso: int) -> None:
    """Il sito di passaggio ha davvero il file intero? Il 30/12 Catbox accettava i caricamenti e teneva file vuoti:
    Metricool li scaricava a zero byte e rispondeva «internal error». Meglio accorgersene qui e riprovare."""
    r = requests.head(url, timeout=ATTESA, headers=CHI_SONO, allow_redirects=False)
    lungo = r.headers.get("Content-Length")
    if r.status_code != 200 or lungo is None or int(lungo) != peso:
        raise ValueError(f"file non arrivato intero: {r.status_code}, {lungo} byte su {peso}")


def _con_riprove(carica, nome: str, b: bytes, volte: int = RIPROVE) -> str:
    """Un caricamento sul sito di passaggio, ripetuto se va storto: capita che rispondano a vuoto e subito dopo no."""
    for giro in range(volte):
        try:
            url = carica(nome, b)
            _controlla_arrivato(url, len(b))
            return url
        except (requests.RequestException, ValueError):
            if giro == volte - 1:
                raise
            time.sleep(PAUSA_RIPROVA)


def _da_ripetere(e: Exception) -> bool:
    """Metricool a volte inciampa mentre copia un file e lo dice: «retry the request in a few seconds»."""
    t = str(e).lower()
    return "internal error" in t and "retry" in t


def programma(strumento: str, argomenti: dict):
    """createScheduledPost o updateScheduledPost, ripetuto quando è Metricool stesso a chiedere di riprovare."""
    for giro in range(RIPROVE):
        try:
            return chiama(strumento, argomenti)
        except NonSiPuo as e:
            if giro == RIPROVE - 1 or not _da_ripetere(e):
                raise
            time.sleep(PAUSA_RIPROVA)


def appoggia(immagini: list[bytes], avanzamento=None, nomi: list[str] | None = None, cosa: str = "la slide") -> list[str]:
    """Mette i file su un sito di passaggio e dà i loro indirizzi, nell'ordine. Tutti sullo stesso sito."""
    ultimo = None
    for nome_sito, carica, diretto in APPOGGI:
        urls = []
        try:
            for i, b in enumerate(immagini, 1):
                if avanzamento:
                    avanzamento(0.1 + 0.6 * (i - 1) / len(immagini),
                                f"Carico {cosa} {i} di {len(immagini)}…" if len(immagini) > 1 else f"Carico {cosa}…")
                # si insiste solo sull'ultimo sito: sul primo, se è giù, si perde tempo e basta
                urls.append(_con_riprove(carica, nomi[i - 1] if nomi else f"slide-{i:02d}.jpg", b,
                                         RIPROVE if carica is APPOGGI[-1][1] else 1))
            return [diretto(u) for u in urls] if diretto else urls
        except (requests.RequestException, ValueError) as e:
            ultimo = e
            registro().warning("Appoggio dei file su %s non riuscito: %r", nome_sito, e)
    raise NonSiPuo("Non riesco a caricare i file sul sito di passaggio (serve per darli a Metricool). "
                   "Controlla la connessione e riprova tra poco.") from ultimo


# --------------------------------------------------------------------------- #
# Il passaggio dal Mac: i file li serve Postilla stessa, per il tempo dell'invio, a un indirizzo pubblico di
# Tailscale (Funnel). Niente siti di mezzo: il 30/12/2026 quelli gratuiti erano tutti rotti, uno dopo l'altro.
# --------------------------------------------------------------------------- #

PORTA_FUNNEL = 8443              # Funnel ascolta solo su 443, 8443 e 10000; la 443 è dell'accesso dall'iPad
_dal_mac: dict = {"file": {}, "server": None, "porta": 0, "link": ""}
_blocco_mac = threading.Lock()


class _Sportello(BaseHTTPRequestHandler):
    """Dà soltanto i file in partenza per Metricool, a chi conosce il loro indirizzo. Tutto il resto: 404."""
    protocol_version = "HTTP/1.1"

    def _trova(self):
        return _dal_mac["file"].get(self.path.split("?", 1)[0])

    def _rispondi(self, corpo: bool):
        b = self._trova()
        if b is None:
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", _tipo_file(self.path))
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if corpo:
            self.wfile.write(b)

    def do_GET(self):
        self._rispondi(True)

    def do_HEAD(self):
        self._rispondi(False)

    def log_message(self, *a):          # niente righe nel registro per ogni richiesta
        pass


def _sportello() -> int:
    """Avvia (una volta) il piccolo server dei file in partenza, solo su questo computer, e dà la sua porta."""
    if _dal_mac["server"] is None:
        server = ThreadingHTTPServer(("127.0.0.1", 0), _Sportello)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True, name="metricool-sportello").start()
        _dal_mac["server"], _dal_mac["porta"] = server, server.server_address[1]
    return _dal_mac["porta"]


def _apri_funnel(porta: int) -> str:
    """Chiede a Tailscale di rendere pubblico lo sportello; dà l'indirizzo di base, o "" se da qui non si può."""
    import re

    import accesso
    st = accesso.stato_tailscale()
    if not st["installato"] or not st["collegato"] or not st["indirizzo"]:
        return ""
    codice, testo = accesso._tailscale("funnel", "--bg", f"--https={PORTA_FUNNEL}", f"http://127.0.0.1:{porta}", attesa=25)
    link = re.search(r"https://login\.tailscale\.com/\S+", testo)
    if link:                                     # Funnel va acceso una volta dal proprio account Tailscale
        _dal_mac["link"] = link.group(0).rstrip(".,;)")
        registro().warning("Metricool: Funnel di Tailscale va acceso una volta: %s", _dal_mac["link"])
        return ""
    if codice != 0:
        registro().warning("Metricool: Tailscale non apre il passaggio dal Mac: %s", testo.strip()[:300] or codice)
        return ""
    _dal_mac["link"] = ""
    if not _attendi_nome(st["indirizzo"]):
        registro().warning("Metricool: il nome pubblico del Mac non è comparso in %d secondi", ATTESA_NOME)
        _chiudi_funnel()
        return ""
    return f"https://{st['indirizzo']}:{PORTA_FUNNEL}"


ATTESA_NOME = 150                # secondi: provato sul Mac il 30/12, il nome pubblico compare 30-60 secondi dopo l'apertura
DNS_PUBBLICI = ("https://dns.google/resolve", "https://cloudflare-dns.com/dns-query")


def _nome_visibile(nome: str, dns: str) -> bool:
    try:
        r = requests.get(dns, params={"name": nome, "type": "A"}, headers={"Accept": "application/dns-json", **CHI_SONO}, timeout=8)
        return r.status_code == 200 and any(x.get("type") == 1 for x in (r.json() or {}).get("Answer") or [])
    except (requests.RequestException, ValueError):
        return False


def _attendi_nome(nome: str) -> bool:
    """Aperto Funnel, il nome del Mac ci mette un po' a comparire su internet: finché non c'è, Metricool non lo
    troverebbe. Aspetta che lo vedano tutti e due i grandi elenchi pubblici (Google e Cloudflare)."""
    fine = time.time() + ATTESA_NOME
    while time.time() < fine:
        if all(_nome_visibile(nome, d) for d in DNS_PUBBLICI):
            time.sleep(PAUSA_FUNNEL)
            return True
        time.sleep(5)
    return False


def _chiudi_funnel() -> None:
    import accesso
    accesso._tailscale("funnel", f"--https={PORTA_FUNNEL}", "off", attesa=20)


def _colpa_dei_file(e: Exception) -> bool:
    """Il rifiuto di Metricool riguarda i file (non li ha potuti prendere), non il post?"""
    return "media" in str(e).lower()


def con_i_file(file: list[bytes], avanzamento, nomi: list[str] | None, cosa: str, invia):
    """Fa arrivare i file a Metricool e chiama `invia(indirizzi)`, che programma il post. Prima strada: dal Mac.
    Se da qui non si può, o Metricool non riesce a prenderli da lì, si passa dai siti di passaggio."""
    nomi = nomi or [f"slide-{i:02d}.jpg" for i in range(1, len(file) + 1)]
    with _blocco_mac:
        base = ""
        try:
            if avanzamento:
                avanzamento(0.1, "Apro il passaggio dal Mac (può volerci un minuto)…")
            base = _apri_funnel(_sportello())
        except Exception as e:                   # qualunque guaio qui non deve fermare l'invio: ci sono i siti
            registro().warning("Metricool: passaggio dal Mac non riuscito: %r", e)
        if base:
            gettone = secrets.token_urlsafe(24)
            try:
                for n, b in zip(nomi, file):
                    _dal_mac["file"][f"/{gettone}/{n}"] = b
                try:
                    return invia([f"{base}/{gettone}/{n}" for n in nomi])
                except NonSiPuo as e:
                    if not _colpa_dei_file(e):
                        raise
                    registro().warning("Metricool non ha preso i file dal Mac, passo dai siti: %s", str(e)[:300])
            finally:
                for n in nomi:
                    _dal_mac["file"].pop(f"/{gettone}/{n}", None)
                try:
                    _chiudi_funnel()
                except Exception as e:
                    registro().warning("Metricool: il passaggio dal Mac non si è chiuso: %r", e)
    return invia(appoggia(file, avanzamento, nomi, cosa))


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
    if "pillola_salva" in p:                     # la pillola «Salvala per ripassare» (27/12): conta solo se scelta
        campi["pillola_salva"] = p["pillola_salva"]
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


def _info(testo: str, media: list[str], quando: str, marca: dict, bozza: bool = False, tipo: str = "POST",
          copertina: str = "", da_solo: bool = True) -> str:
    d = {"autoPublish": da_solo, "descendants": [], "draft": bozza, "firstCommentText": "", "hasNotReadNotes": False,
         "media": media, "mediaAltText": [], "providers": [{"network": "instagram"}],
         "publicationDate": {"dateTime": quando + ":00", "timezone": marca.get("fuso") or "Europe/Rome"},
         "shortener": False, "text": testo, "instagramData": {"type": tipo}}
    if tipo == "REEL":
        d["instagramData"]["showReelOnFeed"] = True
        if copertina:
            d["videoThumbnailUrl"] = copertina
    return json.dumps(d, ensure_ascii=False)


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
    istante = _istante(c["quando"], marca).isoformat(timespec="seconds")

    def invia(urls):
        info = _info(c["testo"], urls, c["quando"], marca)
        av(0.75, "Lo programmo su Metricool…")
        if vecchio.get("uuid") and not vecchio.get("pubblicato"):
            remoto = _cerca(vecchio.get("quando") or c["quando"], marca, uuid=vecchio["uuid"])
            if remoto and not _uscito(remoto):
                return programma("updateScheduledPost", {"id": str(remoto["id"]), "uuid": str(remoto["uuid"]),
                                                         "blogId": marca["id"], "info": info})
        return programma("createScheduledPost", {"date": istante, "blogId": marca["id"], "info": info})

    risposta = con_i_file(immagini, av, None, "la slide", invia)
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
    programma("updateScheduledPost", {"id": str(remoto["id"]), "uuid": str(remoto["uuid"]), "blogId": marca["id"],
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


def _post_da_fermare(sid: str, pid: str) -> bool:
    try:
        st = stato_post(_post(sid, pid), sid)
    except NonSiPuo:
        return False
    return bool(st) and st["stato"] in ("programmato", "da_aggiornare", "data_diversa", "da_fermare", "errore")


def serve_fermare(sid: str, pid: str) -> bool:
    """C'è qualcosa di questo post (carosello, reel, storie) ancora in programma su Metricool?"""
    return _post_da_fermare(sid, pid) or bool(_altri_da_fermare(sid, pid))


def _segna_pubblicato(sid: str, pid: str, remoto: dict, cosa: str = "post") -> None:
    pubblico = next((str(x.get("publicUrl") or "") for x in remoto.get("providers") or [] if x.get("publicUrl")), "")

    def cambia(p):
        sc = _scheda(p, cosa)
        sc.update({"pubblicato": True, "pubblico": pubblico})
        sc.pop("errore", None)
        if cosa == "post" and p.get("stato") == "approvato":
            p["stato"], p["pubblicato_il"] = "pubblicato", dv._ora()
    _segna(sid, pid, cambia)


def controlla(forza: bool = False) -> dict:
    """Chiede a Metricool com'è andata con i post, i reel e le storie mandati: quelli usciti diventano «Pubblicato»
    anche in Postilla."""
    global _ultimo_controllo
    if not stato()["collegato"] or (not forza and time.time() - _ultimo_controllo < OGNI_QUANTO_CONTROLLO):
        return {"cambiati": 0}
    aperti = []
    for sid in dv._file_con_post():
        for p in (dv.leggi(sid) or {}).get("post") or []:
            for cosa, m in [("post", p.get("metricool"))] + list((p.get(ALTRI) or {}).items()):
                if isinstance(m, dict) and m.get("uuid") and not m.get("pubblicato") and not m.get("fermato") and m.get("quando"):
                    aperti.append((sid, p["id"], cosa, m))
    _ultimo_controllo = time.time()
    if not aperti:
        return {"cambiati": 0}
    giorni = [date.fromisoformat(m["quando"][:10]) for *_, m in aperti]
    remoti = {str(x.get("uuid")): x for x in programmati(min(giorni) - timedelta(days=1), max(giorni) + timedelta(days=1))}
    cambiati = 0
    adesso = datetime.now()
    for sid, pid, cosa, m in aperti:
        x = remoti.get(m["uuid"])
        if x and _uscito(x):
            _segna_pubblicato(sid, pid, x, cosa)
            cambiati += 1
        elif x:
            guasto = next((str(pr.get("detailedStatus") or pr.get("status") or "") for pr in x.get("providers") or []
                           if str(pr.get("status") or "").upper() in ("ERROR", "FAILED")), "")
            if guasto != (m.get("errore") or "") or m.get("sparito"):
                def cambia(q, g=guasto, c=cosa):
                    sc = _scheda(q, c)
                    sc.pop("sparito", None)
                    if g:
                        sc["errore"] = g
                    else:
                        sc.pop("errore", None)
                _segna(sid, pid, cambia)
                cambiati += 1
        elif not m.get("sparito") and datetime.fromisoformat(m["quando"]) > adesso:
            _segna(sid, pid, lambda q, c=cosa: _scheda(q, c).update({"sparito": True}))
            cambiati += 1
    return {"cambiati": cambiati}


# --------------------------------------------------------------------------- #
# Reel e storie ricavati dal post (ricava.py): hanno una data loro, scelta al momento dell'invio
# --------------------------------------------------------------------------- #

ALTRI = "metricool_altri"        # sul post: {"reel": scheda, "storia:<id>": scheda}
NOMI_ALTRI = {"programmato": "Su Metricool", "fermo": "Fermo su Metricool", "pubblicato": "Pubblicato da Metricool",
              "errore": "Metricool non l'ha pubblicato", "sparito": "Non più su Metricool", "superato": "Cambiato dopo l'invio"}


def _scheda(p: dict, cosa: str) -> dict:
    """La scheda di un invio sul post: quella del carosello («post») o di un reel o una storia."""
    return p["metricool"] if cosa == "post" else p[ALTRI][cosa]


def stato_altro(m: dict | None, superato: bool = False) -> dict | None:
    if not isinstance(m, dict) or not m.get("uuid"):
        return None
    k = ("pubblicato" if m.get("pubblicato") else "fermo" if m.get("fermato") else "sparito" if m.get("sparito") else
         "errore" if m.get("errore") else "superato" if superato else "programmato")
    return {"stato": k, "nome": NOMI_ALTRI[k], "quando": m.get("quando") or "", "link": m.get("link") or "",
            "a_parole": _a_parole(m["quando"]) if m.get("quando") else "", "pubblico": m.get("pubblico") or "",
            "errore": m.get("errore") or "", "da_solo": m.get("da_solo", True)}


def stato_altri(sid: str, pid: str) -> dict:
    """Per la pagina «Reel e storie»: cosa si può mandare e cosa è già stato mandato."""
    import ricava
    p = _post(sid, pid)
    st = stato()
    altri = p.get(ALTRI) or {}
    video = ricava.file_video(p)
    copione = (p.get("reel_video") or {}).get("copione") if video else None
    m = altri.get("reel")
    giorno = ""
    if dv._valido(sid) and isinstance(p.get("giorno"), int):
        giorno = dv.data_slot(sid, p["giorno"]).isoformat()
    return {"collegato": st["collegato"], "instagram": st["instagram"], "approvato": p.get("stato") in ("approvato", "pubblicato"),
            "giorno_post": giorno, "ora_post": p.get("ora") or "", "titolo": p.get("gancio") or "",
            "reel": {"video": bool(video), "durata": (p.get("reel_video") or {}).get("durata") if video else None,
                     "vecchio": bool(video) and copione != ricava.impronta(p.get("reel")),
                     "stato": stato_altro(m, bool(m) and bool(video) and (m.get("copione") != copione or _reel_cambiato(m, p, sid)))},
            "storie": {x["id"]: stato_altro(altri.get(f"storia:{x['id']}"), bool(altri.get(f"storia:{x['id']}")) and
                                            altri[f"storia:{x['id']}"].get("impronta") != _impronta_di(x))
                       for x in p.get("storie") or []}}


def _impronte_reel(p: dict, sid: str) -> dict:
    """Didascalia e copertina del reel come sono adesso: se cambiano dopo l'invio, su Metricool c'è quello di prima."""
    import ricava
    testo = dv.testo_da_copiare(dv.arricchisci(json.loads(json.dumps(p)), sid), reel=True)
    cop = ricava.file_copertina(p)
    try:
        cop_h = hashlib.sha1(cop.read_bytes()).hexdigest()[:16] if cop else ""
    except OSError:
        cop_h = ""
    return {"testo": hashlib.sha1(testo.encode("utf-8")).hexdigest()[:16], "copertina": cop_h}


def _reel_cambiato(m: dict, p: dict, sid: str) -> bool:
    """Un invio di prima di questo controllo non ha le impronte: per quello vale solo il copione."""
    if "testo" not in m:
        return False
    ora = _impronte_reel(p, sid)
    return ora["testo"] != m.get("testo") or ora["copertina"] != m.get("copertina")


def _impronta_di(x) -> str:
    return hashlib.sha1(json.dumps(x, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:16]


def _prima_altri(sid: str, pid: str, giorno: str, ora: str) -> tuple[dict, dict, str]:
    """Le condizioni comuni a reel e storie: collegato, post approvato, giorno e ora nel futuro."""
    import bozze
    marca = _marca()
    p = _post(sid, pid)
    if p.get("stato") not in ("approvato", "pubblicato"):
        raise NonSiPuo("Prima approva il post da cui viene: a Metricool va solo quello che hai approvato.")
    try:
        g = date.fromisoformat(str(giorno)[:10])
    except ValueError:
        raise NonSiPuo("Scegli il giorno.")
    o = bozze._ora_valida(ora)
    if not o:
        raise NonSiPuo("Scegli l'ora di uscita.")
    q = f"{g.isoformat()}T{o}"
    if _istante(q, marca) < datetime.now(_fuso(marca)) + timedelta(minutes=MARGINE_MINUTI):
        raise NonSiPuo("Il giorno e l'ora scelti sono già passati (o quasi).")
    return marca, p, q


def _crea_o_aggiorna(vecchio: dict | None, quando: str, marca: dict, info: str, testo: str) -> tuple[dict, str]:
    """Programma su Metricool, riscrivendo l'invio di prima se là c'è ancora. Dà il post remoto e il suo indirizzo."""
    risposta = None
    if vecchio and vecchio.get("uuid") and not vecchio.get("pubblicato") and vecchio.get("quando"):
        remoto = _cerca(vecchio["quando"], marca, uuid=vecchio["uuid"])
        if remoto and not _uscito(remoto):
            risposta = programma("updateScheduledPost", {"id": str(remoto["id"]), "uuid": str(remoto["uuid"]),
                                                      "blogId": marca["id"], "info": info})
    if risposta is None:
        risposta = programma("createScheduledPost", {"date": _istante(quando, marca).isoformat(timespec="seconds"),
                                                  "blogId": marca["id"], "info": info})
    trovato = _trova_dentro(risposta, "uuid") or {}
    if not trovato.get("uuid"):                 # la risposta non dice quale post è: lo ritrovo per ora e testo
        try:
            trovato = _cerca(quando, marca, testo=testo) or {}
        except NonSiPuo:
            trovato = {}
    if not trovato.get("uuid"):
        registro().warning("Metricool: invio accettato ma non ritrovato. Risposta: %s", str(risposta)[:400])
        raise NonSiPuo("Metricool ha accettato l'invio ma non lo ritrovo nel suo calendario: controlla su Metricool prima di rimandarlo.")
    return trovato, str((_trova_dentro(risposta, "plannerUrl") or {}).get("plannerUrl") or "")


def manda_reel(sid: str, pid: str, giorno: str, ora: str, avanzamento=None) -> dict:
    """Programma su Metricool il reel esportato (il video sta nella cartella Divulgazione del post)."""
    import ricava
    av = avanzamento or (lambda *_: None)
    av(0.03, "Controllo il reel…")
    marca, p, q = _prima_altri(sid, pid, giorno, ora)
    video = ricava.file_video(p)
    if not video:
        raise NonSiPuo("Prima esporta il video del reel («Esporta il video»).")
    if video.stat().st_size > MAX_VIDEO:
        raise NonSiPuo("Il video pesa più di 95 MB: è troppo per mandarlo da qui.")
    testo = dv.testo_da_copiare(dv.arricchisci(json.loads(json.dumps(p)), sid), reel=True)
    if len(testo) > MAX_TESTO:
        raise NonSiPuo(f"La didascalia con fonte e hashtag è di {len(testo)} caratteri: Instagram ne accetta {MAX_TESTO}. Accorciala.")
    file, nomi = [video.read_bytes()], ["reel.mp4"]
    copertina = video.parent / "reel-copertina.jpg"
    if copertina.is_file() and copertina.read_bytes()[:3] == b"\xff\xd8\xff":
        file.append(copertina.read_bytes())
        nomi.append("reel-copertina.jpg")
    def invia(urls):
        av(0.75, "Lo programmo su Metricool…")
        info = _info(testo, urls[:1], q, marca, tipo="REEL", copertina=urls[1] if len(urls) > 1 else "")
        return _crea_o_aggiorna((_post(sid, pid).get(ALTRI) or {}).get("reel"), q, marca, info, testo)

    remoto, link = con_i_file(file, av, nomi, "il video" if len(file) == 1 else "video e copertina,", invia)
    scheda = {"uuid": str(remoto["uuid"]), "id": str(remoto.get("id") or ""), "quando": q, "tipo": "REEL", "link": link,
              "copione": (p.get("reel_video") or {}).get("copione"), "inviato": datetime.now().isoformat(timespec="seconds"),
              **_impronte_reel(p, sid)}
    _segna(sid, pid, lambda x: x.setdefault(ALTRI, {}).__setitem__("reel", scheda))
    registro().info("Metricool: reel di %s/%s programmato per %s", sid, pid, q)
    return {"messaggio": f"Reel programmato su Instagram per {_a_parole(q)}", "quando": q, "link": link}


def manda_storie(sid: str, pid: str, immagini: list[bytes], ids: list[str], giorno: str, ora: str, da_solo: bool = True,
                 avanzamento=None) -> dict:
    """Programma su Metricool le storie scelte: una storia di Instagram per immagine, a un minuto l'una dall'altra.
    Con `da_solo` falso Metricool manda la notifica sul telefono e la storia si pubblica a mano."""
    av = avanzamento or (lambda *_: None)
    av(0.03, "Controllo le storie…")
    marca, p, q = _prima_altri(sid, pid, giorno, ora)
    storie = {x["id"]: x for x in p.get("storie") or []}
    if not immagini or len(immagini) != len(ids) or len(ids) > MAX_STORIE_INSIEME or len(set(ids)) != len(ids):
        raise NonSiPuo(f"Scegli da 1 a {MAX_STORIE_INSIEME} storie.")
    if any(i not in storie for i in ids):
        raise NonSiPuo("Una delle storie scelte non c'è più: ricarica la pagina.")
    for b in immagini:
        if not b.startswith(b"\xff\xd8\xff") or len(b) > MAX_JPEG:
            raise NonSiPuo("Immagine non valida")

    def invia(urls):
        base = datetime.fromisoformat(q)
        fatte = 0
        for n, (sid_storia, url) in enumerate(zip(ids, urls)):
            av(0.72 + 0.25 * n / len(ids), f"Programmo la storia {n + 1} di {len(ids)}…")
            qn = (base + timedelta(minutes=n)).isoformat(timespec="minutes")
            chiave = f"storia:{sid_storia}"
            try:
                remoto, link = _crea_o_aggiorna((_post(sid, pid).get(ALTRI) or {}).get(chiave), qn, marca,
                                                _info("", [url], qn, marca, tipo="STORY", da_solo=da_solo), "")
            except NonSiPuo as e:
                if fatte:
                    raise NonSiPuo(f"Programmate {fatte} storie su {len(ids)}, poi Metricool si è fermato. {e}")
                raise
            scheda = {"uuid": str(remoto["uuid"]), "id": str(remoto.get("id") or ""), "quando": qn, "tipo": "STORY", "link": link,
                      "da_solo": da_solo, "impronta": _impronta_di(storie[sid_storia]), "inviato": datetime.now().isoformat(timespec="seconds")}
            _segna(sid, pid, lambda x, c=chiave, sc=scheda: x.setdefault(ALTRI, {}).__setitem__(c, sc))
            fatte += 1
        return fatte

    fatte = con_i_file(immagini, av, [f"storia-{i:02d}.jpg" for i in range(1, len(ids) + 1)], "la storia", invia)
    registro().info("Metricool: %d storie di %s/%s programmate dalle %s", fatte, sid, pid, q)
    come = "" if da_solo else " Metricool ti manda la notifica sul telefono per pubblicarle."
    return {"messaggio": (f"{fatte} storie programmate" if fatte > 1 else "Storia programmata") + f" per {_a_parole(q)}.{come}",
            "quando": q}


def ferma_altro(sid: str, pid: str, cosa: str) -> dict:
    """Ferma su Metricool un reel o una storia già mandati: là diventano una bozza e non escono."""
    marca = _marca()
    m = (_post(sid, pid).get(ALTRI) or {}).get(cosa)
    if not m or not m.get("uuid") or m.get("fermato") or m.get("pubblicato"):
        return {"messaggio": "Niente da fermare"}
    remoto = _cerca(m["quando"], marca, uuid=m["uuid"])
    if not remoto:
        _segna(sid, pid, lambda x: _scheda(x, cosa).update({"sparito": True}))
        return {"messaggio": "Su Metricool non c'era più"}
    if _uscito(remoto):
        _segna_pubblicato(sid, pid, remoto, cosa)
        raise NonSiPuo("Metricool lo ha già pubblicato.")
    media = [u for u in remoto.get("media") or [] if isinstance(u, str)]
    programma("updateScheduledPost", {"id": str(remoto["id"]), "uuid": str(remoto["uuid"]), "blogId": marca["id"],
                                   "info": _info(remoto.get("text") or "", media, m["quando"], marca, bozza=True,
                                                 tipo=m.get("tipo") or "POST", copertina=str(remoto.get("videoThumbnailUrl") or ""),
                                                 da_solo=m.get("da_solo", True))})
    _segna(sid, pid, lambda x: _scheda(x, cosa).update({"fermato": True}))
    return {"messaggio": "Fermato: su Metricool ora è una bozza e non esce"}


def dimentica_altro(sid: str, pid: str, cosa: str) -> None:
    _segna(sid, pid, lambda x: (x.get(ALTRI) or {}).pop(cosa, None))


def _altri_da_fermare(sid: str, pid: str) -> list[str]:
    try:
        altri = _post(sid, pid).get(ALTRI) or {}
    except NonSiPuo:
        return []
    return [c for c, m in altri.items() if isinstance(m, dict) and m.get("uuid") and not m.get("fermato")
            and not m.get("pubblicato") and not m.get("sparito")]


def ferma_tutto(sid: str, pid: str) -> None:
    """Prima che un post lasci il calendario o vada nel cestino: ferma il carosello, il reel e le storie mandati."""
    if _post_da_fermare(sid, pid):
        ferma(sid, pid)
    for cosa in _altri_da_fermare(sid, pid):
        ferma_altro(sid, pid, cosa)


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

    @r.get("/api/metricool/{sid}/{pid}/altri")
    def api_altri(sid: str, pid: str):
        try:
            return stato_altri(sid, pid)
        except NonSiPuo as e:
            return errore(e)

    @r.post("/api/metricool/{sid}/{pid}/reel/manda")
    async def api_manda_reel(sid: str, pid: str, request: Request):
        d = await corpo(request)
        try:
            _prima_altri(sid, pid, str(d.get("giorno") or ""), str(d.get("ora") or ""))
        except NonSiPuo as e:
            return errore(e)
        return {"lavoro": lavoro(manda_reel, sid, pid, str(d["giorno"]), str(d["ora"]))}

    @r.post("/api/metricool/{sid}/{pid}/storie/manda")
    async def api_manda_storie(sid: str, pid: str, request: Request):
        modulo = await request.form()
        immagini = [await f.read() for f in modulo.getlist("storia") if hasattr(f, "read")]
        ids = [str(x) for x in modulo.getlist("id")]
        giorno, ora = str(modulo.get("giorno") or ""), str(modulo.get("ora") or "")
        try:
            _prima_altri(sid, pid, giorno, ora)
        except NonSiPuo as e:
            return errore(e)
        return {"lavoro": lavoro(manda_storie, sid, pid, immagini, ids, giorno, ora, str(modulo.get("da_solo") or "1") != "0")}

    @r.post("/api/metricool/{sid}/{pid}/altro/ferma")
    async def api_ferma_altro(sid: str, pid: str, request: Request):
        try:
            return ferma_altro(sid, pid, str((await corpo(request)).get("cosa") or ""))
        except NonSiPuo as e:
            return errore(e)

    @r.post("/api/metricool/{sid}/{pid}/altro/dimentica")
    async def api_dimentica_altro(sid: str, pid: str, request: Request):
        try:
            dimentica_altro(sid, pid, str((await corpo(request)).get("cosa") or ""))
        except NonSiPuo as e:
            return errore(e)
        return {"ok": True}

    @r.post("/api/metricool/{sid}/{pid}/dimentica")
    def api_dimentica(sid: str, pid: str):
        try:
            dimentica(sid, pid)
        except NonSiPuo as e:
            return errore(e)
        return {"ok": True}

    return r
