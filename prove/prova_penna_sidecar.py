"""Prova: cosa arriva dalla Apple Pencil (via Sidecar) a una finestra dell'app sul Mac.
Apre una finestra bianca sullo schermo dell'iPad; scrivi qualche tratto e chiudi (⌘W o pulsante rosso).
Scrive il risultato in ~/ABA Libreria/logs/prova-sidecar.log
"""
import json
from pathlib import Path

import webview
from AppKit import NSScreen
from PyObjCTools import AppHelper

LOG = Path.home() / "ABA Libreria" / "logs" / "prova-sidecar.log"
LOG.parent.mkdir(parents=True, exist_ok=True)
NATIVI = []

HTML = """<!doctype html><html><body style="margin:0;background:#fff;font:22px -apple-system;overflow:hidden">
<div style="padding:14px 18px">Prova Pencil: scrivi qualche parola qui sotto, premendo piano e forte. Poi chiudi la finestra.</div>
<canvas id=c style="position:absolute;left:0;top:60px;width:100%;height:calc(100% - 60px);touch-action:none"></canvas>
<script>
const c=document.getElementById('c'),x=c.getContext('2d');
c.width=c.clientWidth*devicePixelRatio;c.height=c.clientHeight*devicePixelRatio;x.scale(devicePixelRatio,devicePixelRatio);
let giu=false,ult=null,ev=[];
function log(e){ if(ev.length<300) ev.push([e.type,e.pointerType,+(e.pressure||0).toFixed(3),e.tiltX,e.tiltY,Math.round(e.timeStamp),e.getCoalescedEvents?e.getCoalescedEvents().length:-1,window.__np??null]); }
c.addEventListener('pointerdown',e=>{giu=true;ult=[e.offsetX,e.offsetY];log(e)});
c.addEventListener('pointermove',e=>{log(e);if(!giu)return;const p=window.__np!=null?window.__np:(e.pressure||0.5);
 x.lineWidth=0.8+6*p;x.lineCap='round';x.beginPath();x.moveTo(ult[0],ult[1]);x.lineTo(e.offsetX,e.offsetY);x.stroke();ult=[e.offsetX,e.offsetY]});
c.addEventListener('pointerup',e=>{giu=false;log(e);window.pywebview.api.salva(ev);ev=[]});
</script></body></html>"""


class Api:
    def salva(self, ev):
        with LOG.open("a") as f:
            f.write(json.dumps({"js": ev}) + "\n")


def trova_webview(v):
    if v.className().startswith("WKWebView") or "WKWebView" in str(v.className()):
        return v
    for s in v.subviews() or []:
        r = trova_webview(s)
        if r is not None:
            return r
    return None


def installa_monitor():
    from AppKit import NSEvent
    tipi = [1, 2, 5, 6, 23, 24, 34]
    maschera = 0
    for t in tipi:
        maschera |= 1 << t

    def gestore(e):
        try:
            t = int(e.type())
            r = {"t": t, "ts": round(e.timestamp(), 4)}
            try:
                r["sub"] = int(e.subtype())
            except Exception:
                pass
            try:
                r["p"] = round(float(e.pressure()), 3)
            except Exception:
                pass
            if t == 23:
                try:
                    tl = e.tilt()
                    r["tilt"] = [round(tl.x, 2), round(tl.y, 2)]
                except Exception:
                    pass
            if t == 24:
                try:
                    r["entra"] = bool(e.isEnteringProximity())
                    r["punta"] = int(e.pointingDeviceType())
                except Exception:
                    pass
            if len(NATIVI) < 600:
                NATIVI.append(r)
            if "p" in r and t in (1, 6, 23):
                w = e.window()
                wk = trova_webview(w.contentView()) if w else None
                if wk is not None:
                    wk.evaluateJavaScript_completionHandler_(f"window.__np={r['p']}", None)
        except Exception as x:
            NATIVI.append({"errore": str(x)})
        return e

    NSEvent.addLocalMonitorForEventsMatchingMask_handler_(maschera, gestore)


def chiusa():
    with LOG.open("a") as f:
        f.write(json.dumps({"nativi": NATIVI}) + "\n")


def main():
    nomi = [str(s.localizedName()) for s in NSScreen.screens()]
    idx = next((i for i, n in enumerate(nomi) if "sidecar" in n.lower() or "ipad" in n.lower()), None)
    with LOG.open("a") as f:
        f.write(json.dumps({"schermi": nomi, "scelto": idx, "pywebview_screens": [str(s) for s in webview.screens]}) + "\n")
    kw = {}
    if idx is not None and idx < len(webview.screens):
        s = webview.screens[idx]
        kw = {"screen": s, "width": s.width, "height": s.height}
    f = webview.create_window("Prova Pencil", html=HTML, js_api=Api(), **kw)
    f.events.closed += chiusa
    webview.start(lambda: AppHelper.callAfter(installa_monitor))


if __name__ == "__main__":
    main()
