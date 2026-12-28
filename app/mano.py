"""La mano animata di «Mani e voce»: quando c'è la registrazione della voce ma nessun video delle mani, il foglio e
la mano che scrive li disegna Postilla.

Dallo script e dai tempi della voce esce un video muto, lungo quanto il montato: un foglio sul tavolo visto dall'alto
e una mano con il pennarello che scrive in stampatello il titolo, le parole chiave e gli schemi delle scene. Ogni
parola comincia a scriversi quando viene detta (se nelle battute c'è), e una scena finisce di disegnarsi prima che
cominci la prossima. Quando sul foglio non c'è più posto se ne prende uno nuovo.

Tre pezzi, dal più astratto al più concreto:
- `fogli(scene)`: che cosa si scrive e dove (solo conti: niente immagini, si prova senza ffmpeg);
- `tempi(...)`: quando si scrive ogni cosa;
- `rendi(...)`: i fotogrammi, mandati a ffmpeg uno alla volta.

Le lettere sono fatte di tratti (non c'è un carattere da installare): per questo si possono scrivere un po' alla
volta, seguendo la punta del pennarello.
"""
from __future__ import annotations

import hashlib
import json
import math
import random
import re
import subprocess
import unicodedata
from pathlib import Path

W, H, FPS = 1080, 1920, 30
VERSIONE = 2                                   # cambia quando cambia il disegno: i video già fatti si rifanno
INCHIOSTRO, CORALLO = (28, 26, 34), (226, 88, 70)
X0, X1 = 130, 950                              # i margini di quello che si scrive
Y0, Y1 = 360, 1215                             # dall'alto del foglio a sopra i sottotitoli
Y_CHIUSURA = 500                               # la chiusura lascia in alto il posto al cartellino di fonti e firma
FUORI = (1230.0, 2060.0)                       # dove sta la punta quando la mano è fuori dall'inquadratura
VELOCITA = 1500.0                              # punti al secondo con la punta sul foglio
CAMBIO = .45                                   # quanto dura il cambio di foglio
FOGLIO = (62, 286, 956, 1352)                  # x, y, larghezza, altezza del foglio sul tavolo


# ---- le lettere ---------------------------------------------------------------------------------------------------
def _arco(cx, cy, rx, ry, a0, a1, n=14):
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)), cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n)))
            for i in range(n + 1)]


_PUNTO = [(.07, .96), (.08, 1.0)]
LETTERE: dict[str, tuple[float, list]] = {
    "A": (.62, [[(0, 1), (.31, 0), (.62, 1)], [(.12, .62), (.5, .62)]]),
    "B": (.57, [[(0, 1), (0, 0)], [(0, 0), (.28, 0)] + _arco(.28, .24, .24, .24, -90, 90, 8) + [(0, .48)],
                [(0, .48), (.3, .48)] + _arco(.3, .74, .27, .26, -90, 90, 8) + [(0, 1)]]),
    "C": (.62, [_arco(.34, .5, .32, .5, -50, -310)]),
    "D": (.58, [[(0, 1), (0, 0)], [(0, 0), (.2, 0)] + _arco(.22, .5, .36, .5, -90, 90, 10) + [(0, 1)]]),
    "E": (.55, [[(.55, 0), (0, 0), (0, 1), (.55, 1)], [(0, .5), (.42, .5)]]),
    "F": (.55, [[(.55, 0), (0, 0), (0, 1)], [(0, .5), (.42, .5)]]),
    "G": (.68, [_arco(.34, .5, .32, .5, -50, -335) + [(.66, .55), (.38, .55)]]),
    "H": (.56, [[(0, 0), (0, 1)], [(.56, 0), (.56, 1)], [(0, .5), (.56, .5)]]),
    "I": (.2, [[(.1, 0), (.1, 1)]]),
    "J": (.44, [[(.42, 0), (.42, .7)] + _arco(.21, .7, .21, .3, 0, 180, 8)]),
    "K": (.56, [[(0, 0), (0, 1)], [(.54, 0), (0, .58)], [(.2, .42), (.56, 1)]]),
    "L": (.5, [[(0, 0), (0, 1), (.5, 1)]]),
    "M": (.7, [[(0, 1), (0, 0), (.35, .7), (.7, 0), (.7, 1)]]),
    "N": (.58, [[(0, 1), (0, 0), (.58, 1), (.58, 0)]]),
    "O": (.67, [_arco(.34, .5, .33, .5, -100, -460, 20)]),
    "P": (.56, [[(0, 1), (0, 0)], [(0, 0), (.28, 0)] + _arco(.28, .26, .27, .26, -90, 90, 8) + [(0, .52)]]),
    "Q": (.68, [_arco(.34, .5, .33, .5, -100, -460, 20), [(.42, .72), (.7, 1.05)]]),
    "R": (.58, [[(0, 1), (0, 0)], [(0, 0), (.3, 0)] + _arco(.3, .25, .28, .25, -90, 90, 8) + [(0, .5)], [(.25, .5), (.58, 1)]]),
    "S": (.58, [_arco(.31, .25, .27, .25, -30, -270, 10) + _arco(.31, .75, .29, .25, -90, 150, 10)]),
    "T": (.6, [[(0, 0), (.6, 0)], [(.3, 0), (.3, 1)]]),
    "U": (.6, [[(0, 0), (0, .65)] + _arco(.3, .65, .3, .35, 180, 0, 8) + [(.6, 0)]]),
    "V": (.6, [[(0, 0), (.3, 1), (.6, 0)]]),
    "W": (.8, [[(0, 0), (.2, 1), (.4, .25), (.6, 1), (.8, 0)]]),
    "X": (.58, [[(0, 0), (.58, 1)], [(.58, 0), (0, 1)]]),
    "Y": (.6, [[(0, 0), (.3, .5), (.6, 0)], [(.3, .5), (.3, 1)]]),
    "Z": (.58, [[(0, 0), (.58, 0), (0, 1), (.58, 1)]]),
    "0": (.56, [_arco(.28, .5, .27, .5, -90, -450, 18)]),
    "1": (.32, [[(.04, .26), (.25, 0), (.25, 1)]]),
    "2": (.56, [_arco(.28, .27, .26, .27, -170, 40, 10) + [(0, 1), (.56, 1)]]),
    "3": (.54, [_arco(.26, .25, .25, .25, -150, 90, 9) + _arco(.26, .74, .28, .26, -90, 150, 9)]),
    "4": (.58, [[(.42, 1), (.42, 0), (0, .68), (.58, .68)]]),
    "5": (.55, [[(.5, 0), (.07, 0), (.07, .45)] + _arco(.25, .68, .28, .3, -130, 150, 10)]),
    "6": (.56, [[(.48, .04), (.2, .3), (.04, .64)] + _arco(.29, .7, .25, .3, 180, -180, 14)]),
    "7": (.56, [[(0, 0), (.56, 0), (.2, 1)]]),
    "8": (.54, [_arco(.27, .25, .23, .25, 90, -270, 12) + _arco(.27, .75, .27, .25, -90, 270, 12)]),
    "9": (.56, [_arco(.28, .3, .25, .3, 0, -360, 14) + [(.52, .6), (.3, 1)]]),
    ".": (.14, [_PUNTO]),
    ",": (.16, [[(.1, .92), (.04, 1.12)]]),
    ":": (.14, [[(.07, .4), (.08, .44)], _PUNTO]),
    ";": (.16, [[(.09, .4), (.1, .44)], [(.1, .92), (.04, 1.12)]]),
    "?": (.5, [_arco(.25, .25, .24, .25, -170, 90, 9) + [(.25, .7)], [(.25, .96), (.26, 1.0)]]),
    "!": (.16, [[(.08, 0), (.08, .68)], _PUNTO]),
    "'": (.14, [[(.09, 0), (.05, .22)]]),
    "-": (.45, [[(.05, .55), (.4, .55)]]),
    "(": (.24, [_arco(.32, .5, .26, .6, -125, -235, 8)]),
    ")": (.24, [_arco(-.08, .5, .26, .6, -55, 55, 8)]),
    "/": (.4, [[(.4, 0), (0, 1)]]),
    "%": (.62, [[(.52, 0), (.1, 1)], _arco(.12, .2, .11, .17, 0, 360, 8), _arco(.5, .8, .11, .17, 0, 360, 8)]),
    "+": (.5, [[(.05, .55), (.45, .55)], [(.25, .35), (.25, .75)]]),
    "=": (.5, [[(.05, .42), (.45, .42)], [(.05, .66), (.45, .66)]]),
    ">": (.6, [[(0, .55), (.6, .55)], [(.42, .4), (.6, .55), (.42, .7)]]),          # la freccia «→»
}
_UGUALI = {"’": "'", "‘": "'", "`": "'", "–": "-", "—": "-", "→": ">", "×": "X"}
SPAZIO, STACCO = .62, .22                      # lo spazio tra le parole e tra le lettere, in altezze


def _lettere(parola: str) -> list[tuple[str, str]]:
    """Le lettere che si sanno scrivere, in maiuscolo, ognuna con il suo accento («` » grave, «´» acuto) se c'è."""
    out = []
    for c in unicodedata.normalize("NFD", parola.upper()):
        c = _UGUALI.get(c, c)
        if c == "\u0300" and out:
            out[-1] = (out[-1][0], "`")
        elif c == "\u0301" and out:
            out[-1] = (out[-1][0], "´")
        elif c in LETTERE:
            out.append((c, ""))
    return out


def larghezza(parola: str, h: float) -> float:
    ll = _lettere(parola)
    return (sum(LETTERE[c][0] for c, _ in ll) + STACCO * max(0, len(ll) - 1)) * h


def norma(parola: str) -> str:
    s = unicodedata.normalize("NFD", parola.lower())
    return re.sub(r"[^a-z0-9]", "", "".join(c for c in s if not unicodedata.combining(c)))


class _Penna:
    """Fa i tratti come li farebbe una mano: punti fitti, righe che tremano appena, lettere mai uguali. Con lo stesso
    seme rifà lo stesso disegno."""

    def __init__(self, seme: str):
        self.r = random.Random(seme)

    def fitto(self, punti, passo=5.0):
        out = [punti[0]]
        for a, b in zip(punti, punti[1:]):
            n = max(1, int(math.dist(a, b) / passo))
            out += [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(1, n + 1)]
        f1, f2, amp = self.r.uniform(0, 6), self.r.uniform(0, 6), self.r.uniform(.7, 1.5)
        return [(round(x + amp * math.sin(f1 + i * .21), 1), round(y + amp * math.sin(f2 + i * .17), 1)) for i, (x, y) in enumerate(out)]

    def parola(self, parola: str, x: float, y: float, h: float) -> list:
        tratti = []
        for c, accento in _lettere(parola):
            w, tt = LETTERE[c]
            dy, sc, inc = self.r.uniform(-.04, .04) * h, self.r.uniform(.95, 1.04), self.r.uniform(-.06, .03)
            for t in tt:
                tratti.append(self.fitto([(x + (px + inc * (1 - py)) * h * sc, y + dy + py * h * sc) for px, py in t]))
            if accento:
                cx = w / 2
                a, b = ((cx - .12, -.3), (cx + .04, -.12)) if accento == "`" else ((cx + .12, -.3), (cx - .04, -.12))
                tratti.append(self.fitto([(x + a[0] * h, y + a[1] * h), (x + b[0] * h, y + b[1] * h)]))
            x += (w + STACCO) * h
        return tratti

    def riga(self, x0, y0, x1, y1):
        return self.fitto([(x0, y0 + self.r.uniform(-3, 3)), (x1, y1 + self.r.uniform(-3, 3))])

    def riquadro(self, x, y, w, h):
        j = lambda: self.r.uniform(-3, 3)  # noqa: E731
        return [self.fitto([(x, y), (x + w, y + j())]), self.fitto([(x + w, y), (x + w + j(), y + h)]),
                self.fitto([(x + w, y + h), (x, y + h + j())]), self.fitto([(x, y + h), (x + j(), y - 3)])]

    def freccia_giu(self, x, y0, y1):
        a = min(22.0, (y1 - y0) * .5)
        return [self.fitto([(x, y0), (x + 2, y1)]), self.fitto([(x - a, y1 - a), (x + 2, y1), (x + a + 2, y1 - a)])]


# ---- che cosa si scrive, e dove -------------------------------------------------------------------------------------
def _a_capo(testo: str, h: float, larg: float) -> list[list[str]]:
    righe, riga, x = [], [], 0.0
    for p in testo.split():
        if not _lettere(p):
            continue
        w = larghezza(p, h)
        if riga and x + SPAZIO * h + w > larg:
            righe.append(riga)
            riga, x = [], 0.0
        x += (SPAZIO * h if riga else 0) + w
        riga.append(p)
    return righe + ([riga] if riga else [])


def _misura(testo: str, misure, larg: float, max_righe: int):
    """La misura più grande con cui il testo sta nelle righe concesse (se non ci sta mai, la più piccola)."""
    for h in misure:
        righe = _a_capo(testo, h, larg)
        if len(righe) <= max_righe and all(larghezza(p, h) <= larg for r in righe for p in r):
            return h, righe
    return misure[-1], _a_capo(testo, misure[-1], larg)


class _Blocco:
    """Gli elementi di una scena, scritti da y = 0 in giù; `alt` è quanto foglio prendono."""

    def __init__(self, penna: _Penna):
        self.p, self.el, self.alt = penna, [], 0.0

    def segno(self, tratti, colore=INCHIOSTRO, parola=""):
        if tratti:
            self.el.append({"tratti": tratti, "colore": colore, "parola": norma(parola)})

    def testo(self, testo, x, y, misure, larg, max_righe, colore=INCHIOSTRO, centro=None, inter=1.4):
        """Scrive il testo una parola per elemento (così ognuna può aspettare di essere detta); rende quanto è alto e
        quanto è larga la riga più lunga."""
        h, righe = _misura(testo, misure, larg, max_righe)
        largo = 0.0
        for k, riga in enumerate(righe):
            w = sum(larghezza(p, h) for p in riga) + SPAZIO * h * (len(riga) - 1)
            cx = x if centro is None else centro - w / 2
            for parola in riga:
                self.segno(self.p.parola(parola, cx, y + k * h * inter, h), colore, parola)
                cx += larghezza(parola, h) + SPAZIO * h
            largo = max(largo, w)
        return (len(righe) - 1) * h * inter + h if righe else 0.0, largo, h


GRAFICI = {
    "aumento": [[1, 2, 1, 2], [3, 5, 6, 7, 8, 8]],
    "calo": [[8, 7, 8, 8], [6, 4, 3, 2, 1, 1]],
    "alternanza": [[2, 3, 2], [6, 7, 8], [3, 2, 3], [7, 8, 8]],
    "burst": [[5, 6, 5], [8, 9, 6, 4, 2, 1]],
    "mantenimento": [[2, 1, 2], [5, 7, 8], [8, 7, 8]],
    "criterio_variabile": [[2, 2, 3], [4, 4, 4], [6, 6, 6], [8, 8, 8]],
}


def _titolo(b: _Blocco, s: dict) -> float:
    if not (s.get("titolo") or "").strip():
        return 0.0
    alt, largo, h = b.testo(s["titolo"], X0, 0, (58, 50, 42), X1 - X0, 2)
    b.segno([b.p.riga(X0 - 6, alt + 16, X0 + largo + 10, alt + 12)])
    return alt + 62


def _scena(s: dict, penna: _Penna) -> _Blocco:
    """Lo schema di una scena, in alto a sinistra di un foglio ideale: `fogli` lo mette al suo posto."""
    b, tipo, larg = _Blocco(penna), s.get("tipo"), X1 - X0
    voci = [v for v in s.get("voci") or [] if str(v).strip()]
    if tipo == "apertura" and (s.get("titolo") or "").strip():
        alt, largo, h = b.testo(s["titolo"], X0, 0, (92, 80, 68, 58), larg, 4)
        b.segno([b.p.riga(X0 - 8, alt + 24, X0 + largo + 12, alt + 17)])
        b.segno([b.p.riga(X0 + 4, alt + 46, X0 + largo, alt + 40)])
        b.alt = alt + 50
    elif tipo == "volto" and (s.get("scritta") or "").strip():
        alt, largo, h = b.testo(s["scritta"], X0, 0, (84, 72, 60), larg, 2, CORALLO)
        b.segno([b.p.riga(X0 - 6, alt + 20, X0 + largo + 10, alt + 14)], CORALLO)
        b.alt = alt + 24
    elif tipo == "chiusura" and (s.get("testo") or "").strip():
        alt, largo, h = b.testo(s["testo"], X0, 0, (80, 68, 58, 50), larg, 4)
        b.segno([b.p.riga(X0 - 8, alt + 24, X0 + largo + 12, alt + 17)], CORALLO)
        b.segno([b.p.riga(X0 + 4, alt + 46, X0 + largo, alt + 40)], CORALLO)
        b.alt = alt + 50
    elif tipo == "elenco" and voci:
        y = _titolo(b, s)
        for v in voci:
            b.segno([b.p.riga(X0 + 4, y + 26, X0 + 34, y + 25)], CORALLO)
            alt, _, h = b.testo(v, X0 + 62, y, (50, 42), larg - 62, 3, inter=1.42)
            y += alt + 34
        b.alt = y - 34
    elif tipo == "catena" and voci:
        y, lw = _titolo(b, s), 600
        x = (X0 + X1) / 2 - lw / 2
        for k, v in enumerate(voci):
            h, righe = _misura(v, (46, 40), lw - 60, 2)
            ah = (len(righe) - 1) * h * 1.42 + h + 44
            b.segno(b.p.riquadro(x, y, lw, ah))
            b.testo(v, x, y + 22, (h,), lw - 60, 2, centro=x + lw / 2, inter=1.42)
            y += ah
            if k < len(voci) - 1:
                b.segno(b.p.freccia_giu(x + lw / 2, y + 8, y + 46))
                y += 54
        b.alt = y
    elif tipo == "confronto" and (voci or s.get("colonne")):
        y, cw = _titolo(b, s), (larg - 44) / 2
        xs = (X0, X0 + cw + 44)
        y_alto, alt = y, 0.0
        for x, c in zip(xs, (list(s.get("colonne") or []) + ["", ""])[:2]):
            if str(c).strip():
                a, largo, h = b.testo(c, x, y, (46, 40, 34), cw, 2, CORALLO, inter=1.42)
                b.segno([b.p.riga(x - 4, y + a + 14, x + max(largo, 120) + 8, y + a + 10)], CORALLO)
                alt = max(alt, a + 44)
        y += alt
        mezzo = len(b.el)
        for k in range(0, len(voci), 2):
            alt = 0.0
            for x, v in zip(xs, voci[k:k + 2]):
                a, _, h = b.testo(v, x, y, (38, 33), cw, 3, inter=1.42)
                alt = max(alt, a)
            y += alt + 34
        b.alt = y - 34
        b.el.insert(mezzo, {"tratti": [b.p.riga(X0 + cw + 22, y_alto - 6, X0 + cw + 20, b.alt + 6)], "colore": INCHIOSTRO, "parola": ""})
    elif tipo == "matrice" and len(voci) >= 4:
        y, lato = _titolo(b, s), 170
        cw, ch = (larg - lato) / 2, 0.0
        colonne, righe = (list(s.get("colonne") or []) + ["", ""])[:2], (list(s.get("righe") or []) + ["", ""])[:2]
        alt = 0.0
        for k, c in enumerate(colonne):
            if str(c).strip():
                a, _, h = b.testo(c, 0, y, (36, 30), cw - 24, 2, CORALLO, centro=X0 + lato + cw * (k + .5), inter=1.42)
                alt = max(alt, a + 22)
        y += alt
        celle = [_misura(v, (34, 29), cw - 36, 3) for v in voci[:4]]
        alte = [(len(r) - 1) * h * 1.42 + h for h, r in celle]
        ch = max(max(alte) + 48, 150)
        b.segno([b.p.riga(X0 + lato + cw, y - 4, X0 + lato + cw - 2, y + 2 * ch + 4), b.p.riga(X0 + lato - 10, y + ch, X1, y + ch - 3)])
        for r in range(2):
            if str(righe[r]).strip():
                h, rr = _misura(righe[r], (32, 27), lato - 24, 3)
                b.testo(righe[r], X0, y + r * ch + ch / 2 - ((len(rr) - 1) * h * 1.42 + h) / 2, (h,), lato - 24, 3, CORALLO, inter=1.42)
            for c in range(2):
                k = r * 2 + c
                b.testo(voci[k], 0, y + r * ch + ch / 2 - alte[k] / 2, (celle[k][0],), cw - 36, 3,
                        centro=X0 + lato + cw * (c + .5), inter=1.42)
        b.alt = y + 2 * ch
    elif tipo == "grafico":
        y = _titolo(b, s)
        fasi = GRAFICI.get(s.get("grafico")) or GRAFICI["aumento"]
        gx, gw, gh = X0 + 40, larg - 80, 400
        b.segno([b.p.fitto([(gx, y), (gx, y + gh), (gx + gw, y + gh)]),
                 b.p.fitto([(gx - 14, y + 18), (gx, y), (gx + 14, y + 18)]), b.p.fitto([(gx + gw - 18, y + gh - 14), (gx + gw, y + gh), (gx + gw - 18, y + gh + 14)])])
        n = sum(len(f) for f in fasi)
        passo, k = (gw - 80) / max(1, n - 1 + (len(fasi) - 1) * .6), 0.0
        for j, f in enumerate(fasi):
            punti = [(gx + 40 + (k + i) * passo, y + gh - 30 - v / 9 * (gh - 70)) for i, v in enumerate(f)]
            b.segno([b.p.fitto(punti)] + [b.p.fitto(_arco(px, py, 7, 7, 0, 360, 8), 3) for px, py in punti], CORALLO)
            k += len(f) - 1 + .8
            if j < len(fasi) - 1:
                xl = gx + 40 + (k - .4) * passo
                b.segno([b.p.fitto([(xl, y + 20 + q), (xl, y + 44 + q)]) for q in range(0, gh - 50, 48)])
            k += .8
        b.alt = y + gh + 20
    return b


def fogli(scene: list[dict]) -> list[dict]:
    """Per ogni scena che scrive qualcosa: {id, foglio, elementi}. `foglio` è il numero del foglio su cui sta: una
    scena che non entra sotto quella di prima ne comincia uno nuovo, e così la chiusura."""
    out, foglio, y = [], 0, float(Y0)
    for n, s in enumerate(scene):
        b = _scena(s, _Penna(f"{n}|{json.dumps(s, sort_keys=True, ensure_ascii=False)}"))
        if not b.el:
            continue
        nuovo = out and (s.get("tipo") == "chiusura" or y + b.alt > Y1)
        if nuovo:
            foglio, y = foglio + 1, float(Y0)
        if s.get("tipo") == "chiusura":
            y = max(y, float(Y_CHIUSURA))
        k = min(1.0, (Y1 - y) / b.alt) if b.alt else 1.0          # da solo sul foglio non ci sta: si rimpicciolisce
        ox = X0 * (1 - k)
        for e in b.el:
            e["tratti"] = [[(round(ox + px * k, 1), round(y + py * k, 1)) for px, py in t] for t in e["tratti"]]
        out.append({"id": s.get("id"), "foglio": foglio, "elementi": b.el})
        y += b.alt * k + 70
    return out


# ---- quando si scrive -----------------------------------------------------------------------------------------------
def _lungo(t) -> float:
    return sum(math.dist(a, b) for a, b in zip(t, t[1:]))


def tempi(disegno: list[dict], scene_t: list[dict], parole: dict, durata: float) -> list[dict]:
    """Mette nel tempo gli elementi: [{t0, t1, tratti, colore, foglio}]. `scene_t` = [{id, t0, t1}] nel video finito,
    `parole` = {id scena: [{w, t}]}. Una parola scritta aspetta di essere detta; se la scena è troppo corta per
    scriverla al passo normale la mano va più svelta, ma finisce sempre un attimo prima della scena dopo."""
    per_id = {s["id"]: s for s in scene_t}
    out, foglio = [], -1
    for d in disegno:
        st = per_id.get(d["id"])
        if not st:
            continue
        cambio = d["foglio"] != foglio and foglio >= 0
        foglio = d["foglio"]
        da = st["t0"] + (CAMBIO + .3 if cambio else .15 if out else .55)
        a = max(da + .2, min(st["t1"], durata) - .25)
        el = d["elementi"]
        nat = [sum(_lungo(t) for t in e["tratti"]) / VELOCITA + .05 * len(e["tratti"]) + .06 for e in el]
        k = min(1.0, (a - da) / (sum(nat) or 1))
        dette, q, inizio, t = parole.get(d["id"]) or [], 0, [], da
        for e, n in zip(el, nat):
            t0 = t
            if e["parola"]:
                for j in range(q, len(dette)):
                    w = norma(dette[j]["w"])
                    if w and (w == e["parola"] or (len(w) >= 5 and w[:5] == e["parola"][:5])):
                        t0, q = max(t, dette[j]["t"] - .12), j + 1
                        break
            inizio.append(t0)
            t = t0 + n * k
        fine = a
        for i in range(len(el) - 1, -1, -1):                       # da in fondo: nessuno sfora, nessuno si accavalla
            inizio[i] = min(inizio[i], fine - nat[i] * k)
            fine = inizio[i]
        for e, n, t0 in zip(el, nat, inizio):
            out.append({"t0": round(t0, 3), "t1": round(t0 + n * k, 3), "tratti": e["tratti"], "colore": e["colore"], "foglio": d["foglio"]})
            if cambio:                                             # il foglio nuovo si posa quando comincia la scena
                out[-1]["arriva"], cambio = round(st["t0"] + .05, 3), False
    return out


def impronta(scene: list[dict], scene_t: list[dict], parole: dict, fotogrammi: int) -> str:
    dati = [VERSIONE, scene, scene_t, parole, fotogrammi]
    return hashlib.sha1(json.dumps(dati, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]


# ---- i fotogrammi ---------------------------------------------------------------------------------------------------
def _tavolo():
    """Il tavolo vuoto e il foglio (con la sua ombra e il nastro di carta) da posarci sopra."""
    from PIL import Image, ImageChops, ImageDraw, ImageFilter
    grana = Image.effect_noise((W, H), 7)
    venature = Image.effect_noise((1, H // 3), 12).resize((W, H), Image.BICUBIC).filter(ImageFilter.GaussianBlur(3))
    toni = ImageChops.add(grana, venature, 2, -64 + 6)
    tavolo = Image.merge("RGB", [toni.point(lambda v, c=c: max(0, min(255, c + (v - 128) * .5))) for c in (186, 172, 152)])
    luce = Image.new("L", (W // 8, H // 8))
    luce.putdata([int(255 * (1 - .15 * ((x / (W / 8)) * .55 + (y / (H / 8)) * .45))) for y in range(H // 8) for x in range(W // 8)])
    luce = luce.resize((W, H), Image.BILINEAR)
    px, py, pw, ph = FOGLIO
    foglio = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ombra = Image.new("L", (W // 4, H // 4), 0)
    ImageDraw.Draw(ombra).rectangle([(px + 10) // 4, (py + 14) // 4, (px + pw + 14) // 4, (py + ph + 18) // 4], fill=115)
    foglio.paste((70, 60, 50, 255), (0, 0), ombra.filter(ImageFilter.GaussianBlur(5)).resize((W, H)))
    carta = Image.merge("RGB", [Image.effect_noise((pw, ph), 4).point(lambda v, c=c: max(0, min(255, c + v - 128))) for c in (250, 247, 239)])
    carta = carta.rotate(-.6, resample=Image.BICUBIC, expand=True)
    foglio.paste(carta, (px - 6, py - 4), Image.new("L", (pw, ph), 255).rotate(-.6, resample=Image.BICUBIC, expand=True))
    for x, y, ang in ((px - 20, py + 4, 42), (px + pw - 96, py - 8, -44), (px - 22, py + ph - 70, -40), (px + pw - 92, py + ph - 76, 43)):
        nastro = Image.new("RGBA", (130, 44), (232, 196, 120, 205)).rotate(ang, expand=True, resample=Image.BICUBIC)
        foglio.alpha_composite(nastro, (x, y))
    return tavolo, foglio, luce


_OX, _OY = 60, 140                             # dove sta la punta della matita dentro il disegno della mano
_LATO = 1500                                   # il disegno della mano è un quadrato così, e il braccio esce in basso a destra
_CARTA, _TRATTO = (252, 250, 244, 255), (34, 32, 40, 255)
# La mano destra chiusa sulla matita, vista da sopra (il dorso, non le dita): ricalcata a sole linee da un video di
# Andrea. I punti sono quelli di un fermo immagine, con la punta della matita in `_MATITA[0]`.
_SAGOMA = [(600, 720), (604, 676), (584, 640), (572, 598), (544, 566), (528, 522), (494, 496), (474, 456), (436, 438),
           (410, 406), (366, 398), (318, 412), (270, 400), (224, 406), (182, 432), (142, 476), (120, 520), (124, 548),
           (112, 584), (100, 640), (106, 702), (140, 748), (200, 792), (270, 842), (330, 882), (385, 905)]
_PIEGHE = [[(150, 540), (186, 504), (236, 480), (296, 470), (352, 482), (396, 520)],     # l'indice, da sotto
           [(148, 596), (200, 626), (250, 690), (286, 772)],                             # il pollice
           [(214, 572), (262, 552), (312, 566), (330, 606)],                             # il medio, piegato sotto
           [(452, 478), (438, 500)], [(510, 534), (494, 554)], [(556, 606), (540, 622)]]  # tra una nocca e l'altra
_POLSINO = [(600, 720), (522, 790), (442, 858), (385, 905)]
_BRACCIO = (1500, 1383)                         # da che parte va il braccio (esce in basso a destra)
_MATITA = ((120, 575), (270, 452))             # la punta e il fondo, in scorcio


def _curva(punti, n=10):
    """Una linea morbida che passa per i punti (Catmull-Rom)."""
    pp = [punti[0]] + list(punti) + [punti[-1]]
    out = []
    for i in range(1, len(pp) - 2):
        p0, p1, p2, p3 = pp[i - 1], pp[i], pp[i + 1], pp[i + 2]
        for k in range(n):
            t = k / n
            out.append(tuple(.5 * (2 * p1[j] + (p2[j] - p0[j]) * t + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t * t
                                   + (3 * p1[j] - p0[j] - 3 * p2[j] + p3[j]) * t ** 3) for j in (0, 1)))
    return out + [pp[-2]]


def _mano(colore):
    """La mano a sole linee, con la sua ombra leggera. `colore` è quello della punta della matita."""
    from PIL import Image, ImageDraw, ImageFilter
    k, scala = 3, .66
    im = Image.new("RGBA", (_LATO * k, _LATO * k), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    P = lambda q: ((_OX + (q[0] - _MATITA[0][0]) * scala) * k, (_OY + (q[1] - _MATITA[0][1]) * scala) * k)  # noqa: E731
    spesso = int(4.5 * k)

    def linea(punti, w=spesso, col=_TRATTO):
        pp = [P(q) for q in punti]
        d.line(pp, fill=col, width=w, joint="curve")
        for x, y in (pp[0], pp[-1]):
            d.ellipse([x - w / 2, y - w / 2, x + w / 2, y + w / 2], fill=col)

    polsino = _curva(_POLSINO)
    su, giu = [_POLSINO[0], (_POLSINO[0][0] + _BRACCIO[0], _POLSINO[0][1] + _BRACCIO[1])], [_POLSINO[-1], (_POLSINO[-1][0] + _BRACCIO[0], _POLSINO[-1][1] + _BRACCIO[1])]
    d.polygon([P(q) for q in su + giu[::-1] + polsino[::-1]], fill=_CARTA)              # la manica
    linea(su), linea(giu)
    linea([(q[0] + 52, q[1] + 48) for q in polsino], int(3.5 * k))                      # il bordo del polsino
    sagoma = _curva(_SAGOMA)
    d.polygon([P(q) for q in sagoma + polsino[::-1]], fill=_CARTA)                      # la mano
    linea(sagoma), linea(polsino)
    for piega in _PIEGHE:
        linea(_curva(piega) if len(piega) > 2 else piega, int(3.5 * k))
    # la matita, in scorcio, sopra tutto: la punta sul foglio, il fondo verso chi guarda
    (ax, ay), (bx, by) = _MATITA
    lung = math.hypot(bx - ax, by - ay)
    ux, uy = (bx - ax) / lung, (by - ay) / lung
    nx, ny, m = -uy, ux, 17
    Q = lambda t, lato: (ax + ux * t + nx * lato, ay + uy * t + ny * lato)  # noqa: E731
    d.polygon([P(q) for q in (Q(44, -m), Q(lung, -m), Q(lung, m), Q(44, m))], fill=_CARTA)
    d.polygon([P(q) for q in (Q(0, 0), Q(44, -m), Q(44, m))], fill=_CARTA)
    d.polygon([P(q) for q in (Q(0, 0), Q(16, -m * .36), Q(16, m * .36))], fill=colore + (255,))
    fino = int(3.5 * k)
    linea([Q(0, 0), Q(44, -m), Q(lung, -m)], fino), linea([Q(0, 0), Q(44, m), Q(lung, m)], fino)
    linea([Q(44, -m), Q(52, 0), Q(44, m)], int(2.5 * k)), linea([Q(52, 0), Q(lung - 26, 0)], int(2.5 * k))
    linea([Q(lung - 26, -m), Q(lung - 26, m)], int(2.5 * k))
    cx, cy = P(Q(lung, 0))
    d.ellipse([cx - m * scala * k, cy - m * scala * k, cx + m * scala * k, cy + m * scala * k], fill=colore + (255,), outline=_TRATTO, width=fino)
    im = im.resize((_LATO, _LATO), Image.LANCZOS)
    ombra = Image.new("RGBA", im.size, (38, 30, 26, 0))
    q = _LATO // 4
    ombra.putalpha(im.getchannel("A").resize((q, q)).filter(ImageFilter.GaussianBlur(6)).resize((_LATO, _LATO)).point(lambda v: int(v * .16)))
    return im, ombra


def _liscio(u: float) -> float:
    u = max(0.0, min(1.0, u))
    return u * u * (3 - 2 * u)


def _mosse(el: list[dict], durata: float) -> list[tuple]:
    """Dagli elementi nel tempo alle mosse della punta: ("va", t0, t1, da, a) e ("scrive", t0, t1, punti, colore,
    foglio). Tra un elemento e l'altro la mano resta dov'è; a un cambio di foglio e alla fine esce."""
    mosse, p, t, foglio = [], FUORI, 0.0, 0
    for e in el:
        if e["foglio"] != foglio:                                  # esce, il foglio cambia, rientra
            mosse.append(("va", t, t + .25, p, FUORI))
            t += .25
            p, foglio = FUORI, e["foglio"]
        pesi = [_lungo(tr) + 45 for tr in e["tratti"]]
        t0, tot = e["t0"], sum(pesi)
        entra = min(.5, max(.12, (t0 - t) * .8)) if p == FUORI else 0
        if entra:
            mosse.append(("va", max(t, t0 - entra), t0, p, e["tratti"][0][0]))
            p = e["tratti"][0][0]
        for tr, peso in zip(e["tratti"], pesi):
            d = (e["t1"] - e["t0"]) * peso / tot
            salto = d * min(.4, math.dist(p, tr[0]) / (math.dist(p, tr[0]) + _lungo(tr) + 1))
            if salto > 0:
                mosse.append(("va", t0, t0 + salto, p, tr[0]))
            mosse.append(("scrive", t0 + salto, t0 + d, tr, e["colore"], e["foglio"]))
            p, t0 = tr[-1], t0 + d
        t = e["t1"]
    if p != FUORI and durata - t > .5:
        mosse.append(("va", t + min(.6, (durata - t) * .3), t + min(.6, (durata - t) * .3) + .6, p, FUORI))
    return mosse


def rendi(el: list[dict], fotogrammi: int, uscita: Path, comando: list[str], avanzamento=None) -> Path:
    """Disegna i fotogrammi e li passa a ffmpeg. `comando` è la riga di ffmpeg fino al file d'uscita escluso, con
    l'ingresso «-» già dentro (la prepara chi sa quale codificatore c'è)."""
    from PIL import Image, ImageDraw
    tavolo, foglio, luce = _tavolo()

    from PIL import ImageChops
    solo_tavolo = ImageChops.multiply(tavolo, Image.merge("RGB", (luce, luce, luce)))
    con_foglio = tavolo.copy()
    con_foglio.paste(foglio, (0, 0), foglio)
    vuota = ImageChops.multiply(con_foglio, Image.merge("RGB", (luce, luce, luce)))
    sagoma = foglio.getchannel("A")
    pagina, tratto2 = vuota.copy(), Image.new("L", (W * 2, H * 2), 0)
    d2 = ImageDraw.Draw(tratto2)
    mani = {c: _mano(c) for c in {INCHIOSTRO} | {e["colore"] for e in el}}
    durata = fotogrammi / FPS
    mosse = _mosse(el, durata)
    cambi = {}                                                     # foglio → quando arriva
    for e in el:
        cambi.setdefault(e["foglio"], e.get("arriva", e["t0"] - CAMBIO - .25))
    arrivi = sorted((max(0.0, t), f) for f, t in cambi.items() if f > 0)
    fatto, primo, foglio_ora, vecchia, colore, dove = {}, 0, 0, None, INCHIOSTRO, None
    tmp = uscita.with_name("tmp-" + uscita.name)
    proc = subprocess.Popen([*comando, tmp.name], cwd=str(uscita.parent), stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for f in range(fotogrammi):
            t = f / FPS
            while arrivi and t >= arrivi[0][0]:                    # si posa il foglio nuovo
                t_cambio, foglio_ora = arrivi.pop(0)
                vecchia, pagina = (pagina, t_cambio), vuota.copy()
            punta, sporco = None, None
            for i in range(primo, len(mosse)):
                m = mosse[i]
                if t < m[1]:
                    break
                u = min(1.0, (t - m[1]) / max(1e-6, m[2] - m[1]))
                if m[0] == "va":
                    e = _liscio(u)
                    punta = (m[3][0] + (m[4][0] - m[3][0]) * e, m[3][1] + (m[4][1] - m[3][1]) * e)
                else:
                    pts = m[3]
                    n, da = max(1, int(u * (len(pts) - 1))), fatto.get(i, 0)
                    if n > da and m[5] == foglio_ora:
                        seg = pts[da:n + 1]
                        for j, (p, q) in enumerate(zip(seg, seg[1:]), da):
                            w = 17 + 3 * math.sin(j * .35 + i)
                            d2.line([(p[0] * 2, p[1] * 2), (q[0] * 2, q[1] * 2)], fill=255, width=int(w))
                            d2.ellipse([q[0] * 2 - w / 2, q[1] * 2 - w / 2, q[0] * 2 + w / 2, q[1] * 2 + w / 2], fill=255)
                        xs, ys = [p[0] for p in seg], [p[1] for p in seg]
                        x0, y0 = max(0, int(min(xs)) - 14), max(0, int(min(ys)) - 14)
                        x1, y1 = min(W, int(max(xs)) + 14), min(H, int(max(ys)) + 14)
                        if x1 > x0 and y1 > y0:
                            segno = tratto2.crop((x0 * 2, y0 * 2, x1 * 2, y1 * 2)).resize((x1 - x0, y1 - y0), Image.LANCZOS).point(lambda v: int(v * .93))
                            pagina.paste(Image.new("RGB", segno.size, m[4]), (x0, y0), segno)
                            d2.rectangle([x0 * 2, y0 * 2, x1 * 2, y1 * 2], fill=0)
                    fatto[i] = max(n, da)
                    punta, colore = pts[n], m[4]
                if u >= 1 and i == primo:
                    primo += 1
            if punta is None:
                fine = [m for m in mosse[:primo] if m[2] <= t]
                punta = (fine[-1][4] if fine[-1][0] == "va" else fine[-1][3][-1]) if fine else FUORI
            if vecchia and t - vecchia[1] < CAMBIO:                # il foglio pieno scivola via, quello nuovo arriva
                dx = int(_liscio((t - vecchia[1]) / CAMBIO) * (W + 80))
                fr, nx = solo_tavolo.copy(), W + 80 - dx
                if dx < W:
                    fr.paste(vecchia[0].crop((dx, 0, W, H)), (0, 0), sagoma.crop((dx, 0, W, H)))
                if nx < W:
                    fr.paste(vuota.crop((0, 0, W - nx, H)), (nx, 0), sagoma.crop((0, 0, W - nx, H)))
            else:
                vecchia, fr = None, pagina.copy()
            # la mano segue la punta con dolcezza: scivola lungo la riga, non trema su ogni lettera
            dove = punta if dove is None or FUORI in (punta, dove) else (dove[0] + (punta[0] - dove[0]) * .42, dove[1] + (punta[1] - dove[1]) * .42)
            x = int(dove[0] + 1.5 * math.sin(t * 5.1)) - _OX
            y = int(dove[1] + 1.5 * math.sin(t * 4.3)) - _OY
            if x < W and y < H:
                im, ombra = mani[colore]
                fr.paste(ombra, (x + 22, y + 26), ombra)
                fr.paste(im, (x, y), im)
            proc.stdin.write(fr.tobytes())
            if avanzamento and f % 15 == 0:
                avanzamento(f / fotogrammi)
        proc.stdin.close()
        errore = proc.stderr.read().decode("utf-8", "replace")
        if proc.wait() != 0:
            raise RuntimeError("ffmpeg non ha scritto il video della mano: " + errore[-400:])
    except BaseException:
        proc.kill()
        tmp.unlink(missing_ok=True)
        raise
    finally:
        proc.stderr.close()
    tmp.replace(uscita)
    return uscita
