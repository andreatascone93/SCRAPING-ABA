"""Protezioni del server locale: un sito qualunque aperto nel browser non deve poter comandare ABA Libreria.

L'app è un piccolo server web su `127.0.0.1`. Un sito aperto nel browser potrebbe provare a mandargli
richieste (per esempio per cambiare la cartella della libreria). Due controlli lo impediscono:

- il nome con cui il server viene chiamato deve essere quello del Mac stesso (`127.0.0.1`, `localhost`):
  così un sito non può farsi passare per l'app cambiando il proprio indirizzo ("DNS rebinding").
  Chi arriva con un altro nome è "da fuori" e deve passare dalla portineria di `accesso.py`;
- le richieste che modificano qualcosa (tutto tranne GET/HEAD/OPTIONS) devono partire dalle pagine dell'app:
  il browser lo dichiara nelle intestazioni `Origin` e `Sec-Fetch-Site`, e un sito non può falsificarle.

La decisione su ogni richiesta la prende `accesso.controlla`, che usa queste funzioni.
"""

from __future__ import annotations

from urllib.parse import urlsplit

# Nomi con cui il Mac chiama sé stesso ("testserver" è quello usato dalle prove automatiche)
OSPITI_LOCALI = {"127.0.0.1", "localhost", "::1", "testserver"}
METODI_SICURI = ("GET", "HEAD", "OPTIONS")


def ospite(intestazione: str) -> str:
    """'127.0.0.1:8510' → '127.0.0.1'; '[::1]:8510' → '::1'."""
    h = (intestazione or "").strip().lower()
    if h.startswith("["):
        return h[1:].split("]")[0]
    return h.rsplit(":", 1)[0] if ":" in h else h


def ospite_locale(intestazioni) -> bool:
    return ospite(intestazioni.get("host", "")) in OSPITI_LOCALI


def stessa_origine(intestazioni, indirizzo: str = "") -> bool:
    """Vero se la richiesta parte da una pagina dell'app (o da un programma che non è un browser).

    `indirizzo` è l'indirizzo pubblico dell'app, se c'è l'accesso da fuori casa.
    """
    if intestazioni.get("sec-fetch-site", "") == "cross-site":
        return False
    origine = intestazioni.get("origin")
    if not origine:
        return True     # i browser la mandano sempre con POST da un'altra pagina; chi non la manda non è un browser
    buone = {(intestazioni.get("host") or "").lower()}
    if indirizzo:
        buone.add(indirizzo.lower())
    return urlsplit(origine).netloc.lower() in buone
