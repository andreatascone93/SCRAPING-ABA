"""Su Windows i programmi che partono da soli (report delle 20:00, app in sottofondo) sono attività
dell'Utilità di pianificazione, nella cartella «Postilla». Sono l'equivalente dei LaunchAgent del Mac
(vedi pianifica.py, che chiama queste funzioni quando gira su Windows).

Le attività sono dell'utente, partono solo quando l'utente è collegato e non chiedono la password né
i permessi di amministratore.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape

import sistema

CARTELLA_ATTIVITA = "Postilla"
DEFINIZIONI = sistema.cartella_app() / "dati" / "attivita-pianificate"   # per sapere se un'attività è già uguale


def _nome(etichetta: str) -> str:
    """"com.abalibreria.report" -> "\\Postilla\\report"."""
    return f"\\{CARTELLA_ATTIVITA}\\{etichetta.rsplit('.', 1)[-1]}"


def _schtasks(*argomenti: str) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(["schtasks.exe", *argomenti], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", **sistema.SENZA_FINESTRA)
    except OSError as e:
        return subprocess.CompletedProcess(argomenti, 127, "", str(e))


def _utente() -> str:
    dominio = os.environ.get("USERDOMAIN", "")
    utente = os.environ.get("USERNAME", "")
    return f"{dominio}\\{utente}" if dominio else utente


def _argomenti(lista: list[str]) -> str:
    """Gli argomenti come li vuole Windows: tra virgolette quelli con spazi."""
    return subprocess.list2cmdline(lista)


def xml_attivita(comando: list[str], cartella: Path, orario: tuple[int, int] | None = None,
                 al_login: bool = False, sempre_attiva: bool = False) -> str:
    """La definizione dell'attività nel formato dell'Utilità di pianificazione."""
    inneschi = []
    if orario:
        ora, minuto = orario
        inneschi.append(
            f"<CalendarTrigger><StartBoundary>{date.today().isoformat()}T{ora:02d}:{minuto:02d}:00</StartBoundary>"
            "<Enabled>true</Enabled><ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay></CalendarTrigger>")
    if al_login:
        inneschi.append(f"<LogonTrigger><Enabled>true</Enabled><UserId>{escape(_utente())}</UserId></LogonTrigger>")
    durata = "PT0S" if sempre_attiva else "PT2H"
    ripeti = ("<RestartOnFailure><Interval>PT1M</Interval><Count>999</Count></RestartOnFailure>"
              if sempre_attiva else "")
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Author>Postilla</Author><Description>Postilla: attività automatica</Description></RegistrationInfo>
  <Triggers>{''.join(inneschi)}</Triggers>
  <Principals>
    <Principal id="Author">
      <UserId>{escape(_utente())}</UserId>
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <IdleSettings><StopOnIdleEnd>false</StopOnIdleEnd><RestartOnIdle>false</RestartOnIdle></IdleSettings>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
    <Hidden>false</Hidden>
    <ExecutionTimeLimit>{durata}</ExecutionTimeLimit>
    <Priority>7</Priority>
    {ripeti}
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{escape(comando[0])}</Command>
      <Arguments>{escape(_argomenti(comando[1:]))}</Arguments>
      <WorkingDirectory>{escape(str(cartella))}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"""


def crea(etichetta: str, definizione: dict) -> None:
    """Crea (o sostituisce) l'attività. `definizione`: comando, cartella, orario, al_login, sempre_attiva."""
    xml = xml_attivita(definizione["comando"], Path(definizione["cartella"]),
                       tuple(definizione["orario"]) if definizione.get("orario") else None,
                       definizione.get("al_login", False), definizione.get("sempre_attiva", False))
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "attivita.xml"
        f.write_text(xml, encoding="utf-16")
        r = _schtasks("/Create", "/TN", _nome(etichetta), "/XML", str(f), "/F")
    if r.returncode != 0:
        raise RuntimeError(f"Utilità di pianificazione: {(r.stderr or r.stdout).strip()}")
    DEFINIZIONI.mkdir(parents=True, exist_ok=True)
    (DEFINIZIONI / f"{etichetta}.json").write_text(json.dumps(definizione, ensure_ascii=False), encoding="utf-8")


def elimina(etichetta: str) -> None:
    _schtasks("/Delete", "/TN", _nome(etichetta), "/F")
    (DEFINIZIONI / f"{etichetta}.json").unlink(missing_ok=True)


def esiste(etichetta: str) -> bool:
    return _schtasks("/Query", "/TN", _nome(etichetta)).returncode == 0


def uguale(etichetta: str, definizione: dict) -> bool:
    try:
        salvata = json.loads((DEFINIZIONI / f"{etichetta}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return salvata == json.loads(json.dumps(definizione)) and esiste(etichetta)


def avvia(etichetta: str) -> None:
    _schtasks("/Run", "/TN", _nome(etichetta))


def riavvia(etichetta: str) -> None:
    _schtasks("/End", "/TN", _nome(etichetta))
    avvia(etichetta)
