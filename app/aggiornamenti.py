"""Versione dell'app e aggiornamenti dal sito di distribuzione (Cloudflare).

Chi installa ABA Libreria dal sito riceve, insieme al programma, il file `distribuzione.json` con la versione e
l'indirizzo del sito. Da lì l'app controlla (al massimo due volte al giorno, e quando lo si chiede in Impostazioni)
il file `versione.json` del sito e, se c'è una versione nuova, la installa al posto della vecchia:

1. scarica l'archivio e controlla che l'impronta (sha256) sia quella annunciata;
2. lo apre in una cartella temporanea e controlla che contenga davvero ABA Libreria;
3. sposta i file del programma attuale in `.aggiornamento-precedente/`, mette al loro posto i nuovi
   e aggiorna le librerie Python (`uv sync`); se qualcosa va storto rimette tutto com'era;
4. l'app si riavvia.

Gli articoli, le impostazioni, i report e i registri non vengono mai toccati: si sostituiscono solo i file
elencati in `FILE_PROGRAMMA`.

La copia di sviluppo (quella con `.git`, sul Mac di chi pubblica) non ha `distribuzione.json` e si aggiorna da GitHub.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import threading
import time
from datetime import date
from pathlib import Path

import requests

import sistema

BASE = Path(__file__).resolve().parent.parent
FILE_DISTRIBUZIONE = BASE / "distribuzione.json"
FILE_STATO = BASE / "dati" / "aggiornamenti.json"
PRECEDENTE = ".aggiornamento-precedente"
# I file del programma: sono gli unici che un aggiornamento sostituisce
FILE_PROGRAMMA = ("app", "ABA Libreria.app", "Avvia ABA Libreria.command", "pyproject.toml", "uv.lock",
                  ".python-version", "LEGGIMI.md", "distribuzione.json")
NECESSARI = ("app/server.py", "pyproject.toml", "uv.lock", "distribuzione.json", "ABA Libreria.app/Contents/Info.plist")
CARTELLA_ARCHIVIO = "aba-libreria"
NOME_ARCHIVIO = re.compile(r"aba-libreria-[0-9][0-9.]*\.tar\.gz")
MAX_ARCHIVIO = 60 * 1024 * 1024
OGNI = 12 * 3600            # controllo automatico al massimo ogni 12 ore
UA = {"User-Agent": "ABA-Libreria/1.0"}
MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre",
        "novembre", "dicembre"]

_lock = threading.Lock()
log = logging.getLogger("aba.aggiornamenti")


class ErroreAggiornamento(Exception):
    """Messaggio in italiano da mostrare nell'app."""


# --------------------------------------------------------------------------- #
# Versione installata
# --------------------------------------------------------------------------- #

def numero(versione: str) -> tuple[int, ...]:
    """'2026.12.12.97' → (2026, 12, 12, 97). Una versione illeggibile vale meno di tutte."""
    try:
        return tuple(int(x) for x in str(versione).split("."))
    except ValueError:
        return ()


def data_leggibile(iso: str) -> str:
    """'2026-12-12' → '12 dicembre 2026'."""
    try:
        d = date.fromisoformat(str(iso)[:10])
    except ValueError:
        return ""
    return f"{d.day} {MESI[d.month - 1]} {d.year}"


def sviluppo() -> bool:
    """La copia di sviluppo si aggiorna con git, mai da sola."""
    return (BASE / ".git").exists() or not FILE_DISTRIBUZIONE.exists()


def installata() -> dict:
    """La versione di questa copia, come scritta in `distribuzione.json` (vuota nella copia di sviluppo)."""
    try:
        d = json.loads(FILE_DISTRIBUZIONE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(d, dict) or not numero(d.get("versione", "")):
        return {}
    sito = str(d.get("sito") or "").rstrip("/")
    if not re.fullmatch(r"https://[a-z0-9.-]+(:[0-9]+)?|http://127\.0\.0\.1:[0-9]+", sito):
        sito = ""
    return {"versione": str(d["versione"]), "data": str(d.get("data") or ""), "commit": str(d.get("commit") or ""),
            "sito": sito}


# --------------------------------------------------------------------------- #
# Controllo sul sito
# --------------------------------------------------------------------------- #

def _leggi_stato() -> dict:
    try:
        d = json.loads(FILE_STATO.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _salva_stato(d: dict) -> None:
    FILE_STATO.parent.mkdir(parents=True, exist_ok=True)
    tmp = FILE_STATO.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, FILE_STATO)


def _annuncio(sito: str) -> dict:
    """Il file `versione.json` del sito, controllato."""
    try:
        r = requests.get(f"{sito}/versione.json", timeout=15, headers=UA)
        r.raise_for_status()
        d = r.json()
    except (requests.RequestException, ValueError) as e:
        raise ErroreAggiornamento("Non riesco a raggiungere il sito degli aggiornamenti. Controlla la connessione "
                                  "a internet e riprova.") from e
    if not isinstance(d, dict) or not numero(d.get("versione", "")) or not NOME_ARCHIVIO.fullmatch(str(d.get("file", ""))) \
            or not re.fullmatch(r"[0-9a-f]{64}", str(d.get("sha256", ""))):
        raise ErroreAggiornamento("Il sito degli aggiornamenti ha risposto in modo inatteso.")
    novita = [str(x)[:200] for x in d.get("novita") or [] if isinstance(x, str)][:8]
    return {"versione": str(d["versione"]), "data": str(d.get("data") or ""), "file": d["file"],
            "sha256": d["sha256"], "dimensione": int(d.get("dimensione") or 0), "novita": novita}


def stato(controlla_se_vecchio: bool = False) -> dict:
    """Quello che mostra l'app: versione installata, ultima versione vista sul sito, se ce n'è una nuova."""
    mia = installata()
    if sviluppo() or not mia:
        return {"sviluppo": True, "disponibile": False}
    s = _leggi_stato()
    if controlla_se_vecchio and time.time() - float(s.get("controllato") or 0) > OGNI:
        try:
            return controlla()
        except ErroreAggiornamento:
            s = _leggi_stato()
    nuova = s.get("nuova") if isinstance(s.get("nuova"), dict) else None
    disponibile = bool(nuova and numero(nuova.get("versione", "")) > numero(mia["versione"]))
    return {"sviluppo": False, "versione": mia["versione"], "data": data_leggibile(mia["data"]), "sito": mia["sito"],
            "controllato": s.get("controllato"), "errore": s.get("errore"), "disponibile": disponibile,
            "nuova": ({**nuova, "data_leggibile": data_leggibile(nuova.get("data", ""))} if disponibile else None),
            "installato_ora": s.get("installato_ora")}


def controlla() -> dict:
    """Chiede al sito l'ultima versione e ricorda la risposta."""
    mia = installata()
    if sviluppo() or not mia:
        return {"sviluppo": True, "disponibile": False}
    if not mia["sito"]:
        raise ErroreAggiornamento("Questa copia non sa da quale sito aggiornarsi: reinstallala dal sito.")
    s = _leggi_stato()
    try:
        nuova = _annuncio(mia["sito"])
    except ErroreAggiornamento as e:
        _salva_stato({**s, "controllato": time.time(), "errore": str(e)})
        raise
    _salva_stato({**s, "controllato": time.time(), "errore": None, "nuova": nuova})
    return stato()


def controlla_in_sottofondo() -> None:
    """All'avvio dell'app: controlla senza far aspettare nessuno (solo se l'ultimo controllo è vecchio)."""
    if sviluppo():
        return

    def corri():
        try:
            stato(controlla_se_vecchio=True)
        except Exception:
            log.exception("Controllo degli aggiornamenti non riuscito")

    threading.Thread(target=corri, daemon=True).start()


# --------------------------------------------------------------------------- #
# Installazione
# --------------------------------------------------------------------------- #

def _uv() -> str:
    for p in (Path.home() / ".local" / "bin" / "uv", Path.home() / ".local" / "bin" / "uv.exe",
              Path("/opt/homebrew/bin/uv"), Path("/usr/local/bin/uv")):
        if p.is_file() and os.access(p, os.X_OK):
            return str(p)
    trovato = shutil.which("uv")
    if not trovato:
        raise ErroreAggiornamento("Manca il programma «uv», che serve ad aggiornare le librerie dell'app.")
    return trovato


def _scarica(url: str, destinazione: Path, sha256: str, avanzamento) -> None:
    h = hashlib.sha256()
    letti = 0
    try:
        with requests.get(url, timeout=60, headers=UA, stream=True) as r:
            r.raise_for_status()
            totale = int(r.headers.get("content-length") or 0)
            with open(destinazione, "wb") as f:
                for pezzo in r.iter_content(256 * 1024):
                    letti += len(pezzo)
                    if letti > MAX_ARCHIVIO:
                        raise ErroreAggiornamento("L'aggiornamento è troppo grande: qualcosa non va sul sito.")
                    h.update(pezzo)
                    f.write(pezzo)
                    if totale:
                        avanzamento(0.1 + 0.3 * letti / totale, "Scarico la nuova versione…")
    except requests.RequestException as e:
        raise ErroreAggiornamento("Download dell'aggiornamento interrotto: riprova tra poco.") from e
    if h.hexdigest() != sha256:
        raise ErroreAggiornamento("Il file scaricato non corrisponde a quello annunciato dal sito: non lo installo.")


def _estrai(archivio: Path, dove: Path, versione_attesa: str) -> Path:
    try:
        with tarfile.open(archivio, "r:gz") as tar:
            tar.extractall(dove, filter="data")
    except (tarfile.TarError, OSError, ValueError) as e:
        raise ErroreAggiornamento("L'archivio dell'aggiornamento è danneggiato: non lo installo.") from e
    radice = dove / CARTELLA_ARCHIVIO
    if not radice.is_dir() or any(not (radice / x).exists() for x in NECESSARI):
        raise ErroreAggiornamento("L'archivio scaricato non contiene ABA Libreria: non lo installo.")
    try:
        nuova = json.loads((radice / "distribuzione.json").read_text(encoding="utf-8"))
    except ValueError as e:
        raise ErroreAggiornamento("L'archivio scaricato è incompleto: non lo installo.") from e
    if str(nuova.get("versione")) != versione_attesa:
        raise ErroreAggiornamento("L'archivio scaricato non è la versione annunciata: non lo installo.")
    return radice


def _sync(uv: str) -> None:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("VIRTUAL_ENV", "UV_PROJECT"))}
    r = subprocess.run([uv, "sync", "--frozen", "--quiet"], cwd=BASE, env=env, capture_output=True, text=True,
                       timeout=20 * 60)
    if r.returncode != 0:
        raise ErroreAggiornamento("Non sono riuscito a preparare le librerie della nuova versione: "
                                  "ho rimesso la versione di prima.") from RuntimeError((r.stderr or r.stdout)[-2000:])


def _sostituisci(nuovi: Path, sito: str) -> Path:
    """Mette i file del programma nuovo al posto dei vecchi; i vecchi vanno in `.aggiornamento-precedente/`."""
    indietro = BASE / PRECEDENTE
    if indietro.exists():
        shutil.rmtree(indietro)
    indietro.mkdir()
    spostati: list[str] = []
    try:
        for nome in FILE_PROGRAMMA:
            if (BASE / nome).exists() or (BASE / nome).is_symlink():
                os.replace(BASE / nome, indietro / nome)
                spostati.append(nome)
        for nome in FILE_PROGRAMMA:
            if (nuovi / nome).exists():
                os.replace(nuovi / nome, BASE / nome)
        # il sito da cui aggiornarsi resta quello di questa copia
        d = json.loads((BASE / "distribuzione.json").read_text(encoding="utf-8"))
        d["sito"] = sito
        (BASE / "distribuzione.json").write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        _ripristina(indietro, spostati)
        raise
    return indietro


def _ripristina(indietro: Path, nomi=FILE_PROGRAMMA) -> None:
    for nome in nomi:
        if (indietro / nome).exists() or (indietro / nome).is_symlink():
            p = BASE / nome
            if p.is_dir() and not p.is_symlink():
                shutil.rmtree(p)
            elif p.exists() or p.is_symlink():
                p.unlink()
            os.replace(indietro / nome, p)


def installa(avanzamento=lambda f, m: None) -> dict:
    """Scarica e installa l'ultima versione. Restituisce la versione installata; poi serve `riavvia()`."""
    if not _lock.acquire(blocking=False):
        raise ErroreAggiornamento("Sto già installando un aggiornamento.")
    try:
        if sviluppo():
            raise ErroreAggiornamento("Questa è la copia di sviluppo: si aggiorna da GitHub, non da qui.")
        avanzamento(0.03, "Controllo l'ultima versione…")
        s = controlla()
        if not s.get("disponibile"):
            return {"versione": s.get("versione"), "gia_aggiornata": True}
        nuova, mia = s["nuova"], installata()
        uv = _uv()
        # cartella di lavoro dentro quella dell'app: gli spostamenti restano sullo stesso disco
        with tempfile.TemporaryDirectory(prefix=".aggiornamento-", dir=BASE) as tmp:
            archivio = Path(tmp) / nuova["file"]
            _scarica(f"{mia['sito']}/{nuova['file']}", archivio, nuova["sha256"], avanzamento)
            avanzamento(0.45, "Controllo il contenuto…")
            radice = _estrai(archivio, Path(tmp) / "estratto", nuova["versione"])
            avanzamento(0.55, "Sostituisco i file del programma (articoli e impostazioni restano dove sono)…")
            indietro = _sostituisci(radice, mia["sito"])
        avanzamento(0.65, "Preparo le librerie della nuova versione (può richiedere un minuto)…")
        try:
            _sync(uv)
        except Exception:
            log.exception("uv sync della nuova versione non riuscito: ripristino la versione precedente")
            _ripristina(indietro)
            try:
                _sync(uv)
            except Exception:
                log.exception("Anche il ripristino delle librerie non è riuscito")
            raise
        _salva_stato({**_leggi_stato(), "installato_ora": nuova["versione"], "nuova": nuova})
        log.info("Aggiornata da %s a %s", mia["versione"], nuova["versione"])
        avanzamento(1, "Fatto")
        return {"versione": nuova["versione"], "data": data_leggibile(nuova.get("data", "")), "riavvio": True}
    finally:
        _lock.release()


def riavvia() -> None:
    """Chiude l'app e la riapre (serve dopo un aggiornamento: il codice nuovo parte solo da capo)."""
    import pianifica
    if pianifica.dentro_agente():
        # Con l'accesso da fuori casa l'app gira in sottofondo: launchd la fa ripartire da solo (KeepAlive)
        # e la finestra già aperta si ricarica quando il server risponde di nuovo.
        if sistema.WINDOWS:
            # su Windows l'Utilità di pianificazione non la rilancia dopo un'uscita normale: lo faccio io.
            # La copia nuova aspetta che la porta si liberi (--attendi).
            subprocess.Popen([str(sistema.pythonw()), "-X", "utf8", str(BASE / "app" / "server.py"), "--attendi",
                              "--agente"], cwd=BASE, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, creationflags=0x00000008 | 0x08000000)
        threading.Timer(0.8, os._exit, args=(0,)).start()
        return
    if sistema.WINDOWS:
        # la stessa cosa che fa l'icona sul Desktop, dopo 2 secondi (il tempo che questa copia si chiuda)
        finestra = BASE / "app" / "finestra.py"
        avvio = (f"Start-Sleep -Seconds 2; Start-Process -FilePath {sistema._ps_testo(sistema.pythonw())} "
                 f"-ArgumentList '-X','utf8',{sistema._ps_testo(chr(34) + str(finestra) + chr(34))} "
                 f"-WorkingDirectory {sistema._ps_testo(BASE)}")
        subprocess.Popen(["powershell.exe", "-NoProfile", "-WindowStyle", "Hidden", "-Command", avvio],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=0x00000008 | 0x08000000)    # DETACHED_PROCESS | CREATE_NO_WINDOW
        threading.Timer(0.8, os._exit, args=(0,)).start()
        return
    app = BASE / "ABA Libreria.app"
    subprocess.Popen(["/bin/sh", "-c", f'sleep 2; open "{app}"'], start_new_session=True, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    threading.Timer(0.8, os._exit, args=(0,)).start()
