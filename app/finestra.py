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


def gia_attivo() -> bool:
    try:
        return requests.get(URL + "api/stato", timeout=1).json().get("app") == "ABA Libreria"
    except Exception:
        return False


def icona_dock() -> None:
    """Mostra l'icona dell'app nel Dock (altrimenti comparirebbe quella di Python)."""
    try:
        from AppKit import NSApplication, NSImage
        img = NSImage.alloc().initWithContentsOfFile_(str(QUI / "static" / "icona.png"))
        if img:
            NSApplication.sharedApplication().setApplicationIconImage_(img)
    except Exception:
        pass


def main() -> None:
    if not gia_attivo():
        threading.Thread(target=server.avvia, daemon=True).start()
        for _ in range(100):
            if gia_attivo():
                break
            time.sleep(0.1)
    webview.create_window("ABA Libreria", URL, width=1380, height=900, min_size=(960, 640),
                          background_color="#f6f5f2", text_select=True)
    webview.start(icona_dock, private_mode=False)


if __name__ == "__main__":
    main()
