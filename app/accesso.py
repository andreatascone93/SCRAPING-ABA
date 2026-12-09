"""Accesso da fuori casa: l'app resta sul Mac, Cloudflare fa da portineria.

Come funziona
- Il programma `cloudflared` sul Mac apre un collegamento *in uscita* verso Cloudflare (Cloudflare Tunnel): sul
  router non si apre nessuna porta. Cloudflare inoltra le richieste alla porta 8511 di questo Mac.
- Prima di inoltrare, Cloudflare Access chiede il login (codice via email o Google) e attacca a ogni richiesta
  un gettone firmato, nell'intestazione `Cf-Access-Jwt-Assertion`.
- Qui il gettone viene ricontrollato da capo: firma, destinatario (codice AUD), emittente, scadenza ed email.
  Così, anche se su Cloudflare la protezione venisse tolta per sbaglio, da fuori non entra nessuno.

Chi usa la finestra dell'app o il browser del Mac (porta 8510) non deve fare nessun login.

I file non lasciano mai il Mac: Cloudflare fa solo passare le pagine verso chi ha fatto il login.
"""

from __future__ import annotations

import os
import re
import subprocess
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

import requests

import impostazioni

PORTA_FUORI = 8511          # la porta a cui punta il tunnel: qui entra solo chi ha il gettone di Cloudflare
FILE_TOKEN = Path(__file__).resolve().parent.parent / "dati" / "tunnel-token"

# Nomi con cui il Mac chiama sé stesso ("testserver" è quello usato dalle prove automatiche)
OSPITI_LOCALI = {"127.0.0.1", "localhost", "::1", "testserver"}
# Intestazioni che Cloudflare aggiunge sempre e che chi naviga non può togliere
INTESTAZIONI_CLOUDFLARE = ("cf-ray", "cf-connecting-ip", "cf-access-jwt-assertion", "cf-visitor", "cdn-loop",
                           "x-forwarded-for")
METODI_SICURI = ("GET", "HEAD", "OPTIONS")

SOLO_MAC = "Questa azione si fa solo dal Mac, perché apre una finestra o un programma lì."


class AccessoNegato(Exception):
    """Il motivo, in italiano, per cui una richiesta da fuori non può entrare."""


# --------------------------------------------------------------------------- #
# Impostazioni
# --------------------------------------------------------------------------- #

def dominio_squadra(valore: str) -> str:
    """'miasquadra' oppure 'https://miasquadra.cloudflareaccess.com/' → 'miasquadra.cloudflareaccess.com'."""
    v = (valore or "").strip().lower()
    v = re.sub(r"^https?://", "", v).split("/")[0]
    v = v.removesuffix(".cloudflareaccess.com")
    if not re.fullmatch(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?", v):
        return ""
    return f"{v}.cloudflareaccess.com"


def pulisci_indirizzo(valore: str) -> str:
    """'https://Libreria.Esempio.it/qualcosa' → 'libreria.esempio.it' (vuoto se non è un indirizzo valido)."""
    v = re.sub(r"^https?://", "", (valore or "").strip().lower()).split("/")[0]
    if not re.fullmatch(r"([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,}", v):
        return ""
    return v


def pulisci_email(valore) -> list[str]:
    if isinstance(valore, str):
        valore = re.split(r"[\s,;]+", valore)
    viste = []
    for e in valore or []:
        e = str(e).strip().lower()
        if re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", e) and e not in viste:
            viste.append(e)
    return viste


def configurazione(imp: dict | None = None) -> dict:
    imp = imp if imp is not None else impostazioni.leggi()
    return {"attivo": bool(imp.get("fuori_attivo")),
            "indirizzo": pulisci_indirizzo(imp.get("fuori_indirizzo", "")),
            "squadra": dominio_squadra(imp.get("fuori_squadra", "")),
            "aud": str(imp.get("fuori_aud") or "").strip(),
            "email": pulisci_email(imp.get("fuori_email")),
            "sveglio": bool(imp.get("fuori_sveglio", True))}


def cosa_manca(conf: dict) -> list[str]:
    """Quello che serve prima di poter accendere l'accesso da fuori."""
    manca = []
    if not conf["indirizzo"]:
        manca.append("l'indirizzo")
    if not conf["squadra"]:
        manca.append("il nome della squadra Cloudflare")
    if not re.fullmatch(r"[0-9a-f]{32,128}", conf["aud"]):
        manca.append("il codice dell'applicazione (AUD)")
    if not conf["email"]:
        manca.append("almeno un'email che può entrare")
    return manca


# --------------------------------------------------------------------------- #
# Chi sta bussando: dal Mac o da fuori?
# --------------------------------------------------------------------------- #

def _ospite(intestazione: str) -> str:
    """'127.0.0.1:8510' → '127.0.0.1'; '[::1]:8510' → '::1'."""
    h = (intestazione or "").strip().lower()
    if h.startswith("["):
        return h[1:].split("]")[0]
    return h.rsplit(":", 1)[0] if ":" in h else h


def da_fuori(porta: int | None, intestazioni) -> bool:
    """Vero se la richiesta non nasce su questo Mac: nel dubbio è «da fuori» e deve mostrare il gettone.

    Tre controlli indipendenti: la porta riservata al tunnel, le intestazioni che Cloudflare aggiunge sempre,
    e il nome con cui è stato chiamato il Mac (un sito qualunque non può farsi passare per `127.0.0.1`).
    """
    if porta == PORTA_FUORI:
        return True
    if any(n in intestazioni for n in INTESTAZIONI_CLOUDFLARE):
        return True
    return _ospite(intestazioni.get("host", "")) not in OSPITI_LOCALI


def stessa_origine(intestazioni, indirizzo: str = "") -> bool:
    """Le richieste che cambiano qualcosa devono partire dalle pagine dell'app, non da un altro sito aperto nel browser.

    `indirizzo` è l'indirizzo pubblico dell'app (vale solo per chi arriva da fuori).
    """
    if intestazioni.get("sec-fetch-site", "") == "cross-site":
        return False
    origine = intestazioni.get("origin")
    if not origine:
        return True     # i browser la mandano sempre con POST da un'altra pagina; chi non la manda non è un browser
    buone = {(intestazioni.get("host") or "").lower()}
    if indirizzo:
        buone.add(indirizzo)
    return urlsplit(origine).netloc.lower() in buone


# --------------------------------------------------------------------------- #
# Il gettone di Cloudflare Access
# --------------------------------------------------------------------------- #

_chiavi = {"squadra": "", "per_kid": {}, "letto": 0.0}
_lucchetto = threading.Lock()
DURATA_CHIAVI = 6 * 3600        # Cloudflare cambia chiave ogni 6 settimane e tiene valida la vecchia per 7 giorni
PAUSA_RICARICA = 60             # una chiave sconosciuta non mi fa riscaricare l'elenco più di una volta al minuto


def _scarica_chiavi(squadra: str) -> dict:
    import jwt
    r = requests.get(f"https://{squadra}/cdn-cgi/access/certs", timeout=10, headers={"User-Agent": "ABA-Libreria/1.0"})
    r.raise_for_status()
    return {k["kid"]: jwt.PyJWK(k).key for k in r.json().get("keys", []) if k.get("kty") == "RSA" and k.get("kid")}


def _chiave(squadra: str, kid: str):
    with _lucchetto:
        adesso = time.time()
        stessa = _chiavi["squadra"] == squadra
        fresche = stessa and adesso - _chiavi["letto"] < DURATA_CHIAVI
        if fresche and kid in _chiavi["per_kid"]:
            return _chiavi["per_kid"][kid]
        if not stessa or not fresche or adesso - _chiavi["letto"] > PAUSA_RICARICA:
            try:
                per_kid = _scarica_chiavi(squadra)
            except Exception as e:
                if stessa and kid in _chiavi["per_kid"]:      # internet fa i capricci: la chiave di prima vale ancora
                    return _chiavi["per_kid"][kid]
                raise AccessoNegato("Non riesco a controllare il login con Cloudflare in questo momento. "
                                    "Riprova tra un minuto.") from e
            _chiavi.update(squadra=squadra, per_kid=per_kid, letto=adesso)
        return _chiavi["per_kid"].get(kid)


def svuota_chiavi() -> None:
    with _lucchetto:
        _chiavi.update(squadra="", per_kid={}, letto=0.0)


def verifica_gettone(gettone: str, conf: dict) -> str:
    """Controlla il gettone di Cloudflare Access e restituisce l'email di chi è entrato. Altrimenti `AccessoNegato`."""
    import jwt
    if not gettone:
        raise AccessoNegato("Manca il login di Cloudflare.")
    try:
        testa = jwt.get_unverified_header(gettone)
    except jwt.PyJWTError as e:
        raise AccessoNegato("Il login di Cloudflare non è leggibile.") from e
    if testa.get("alg") != "RS256" or not testa.get("kid"):
        raise AccessoNegato("Il login di Cloudflare non è del tipo previsto.")
    chiave = _chiave(conf["squadra"], testa["kid"])
    if chiave is None:
        raise AccessoNegato("Il login non arriva dalla squadra Cloudflare indicata nelle impostazioni.")
    try:
        dati = jwt.decode(gettone, chiave, algorithms=["RS256"], audience=conf["aud"],
                          issuer=f"https://{conf['squadra']}", leeway=30,
                          options={"require": ["exp", "iat", "iss", "aud"]})
    except jwt.ExpiredSignatureError as e:
        raise AccessoNegato("Il login è scaduto: ricarica la pagina per rifarlo.") from e
    except jwt.PyJWTError as e:
        raise AccessoNegato("Il login di Cloudflare non è valido per questa app.") from e
    email = str(dati.get("email") or "").strip().lower()
    if not email or email not in conf["email"]:
        raise AccessoNegato("Questo indirizzo email non è tra quelli che possono entrare.")
    return email


def controlla(porta: int | None, intestazioni, metodo: str = "GET") -> tuple[bool, str]:
    """Decide se una richiesta può passare. Restituisce (da_fuori, email); se non può, `AccessoNegato`."""
    fuori = da_fuori(porta, intestazioni)
    conf = configurazione() if fuori else None
    if metodo.upper() not in METODI_SICURI and not stessa_origine(intestazioni, conf["indirizzo"] if conf else ""):
        raise AccessoNegato("Questa richiesta arriva da un'altra pagina, non da ABA Libreria.")
    if not fuori:
        return False, ""
    if not conf["attivo"]:
        raise AccessoNegato("L'accesso da fuori casa è spento. Si accende dal Mac, in Impostazioni.")
    if cosa_manca(conf):
        raise AccessoNegato("L'accesso da fuori casa non è ancora configurato del tutto.")
    return True, verifica_gettone(intestazioni.get("cf-access-jwt-assertion", ""), conf)


PAGINA_RIFIUTO = """<!doctype html><html lang="it"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>ABA Libreria</title>
<style>body{{font:17px/1.5 -apple-system,system-ui,sans-serif;background:#f6f5f2;color:#1f2a27;display:grid;
place-items:center;min-height:100vh;margin:0}}main{{max-width:440px;padding:32px;text-align:center}}
h1{{font-size:22px;margin:0 0 10px}}p{{color:#5c6865;margin:0 0 18px}}a{{color:#1f7a6a;font-weight:600}}
@media(prefers-color-scheme:dark){{body{{background:#161a19;color:#e8ecea}}p{{color:#a3aeab}}a{{color:#6fd0bd}}}}</style>
</head><body><main><h1>Da qui non si entra</h1><p>{motivo}</p>{uscita}</main></body></html>"""


def pagina_rifiuto(motivo: str, con_uscita: bool = False) -> str:
    from html import escape
    uscita = '<p><a href="/cdn-cgi/access/logout">Esci e accedi con un altro indirizzo</a></p>' if con_uscita else ""
    return PAGINA_RIFIUTO.format(motivo=escape(motivo), uscita=uscita)


# --------------------------------------------------------------------------- #
# Il token del tunnel (resta in un file leggibile solo da questo utente del Mac)
# --------------------------------------------------------------------------- #

def token_salvato() -> bool:
    try:
        return bool(FILE_TOKEN.read_text(encoding="utf-8").strip())
    except OSError:
        return False


def salva_token(token: str) -> None:
    token = estrai_token(token)
    if not token:
        raise ValueError("Il token del tunnel non sembra giusto: copialo di nuovo da Cloudflare.")
    FILE_TOKEN.parent.mkdir(parents=True, exist_ok=True)
    descrittore = os.open(FILE_TOKEN, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descrittore, "w", encoding="utf-8") as f:
        f.write(token + "\n")
    os.chmod(FILE_TOKEN, 0o600)


def estrai_token(testo: str) -> str:
    """Accetta il token da solo oppure l'intero comando copiato da Cloudflare (`… service install eyJ…`)."""
    for pezzo in reversed((testo or "").split()):
        if re.fullmatch(r"[A-Za-z0-9_\-=+/]{80,}", pezzo):
            return pezzo
    return ""


# --------------------------------------------------------------------------- #
# Mac sveglio: se va in stop, da fuori l'app non risponde
# --------------------------------------------------------------------------- #

CAFFEINATE = "/usr/bin/caffeinate"
_sveglia: subprocess.Popen | None = None


def tieni_sveglio() -> bool:
    """Con l'accesso da fuori acceso, chiede a macOS di non andare in stop finché il Mac è collegato alla corrente.

    Vale finché l'app è in funzione (`caffeinate -s -w <questo programma>`); a batteria o a coperchio chiuso
    il Mac va in stop lo stesso. Restituisce True se la richiesta è attiva.
    """
    global _sveglia
    conf = configurazione()
    serve = conf["attivo"] and conf["sveglio"] and os.path.exists(CAFFEINATE)
    attiva = _sveglia is not None and _sveglia.poll() is None
    if serve and not attiva:
        _sveglia = subprocess.Popen([CAFFEINATE, "-s", "-w", str(os.getpid())], stdin=subprocess.DEVNULL,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    elif not serve and attiva:
        _sveglia.terminate()
        _sveglia = None
    return bool(serve)


# --------------------------------------------------------------------------- #
# Prova: da fuori si vede davvero la portineria?
# --------------------------------------------------------------------------- #

def prova(conf: dict | None = None) -> dict:
    """Bussa all'indirizzo pubblico senza login: deve rispondere la portineria di Cloudflare, non l'app."""
    conf = conf or configurazione()
    if cosa_manca(conf):
        return {"ok": False, "messaggio": "Manca ancora: " + ", ".join(cosa_manca(conf)) + "."}
    try:
        _scarica_chiavi(conf["squadra"])
    except Exception:
        return {"ok": False, "messaggio": f"Non trovo la squadra Cloudflare «{conf['squadra'].split('.')[0]}»: "
                                          "controlla il nome (o il collegamento a internet)."}
    try:
        r = requests.get(f"https://{conf['indirizzo']}/api/stato", timeout=15, allow_redirects=False,
                         headers={"User-Agent": "ABA-Libreria/1.0"})
    except requests.RequestException:
        return {"ok": False, "messaggio": f"L'indirizzo {conf['indirizzo']} non risponde: il tunnel non è collegato "
                                          "o l'indirizzo non è ancora stato creato su Cloudflare."}
    destinazione = r.headers.get("location", "")
    if r.status_code in (301, 302, 303, 307) and urlsplit(destinazione).netloc.lower() == conf["squadra"]:
        return {"ok": True, "messaggio": f"Tutto a posto: {conf['indirizzo']} chiede il login prima di far entrare."}
    if r.status_code == 200 and "ABA Libreria" in r.text:
        return {"ok": False, "grave": True,
                "messaggio": "Attenzione: su Cloudflare manca la protezione con login per questo indirizzo. "
                             "L'app rifiuta comunque chi non ha fatto il login, ma va sistemata subito."}
    if r.status_code == 403 and "ABA Libreria" in r.text:
        return {"ok": False, "grave": True,
                "messaggio": "L'indirizzo arriva al Mac senza passare dal login di Cloudflare: l'app sta rifiutando "
                             "tutti. Su Cloudflare va creata l'applicazione Access per questo indirizzo."}
    if r.status_code in (502, 503, 530) or r.status_code >= 520:
        return {"ok": False, "messaggio": "Cloudflare risponde, ma non raggiunge il Mac: il tunnel non è collegato."}
    return {"ok": False, "messaggio": f"Risposta inattesa da {conf['indirizzo']} (codice {r.status_code})."}
