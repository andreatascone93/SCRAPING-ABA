"""Le poche cose che cambiano tra Mac e Windows: aprire file e cartelle, notifiche, scelta di una cartella.

Il resto dell'app è uguale sui due sistemi. Qui niente dipende da librerie in più: su Windows si usano
`os.startfile`, Esplora file e PowerShell (sempre presenti da Windows 10 in poi).
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

WINDOWS = sys.platform == "win32"
MAC = sys.platform == "darwin"
NOME_SISTEMA = "Windows" if WINDOWS else "Mac" if MAC else "computer"

# Su Windows i programmi avviati dall'app non devono aprire una finestra nera del Prompt dei comandi
SENZA_FINESTRA = {"creationflags": 0x08000000} if WINDOWS else {}   # CREATE_NO_WINDOW


def _niente_finestre_nere() -> None:
    """Su Windows: ogni programma a riga di comando lanciato dall'app (claude, uv, tailscale…) parte senza la sua
    finestra nera. Postilla è aperta senza console (pythonw), quindi altrimenti ne comparirebbe una a ogni
    riassunto. Chi vuole davvero una finestra (il login di Claude) lo chiede con i suoi `creationflags`."""
    if not WINDOWS or getattr(subprocess.Popen, "_postilla", False):
        return
    originale = subprocess.Popen.__init__

    def __init__(self, *args, **kwargs):
        if not kwargs.get("creationflags"):
            kwargs["creationflags"] = 0x08000000
        originale(self, *args, **kwargs)

    subprocess.Popen.__init__ = __init__
    subprocess.Popen._postilla = True


_niente_finestre_nere()


def _esegui(comando: list[str], **extra) -> None:
    try:
        subprocess.run(comando, check=False, capture_output=True, **SENZA_FINESTRA, **extra)
    except (OSError, subprocess.SubprocessError):
        pass


def apri(percorso: str | Path) -> None:
    """Apre un file, una cartella o un indirizzo web con il programma predefinito."""
    if WINDOWS:
        try:
            os.startfile(str(percorso))      # noqa: S606 - file dell'utente o indirizzo dell'app
        except OSError:
            pass
    elif MAC:
        _esegui(["open", str(percorso)])
    else:
        _esegui(["xdg-open", str(percorso)])


def mostra(percorso: str | Path) -> None:
    """Mostra un file selezionato nella sua cartella (Finder su Mac, Esplora file su Windows)."""
    p = Path(percorso)
    if not p.exists():
        return apri(p.parent if p.parent.exists() else p)
    if WINDOWS:
        if p.is_dir():
            return apri(p)
        # explorer.exe risponde sempre con codice 1: lo si lancia e basta
        subprocess.Popen(["explorer", f"/select,{p}"], **SENZA_FINESTRA)
    elif MAC:
        _esegui(["open", "-R", str(p)])
    else:
        apri(p.parent)


def apri_pdf(percorso: str | Path) -> None:
    """Apre un PDF: in Anteprima sul Mac, col lettore PDF predefinito altrove."""
    if MAC:
        _esegui(["open", "-a", "Preview", str(percorso)])
    else:
        apri(percorso)


def apri_testo(percorso: str | Path) -> None:
    """Apre un file di testo nell'editor semplice del sistema (TextEdit, Blocco note)."""
    if MAC:
        _esegui(["open", "-e", str(percorso)])
    elif WINDOWS:
        try:
            subprocess.Popen(["notepad.exe", str(percorso)])
        except OSError:
            apri(percorso)
    else:
        apri(percorso)


def _powershell(script: str, timeout: float = 30) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                               "-Command", script], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=timeout,
                              **SENZA_FINESTRA)
    except (OSError, subprocess.SubprocessError):
        return None


def _ps_testo(s: str) -> str:
    """Una stringa sicura dentro gli apici singoli di PowerShell."""
    return "'" + str(s).replace("'", "''") + "'"


def notifica(titolo: str, testo: str) -> None:
    """Una notifica del sistema (angolo in alto a destra sul Mac, in basso a destra su Windows)."""
    if MAC:
        import json
        script = f'display notification {json.dumps(testo)} with title {json.dumps(titolo)} sound name "Glass"'
        _esegui(["osascript", "-e", script])
    elif WINDOWS:
        # Notifica di Windows 10/11 senza programmi in più (a nome di PowerShell)
        script = (
            "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType=WindowsRuntime] | Out-Null;"
            "$x = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent("
            "[Windows.UI.Notifications.ToastTemplateType]::ToastText02);"
            f"$t = $x.GetElementsByTagName('text'); $t.Item(0).InnerText = {_ps_testo(titolo)};"
            f"$t.Item(1).InnerText = {_ps_testo(testo)};"
            "$n = [Windows.UI.Notifications.ToastNotification]::new($x);"
            "$id = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe';"
            "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($id).Show($n)"
        )
        _powershell(script)


def scegli_cartella(iniziale: str, messaggio: str = "Scegli la cartella dove salvare gli articoli") -> str | None:
    """Finestra del sistema per scegliere una cartella (riserva quando l'app è aperta nel browser)."""
    if MAC:
        script = (f'POSIX path of (choose folder with prompt "{messaggio}" '
                  f'default location (POSIX file "{iniziale}"))')
        try:
            r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=900)
        except (OSError, subprocess.SubprocessError):
            return None
        if r.returncode != 0:      # annullato
            return None
        return r.stdout.strip().rstrip("/") or None
    if WINDOWS:
        script = (
            "Add-Type -AssemblyName System.Windows.Forms;"
            "$d = New-Object System.Windows.Forms.FolderBrowserDialog;"
            f"$d.Description = {_ps_testo(messaggio)}; $d.SelectedPath = {_ps_testo(iniziale)};"
            "$d.ShowNewFolderButton = $true;"
            "if ($d.ShowDialog() -eq 'OK') { [Console]::OutputEncoding = [Text.Encoding]::UTF8; $d.SelectedPath }"
        )
        r = _powershell(script, timeout=900)
        scelta = (r.stdout.strip() if r and r.returncode == 0 else "")
        return scelta or None
    return None


def cartella_programmi_venv(venv: Path) -> Path:
    """La cartella dei programmi di un ambiente Python: `bin` su Mac e Linux, `Scripts` su Windows."""
    return venv / ("Scripts" if WINDOWS else "bin")


def eseguibile(nome: str) -> str:
    """Il nome di un programma col suo `.exe` su Windows."""
    return f"{nome}.exe" if WINDOWS and not nome.endswith(".exe") else nome


def processo_vivo(pid: int) -> bool:
    """Vero se il programma con questo numero è ancora in funzione.

    Su Windows non si può usare `os.kill(pid, 0)`: lì chiuderebbe il programma invece di controllarlo.
    """
    if not WINDOWS:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except OSError:
            return True   # esiste ma è di un altro utente
        return True
    import ctypes
    kernel32 = ctypes.windll.kernel32
    maniglia = kernel32.OpenProcess(0x1000, False, int(pid))   # PROCESS_QUERY_LIMITED_INFORMATION
    if not maniglia:
        return ctypes.GetLastError() == 5        # accesso negato: esiste, ma è di un altro utente
    try:
        codice = ctypes.c_ulong()
        if not kernel32.GetExitCodeProcess(maniglia, ctypes.byref(codice)):
            return False
        return codice.value == 259               # STILL_ACTIVE
    finally:
        kernel32.CloseHandle(maniglia)


def nome_account() -> str:
    """Il nome di battesimo dell'account del computer, se il sistema lo conosce."""
    if WINDOWS:
        r = _powershell("[Console]::OutputEncoding = [Text.Encoding]::UTF8;"
                        "([adsi]\"WinNT://$env:USERDOMAIN/$env:USERNAME,user\").FullName", timeout=5)
        nome = (r.stdout.strip() if r and r.returncode == 0 else "")
        return nome.split(" ")[0] if nome else ""
    try:
        import pwd
        return (pwd.getpwuid(os.getuid()).pw_gecos or "").split(",")[0].strip().split(" ")[0]
    except (ImportError, KeyError, OSError, AttributeError):
        return ""


_DOCX_TIPI = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Default Extension="html" ContentType="text/html"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>"""
_DOCX_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""
_DOCX_DOC_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="htmlChunk" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/aFChunk" Target="documento.html"/>
</Relationships>"""
_DOCX_DOC = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
<w:body><w:altChunk r:id="htmlChunk"/><w:sectPr/></w:body>
</w:document>"""


def html_in_docx(html: Path, destinazione: Path) -> None:
    """Trasforma una pagina HTML in un documento Word.

    Sul Mac lo fa `textutil` (incluso in macOS). Altrove si crea un .docx che contiene la pagina così com'è:
    Word la impagina da sé all'apertura.
    """
    if MAC:
        subprocess.run(["textutil", "-convert", "docx", str(html), "-output", str(destinazione)], check=True)
        return
    import zipfile
    with zipfile.ZipFile(destinazione, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", _DOCX_TIPI)
        z.writestr("_rels/.rels", _DOCX_RELS)
        z.writestr("word/_rels/document.xml.rels", _DOCX_DOC_RELS)
        z.writestr("word/document.xml", _DOCX_DOC)
        z.writestr("word/documento.html", html.read_bytes())


# Windows: "non andare in sospensione finché Postilla è aperta" (l'equivalente di `caffeinate -s` del Mac).
# La richiesta vale per il filo di esecuzione che la fa: per questo la tiene un filo dedicato, che resta vivo.
_sveglia_windows: "threading.Event | None" = None


def sveglia_windows(attiva: bool) -> bool:
    """Accende o spegne la richiesta a Windows di non andare in sospensione. Vero se è accesa."""
    global _sveglia_windows
    if not WINDOWS:
        return False
    import ctypes
    import threading
    if attiva and _sveglia_windows is None:
        fine = threading.Event()

        def tieni():
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)   # CONTINUOUS | SYSTEM_REQUIRED
            fine.wait()
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)

        threading.Thread(target=tieni, daemon=True, name="postilla-sveglia").start()
        _sveglia_windows = fine
    elif not attiva and _sveglia_windows is not None:
        _sveglia_windows.set()
        _sveglia_windows = None
    return _sveglia_windows is not None


def cartella_app() -> Path:
    """La cartella di Postilla (quella con `app/`, `.venv/`, `Libreria/`…)."""
    return Path(__file__).resolve().parent.parent


def pythonw() -> Path:
    """Il Python dell'app che parte senza finestra nera (Windows); altrove il Python normale dell'app."""
    venv = cartella_app() / ".venv"
    if WINDOWS:
        return venv / "Scripts" / "pythonw.exe"
    return venv / "bin" / "python"


def prepara_uscite(nome_registro: str) -> None:
    """Avviata senza finestra (pythonw su Windows), l'app non ha dove scrivere i messaggi: li mando nel registro
    `logs/<nome_registro>`, come fa launchd sul Mac con StandardOutPath."""
    if sys.stdout is not None and sys.stderr is not None:
        return
    cartella = cartella_app() / "logs"
    try:
        cartella.mkdir(exist_ok=True)
        f = open(cartella / nome_registro, "a", encoding="utf-8", buffering=1)
    except OSError:
        f = open(os.devnull, "w")
    if sys.stdout is None:
        sys.stdout = f
    if sys.stderr is None:
        sys.stderr = f
