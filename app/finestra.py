"""Apre ABA Libreria in una finestra nativa del Mac (pywebview + server locale).

Chiudendo la finestra si chiude anche il server. Se l'app è già aperta,
apre solo un'altra finestra sullo stesso server.
"""

import sys
import threading
import time
from pathlib import Path

import requests
import webview

QUI = Path(__file__).resolve().parent
sys.path.insert(0, str(QUI))
import server  # noqa: E402

URL = f"http://127.0.0.1:{server.PORTA}/"


def gia_attivo(attesa: float = 1) -> bool:
    try:
        return requests.get(URL + "api/stato", timeout=attesa).json().get("app") == "ABA Libreria"
    except Exception:
        return False


def porta_occupata() -> bool:
    """La porta dell'app è già presa (di solito dall'app tenuta accesa in sottofondo, magari un po' lenta)."""
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", server.PORTA)) == 0


def icona_dock() -> None:
    """Mostra l'icona dell'app nel Dock (altrimenti comparirebbe quella di Python)."""
    try:
        from AppKit import NSApplication, NSImage
        img = NSImage.alloc().initWithContentsOfFile_(str(QUI / "static" / "icona.png"))
        if img:
            NSApplication.sharedApplication().setApplicationIconImage_(img)
    except Exception:
        pass


# Testi della finestra in italiano (il resto lo traduce già macOS)
ITALIANO = {
    "global.quitConfirmation": "Postilla sta ancora lavorando (per esempio Claude sta scrivendo un riassunto). "
                               "Se chiudi adesso, il lavoro in corso si perde. Chiudere comunque?",
    "global.quit": "Chiudi comunque",
    "global.cancel": "Annulla",
    "global.ok": "OK",
    "cocoa.menu.about": "Informazioni su Postilla",
    "cocoa.menu.hide": "Nascondi",
    "cocoa.menu.hideOthers": "Nascondi altre",
    "cocoa.menu.showAll": "Mostra tutte",
    "cocoa.menu.quit": "Esci",
    "cocoa.menu.edit": "Modifica",
    "cocoa.menu.view": "Vista",
    "cocoa.menu.cut": "Taglia",
    "cocoa.menu.copy": "Copia",
    "cocoa.menu.paste": "Incolla",
    "cocoa.menu.selectAll": "Seleziona tutto",
    "cocoa.menu.fullscreen": "Schermo intero",
}


def chiedi_prima_di_chiudere(finestra) -> None:
    """Se c'è un lavoro in corso (riassunto, download…), chiudendo la finestra l'app chiede conferma."""
    while True:
        try:
            finestra.confirm_close = server.lavori_in_corso()
        except Exception:
            pass
        time.sleep(1)


def main() -> None:
    # Se l'app è già accesa in sottofondo uso quella, anche quando il Mac è carico e risponde lenta:
    # prima la finestra provava ad avviarne una seconda, si scontrava con la prima e restava ferma
    # fino a due minuti senza mostrare nulla.
    if not gia_attivo(attesa=5) and not porta_occupata():
        threading.Thread(target=server.avvia, daemon=True).start()
        fine = time.monotonic() + 15
        while time.monotonic() < fine and not gia_attivo():
            time.sleep(0.2)
    finestra = webview.create_window("Postilla", URL, width=1380, height=900, min_size=(960, 640),
                                     background_color="#f6f5f2", text_select=True, localization=ITALIANO)
    threading.Thread(target=chiedi_prima_di_chiudere, args=(finestra,), daemon=True).start()
    webview.start(icona_dock, private_mode=False, localization=ITALIANO)


if __name__ == "__main__":
    main()
