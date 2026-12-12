"""Pianificazione del report giornaliero con launchd (funziona ad app chiusa).

Due LaunchAgent utente in ~/Library/LaunchAgents:
- com.abalibreria.report           ogni giorno all'ora scelta (predefinita 20:00)
- com.abalibreria.report-recupero  al login: recupera se l'ultimo report manca
  (Mac spento all'ora prevista). Se il Mac era solo in stop, launchd esegue
  il report appena si risveglia.
"""

from __future__ import annotations

import getpass
import os
import plistlib
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

import impostazioni

BASE_DIR = Path(__file__).resolve().parent.parent
UV = Path.home() / ".local" / "bin" / "uv"
AGENTI = Path.home() / "Library" / "LaunchAgents"
ETICHETTA = "com.abalibreria.report"
ETICHETTA_RECUPERO = "com.abalibreria.report-recupero"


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


def _plist(etichetta: str, argomenti: list[str], extra: dict) -> dict:
    return {
        "Label": etichetta,
        "ProgramArguments": [str(UV), "run", "--quiet", "--project", str(BASE_DIR), "python",
                             str(BASE_DIR / "app" / "report.py"), *argomenti],
        "WorkingDirectory": str(BASE_DIR),
        "EnvironmentVariables": {"PATH": f"{UV.parent}:/usr/bin:/bin:/usr/sbin:/sbin", **_ambiente_utente()},
        "StandardOutPath": str(BASE_DIR / "logs" / "launchd.log"),
        "StandardErrorPath": str(BASE_DIR / "logs" / "launchd.log"),
        "ProcessType": "Background",
        **extra,
    }


def _launchctl(*args: str) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(["launchctl", *args], capture_output=True, text=True)
    except FileNotFoundError:        # non è un Mac (prove automatiche): nessun agente è caricato
        return subprocess.CompletedProcess(args, 127, "", "launchctl non trovato")


def _dominio() -> str:
    return f"gui/{os.getuid()}"


def _carica(etichetta: str, dati: dict | None) -> None:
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
    r = _launchctl("bootstrap", _dominio(), str(percorso))
    if r.returncode != 0 and "already" not in (r.stderr or ""):
        raise RuntimeError(f"launchctl bootstrap: {r.stderr.strip()}")


def applica() -> None:
    """Installa/aggiorna o rimuove gli agenti secondo le impostazioni."""
    imp = impostazioni.leggi()
    if not imp.get("report_attivo", True):
        _carica(ETICHETTA, None)
        _carica(ETICHETTA_RECUPERO, None)
        return
    ora, minuto = (int(x) for x in imp.get("report_ora", "20:00").split(":"))
    _carica(ETICHETTA, _plist(ETICHETTA, [], {"StartCalendarInterval": {"Hour": ora, "Minute": minuto}}))
    _carica(ETICHETTA_RECUPERO, _plist(ETICHETTA_RECUPERO, ["--se-mancante"], {"RunAtLoad": True}))


def caricato() -> bool:
    return _launchctl("print", f"{_dominio()}/{ETICHETTA}").returncode == 0


def avvia_ora() -> None:
    """Fa partire subito il report attraverso launchd (stesso percorso dell'esecuzione delle 20:00)."""
    _launchctl("kickstart", f"{_dominio()}/{ETICHETTA}")


def ultima_scadenza(adesso: datetime | None = None) -> datetime:
    """L'ultimo orario programmato già passato (oggi o ieri all'ora scelta)."""
    adesso = adesso or datetime.now()
    ora, minuto = (int(x) for x in impostazioni.leggi().get("report_ora", "20:00").split(":"))
    oggi = adesso.replace(hour=ora, minute=minuto, second=0, microsecond=0)
    return oggi if adesso >= oggi else oggi - timedelta(days=1)
