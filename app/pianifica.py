"""Programmi che il Mac avvia da solo con launchd (funzionano ad app chiusa).

LaunchAgent utente in ~/Library/LaunchAgents. Su Windows le stesse cose sono attività dell'Utilità di
pianificazione (cartella «Postilla»): qui si descrivono sempre come LaunchAgent e pianifica_windows.py le traduce.

Report giornaliero:
- com.abalibreria.report           ogni giorno all'ora scelta (predefinita 20:00)
- com.abalibreria.report-recupero  al login: recupera se l'ultimo report manca
  (Mac spento all'ora prevista). Se il Mac era solo in stop, launchd esegue
  il report appena si risveglia.

Accesso da fuori casa (solo se acceso in Impostazioni, vedi accesso.py):
- com.abalibreria.server   l'app resta in funzione in sottofondo dal login, anche a finestra chiusa
- com.abalibreria.tunnel   `cloudflared`: il collegamento in uscita verso Cloudflare (solo nel modo Cloudflare;
                           nel modo Tailscale ci pensa l'app Tailscale con `tailscale serve`)
"""

from __future__ import annotations

import getpass
import os
import plistlib
import shutil
import subprocess
import time
from datetime import datetime, timedelta
from pathlib import Path

import accesso
import impostazioni
import sistema

BASE_DIR = Path(__file__).resolve().parent.parent
UV = Path.home() / ".local" / "bin" / "uv"
AGENTI = Path.home() / "Library" / "LaunchAgents"
ETICHETTA = "com.abalibreria.report"
ETICHETTA_RECUPERO = "com.abalibreria.report-recupero"
ETICHETTA_SERVER = "com.abalibreria.server"
ETICHETTA_TUNNEL = "com.abalibreria.tunnel"
VAR_AGENTE = "ABA_AGENTE"       # presente quando l'app è stata avviata da com.abalibreria.server


def _ambiente_utente() -> dict:
    """Le variabili che dicono chi è l'utente del Mac.

    Claude Code ne ha bisogno per ritrovare il login dell'abbonamento: con le sole HOME e PATH risponde
    "Not logged in" (visto il 9 dicembre 2026). Il report delle 20 chiede a Claude la sintesi delle novità.
    """
    utente = getpass.getuser()
    ambiente = {"HOME": str(Path.home()), "USER": utente, "LOGNAME": utente,
                "SHELL": os.environ.get("SHELL") or "/bin/zsh"}
    if os.environ.get("TMPDIR"):
        ambiente["TMPDIR"] = os.environ["TMPDIR"]
    return ambiente


def _python(script: str, *argomenti: str) -> list[str]:
    """Il comando che fa partire uno script dell'app: con uv sul Mac, col Python senza finestra su Windows."""
    if sistema.WINDOWS:
        return [str(sistema.pythonw()), "-X", "utf8", str(BASE_DIR / "app" / script), *argomenti]
    return [str(UV), "run", "--quiet", "--project", str(BASE_DIR), "python", str(BASE_DIR / "app" / script),
            *argomenti]


def _plist(etichetta: str, argomenti: list[str], extra: dict) -> dict:
    return {
        "Label": etichetta,
        "ProgramArguments": _python("report.py", *argomenti),
        "WorkingDirectory": str(BASE_DIR),
        "EnvironmentVariables": {"PATH": f"{UV.parent}:/usr/bin:/bin:/usr/sbin:/sbin", **_ambiente_utente()},
        "StandardOutPath": str(BASE_DIR / "logs" / "launchd.log"),
        "StandardErrorPath": str(BASE_DIR / "logs" / "launchd.log"),
        "ProcessType": "Background",
        **extra,
    }


def _per_windows(dati: dict) -> dict:
    """Un LaunchAgent descritto qui sopra, nella forma che serve a pianifica_windows."""
    orario = dati.get("StartCalendarInterval")
    return {"comando": dati["ProgramArguments"], "cartella": dati.get("WorkingDirectory", str(BASE_DIR)),
            "orario": [orario["Hour"], orario["Minute"]] if orario else None,
            "al_login": bool(dati.get("RunAtLoad")), "sempre_attiva": bool(dati.get("KeepAlive"))}


def _launchctl(*args: str) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(["launchctl", *args], capture_output=True, text=True)
    except FileNotFoundError:        # non è un Mac (prove automatiche): nessun agente è caricato
        return subprocess.CompletedProcess(args, 127, "", "launchctl non trovato")


def _dominio() -> str:
    return f"gui/{os.getuid()}" if hasattr(os, "getuid") else "gui"


def _carica(etichetta: str, dati: dict | None) -> None:
    if sistema.WINDOWS:
        import pianifica_windows
        if dati is None:
            pianifica_windows.elimina(etichetta)
        else:
            pianifica_windows.crea(etichetta, _per_windows(dati))
        return
    percorso = AGENTI / f"{etichetta}.plist"
    _launchctl("bootout", f"{_dominio()}/{etichetta}")
    if dati is None:
        if percorso.exists():
            percorso.unlink()   # file creato da noi: lo togliamo quando il report è spento
        return
    AGENTI.mkdir(parents=True, exist_ok=True)
    (BASE_DIR / "logs").mkdir(exist_ok=True)
    with open(percorso, "wb") as f:
        plistlib.dump(dati, f)
    for tentativo in range(5):       # subito dopo un bootout launchd a volte risponde "riprova"
        r = _launchctl("bootstrap", _dominio(), str(percorso))
        if r.returncode == 0 or "already" in (r.stderr or ""):
            return
        time.sleep(1)
    raise RuntimeError(f"launchctl bootstrap: {r.stderr.strip()}")


def applica() -> None:
    """Installa/aggiorna o rimuove gli agenti del report secondo le impostazioni."""
    imp = impostazioni.leggi()
    if not imp.get("report_attivo", True):
        _carica(ETICHETTA, None)
        _carica(ETICHETTA_RECUPERO, None)
        return
    ora, minuto = (int(x) for x in imp.get("report_ora", "20:00").split(":"))
    _carica(ETICHETTA, _plist(ETICHETTA, [], {"StartCalendarInterval": {"Hour": ora, "Minute": minuto}}))
    _carica(ETICHETTA_RECUPERO, _plist(ETICHETTA_RECUPERO, ["--se-mancante"], {"RunAtLoad": True}))


def caricato() -> bool:
    if sistema.WINDOWS:
        import pianifica_windows
        return pianifica_windows.esiste(ETICHETTA)
    return _launchctl("print", f"{_dominio()}/{ETICHETTA}").returncode == 0


def avvia_ora() -> None:
    """Fa partire subito il report attraverso launchd (stesso percorso dell'esecuzione delle 20:00)."""
    if sistema.WINDOWS:
        import pianifica_windows
        return pianifica_windows.avvia(ETICHETTA)
    _launchctl("kickstart", f"{_dominio()}/{ETICHETTA}")


def ultima_scadenza(adesso: datetime | None = None) -> datetime:
    """L'ultimo orario programmato già passato (oggi o ieri all'ora scelta)."""
    adesso = adesso or datetime.now()
    ora, minuto = (int(x) for x in impostazioni.leggi().get("report_ora", "20:00").split(":"))
    oggi = adesso.replace(hour=ora, minute=minuto, second=0, microsecond=0)
    return oggi if adesso >= oggi else oggi - timedelta(days=1)


# --------------------------------------------------------------------------- #
# Accesso da fuori casa: app in sottofondo + tunnel verso Cloudflare
# --------------------------------------------------------------------------- #

def trova_cloudflared() -> str | None:
    """Il programma `cloudflared`: quello messo in `strumenti/`, quello di Homebrew o uno nel PATH."""
    for p in (BASE_DIR / "strumenti" / "cloudflared", Path("/opt/homebrew/bin/cloudflared"),
              Path("/usr/local/bin/cloudflared"), Path.home() / ".local" / "bin" / "cloudflared"):
        if p.is_file() and os.access(p, os.X_OK):
            return str(p)
    return shutil.which("cloudflared")


def _agente(etichetta: str, comando: list[str], registro: str, ambiente: dict | None = None) -> dict:
    """Un programma che parte al login e che launchd riavvia se si ferma."""
    percorso = f"{UV.parent}:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
    return {
        "Label": etichetta,
        "ProgramArguments": comando,
        "WorkingDirectory": str(BASE_DIR),
        "EnvironmentVariables": {"PATH": percorso, **_ambiente_utente(), **(ambiente or {})},
        "StandardOutPath": str(BASE_DIR / "logs" / registro),
        "StandardErrorPath": str(BASE_DIR / "logs" / registro),
        "RunAtLoad": True,
        "KeepAlive": True,
        "ThrottleInterval": 15,
    }


def _uguale(etichetta: str, dati: dict) -> bool:
    """Vero se l'agente è già installato così com'è e sta girando: non serve toccarlo."""
    if sistema.WINDOWS:
        import pianifica_windows
        return pianifica_windows.uguale(etichetta, _per_windows(dati))
    try:
        with open(AGENTI / f"{etichetta}.plist", "rb") as f:
            return plistlib.load(f) == dati and _attivo(etichetta)
    except (OSError, plistlib.InvalidFileException):
        return False


def _attivo(etichetta: str) -> bool:
    if sistema.WINDOWS:
        import pianifica_windows
        return pianifica_windows.esiste(etichetta)
    return getattr(_launchctl("print", f"{_dominio()}/{etichetta}"), "returncode", 1) == 0


def dentro_agente() -> bool:
    """Vero se questo programma è l'app tenuta in sottofondo da launchd."""
    return os.environ.get(VAR_AGENTE) == "1"


def applica_fuori() -> None:
    """Accende o spegne l'accesso da fuori casa secondo le impostazioni.

    Acceso: l'app resta in sottofondo e `tailscale serve` (o `cloudflared`) la fa raggiungere da fuori.
    Spento: la pubblicazione su Tailscale e il tunnel si fermano subito.
    L'app in sottofondo non spegne mai sé stessa a metà di una richiesta: se è lei a ricevere lo spegnimento,
    toglie solo l'avvio automatico e resta in funzione fino al prossimo riavvio del Mac (da fuori non entra più
    nessuno: il tunnel è chiuso e `accesso.controlla` rifiuta tutti).
    """
    conf = accesso.configurazione()
    if not conf["attivo"] or conf["modo"] != "tailscale":
        accesso.disattiva_serve()
    if not conf["attivo"]:
        _carica(ETICHETTA_TUNNEL, None)
        if dentro_agente() and not sistema.WINDOWS:
            (AGENTI / f"{ETICHETTA_SERVER}.plist").unlink(missing_ok=True)
        else:                    # su Windows togliere l'attività non ferma l'app già in funzione
            _carica(ETICHETTA_SERVER, None)
        return
    if conf["modo"] == "tailscale":
        ts = accesso.stato_tailscale()
        if not ts["installato"]:
            raise RuntimeError("Su questo Mac manca l'app Tailscale: installala dal sito di Tailscale o dall'App Store.")
        if not ts["collegato"]:
            raise RuntimeError("Tailscale è installato ma non collegato: aprilo dalla barra in alto e fai l'accesso.")
        _carica(ETICHETTA_TUNNEL, None)
    else:
        cloudflared = trova_cloudflared()
        if not cloudflared:
            raise RuntimeError("Su questo Mac manca il programma «cloudflared», che tiene il collegamento con Cloudflare.")
        if not accesso.token_salvato():
            raise RuntimeError("Manca il token del tunnel: incollalo nel campo qui sopra.")
    server = _agente(ETICHETTA_SERVER,
                     _python("server.py", "--attendi", *(["--agente"] if sistema.WINDOWS else [])),
                     "server.log", {VAR_AGENTE: "1"})
    if not _uguale(ETICHETTA_SERVER, server):
        if dentro_agente() and not sistema.WINDOWS:      # non mi riavvio da sola: aggiorno solo il file, vale dal prossimo login
            with open(AGENTI / f"{ETICHETTA_SERVER}.plist", "wb") as f:
                plistlib.dump(server, f)
        else:
            _carica(ETICHETTA_SERVER, server)
    if conf["modo"] == "tailscale":
        accesso.attiva_serve()             # Tailscale ricorda la pubblicazione anche dopo un riavvio
        return
    tunnel = _agente(ETICHETTA_TUNNEL, [cloudflared, "tunnel", "--no-autoupdate", "run", "--token-file",
                                       str(accesso.FILE_TOKEN)], "tunnel.log")
    _carica(ETICHETTA_TUNNEL, tunnel)      # sempre ricaricato: così un token nuovo viene letto subito


def stato_fuori() -> dict:
    return {"cloudflared": bool(trova_cloudflared()), "tunnel": _attivo(ETICHETTA_TUNNEL),
            "server": _attivo(ETICHETTA_SERVER), "tailscale": accesso.stato_tailscale()}


def riavvia_server() -> None:
    """Dopo un aggiornamento del codice: fa ripartire l'app in sottofondo (se c'è)."""
    if sistema.WINDOWS:
        import pianifica_windows
        if pianifica_windows.esiste(ETICHETTA_SERVER):
            pianifica_windows.riavvia(ETICHETTA_SERVER)
        return
    _launchctl("kickstart", "-k", f"{_dominio()}/{ETICHETTA_SERVER}")
