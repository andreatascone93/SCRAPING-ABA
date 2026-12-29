"""Il montaggio dei video girati per «Con te presente».

Dal girato al video montato si passa così:
  1. `sonda`: com'è fatto il file (durata, misure, se è girato in verticale, se è HDR);
  2. `estrai_audio` + `inviluppo`: dove c'è davvero la voce, finestra per finestra;
  3. la trascrizione (trascrizione.py) dà le parole con i tempi; `allinea` le confronta col copione e trova
     ogni volta che una battuta è stata detta (le ripetizioni, le false partenze, le frasi dette con altre parole);
  4. `piano`: la ripresa scelta di ogni battuta diventa uno o più pezzi, con le pause lunghe accorciate;
  5. `rendi_unita`: ogni pezzo è tagliato dal girato, portato a 1080×1920, 30 fotogrammi al secondo, e colorato
     con una tabella dei colori (`cubo`) che fa anche da HDR→SDR; `unisci` li mette in fila e pareggia il volume;
  6. `Composizione`: sopra il video montato vanno le grafiche che il browser disegna, fotogramma per fotogramma.

Tutto quello che non tocca ffmpeg è fatto di funzioni pure, che si provano senza video.
"""
from __future__ import annotations

import bisect
import difflib
import hashlib
import json
import math
import re
import subprocess
import sys
import threading
import unicodedata
import wave
from array import array
from operator import mul
from pathlib import Path

import ricava
from divulgazione import NonSiPuo

FPS = 30
W, H = 1080, 1920
PASSO = 0.02                 # la finestra con cui si ascolta la voce, in secondi
TAGLI = {"pausa": 0.6,       # una pausa più lunga di così viene accorciata
         "prima": 0.12,      # quanto si tiene prima dell'attacco della voce
         "dopo": 0.18,       # e dopo il rilascio
         "stacco": 1.07,     # quanto si stringe l'inquadratura a ogni stacco (1 = niente)
         "veloci": 0,        # «mani e voce»: i tratti senza voce tra due pezzi della stessa ripresa non si tagliano,
                             # scorrono a questa velocità (0 = si tagliano, come nel reel con il volto)
         "tetto": 2.5,       # e comunque uno di quei tratti nel video non dura più di così
         "soglia": 0.3}      # sotto questa durata un tratto senza voce si taglia e basta
RESE = ("carta", "pastello", "inchiostro", "naturale")
CARTA = (1.0, 0.992, 0.973)                  # #fffdf8
INCHIOSTRO = (0.090, 0.082, 0.110)           # #17151c
PASTELLI = {"lilla": "#cdbcff", "menta": "#a6e8c8", "pesca": "#ffc9a6", "limone": "#ffe57f", "cielo": "#a9d4ff",
            "rosa": "#ffb3c8", "corallo": "#ff9d96"}
LATO_CUBO = 33
VERSIONE = 1                 # cambia quando cambia il modo di rendere i pezzi: i pezzi già fatti non valgono più


# ------------------------------------------------------------------ ffmpeg

def exe() -> str:
    f = ricava.ffmpeg()
    if not f:
        raise NonSiPuo("Su questo computer manca ffmpeg, il programma che monta i video: si installa con "
                       "l'aggiornamento di Postilla.")
    return f["exe"]


def _esegui(cmd: list[str], cwd: Path | None = None, timeout: int = 3600, cosa: str = "") -> subprocess.CompletedProcess:
    try:
        r = subprocess.run(cmd, cwd=str(cwd) if cwd else None, capture_output=True, text=True, errors="replace",
                           timeout=timeout)
    except subprocess.TimeoutExpired:
        raise NonSiPuo(f"{cosa or 'Il montaggio'} ci sta mettendo troppo: l'ho fermato.")
    except OSError as e:
        raise NonSiPuo(f"Non riesco ad avviare ffmpeg: {e}")
    if r.returncode != 0:
        coda = " ".join((r.stderr or "").strip().splitlines()[-3:])[:400]
        raise NonSiPuo(f"{cosa or 'Il montaggio'} non è riuscito" + (f": {coda}" if coda else "."))
    return r


_DURATA = re.compile(r"Duration:\s*(\d+):(\d\d):(\d\d(?:\.\d+)?)")
_FLUSSO = re.compile(r"Stream #\d+:\d+.*?: (Video|Audio): (.*)")


def leggi_sonda(testo: str) -> dict:
    """Quello che ffmpeg dice di un file, letto dal suo resoconto (con l'app non arriva ffprobe)."""
    out = {"durata": 0.0, "audio": False, "video": False}
    m = _DURATA.search(testo or "")
    if m:
        out["durata"] = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])
    righe = (testo or "").splitlines()
    for i, riga in enumerate(righe):
        m = _FLUSSO.search(riga)
        if not m:
            continue
        if m[1] == "Audio":
            out["audio"] = True
            continue
        if out["video"] or "attached pic" in riga:
            continue
        d = m[2]
        misure = re.search(r"\b(\d{2,5})x(\d{2,5})\b", d)
        if not misure:
            continue
        fps = re.search(r"([\d.]+) fps", d) or re.search(r"([\d.]+) tbr", d)
        formato = re.search(r",\s*(\w+)\s*(?:\(([^)]*)\))?", d)
        colori = (formato[2] if formato and formato[2] else "").lower()
        giro = 0
        for seguente in righe[i + 1:]:
            if "Stream #" in seguente:
                break
            g = re.search(r"rotation of (-?[\d.]+) degrees", seguente)
            if g:
                giro = round(float(g[1])) % 360
        larg, alt = int(misure[1]), int(misure[2])
        if giro in (90, 270):
            larg, alt = alt, larg
        out.update(
            video=True, codec=d.split()[0].strip(","), larghezza=larg, altezza=alt, giro=giro,
            fps=round(float(fps[1]), 3) if fps else 30.0,
            bit=10 if formato and re.search(r"p1[02]", formato[1]) else 8,
            hdr="hlg" if "arib-std-b67" in colori else "pq" if "smpte2084" in colori else "",
            matrice=("bt2020" if "bt2020" in colori else "bt601" if re.search(r"smpte170m|bt470bg", colori)
                     else "bt709" if "bt709" in colori or alt >= 720 else "bt601"),
            pieno="pc" in colori.split(",")[0] or bool(formato and formato[1].startswith("yuvj")))
    return out


def sonda(file: Path) -> dict:
    try:
        r = subprocess.run([exe(), "-hide_banner", "-i", str(file)], capture_output=True, text=True, errors="replace",
                           timeout=120)
    except (OSError, subprocess.SubprocessError) as e:
        raise NonSiPuo(f"Non riesco a leggere {Path(file).name}: {e}")
    s = leggi_sonda(r.stderr)
    if not s["video"] or s["durata"] <= 0:
        raise NonSiPuo(f"«{Path(file).name}» non sembra un video che ffmpeg sa leggere.")
    return s


def sonda_voce(file: Path) -> dict:
    """Una registrazione della sola voce (WAV, M4A, MP3…): basta che abbia l'audio e una durata."""
    try:
        r = subprocess.run([exe(), "-hide_banner", "-i", str(file)], capture_output=True, text=True, errors="replace",
                           timeout=120)
    except (OSError, subprocess.SubprocessError) as e:
        raise NonSiPuo(f"Non riesco a leggere {Path(file).name}: {e}")
    s = leggi_sonda(r.stderr)
    if not s["audio"] or s["durata"] <= 0:
        raise NonSiPuo(f"«{Path(file).name}» non sembra una registrazione audio che ffmpeg sa leggere.")
    return s


# ------------------------------------------------------------------ la voce

def estrai_audio(file: Path, wav: Path) -> None:
    _esegui([exe(), "-y", "-loglevel", "error", "-i", str(file), "-vn", "-map", "0:a:0", "-ac", "1", "-ar", "16000",
             "-c:a", "pcm_s16le", str(wav)], cosa=f"La lettura dell'audio di «{Path(file).name}»")


def inviluppo(wav: Path) -> list[list[float]]:
    """I tratti in cui c'è la voce: [[inizio, fine], …] in secondi. La soglia si regola sul file: sta un po'
    sopra il rumore di fondo, a un terzo della strada verso il livello del parlato."""
    with wave.open(str(wav), "rb") as w:
        sr = w.getframerate()
        dati = array("h")
        dati.frombytes(w.readframes(w.getnframes()))
    if sys.byteorder == "big":
        dati.byteswap()
    k = max(1, int(sr * PASSO))
    db = []
    for i in range(0, len(dati) - k + 1, k):
        p = dati[i:i + k]
        db.append(10 * math.log10(sum(map(mul, p, p)) / k + 1))
    if not db:
        return []
    ordinati = sorted(db)
    fondo, voce = ordinati[int(len(ordinati) * .1)], ordinati[min(len(ordinati) - 1, int(len(ordinati) * .95))]
    if voce - fondo < 8:                                   # tutto silenzio, o tutto rumore: non c'è niente da distinguere
        return []
    soglia = fondo + max(6.0, (voce - fondo) * .3)
    attivo = [x > soglia for x in db]
    n = len(attivo)
    i = 0                                                  # i buchi brevi dentro una parola (le consonanti sorde) si chiudono
    while i < n:
        if not attivo[i]:
            j = i
            while j < n and not attivo[j]:
                j += 1
            if 0 < i and j < n and j - i <= 6:
                attivo[i:j] = [True] * (j - i)
            i = j
        else:
            i += 1
    tratti, i = [], 0
    while i < n:
        if attivo[i]:
            j = i
            while j < n and attivo[j]:
                j += 1
            if j - i >= 3:                                 # un colpo isolato non è voce
                tratti.append([round(i * PASSO, 3), round(j * PASSO, 3)])
            i = j
        else:
            i += 1
    return tratti


def attacco(tratti: list, t: float, limite: float) -> float:
    """Dove comincia davvero la voce attorno all'istante t (la trascrizione sbaglia di un decimo di secondo),
    senza scendere sotto `limite` (la fine della parola prima)."""
    if not tratti:
        return max(limite, t)
    i = bisect.bisect_right(tratti, [t + .08, math.inf]) - 1
    if i >= 0 and tratti[i][1] > t + .02:
        return max(limite, min(tratti[i][0], t + .08))
    if i + 1 < len(tratti) and tratti[i + 1][0] - t < .35:
        return max(limite, tratti[i + 1][0])
    return max(limite, t)


def rilascio(tratti: list, t: float, limite: float) -> float:
    """Dove finisce davvero la voce attorno all'istante t, senza superare `limite` (l'inizio della parola dopo)."""
    if not tratti:
        return min(limite, t)
    i = bisect.bisect_right(tratti, [t - .08, math.inf]) - 1
    if i >= 0 and tratti[i][1] >= t - .12:
        return min(limite, max(tratti[i][1], t - .08))
    return min(limite, t)


def varchi(parole: list[dict], tratti: list, durata: float) -> tuple[list[float], list[float]]:
    """Per ogni spazio tra due parole (anche prima della prima e dopo l'ultima): dove si rilascia la voce a
    sinistra e dove attacca a destra. Con questi due elenchi i tagli si calcolano senza riaprire l'audio."""
    n = len(parole)
    ril, att = [0.0] * (n + 1), [durata] * (n + 1)
    for i in range(n + 1):
        prima = parole[i - 1]["t1"] if i else 0.0
        dopo = parole[i]["t0"] if i < n else durata
        dopo = max(dopo, prima)
        r = rilascio(tratti, prima, dopo) if i else 0.0
        a = attacco(tratti, dopo, prima) if i < n else durata
        if a < r:
            a = r = (a + r) / 2
        ril[i], att[i] = round(r, 3), round(a, 3)
    return ril, att


# ------------------------------------------------------------------ le parole e il copione

def norma(parola: str) -> str:
    s = unicodedata.normalize("NFD", (parola or "").lower())
    return "".join(c for c in s if c.isalnum() and unicodedata.category(c) != "Mn")


_simili: dict = {}


def simile(a: str, b: str) -> float:
    if a == b:
        return 1.0
    k = (a, b)
    if k not in _simili:
        if len(_simili) > 50000:
            _simili.clear()
        _simili[k] = difflib.SequenceMatcher(None, a, b).ratio()
    return _simili[k]


def _costo(a: str, b: str) -> float:
    s = simile(a, b)
    return 0.0 if s == 1 else 1 - s if s >= .6 else 1.0


def _fuse(a: str, b: str) -> float:
    """Quanto costa leggere due parole come una sola: si può solo se, attaccate, sono proprio quella parola
    (altrimenti sarebbe un modo comodo di saltarne una senza pagarla)."""
    s = simile(a, b)
    return 1.01 - s if s >= .9 else float("inf")


def _coppie(S: list[str], T: list[str]) -> list[tuple]:
    """L'allineamento parola per parola tra la battuta S e il tratto T: [(indici di S, indici di T)]. Oltre a
    uguale o simile (1-1), saltata (1-0) e in più (0-1), una parola scritta può essere stata sentita come due
    («intraverbale» → «intra verbale», 1-2) e due come una (2-1)."""
    m, n = len(S), len(T)
    inf = float("inf")
    D = [[inf] * (n + 1) for _ in range(m + 1)]
    da: list[list] = [[None] * (n + 1) for _ in range(m + 1)]
    D[0][0] = 0.0
    for i in range(m + 1):
        for j in range(n + 1):
            if not i and not j:
                continue
            mosse = []
            if i and j:
                mosse.append((D[i - 1][j - 1] + _costo(S[i - 1], T[j - 1]), 1, 1))
            if i:
                mosse.append((D[i - 1][j] + 1, 1, 0))
            if j:
                mosse.append((D[i][j - 1] + 1, 0, 1))
            if i and j >= 2:
                mosse.append((D[i - 1][j - 2] + _fuse(S[i - 1], T[j - 2] + T[j - 1]), 1, 2))
            if i >= 2 and j:
                mosse.append((D[i - 2][j - 1] + _fuse(S[i - 2] + S[i - 1], T[j - 1]), 2, 1))
            D[i][j], di, dj = min(mosse, key=lambda x: x[0])
            da[i][j] = (di, dj)
    out, i, j = [], m, n
    while i or j:
        di, dj = da[i][j]
        out.append((list(range(i - di, i)), list(range(j - dj, j))))
        i, j = i - di, j - dj
    return out[::-1]


def cerca(S: list[str], T: list[str], soglia: float = .5) -> list[dict]:
    """Tutte le volte che la battuta S compare nelle parole dette T, anche a metà o con parole diverse:
    [{da, a (escluso), costo}], dove costo è la parte della battuta che non torna (0 = detta giusta)."""
    m, n = len(S), len(T)
    if not m or not n:
        return []
    prima, inizio = [0.0] * (n + 1), list(range(n + 1))        # riga 0: si può cominciare ovunque, gratis
    for i in range(1, m + 1):
        riga, da = [float(i)] + [0.0] * n, [0] * (n + 1)
        for j in range(1, n + 1):
            diag, su, sin = prima[j - 1] + _costo(S[i - 1], T[j - 1]), prima[j] + 1, riga[j - 1] + 1
            if diag <= su and diag <= sin:
                riga[j], da[j] = diag, inizio[j - 1]
            elif su <= sin:
                riga[j], da[j] = su, inizio[j]
            else:
                riga[j], da[j] = sin, da[j - 1]
        prima, inizio = riga, da
    candidati = sorted(((prima[j] / m, -j, inizio[j], j) for j in range(1, n + 1)
                        if prima[j] / m <= soglia and j > inizio[j]))
    presi: list[dict] = []
    for costo, _, da, a in candidati:
        if all(a <= p["da"] or da >= p["a"] for p in presi):
            presi.append({"da": da, "a": a, "costo": round(costo, 3)})
    return sorted(presi, key=lambda p: p["da"])


def _bordi(S: list[str], T: list[str], da: int, a: int) -> tuple[int, int]:
    """Una parola scritta può essere stata sentita come due («intraverbale» → «intra verbale»). Se è la prima o
    l'ultima della battuta, il pezzo che manca è rimasto appena fuori dal tratto trovato: qui lo si riprende."""
    if da > 0 and simile(S[0], T[da - 1] + T[da]) >= max(.9, simile(S[0], T[da]) + .01):
        da -= 1
    if a < len(T) and simile(S[-1], T[a - 1] + T[a]) >= max(.9, simile(S[-1], T[a - 1]) + .01):
        a += 1
    return da, a


def allinea(battute: list[dict], clip: list[dict]) -> dict:
    """Confronta il copione col girato. `battute`: [{id, testo}]; `clip`: [{id, parole: [{w, t0, t1}]}].
    Rende {prese: {id battuta: [presa, …]}, avanzi: [{clip, da, a}]}: una presa è una volta in cui la battuta è
    stata detta ({clip, da, a, voto, completa, parole: [{w, i, f?}]}), in ordine di girato; gli avanzi sono le
    frasi dette che non stanno in nessuna battuta. Nei sottotitoli una parola detta come nel copione prende la
    grafia del copione (che i termini tecnici li scrive giusti); una detta diversa resta com'è stata detta."""
    dette = {c["id"]: [norma(p["w"]) for p in c.get("parole") or []] for c in clip}
    trovate = []
    for b in battute:
        mostrate = (b.get("testo") or "").split()
        S = [norma(x) for x in mostrate]
        tieni = [k for k, x in enumerate(S) if x]
        S, mostrate = [S[k] for k in tieni], [mostrate[k] for k in tieni]
        if not S:
            continue
        for c in clip:
            T = dette[c["id"]]
            for p in cerca(S, T):
                p["da"], p["a"] = _bordi(S, T, p["da"], p["a"])
                giuste, parole = set(), []
                for si, tj in _coppie(S, T[p["da"]:p["a"]]):
                    tj = [p["da"] + j for j in tj]
                    quanto = simile("".join(S[i] for i in si), "".join(T[j] for j in tj)) if si and tj else 0
                    if quanto >= .6:
                        giuste.update(si)
                    if not tj:
                        continue                                  # scritta ma non detta: non va nei sottotitoli
                    if quanto >= .8 and len(si) == 1:
                        parole.append({"w": mostrate[si[0]], "i": tj[0], **({"f": tj[-1]} if len(tj) > 1 else {})})
                    elif quanto >= .8:
                        parole += [{"w": mostrate[i], "i": tj[0]} for i in si]
                    else:
                        parole += [{"w": c["parole"][j]["w"].strip(), "i": j} for j in tj]
                trovate.append({"battuta": b["id"], "clip": c["id"], "da": p["da"], "a": p["a"],
                                "voto": round(1 - p["costo"], 3), "parole": parole,
                                "completa": len(giuste) / len(S) >= .8 and bool({len(S) - 1, len(S) - 2} & giuste)
                                and bool({0, 1} & giuste)})
    # lo stesso tratto non può essere due battute: vince quella che gli somiglia di più e, alla pari, la più lunga
    trovate.sort(key=lambda p: (-p["voto"], p["da"] - p["a"]))
    tenute: list[dict] = []
    for p in trovate:
        if all(q["clip"] != p["clip"] or p["a"] <= q["da"] or p["da"] >= q["a"] for q in tenute):
            tenute.append(p)
    ordine = {c["id"]: k for k, c in enumerate(clip)}
    tenute.sort(key=lambda p: (ordine[p["clip"]], p["da"]))
    # una frase non si taglia a metà: la presa si allarga alle parole attaccate (senza pausa) che nessun'altra ha preso
    per_clip = {c["id"]: c.get("parole") or [] for c in clip}
    for k, p in enumerate(tenute):
        P = per_clip[p["clip"]]
        prima = tenute[k - 1]["a"] if k and tenute[k - 1]["clip"] == p["clip"] else 0
        dopo = tenute[k + 1]["da"] if k + 1 < len(tenute) and tenute[k + 1]["clip"] == p["clip"] else len(P)
        aggiunte = 0
        while p["a"] < dopo and aggiunte < 6 and P[p["a"]]["t0"] - P[p["a"] - 1]["t1"] < .3:
            p["parole"].append({"w": P[p["a"]]["w"].strip(), "i": p["a"]})
            p["a"] += 1
            aggiunte += 1
        aggiunte = 0
        while p["da"] > prima and aggiunte < 6 and P[p["da"]]["t0"] - P[p["da"] - 1]["t1"] < .3:
            p["da"] -= 1
            p["parole"].insert(0, {"w": P[p["da"]]["w"].strip(), "i": p["da"]})
            aggiunte += 1
    prese: dict = {}
    for p in tenute:
        prese.setdefault(p.pop("battuta"), []).append(p)
    avanzi = []
    for c in clip:
        coperte = sorted((p["da"], p["a"]) for p in tenute if p["clip"] == c["id"])
        da = 0
        for a0, a1 in coperte + [(len(c.get("parole") or []), None)]:
            if a0 - da >= 3:
                avanzi.append({"clip": c["id"], "da": da, "a": a0})
            da = a1 if a1 is not None else a0
    return {"prese": prese, "avanzi": avanzi}


def scegli(prese: list[dict]) -> int:
    """Quale ripresa tenere: l'ultima detta per intero (si ripete finché non viene bene); se nessuna è intera,
    quella che somiglia di più al copione."""
    intere = [k for k, p in enumerate(prese) if p.get("completa")]
    if intere:
        return intere[-1]
    return max(range(len(prese)), key=lambda k: (prese[k]["voto"], k)) if prese else -1


# ------------------------------------------------------------------ il piano dei tagli

def _pezzi(c: dict, da: int, a: int, o: dict) -> list[list[float]]:
    """I pezzi [t0, t1] di una ripresa (le parole da..a della clip c): comincia poco prima dell'attacco, finisce
    poco dopo il rilascio, e dove dentro c'è una pausa lunga si spezza e la pausa si accorcia."""
    ril, att, stretto = c["ril"], c["att"], o["prima"] + o["dopo"]

    def bordo(i: int, tenuta: float) -> tuple[float, float]:
        g = att[i] - ril[i]
        if g <= tenuta:
            m = ril[i] + g * o["dopo"] / stretto
            return m, m
        return ril[i] + o["dopo"], att[i] - o["prima"]

    out, t0 = [], bordo(da, stretto)[1] if da else max(0.0, att[0] - o["prima"])
    for i in range(da + 1, a):
        if att[i] - ril[i] > o["pausa"]:
            fine, riparte = bordo(i, o["pausa"])
            out.append([t0, fine])
            t0 = riparte
    t1 = bordo(a, stretto)[0] if a < len(c["parole"]) else min(c["durata"], ril[a] + o["dopo"])
    out.append([t0, t1])
    return [[round(x, 3), round(max(y, x + .2), 3)] for x, y in out]


def piano(battute: list[dict], clip: list[dict], stato: dict, opzioni: dict | None = None) -> dict:
    """Il montaggio com'è adesso. `battute`: il copione in ordine [{id, testo}]; `clip`: quelle analizzate
    ({id, durata, parole, ril, att}); `stato`: {id battuta: {prese, scelta, attiva, inizio, fine, detto}}.

    Rende le unità da rendere, in ordine ({clip, t0, t1, n fotogrammi, o0, zoom}), le battute col loro posto nel
    video finito ({id, o0, o1, parole: [{w, t, d}]}) e la durata. Due pezzi che nel girato sono attaccati
    diventano un'unità sola: lì non c'è nessuno stacco."""
    o = {**TAGLI, **(opzioni or {})}
    per_id = {c["id"]: c for c in clip}
    pezzi, mancanti = [], []
    for b in battute:
        st = stato.get(b["id"]) or {}
        prese = st.get("prese") or []
        k = st.get("scelta", -1)
        if st.get("attiva") is False:
            continue
        if not prese or not 0 <= k < len(prese) or prese[k]["clip"] not in per_id:
            mancanti.append(b["id"])
            continue
        p, c = prese[k], per_id[prese[k]["clip"]]
        tratti = _pezzi(c, p["da"], p["a"], o)
        tratti[0][0] = min(max(0.0, tratti[0][0] - float(st.get("inizio") or 0)), tratti[0][1] - .1)
        tratti[-1][1] = max(min(c["durata"], tratti[-1][1] + float(st.get("fine") or 0)), tratti[-1][0] + .1)
        for n, (t0, t1) in enumerate(tratti):
            pezzi.append({"battuta": b["id"], "clip": c["id"], "t0": t0, "t1": t1, "da": p["da"], "a": p["a"],
                          "primo": n == 0, "ultimo": n == len(tratti) - 1})
    # le battute dette di fila, senza una pausa lunga in mezzo, restano attaccate: niente stacco tra loro
    for x, y in zip(pezzi, pezzi[1:]):
        if x["clip"] == y["clip"] and x["ultimo"] and y["primo"] and x["a"] == y["da"] and x["battuta"] != y["battuta"]:
            c = per_id[x["clip"]]
            g = c["att"][x["a"]] - c["ril"][x["a"]]
            ritoccati = (stato.get(x["battuta"]) or {}).get("fine") or (stato.get(y["battuta"]) or {}).get("inizio")
            if g <= o["pausa"] and not ritoccati:
                x["t1"] = y["t0"] = round(c["ril"][x["a"]] + g * o["dopo"] / (o["prima"] + o["dopo"]), 3)
    unita: list[dict] = []
    for p in pezzi:
        u = unita[-1] if unita else None
        if u and u["clip"] == p["clip"] and abs(p["t0"] - u["t1"]) < .5 / FPS:
            u["t1"] = p["t1"]
            u["pezzi"].append(p)
        else:
            unita.append({"clip": p["clip"], "t0": p["t0"], "t1": p["t1"], "pezzi": [p]})
    if o["veloci"]:
        # «mani e voce»: tra due pezzi della stessa ripresa, in avanti nel tempo, la mano continua a scrivere. Quel
        # tratto resta nel video, accelerato: così il disegno non salta. Dove la ripresa torna indietro si taglia.
        con_veloci = []
        for u in unita:
            prima = con_veloci[-1] if con_veloci else None
            if prima and prima["clip"] == u["clip"] and u["t0"] - prima["t1"] >= o["soglia"]:
                vuoto = u["t0"] - prima["t1"]
                passo = round(max(float(o["veloci"]), vuoto / o["tetto"]), 3)
                con_veloci.append({"clip": u["clip"], "t0": prima["t1"], "t1": u["t0"], "pezzi": [], "passo": passo})
            con_veloci.append(u)
        unita = con_veloci
    fot, zoom, veloci = 0, 1.0, []
    for k, u in enumerate(unita):
        prima = unita[k - 1] if k else None
        if u.get("passo") or (prima and prima.get("passo")):
            zoom = 1.0                                         # nessuno stacco: il girato scorre di seguito
        elif prima and prima["clip"] == u["clip"]:
            zoom = 1.0 if zoom > 1 else o["stacco"]            # stacco dentro la stessa ripresa: cambia l'inquadratura
        else:
            zoom = 1.0
        u["n"] = max(3, round((u["t1"] - u["t0"]) / (u.get("passo") or 1) * FPS))
        u["o0"], u["zoom"] = round(fot / FPS, 4), zoom
        if u.get("passo"):
            veloci.append({"o0": u["o0"], "o1": round((fot + u["n"]) / FPS, 4), "passo": u["passo"]})
        fot += u["n"]
    fuori = {}
    for u in unita:
        fine = u["o0"] + u["n"] / FPS
        for p in u.pop("pezzi"):
            b = fuori.setdefault(p["battuta"], {"id": p["battuta"], "o0": None, "o1": 0, "tratti": [], "da": p["da"],
                                                "a": p["a"], "clip": p["clip"]})
            a0 = min(fine, max(u["o0"], u["o0"] + p["t0"] - u["t0"]))
            a1 = min(fine, max(a0, u["o0"] + p["t1"] - u["t0"]))
            b["o0"] = a0 if b["o0"] is None else b["o0"]
            b["o1"] = a1
            b["tratti"].append((p["t0"], p["t1"], a0))
    testi = {b["id"]: b for b in battute}
    uscita = []
    for bid, b in fuori.items():
        st, c = stato.get(bid) or {}, per_id[b["clip"]]
        presa = st["prese"][st["scelta"]]

        def fuori_t(t: float, tratti=b["tratti"]) -> float:
            for t0, t1, a0 in tratti:
                if t <= t1:
                    return a0 + max(0.0, t - t0)
            return tratti[-1][2] + (tratti[-1][1] - tratti[-1][0])

        parole = []
        for w in presa["parole"]:
            t = fuori_t(c["parole"][w["i"]]["t0"])
            fine = fuori_t(c["parole"][w.get("f", w["i"])]["t1"])
            if parole and parole[-1]["_i"] == w["i"]:              # due parole scritte dette in una: si dividono il tempo
                x = parole[-1]
                meta = x["d"] * len(x["w"]) / (len(x["w"]) + len(w["w"]) or 1)
                t, fine = x["t"] + meta, x["t"] + x["d"]
                x["d"] = round(meta, 3)
            parole.append({"w": w["w"], "t": round(t, 3), "d": round(max(.05, fine - t), 3), "_i": w["i"]})
        for w in parole:
            del w["_i"]
        detto = (st.get("detto") or "").split()
        if detto and parole:                                   # testo corretto a mano: stessi tempi, parole nuove
            inizio, fine = parole[0]["t"], parole[-1]["t"] + parole[-1]["d"]
            tot, corso, nuove = sum(len(x) + 1 for x in detto), 0, []
            for x in detto:
                nuove.append({"w": x, "t": round(inizio + (fine - inizio) * corso / tot, 3),
                              "d": round((fine - inizio) * (len(x) + 1) / tot, 3)})
                corso += len(x) + 1
            parole = nuove
        uscita.append({"id": bid, "o0": round(b["o0"], 3), "o1": round(b["o1"], 3), "parole": parole,
                       "testo": (testi.get(bid) or {}).get("testo", "")})
    return {"unita": unita, "battute": uscita, "mancanti": mancanti, "fotogrammi": fot, "durata": round(fot / FPS, 3),
            "veloci": veloci}


# ------------------------------------------------------------------ il colore

def _hex(c: str) -> tuple[float, float, float]:
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) / 255 for i in (0, 2, 4))


def _hlg(v: float) -> float:
    return v * v / 3 if v <= .5 else (math.exp((v - 0.55991073) / 0.17883277) + 0.28466892) / 12


def _pq(v: float) -> float:
    p = max(v, 0.0) ** (1 / 78.84375)
    return 10000 * (max(p - 0.8359375, 0.0) / (18.8515625 - 18.6875 * p)) ** (1 / 0.1593017578125)


def _spalla(x: float, ginocchio: float = .8) -> float:
    return x if x <= ginocchio else ginocchio + (1 - ginocchio) * (1 - math.exp(-(x - ginocchio) / (1 - ginocchio)))


def _da_hdr(r: float, g: float, b: float, hdr: str) -> tuple[float, float, float]:
    """Dal segnale HDR del telefono (HLG o PQ, colori BT.2020) a un'immagine normale: luce di scena → luce di
    schermo, il bianco di riferimento (203 nit) al bianco, le alte luci piegate piano, i colori riportati al BT.709."""
    if hdr == "hlg":
        r, g, b = _hlg(r), _hlg(g), _hlg(b)
        y = 0.2627 * r + 0.6780 * g + 0.0593 * b
        k = (y ** .2 if y > 0 else 0.0) / .203
        r, g, b = r * k, g * k, b * k
    else:
        r, g, b = _pq(r) / 203, _pq(g) / 203, _pq(b) / 203
    r, g, b = (max(0.0, 1.6605 * r - 0.5876 * g - 0.0728 * b), max(0.0, -0.1246 * r + 1.1329 * g - 0.0083 * b),
               max(0.0, -0.0182 * r - 0.1006 * g + 1.1187 * b))
    m = max(r, g, b)
    if m > .75:
        k = _spalla(m, .75) / m
        r, g, b = r * k, g * k, b * k
    return r ** (1 / 2.2), g ** (1 / 2.2), b ** (1 / 2.2)


def _resa(r: float, g: float, b: float, a: dict) -> tuple[float, float, float]:
    """La veste del profilo sul video: bianchi di carta, neri d'inchiostro appena sollevati, colori più tenui."""
    if a["ev"] or a["calore"]:
        k, cal = 2 ** a["ev"], a["calore"]
        r, g, b = (_spalla((r ** 2.2) * k * (1 + .1 * cal)) ** (1 / 2.2), _spalla((g ** 2.2) * k) ** (1 / 2.2),
                   _spalla((b ** 2.2) * k * (1 - .1 * cal)) ** (1 / 2.2))
    f, resa = a["forza"], a["resa"]
    if resa == "naturale" or f <= 0:
        return r, g, b
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    piede, testa, contrasto, sat, tenue = {"carta": (.030, .985, .18, .10, .25), "pastello": (.065, .972, .0, .26, .45),
                                           "inchiostro": (.040, .985, .30, 1.0, .0)}[resa]
    s = y + contrasto * (y * y * (3 - 2 * y) - y)
    ty = piede + (testa - piede) * s
    if resa == "inchiostro":
        o = tuple(INCHIOSTRO[k] + (CARTA[k] - INCHIOSTRO[k]) * ty for k in range(3))
    else:
        croma = max(r, g, b) - min(r, g, b)
        q = (1 - sat) * (1 - tenue * croma)
        o = [ty + (c - y) * q for c in (r, g, b)]
        ombra, luce = (1 - ty) ** 2, ty ** 2
        tinta = (-.010, -.030, .040)                               # verso l'inchiostro, che è un nero un po' viola
        o = [(o[k] + ombra * tinta[k] * .6) * (1 + (CARTA[k] - 1) * luce) for k in range(3)]
        if resa == "pastello":
            p = _hex(PASTELLI.get(a.get("colore") or "", PASTELLI["lilla"]))
            yp = 0.2126 * p[0] + 0.7152 * p[1] + 0.0722 * p[2]
            mezzi = 4 * ty * (1 - ty)
            o = [o[k] + (p[k] - yp) * .10 * mezzi for k in range(3)]
    return tuple(min(1.0, max(0.0, c + (v - c) * f)) for c, v in zip((r, g, b), o))


def aspetto_pulito(a: dict | None) -> dict:
    a = a or {}

    def num(k, lo, hi, base):
        try:
            v = float(a.get(k, base))
        except (TypeError, ValueError):
            v = base
        return min(hi, max(lo, v)) if math.isfinite(v) else base
    return {"resa": a.get("resa") if a.get("resa") in RESE else "carta", "forza": num("forza", 0, 1, .7),
            "ev": num("ev", -1.5, 1.5, 0), "calore": num("calore", -1, 1, 0),
            "colore": a.get("colore") if a.get("colore") in PASTELLI else "lilla",
            "hdr": a.get("hdr") if a.get("hdr") in ("hlg", "pq") else ""}


def cubo(aspetto: dict) -> str:
    """La tabella dei colori (.cube) per lut3d: dentro ci sono, in fila, la conversione dall'HDR se serve, la
    luce e il calore della clip, e la resa scelta."""
    a = aspetto_pulito(aspetto)
    n = LATO_CUBO
    righe = ['TITLE "Postilla"', f"LUT_3D_SIZE {n}", "DOMAIN_MIN 0 0 0", "DOMAIN_MAX 1 1 1"]
    passi = [i / (n - 1) for i in range(n)]
    for b in passi:
        for g in passi:
            for r in passi:
                v = _da_hdr(r, g, b, a["hdr"]) if a["hdr"] else (r, g, b)
                v = _resa(min(1.0, v[0]), min(1.0, v[1]), min(1.0, v[2]), a)
                righe.append(f"{v[0]:.5f} {v[1]:.5f} {v[2]:.5f}")
    return "\n".join(righe) + "\n"


_blocco_cubi = threading.Lock()


def file_cubo(aspetto: dict, cartella: Path) -> Path:
    a = aspetto_pulito(aspetto)
    nome = "cubo-" + hashlib.sha1(json.dumps([a, LATO_CUBO, VERSIONE], sort_keys=True).encode()).hexdigest()[:12] + ".cube"
    dove = cartella / nome
    with _blocco_cubi:                                         # la pagina chiede più fotogrammi insieme: la tabella si fa una volta
        if not dove.exists():
            cartella.mkdir(parents=True, exist_ok=True)
            tmp = dove.with_suffix(f".{threading.get_ident()}.tmp")
            tmp.write_text(cubo(a), encoding="ascii")
            tmp.replace(dove)
    return dove


def luce_media(file: Path, c: dict) -> float | None:
    """La luminosità media della clip (0-1, sui fotogrammi chiave), per pareggiare clip girate con luce diversa."""
    try:
        r = subprocess.run([exe(), "-hide_banner", "-loglevel", "error", "-skip_frame", "nokey", "-t", "180", "-i",
                            str(file), "-an", "-vf", "scale=96:-2,format=yuv420p,signalstats,"
                            "metadata=print:key=lavfi.signalstats.YAVG:file=-", "-fps_mode", "passthrough",
                            "-f", "null", "-"], capture_output=True, text=True, errors="replace", timeout=300)
    except (OSError, subprocess.SubprocessError):
        return None
    valori = [float(x) for x in re.findall(r"YAVG=([\d.]+)", r.stdout)]
    if not valori:
        return None
    y = sum(valori) / len(valori)
    return min(1.0, max(0.0, y / 255 if c.get("pieno") else (y - 16) / 219))


def correzione_luce(media: float | None) -> float:
    """Di quanti stop schiarire o scurire una clip perché il suo grigio medio stia dove deve: solo metà della
    strada, e mai più di tanto (una stanza scura deve restare una stanza scura)."""
    if not media or media <= .02:
        return 0.0
    ev = math.log2((.44 ** 2.2) / (media ** 2.2)) * .5
    return round(min(.7, max(-.5, ev)), 2)


# ------------------------------------------------------------------ dal girato al video montato

def ritaglio(c: dict, inq: dict | None, zoom: float = 1.0, intera: bool = False) -> tuple:
    """Il rettangolo 9:16 da prendere nel girato (larghezza, altezza, x, y): il più grande che ci sta, stretto
    dallo zoom, centrato sul punto scelto e spinto dentro i bordi. Con `intera` si prende tutto il girato (lo
    schermo dell'iPad, un foglio ripreso in orizzontale): il quinto valore dice al filtro di non riempire il
    formato ma di starci dentro, con la carta sopra e sotto."""
    inq = inq or {}
    sw, sh = c["larghezza"], c["altezza"]
    if intera:
        return sw // 2 * 2, sh // 2 * 2, 0, 0, "intera"
    cw, ch = (sh * W / H, sh) if sw / sh > W / H else (sw, sw * H / W)
    z = max(1.0, float(inq.get("zoom") or 1)) * max(1.0, zoom)
    cw, ch = cw / z, ch / z
    cx = min(max(float(inq.get("x", .5)) * sw, cw / 2), sw - cw / 2)
    cy = min(max(float(inq.get("y", .5)) * sh, ch / 2), sh - ch / 2)
    cw, ch = int(cw) // 2 * 2, int(ch) // 2 * 2
    return cw, ch, max(0, min(sw - cw, round(cx - cw / 2))), max(0, min(sh - ch, round(cy - ch / 2)))


def _filtro_video(c: dict, rit: tuple, cubo_nome: str, larg: int = W, alt: int = H) -> str:
    entra = f":in_color_matrix={c.get('matrice') or 'bt709'}:in_range={'pc' if c.get('pieno') else 'tv'}"
    rgb = "gbrp10le" if c.get("bit", 8) > 8 else "gbrp"
    lw, la, carta = larg, alt, ""
    if len(rit) > 4:                                           # intera: sta dentro il formato, il resto è carta
        k = min(larg / rit[0], alt / rit[1])
        lw, la = max(2, round(rit[0] * k / 2) * 2), max(2, round(rit[1] * k / 2) * 2)
        carta = f"pad={larg}:{alt}:(ow-iw)/2:(oh-ih)/2:color=0xfffdf8,"
    return (f"crop={rit[0]}:{rit[1]}:{rit[2]}:{rit[3]},scale={lw}:{la}:flags=lanczos{entra},setsar=1,format={rgb},"
            f"lut3d=file={cubo_nome}:interp=tetrahedral,{carta}scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,"
            "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv")


def chiave_unita(c: dict, u: dict, rit: tuple, cubo_nome: str) -> str:
    """Il nome del pezzo già reso: se non cambia niente di quello che lo determina, non si rifà."""
    try:
        st = Path(c["file"]).stat()
        impronta = [st.st_size, int(st.st_mtime)]
    except OSError:
        impronta = [0, 0]
    dati = [VERSIONE, c["file"], impronta, round(u["t0"], 3), u["n"], list(rit), cubo_nome]
    if u.get("passo"):
        dati.append(["veloce", round(u["t1"], 3), u["passo"]])
    return "u-" + hashlib.sha1(json.dumps(dati).encode()).hexdigest()[:16] + ".mov"


def rendi_unita(c: dict, u: dict, rit: tuple, cubo_nome: str, lavoro: Path, nome: str) -> Path:
    """Un pezzo del girato, tagliato al fotogramma, in verticale e già colorato. L'audio resta non compresso e
    lungo esattamente quanto i fotogrammi, così mettendo i pezzi in fila voce e immagine non si scostano."""
    dove = lavoro / nome
    if dove.exists() and dove.stat().st_size > 1000:
        return dove
    durata = u["n"] / FPS
    passo = float(u.get("passo") or 0)
    corre = f"setpts=(PTS-STARTPTS)/{passo:.4f}," if passo else ""
    video = f"[0:v:0]{corre}fps={FPS},{_filtro_video(c, rit, cubo_nome)},tpad=stop_mode=clone:stop_duration=2[v]"
    if passo:
        # un tratto accelerato non porta la sua voce (sarebbero parole storpiate): sotto c'è la matita sul foglio,
        # piano, la stessa registrazione dei reel disegnati; se manca, silenzio
        matita = Path(__file__).parent / "static" / "suoni" / "penna-01.wav"
        if matita.exists():
            ingressi = ["-stream_loop", "-1", "-i", str(matita)]
            sfuma = min(.15, durata / 3)
            audio = (f"[1:a]aresample=48000,aformat=sample_fmts=s16:channel_layouts=stereo,volume=0.5,"
                     f"atrim=end={durata:.5f},afade=t=in:d={sfuma:.3f},"
                     f"afade=t=out:st={max(0, durata - sfuma):.5f}:d={sfuma:.3f},apad=whole_dur={durata:.5f}[a]")
        else:
            ingressi = ["-f", "lavfi", "-t", f"{durata:.5f}", "-i", "anullsrc=r=48000:cl=stereo"]
            audio = "[1:a]anull[a]"
    elif c.get("audio", True):
        ingressi = []
        audio = (f"[0:a:0]aresample=48000,aformat=sample_fmts=s16:channel_layouts=stereo,afade=t=in:d=0.008,"
                 f"apad=whole_dur={durata:.5f},atrim=end={durata:.5f},"
                 f"afade=t=out:st={max(0, durata - .012):.5f}:d=0.012[a]")
    else:
        ingressi = ["-f", "lavfi", "-t", f"{durata:.5f}", "-i", "anullsrc=r=48000:cl=stereo"]
        audio = "[1:a]anull[a]"
    f = ricava.ffmpeg()
    qualita = ["-preset", "veryfast", "-crf", "14", "-bf", "0"] if f["video"] == "libx264" else ["-b:v", "24M"]
    tmp = lavoro / ("tmp-" + nome)
    quanto = (u["t1"] - u["t0"]) if passo else durata
    _esegui([f["exe"], "-y", "-loglevel", "error", "-ss", f"{u['t0']:.3f}", "-t", f"{quanto + .5:.3f}", "-i", c["file"],
             *ingressi, "-filter_complex", video + ";" + audio, "-map", "[v]", "-map", "[a]",
             "-frames:v", str(u["n"]), "-c:v", f["video"], *qualita, "-g", str(FPS), "-pix_fmt", "yuv420p",
             "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2", tmp.name],
            cwd=lavoro, cosa=f"Il taglio di «{Path(c['file']).name}»")
    tmp.replace(dove)
    return dove


def chiave_voce(c: dict, u: dict) -> str:
    try:
        st = Path(c["file"]).stat()
        impronta = [st.st_size, int(st.st_mtime)]
    except OSError:
        impronta = [0, 0]
    return "v-" + hashlib.sha1(json.dumps([VERSIONE, c["file"], impronta, round(u["t0"], 3), u["n"]]).encode()).hexdigest()[:16] + ".wav"


def rendi_voce(c: dict, u: dict, lavoro: Path, nome: str) -> Path:
    """Un pezzo della voce registrata a parte: lungo esattamente quanto i suoi fotogrammi, con due dissolvenze
    di pochi millisecondi perché il taglio non faccia «clic»."""
    dove = lavoro / nome
    if dove.exists() and dove.stat().st_size > 100:
        return dove
    durata = u["n"] / FPS
    tmp = lavoro / ("tmp-" + nome)
    _esegui([exe(), "-y", "-loglevel", "error", "-ss", f"{u['t0']:.3f}", "-t", f"{durata + .5:.3f}", "-i", c["file"],
             "-vn", "-map", "0:a:0", "-af",
             f"aresample=48000,aformat=sample_fmts=s16:channel_layouts=stereo,afade=t=in:d=0.008,"
             f"apad=whole_dur={durata:.5f},atrim=end={durata:.5f},afade=t=out:st={max(0, durata - .012):.5f}:d=0.012",
             "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2", "-f", "wav", tmp.name],
            cwd=lavoro, cosa=f"Il taglio della voce di «{Path(c['file']).name}»")
    tmp.replace(dove)
    return dove


def mani_sulla_voce(scene: list[dict], clip: list[dict], fotogrammi: int) -> list[dict]:
    """«Mani e voce» con la voce registrata a parte: quale pezzo di quale video delle mani sta sotto ogni tratto
    del parlato. `scene`: quelle che hanno voce, in ordine ({id, t0, t1} nel tempo del video finito); `clip`: i
    video delle mani in ordine ({id, durata, da, a, scene: [prima, ultima] o niente}).

    Un video copre una o più scene di fila. Chi ha le sue scene indicate le tiene (la prima indicazione vince);
    gli altri si prendono, in ordine, le scene rimaste scoperte: una a testa, e l'ultimo tutte quelle che restano.
    Una scena rimasta senza video si attacca al video vicino. Dentro il suo tratto il video scorre tutto, dalla
    partenza alla fine scelte, alla velocità che serve per finire insieme alla voce; se è più corto della voce
    scorre al naturale e poi resta fermo sull'ultima immagine (il disegno finito)."""
    if not scene or not clip:
        return []
    indice = {s["id"]: k for k, s in enumerate(scene)}
    di = [None] * len(scene)
    liberi = []
    for c in clip:
        sc = c.get("scene") if isinstance(c.get("scene"), list) and len(c["scene"]) == 2 else None
        if sc and sc[0] in indice and sc[1] in indice:
            a, b = sorted((indice[sc[0]], indice[sc[1]]))
            presi = [k for k in range(a, b + 1) if di[k] is None]
            for k in presi:
                di[k] = c["id"]
            if presi:
                continue
        elif sc:
            continue                                           # scene che non ci sono più: quel video resta fuori
        else:
            liberi.append(c)
    scoperte = [k for k in range(len(scene)) if di[k] is None]
    for n, c in enumerate(liberi):
        if not scoperte:
            break
        if n == len(liberi) - 1:
            # l'ultimo si prende le scene rimaste, finché sono di fila
            k0 = scoperte.pop(0)
            di[k0] = c["id"]
            while scoperte and scoperte[0] == k0 + 1:
                k0 = scoperte.pop(0)
                di[k0] = c["id"]
        else:
            di[scoperte.pop(0)] = c["id"]
    if all(x is None for x in di):
        return []
    for k in range(len(di)):                                    # le scene senza video: quello di prima, o quello dopo
        if di[k] is None:
            di[k] = di[k - 1] if k and di[k - 1] is not None else next(x for x in di[k:] if x is not None)
    per_id = {c["id"]: c for c in clip}
    tratti: list[dict] = []
    for k, s in enumerate(scene):
        if tratti and tratti[-1]["clip"] == di[k] and tratti[-1]["fine"] == k - 1:
            tratti[-1]["fine"] = k
            tratti[-1]["scene"].append(s["id"])
        else:
            tratti.append({"clip": di[k], "inizio": k, "fine": k, "scene": [s["id"]]})
    out, viste = [], {}
    for n, t in enumerate(tratti):
        c = per_id[t["clip"]]
        f0 = 0 if n == 0 else round(scene[t["inizio"]]["t0"] * FPS)
        f1 = fotogrammi if n == len(tratti) - 1 else round(scene[t["fine"]]["t1"] * FPS)
        if f1 - f0 < 3:
            continue
        da = min(max(0.0, float(c.get("da") or 0)), max(0.0, c["durata"] - .2))
        a = float(c.get("a") or 0)
        a = min(c["durata"], a) if a > da + .2 else c["durata"]
        # lo stesso video tornato una seconda volta (due tratti staccati) riparte da dove era arrivato
        da = max(da, viste.get(c["id"], da))
        if a - da < .2:
            da = max(0.0, a - .2)
        durata = (f1 - f0) / FPS
        passo = max(1.0, (a - da) / durata)
        viste[c["id"]] = a
        out.append({"clip": c["id"], "t0": round(da, 3), "t1": round(a, 3), "n": f1 - f0, "o0": round(f0 / FPS, 4),
                    "passo": round(passo, 4), "fermo": round(max(0.0, durata - (a - da)), 3), "scene": t["scene"]})
    return out


def chiave_mani(c: dict, g: dict, rit: tuple, cubo_nome: str) -> str:
    try:
        st = Path(c["file"]).stat()
        impronta = [st.st_size, int(st.st_mtime)]
    except OSError:
        impronta = [0, 0]
    dati = [VERSIONE, "mani", c["file"], impronta, g["t0"], g["t1"], g["n"], g["passo"], list(rit), cubo_nome]
    return "m-" + hashlib.sha1(json.dumps(dati).encode()).hexdigest()[:16] + ".mov"


def rendi_mani(c: dict, g: dict, rit: tuple, cubo_nome: str, lavoro: Path, nome: str) -> Path:
    """Un tratto del video delle mani, senza audio: in verticale, colorato, alla velocità che lo fa finire con la
    voce. Se finisce prima resta fermo sull'ultima immagine."""
    dove = lavoro / nome
    if dove.exists() and dove.stat().st_size > 1000:
        return dove
    f = ricava.ffmpeg()
    qualita = ["-preset", "veryfast", "-crf", "14", "-bf", "0"] if f["video"] == "libx264" else ["-b:v", "24M"]
    durata = g["n"] / FPS
    video = (f"[0:v:0]setpts=(PTS-STARTPTS)/{g['passo']:.4f},fps={FPS},{_filtro_video(c, rit, cubo_nome)},"
             f"tpad=stop_mode=clone:stop_duration={durata + 2:.3f}[v]")
    tmp = lavoro / ("tmp-" + nome)
    _esegui([f["exe"], "-y", "-loglevel", "error", "-ss", f"{g['t0']:.3f}", "-t", f"{g['t1'] - g['t0']:.3f}", "-i", c["file"],
             "-filter_complex", video, "-map", "[v]", "-an", "-frames:v", str(g["n"]), "-c:v", f["video"], *qualita,
             "-g", str(FPS), "-pix_fmt", "yuv420p", tmp.name],
            cwd=lavoro, cosa=f"Il video delle mani «{Path(c['file']).name}»")
    tmp.replace(dove)
    return dove


def comando_fotogrammi() -> list[str]:
    """La riga di ffmpeg che riceve fotogrammi 1080×1920 già disegnati (rgb24, dallo standard input) e ne fa un
    pezzo come gli altri: stesso codificatore, stessa cadenza. Manca solo il nome del file."""
    f = ricava.ffmpeg()
    qualita = ["-preset", "veryfast", "-crf", "14", "-bf", "0"] if f["video"] == "libx264" else ["-b:v", "24M"]
    return [f["exe"], "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
            "-an", "-c:v", f["video"], *qualita, "-g", str(FPS), "-pix_fmt", "yuv420p"]


def unisci(nomi: list[str], lavoro: Path, uscita: Path, voce: list[str] | None = None) -> None:
    """I pezzi in fila in un solo video (le immagini non si ricomprimono), con la voce portata al volume giusto
    per i social (-16 LUFS) in due passate: prima si misura, poi si corregge senza pompare. Con `voce` l'audio
    non viene dai pezzi del video ma da quelli della voce registrata a parte, messi in fila allo stesso modo."""
    (lavoro / "lista.txt").write_text("".join(f"file '{n}'\n" for n in nomi), encoding="utf-8")
    ingresso = ["-f", "concat", "-safe", "0", "-i", "lista.txt"]
    mappa = []
    if voce:
        (lavoro / "lista-voce.txt").write_text("".join(f"file '{n}'\n" for n in voce), encoding="utf-8")
        suono = ["-f", "concat", "-safe", "0", "-i", "lista-voce.txt"]
        mappa = ["-map", "0:v:0", "-map", "1:a:0"]
    else:
        suono = ingresso
    filtro = "highpass=f=70"
    try:
        r = subprocess.run([exe(), "-hide_banner", *suono, "-vn", "-af",
                            "highpass=f=70,loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"],
                           cwd=str(lavoro), capture_output=True, text=True, errors="replace", timeout=900)
        m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr, re.S)
        d = json.loads(m[0]) if m else {}
        chiavi = ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")
        if d and all(math.isfinite(float(d[k])) for k in chiavi) and float(d["input_i"]) > -60:
            filtro += (f",loudnorm=I=-16:TP=-1.5:LRA=11:measured_I={d['input_i']}:measured_TP={d['input_tp']}:"
                       f"measured_LRA={d['input_lra']}:measured_thresh={d['input_thresh']}:offset={d['target_offset']}:"
                       "linear=true")
    except (OSError, subprocess.SubprocessError, ValueError, KeyError):
        pass                                                   # senza misura il volume resta quello del girato
    tmp = uscita.with_name("tmp-" + uscita.name)
    _esegui([exe(), "-y", "-loglevel", "error", *ingresso, *(suono if voce else []), *mappa, "-c:v", "copy",
             "-af", filtro + ",aresample=48000",
             "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", str(tmp)],
            cwd=lavoro, cosa="L'unione dei pezzi")
    tmp.replace(uscita)


def fotogramma(c: dict, t: float, rit: tuple, cubo_file: Path, larg: int = 540) -> bytes:
    """Un fotogramma del girato com'è con una certa resa: per scegliere il colore senza rimontare tutto."""
    alt = round(larg * H / W / 2) * 2
    r = subprocess.run([exe(), "-loglevel", "error", "-ss", f"{max(0, t):.3f}", "-i", c["file"], "-frames:v", "1",
                        "-vf", _filtro_video(c, rit, cubo_file.name, larg, alt), "-f", "image2", "-c:v", "mjpeg",
                        "-q:v", "3", "-"], cwd=str(cubo_file.parent), capture_output=True, timeout=120)
    if r.returncode != 0 or not r.stdout:
        raise NonSiPuo("Non riesco a leggere un fotogramma da questa clip.")
    return r.stdout


def espressione(chiavi: list[dict], campo: str) -> str:
    """Il valore di `campo` nel tempo, scritto come lo capisce ffmpeg: fermo tra un punto e l'altro, morbido
    nei passaggi (la stessa curva che usa il browser per l'anteprima)."""
    parti = [f"{chiavi[0][campo]:.2f}"]
    for a, b in zip(chiavi, chiavi[1:]):
        d = b[campo] - a[campo]
        if abs(d) < .01:
            continue
        dt = b["t"] - a["t"]
        if dt < .5 / FPS:
            parti.append(f"{d:+.2f}*gte(t,{b['t']:.4f})")
        else:
            u = f"clip((t-{a['t']:.4f})/{dt:.4f},0,1)"
            parti.append(f"{d:+.2f}*{u}*{u}*(3-2*{u})")
    return "".join(parti)


def geometria_pulita(chiavi) -> list[dict]:
    """I punti chiave del riquadro del video ({t, x, y, w, h}) come arrivano dal browser, controllati."""
    out = []
    for k in chiavi if isinstance(chiavi, list) else []:
        try:
            p = {c: float(k[c]) for c in ("t", "x", "y", "w", "h")}
        except (KeyError, TypeError, ValueError):
            continue
        if not all(math.isfinite(v) for v in p.values()) or not (40 <= p["w"] <= 4 * W and 40 <= p["h"] <= 4 * H):
            continue
        if not (-4 * W <= p["x"] <= W and -4 * H <= p["y"] <= H):
            continue
        if out and p["t"] < out[-1]["t"]:
            continue
        out.append(p)
    return out[:400]


def _fermo(chiavi: list[dict]) -> bool:
    return all(abs(k[c] - v) < .5 for k in chiavi for c, v in (("x", 0), ("y", 0), ("w", W), ("h", H)))


def comando_finale(base: Path, uscita: Path, chiavi: list[dict], fotogrammi: int, fondo: str = "fffdf8") -> list[str]:
    """Il comando che mette insieme il video montato (ingresso 0) e le grafiche che arrivano dal browser come
    PNG trasparenti (ingresso 1, dal canale d'ingresso). Se il riquadro del video si muove, il video viene
    rimpicciolito e spostato fotogramma per fotogramma sopra un fondo color carta."""
    f = ricava.ffmpeg()
    if not chiavi or _fermo(chiavi):
        grafo = "[0:v]format=yuv444p[b];[1:v]format=rgba[g];[b][g]overlay=0:0:format=auto:eof_action=repeat"
    else:
        w, h = espressione(chiavi, "w"), espressione(chiavi, "h")
        grafo = (f"color=c=0x{fondo}:s={W}x{H}:r={FPS}[c];"
                 f"[0:v]format=yuv444p,scale=w='2*trunc(({w})/2)':h='2*trunc(({h})/2)':eval=frame:flags=bicubic[v];"
                 f"[c][v]overlay=x='{espressione(chiavi, 'x')}':y='{espressione(chiavi, 'y')}':eval=frame:shortest=1[b];"
                 "[1:v]format=rgba[g];[b][g]overlay=0:0:format=auto:eof_action=repeat")
    grafo += (",format=yuv420p,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv[o]")
    qualita = {"libx264": ["-preset", "medium", "-crf", "17", "-profile:v", "high"],
               "h264_videotoolbox": ["-b:v", "12M", "-profile:v", "high"], "libopenh264": ["-b:v", "12M"]}[f["video"]]
    return [f["exe"], "-y", "-loglevel", "error", "-i", str(base), "-f", "image2pipe", "-framerate", str(FPS),
            "-c:v", "png", "-i", "-", "-filter_complex", grafo, "-map", "[o]", "-map", "0:a?",
            "-frames:v", str(fotogrammi), "-c:v", f["video"], *qualita, "-r", str(FPS),
            "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-color_range", "tv",
            "-c:a", "copy", "-movflags", "+faststart", str(uscita)]


def copertina(video: Path, t: float, dove: Path) -> None:
    _esegui([exe(), "-y", "-loglevel", "error", "-ss", f"{max(0, t):.3f}", "-i", str(video), "-frames:v", "1",
             "-q:v", "2", str(dove)], cosa="La copertina")
