"""Taccuino sull'iPad collegato come secondo schermo del Mac (Sidecar).

Quando l'iPad fa da schermo esteso, l'app può aprire lì lo Studio in una sua finestra
a tutto schermo: la Apple Pencil scrive come una tavoletta grafica del Mac, con la pressione.
Tutto gira dentro la finestra dell'app (pywebview): il server e gli appunti sono gli stessi
dello Studio, quindi i segni fatti qui si ritrovano anche sul Mac e dall'iPad via Safari.

Due pezzi:
- `Ponte`: i comandi che le pagine possono chiamare (c'è l'iPad? apri lì questo articolo).
- `installa_penna()`: legge la pressione della Pencil dagli eventi del Mac e la passa alla pagina,
  perché nelle pagine web del Mac la penna arriva come un mouse, senza pressione.
"""

from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path

TITOLO = "ABA Libreria · Taccuino sull'iPad"
LOG = Path(__file__).resolve().parent.parent / "logs" / "sidecar.log"

_finestra = None            # la finestra del taccuino, se aperta
_monitor = None
_viste: dict = {}          # numero della finestra → la sua WKWebView

# Tipi di evento del Mac (NSEventType) e sottotipo "tavoletta"
SINISTRO_GIU, SINISTRO_SU, TRASCINA, TAVOLETTA_PUNTO, VICINANZA = 1, 2, 6, 23, 24
SOTTOTIPO_TAVOLETTA = 1
CLIC_ALTRI = (3, 4, 25, 26, 27)                 # clic destro e altri tasti
GESTI = (18, 19, 20, 22, 29, 30, 31, 32)        # rotazione, gesti, scorrimento, zoom, swipe


def registra(evento: str, **dati) -> None:
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        riga = {"ora": time.strftime("%Y-%m-%d %H:%M:%S"), "evento": evento, **dati}
        with LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps(riga, ensure_ascii=False) + "\n")
    except Exception:
        pass


def e_ipad(nome: str) -> bool:
    n = (nome or "").lower()
    return "sidecar" in n or "ipad" in n


def scegli_schermo(nomi: list[str]) -> int | None:
    """Indice dello schermo dell'iPad tra quelli del Mac (il primo è sempre quello principale)."""
    for i, n in enumerate(nomi):
        if i > 0 and e_ipad(n):
            return i
    return None


def uid_da(pagina: str) -> str | None:
    """L'articolo aperto nello Studio del Mac (/studio/<uid>), se c'è."""
    m = re.match(r"^/studio/([A-Za-z0-9_-]+)/?$", pagina or "")
    return m.group(1) if m and m.group(1) != "miniatura" else None


def percorso_taccuino(uid: str) -> str:
    """Sull'iPad va solo il foglio degli appunti di quell'articolo: il PDF resta sul Mac."""
    return f"/studio/{uid}?solo=foglio"


def _sul_main(fn, attesa: float = 3.0):
    """Esegue `fn` nel thread principale di AppKit e ne restituisce il risultato."""
    from PyObjCTools import AppHelper
    if threading.current_thread() is threading.main_thread():
        return fn()
    esito, fatto = {}, threading.Event()

    def corri():
        try:
            esito["r"] = fn()
        except Exception as x:   # noqa: BLE001
            esito["e"] = x
        fatto.set()

    AppHelper.callAfter(corri)
    fatto.wait(attesa)
    if "e" in esito:
        raise esito["e"]
    return esito.get("r")


def nomi_schermi() -> list[str]:
    from AppKit import NSScreen
    return _sul_main(lambda: [str(s.localizedName()) for s in NSScreen.screens()]) or []


def _finestra_aperta() -> bool:
    import webview
    return _finestra is not None and _finestra in webview.windows


_segue = {"uid": None, "pagina": 0}   # l'articolo e la pagina che il Mac sta leggendo
_uid_taccuino = None                 # l'articolo del foglio aperto sull'iPad


def _js(finestra, codice: str) -> None:
    try:
        finestra.run_js(codice)
    except Exception as x:   # noqa: BLE001
        registra("errore", dove="js", errore=str(x))


def _al_mac(codice: str) -> None:
    """Esegue `codice` nelle finestre dell'app sul Mac (tutte tranne il taccuino)."""
    import webview
    for w in list(webview.windows):
        if w is not _finestra:
            _js(w, codice)


def _quando_chiuso() -> None:
    global _finestra, _uid_taccuino
    _finestra = None
    _uid_taccuino = None
    registra("chiuso")
    _al_mac("window.__sganciato&&window.__sganciato(false)")   # il foglio torna accanto al PDF


class Ponte:
    """I comandi che le pagine dell'app chiamano con window.pywebview.api.*"""

    def __init__(self, ruolo: str, base_url: str):
        self.ruolo = ruolo           # "mac" (finestra principale) o "ipad" (il taccuino)
        self.base_url = base_url.rstrip("/")

    def ipad(self) -> dict:
        try:
            nomi = nomi_schermi()
        except Exception as x:   # noqa: BLE001
            return {"collegato": False, "errore": str(x), "qui": self.ruolo}
        i = scegli_schermo(nomi)
        return {"collegato": i is not None, "nome": nomi[i] if i is not None else "",
                "aperto": _finestra_aperta(), "qui": self.ruolo}

    def pagina_mac(self, uid: str, pagina: int) -> dict:
        """Lo Studio sul Mac ha cambiato pagina (o articolo): il foglio sull'iPad lo segue."""
        global _uid_taccuino
        if self.ruolo != "mac":
            return {"ok": False}
        _segue.update(uid=uid, pagina=int(pagina))
        if not _finestra_aperta():
            return {"ok": True, "sganciato": False}
        if uid != _uid_taccuino:
            _uid_taccuino = uid
            _finestra.load_url(self.base_url + percorso_taccuino(uid))
        else:
            _js(_finestra, f"window.__segui&&window.__segui({int(pagina)})")
        return {"ok": True, "sganciato": True}

    def pagina_attuale(self) -> dict:
        """Il foglio sull'iPad, appena pronto, chiede quale pagina sta leggendo il Mac."""
        return dict(_segue)

    def apri_su_ipad(self, pagina: str = "") -> dict:
        global _finestra, _uid_taccuino
        import webview
        uid = uid_da(pagina) or _segue["uid"]
        if not uid:
            return {"ok": False, "messaggio": "Apri prima un articolo nello Studio: sull'iPad va il suo foglio degli appunti."}
        nomi = nomi_schermi()
        i = scegli_schermo(nomi)
        if i is None:
            return {"ok": False, "messaggio": "Non vedo l'iPad come schermo del Mac. "
                    "Collegalo da Centro di Controllo → Duplica schermo → il tuo iPad (come schermo separato)."}
        url = self.base_url + percorso_taccuino(uid)
        _uid_taccuino = uid
        if _finestra_aperta():
            _finestra.load_url(url)
            _sul_main(lambda: _finestra.native.makeKeyAndOrderFront_(None))
            registra("riapri", url=url)
        else:
            schermi = webview.screens
            s = schermi[i] if i < len(schermi) else None
            kw = {"screen": s, "width": int(s.width), "height": int(s.height)} if s else {}
            _finestra = webview.create_window(TITOLO, url, background_color="#f6f5f2", text_select=False,
                                              frameless=True, easy_drag=False, js_api=Ponte("ipad", self.base_url), **kw)
            _finestra.events.closed += _quando_chiuso
            registra("apri", url=url, schermo=nomi[i], schermi=nomi)
        _al_mac("window.__sganciato&&window.__sganciato(true)")
        return {"ok": True, "messaggio": "Il foglio degli appunti è sull'iPad"}

    def chiudi_ipad(self) -> dict:
        f = _finestra
        if f is not None:
            registra("chiudi", da=self.ruolo)
            threading.Thread(target=f.destroy, daemon=True).start()
        return {"ok": True}


def _webview_di(vista):
    """La WKWebView dentro una finestra (pywebview usa una sua sottoclasse, «WebKitHost»)."""
    from WebKit import WKWebView
    if vista is None:
        return None
    if vista.isKindOfClass_(WKWebView):
        return vista
    for s in vista.subviews() or []:
        r = _webview_di(s)
        if r is not None:
            return r
    return None


def _e_taccuino(w) -> bool:
    """L'evento è nella finestra del taccuino sull'iPad? Solo lì si scarta il palmo:
    la finestra dell'app sul Mac non va mai toccata (trackpad e mouse devono funzionare come sempre)."""
    f = _finestra
    if w is None or f is None or getattr(f, "native", None) is None:
        return False
    try:
        return int(w.windowNumber()) == int(f.native.windowNumber())
    except Exception:   # noqa: BLE001
        return False


def _vista_di(w):
    if w is None:
        return None
    n = int(w.windowNumber())
    wk = _viste.get(n)
    if wk is None:
        wk = _viste[n] = _webview_di(w.contentView())
    return wk


def installa_penna() -> None:
    """Da chiamare nel thread principale, una volta.

    Con Sidecar la Pencil arriva al Mac come una tavoletta: eventi del mouse con sottotipo
    «tavoletta», la pressione (0-1) e l'inclinazione. La pagina web invece la riceve come un mouse
    senza pressione. Qui:
    - passiamo la pressione alla pagina con window.__penna(pressione, incl_x, incl_y, tipo);
    - nella finestra del taccuino scartiamo il palmo: clic che non vengono dalla Pencil, e scorrimenti
      o zoom con le dita mentre la Pencil è vicina allo schermo.
    """
    global _monitor
    if _monitor is not None:
        return
    from AppKit import NSEvent
    maschera = 0
    for t in (SINISTRO_GIU, SINISTRO_SU, TRASCINA, TAVOLETTA_PUNTO, VICINANZA, *CLIC_ALTRI, *GESTI):
        maschera |= 1 << t
    stato = {"vicina": False, "ultima": 0.0, "visti": {}}

    def diagnosi(t, sub, **dati):
        chiave = f"{t}/{sub}"
        n = stato["visti"].get(chiave, 0)
        if n < 6:
            stato["visti"][chiave] = n + 1
            registra("evento", tipo=t, sottotipo=sub, **dati)

    def gestore(e):
        try:
            t = int(e.type())
            w = e.window()
            taccuino = _e_taccuino(w)
            ora = time.monotonic()
            if t == VICINANZA:
                stato["vicina"] = bool(e.isEnteringProximity())
                stato["ultima"] = ora
                diagnosi(t, -1, entra=stato["vicina"], taccuino=taccuino)
                wk = _vista_di(w)
                if wk is not None:   # la pagina sa che la Pencil è vicina: il clic che arriva scrive, non sfoglia
                    wk.evaluateJavaScript_completionHandler_(
                        f"window.__penna&&window.__penna(0,{1 if stato['vicina'] else 0},0,{VICINANZA})", None)
                return e
            try:
                sub = int(e.subtype()) if t in (SINISTRO_GIU, SINISTRO_SU, TRASCINA, *CLIC_ALTRI) else -1
            except Exception:   # noqa: BLE001
                sub = -1
            penna = t == TAVOLETTA_PUNTO or sub == SOTTOTIPO_TAVOLETTA
            if not penna:
                diagnosi(t, sub, taccuino=taccuino, vicina=stato["vicina"])
                if not taccuino:
                    return e
                if t in GESTI:
                    # le dita scorrono e ingrandiscono, ma non mentre si scrive (il palmo appoggiato)
                    if stato["vicina"] or ora - stato["ultima"] < 0.8:
                        return None
                    return e
                return None                    # clic non della Pencil sul taccuino: è il palmo (o un dito)
            stato["ultima"] = ora
            p = 0.0 if t == SINISTRO_SU else float(e.pressure())
            try:
                tl = e.tilt()
                tx, ty = round(tl.x, 2), round(tl.y, 2)
            except Exception:   # noqa: BLE001
                tx = ty = 0
            wk = _vista_di(w)
            if wk is not None:
                wk.evaluateJavaScript_completionHandler_(
                    f"window.__penna&&window.__penna({p:.3f},{tx},{ty},{t})", None)
            diagnosi(t, sub, pressione=round(p, 3), taccuino=taccuino, pagina=wk is not None)
        except Exception as x:   # noqa: BLE001
            registra("errore", dove="penna", errore=str(x))
        return e

    _monitor = NSEvent.addLocalMonitorForEventsMatchingMask_handler_(maschera, gestore)
