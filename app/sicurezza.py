"""Protezioni del server locale: risponde solo alle pagine di ABA Libreria aperte su questo Mac.

L'app è un piccolo server web su `127.0.0.1:8510`. Un sito qualunque aperto nel browser potrebbe provare a
mandargli richieste (per esempio per cambiare la cartella della libreria). Due controlli lo impediscono:

- il nome con cui il server viene chiamato deve essere quello del Mac stesso (`127.0.0.1`, `localhost`):
  così un sito non può farsi passare per l'app cambiando il proprio indirizzo ("DNS rebinding");
- le richieste che modificano qualcosa (tutto tranne GET/HEAD/OPTIONS) devono partire dalle pagine dell'app:
  il browser lo dichiara nelle intestazioni `Origin` e `Sec-Fetch-Site`, e un sito non può falsificarle.
"""

from __future__ import annotations

from urllib.parse import urlsplit

# Nomi con cui il Mac chiama sé stesso ("testserver" è quello usato dalle prove automatiche)
OSPITI_LOCALI = {"127.0.0.1", "localhost", "::1", "testserver"}
METODI_SICURI = ("GET", "HEAD", "OPTIONS")


class Rifiutata(Exception):
    """Il motivo, in italiano, per cui una richiesta non viene accettata."""


def _ospite(intestazione: str) -> str:
    """'127.0.0.1:8510' → '127.0.0.1'; '[::1]:8510' → '::1'."""
    h = (intestazione or "").strip().lower()
    if h.startswith("["):
        return h[1:].split("]")[0]
    return h.rsplit(":", 1)[0] if ":" in h else h


def ospite_locale(intestazioni) -> bool:
    return _ospite(intestazioni.get("host", "")) in OSPITI_LOCALI


def stessa_origine(intestazioni) -> bool:
    """Vero se la richiesta parte da una pagina dell'app (o da un programma che non è un browser)."""
    if intestazioni.get("sec-fetch-site", "") == "cross-site":
        return False
    origine = intestazioni.get("origin")
    if not origine:
        return True     # i browser la mandano sempre con POST da un'altra pagina; chi non la manda non è un browser
    return urlsplit(origine).netloc.lower() == (intestazioni.get("host") or "").lower()


def controlla(intestazioni, metodo: str) -> None:
    """Solleva `Rifiutata` se la richiesta non arriva dalle pagine dell'app su questo Mac."""
    if not ospite_locale(intestazioni):
        raise Rifiutata("ABA Libreria risponde solo dal Mac su cui è installata.")
    if metodo.upper() not in METODI_SICURI and not stessa_origine(intestazioni):
        raise Rifiutata("Questa richiesta arriva da un'altra pagina, non da ABA Libreria.")
