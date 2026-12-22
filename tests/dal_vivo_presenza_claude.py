"""Prova dal vivo dello script di «Con te presente» scritto da Claude vero, su una COPIA delle bozze: i post veri e i
reel già preparati non vengono toccati, la produzione di prova nasce in una cartella che poi sparisce.

    uv run python tests/dal_vivo_presenza_claude.py [id del post] [--da-zero "argomento"] [--salva cartella]
                                                   [--bozze /percorso/di/un/bozze.json]

Di serie parte da un post (quello indicato, o il primo con almeno quattro schede): è il «reel da un contenuto già
presente». Con `--da-zero` parte da un argomento, senza fonti.

Chiede lo script a Claude e lo rilegge come lo leggerà il montaggio:
- la risposta deve leggersi come script (scene e battute) e non avere testo fuori dalle etichette;
- le misure chieste: 6-12 battute, 80-150 parole, ogni battuta da 6 a 22 parole, apertura in testa e chiusura in
  coda, al massimo due schemi, le scritte entro i loro caratteri;
- ogni voce di uno schema deve essere nominata nelle battute della sua scena, nello stesso ordine: è da lì che il
  montaggio sa quando farla comparire (stessa regola di `passi` in parlato.js);
- niente cifre nelle battute e niente testo che si rivolge a chi guarda.
Con `--salva` lascia nella cartella la risposta di Claude com'è arrivata e lo script come è stato salvato.

Non è una prova automatica (il nome non comincia per `test`): costa UNA richiesta del piano Claude.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
from pathlib import Path
from unittest import mock

RADICE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RADICE / "app"))

import bozze  # noqa: E402
import divulgazione as dv  # noqa: E402
import impostazioni  # noqa: E402
import presenza  # noqa: E402

# Le parole con cui un testo si rivolge a chi guarda: nei contenuti di Andrea non ci devono essere
RIVOLTO = re.compile(r"\b(tu|ti|te|tuo|tua|tuoi|tue|voi|vi|vostr[oaie]|segui|salva|scorri|commenta|guarda|scopri|"
                     r"prova a|pensa a|immagina)\b", re.I)
SCHEMI = ("elenco", "catena", "confronto", "matrice", "grafico")
ETICHETTE = re.compile(r"<(risposta|nome|didascalia)\b[^>]*>.*?</\1\s*>", re.DOTALL | re.IGNORECASE)
PAROLE_VICINE = 5                    # la pagina guarda due secondi indietro: a due parole e mezzo al secondo, cinque


def scrivi(r: dict) -> dict:
    print(json.dumps(r, ensure_ascii=False, indent=1), flush=True)
    return r


def norma(parola: str) -> str:
    """Come `norma` di parlato.js: minuscole, senza accenti né segni."""
    return "".join(c for c in unicodedata.normalize("NFD", str(parola or "").lower()) if c.isalnum())


def nominate(voci: list[str], battute: list[str]) -> tuple[list[bool], bool]:
    """Quali voci dello schema vengono nominate nelle battute della scena, e se l'ordine a voce è un altro: la stessa
    ricerca di `passi` in parlato.js, fatta sulle parole dello script invece che su quelle riconosciute nel girato."""
    dette = [n for n in (norma(w) for b in battute for w in b.split()) if n]

    def uguale(a: str, b: str) -> bool:
        return a == b or (len(a) >= 5 and len(b) >= 5 and a[:5] == b[:5])

    chiavi = [[x for x in (norma(w) for w in str(v).split()) if len(x) >= 4] for v in voci]
    sue = [[x for x in ch if not any(uguale(y, x) for q, altre in enumerate(chiavi) if q != k for y in altre)]
           for k, ch in enumerate(chiavi)]

    def lettura(in_fila: bool) -> list[bool]:
        trovate, prese, dopo = [False] * len(voci), set(), -1

        def cerca(lista: list[str]) -> int:
            return next((i for i, d in enumerate(dette) if i > dopo and i not in prese and any(uguale(ch, d) for ch in lista)), -1)

        def prendi(k: int, i: int) -> int:
            j = i
            for q in range(i - 1, dopo, -1):                 # la nomina comincia prima, se le parole di prima sono sue
                if i - q >= PAROLE_VICINE:
                    break
                if len(dette[q]) < 4:
                    continue
                if not any(uguale(ch, dette[q]) for ch in chiavi[k]):
                    break
                j = q
            prese.update(range(j, i + 1))
            trovate[k] = True
            return i

        if in_fila:
            for k in range(len(voci)):
                i = cerca(sue[k])
                if i < 0:
                    i = cerca(chiavi[k])
                if i >= 0:
                    dopo = prendi(k, i)
        else:
            for liste in (sue, chiavi):
                for k in range(len(voci)):
                    if not trovate[k]:
                        i = cerca(liste[k])
                        if i >= 0:
                            prendi(k, i)
        return trovate

    fila, libera = lettura(True), lettura(False)
    return (libera, True) if sum(libera) > sum(fila) else (fila, False)


def scritte(scena: dict) -> list[str]:
    """Tutto quello che di una scena finisce sullo schermo."""
    return [str(scena[k]) for k in ("occhiello", "titolo", "scritta", "testo") if scena.get(k)] \
        + [x for k in ("voci", "righe", "colonne") for x in scena.get(k) or [] if x]


def rileggi(pr: dict, grezza: str) -> list[str]:
    """Le note: tutto quello che nello script non è come è stato chiesto."""
    note: list[str] = []
    scene = (pr.get("copione") or {}).get("scene") or []
    m = presenza.misura(pr.get("copione") or {})
    fuori = ETICHETTE.sub("", presenza._SCENA.sub("", grezza)).strip()
    if fuori:
        note.append(f"fuori dalle etichette c'è del testo: «{fuori[:120]}»")
    arrivate = len(presenza._SCENA.findall(grezza))
    if arrivate != len(scene):
        note.append(f"Claude ha scritto {arrivate} scene, se ne leggono {len(scene)}")
    if not 6 <= m["battute"] <= 12:
        note.append(f"le battute sono {m['battute']} (chieste da 6 a 12)")
    if not 80 <= m["parole"] <= 150:
        note.append(f"le parole sono {m['parole']} (chieste da 80 a 150): circa {m['secondi']} secondi")
    for b in presenza.battute_di(pr.get("copione") or {}):
        n = len(b["testo"].split())
        if not 6 <= n <= 22:
            note.append(f"una battuta di {n} parole (chieste da 6 a 22): «{b['testo'][:70]}»")
        if re.search(r"\d", b["testo"]):
            note.append(f"una battuta con le cifre, a voce si scrivono in lettere: «{b['testo'][:70]}»")
    if scene and scene[0]["tipo"] != "apertura":
        note.append(f"la prima scena è «{scene[0]['tipo']}», non l'apertura")
    if scene and scene[-1]["tipo"] != "chiusura":
        note.append(f"l'ultima scena è «{scene[-1]['tipo']}», non la chiusura")
    schemi = [s for s in scene if s["tipo"] in SCHEMI]
    if len(schemi) > 2:
        note.append(f"gli schemi sono {len(schemi)} (al massimo due)")
    for s in scene:
        t = presenza.TIPI[s["tipo"]]
        if not s.get("battute"):
            note.append(f"la scena «{s['tipo']}» non ha battute: resterebbe sullo schermo per un istante")
        lunghe = [(s.get(k) or "", massimo) for k, _, massimo in t["campi"]] \
            + [(x, t[k]) for k in ("righe", "colonne") if t.get(k) for x in s.get(k) or []] \
            + [(v, t["voci"][2]) for v in s.get("voci") or [] if t.get("voci")]
        note += [f"scritta più lunga dei suoi {massimo} caratteri ({len(x)}): «{x[:70]}»" for x, massimo in lunghe if len(x) > massimo]
        if not t.get("voci"):
            continue
        voci = s.get("voci") or []
        if not t["voci"][0] <= len(voci) <= t["voci"][1] or (s["tipo"] == "confronto" and len(voci) % 2):
            note.append(f"lo schema «{s['tipo']}» ha {len(voci)} voci")
        trovate, altro_ordine = nominate(voci, [b["testo"] for b in s.get("battute") or []])
        mute = [v for v, ok in zip(voci, trovate) if not ok]
        if mute:
            note.append(f"nello schema «{s['tipo']}» queste voci non vengono nominate nelle battute, comparirebbero a "
                        f"tempo stimato: {', '.join('«' + v + '»' for v in mute)}")
        if altro_ordine:
            note.append(f"nello schema «{s['tipo']}» le voci vengono dette in un ordine diverso da quello scritto")
    testi = [b["testo"] for b in presenza.battute_di(pr.get("copione") or {})] + [x for s in scene for x in scritte(s)] \
        + [pr.get("didascalia") or ""]
    rivolte = sorted({x.group(0).lower() for t in testi for x in RIVOLTO.finditer(t)})
    if rivolte:
        note.append(f"da rileggere, forse si rivolge a chi guarda: {', '.join(rivolte)}")
    return note


def chiedi(pid: str) -> tuple[dict, str]:
    """La richiesta a Claude, con i tempi; rende anche la risposta com'è arrivata."""
    inizio = time.monotonic()
    primo: list[float] = []
    grezza: list[str] = []
    vera = dv.chiedi_testo

    def registra(*a, **k):
        grezza.append(vera(*a, **k))
        return grezza[-1]

    def avanzamento(_frazione, messaggio=""):
        if not primo and messaggio and not messaggio.startswith(("Claude legge", "Claude sta ragionando")):
            primo.append(time.monotonic() - inizio)

    try:
        with mock.patch.object(dv, "chiedi_testo", registra):
            presenza.scrivi_copione(pid, "", avanzamento)
    except Exception as e:  # noqa: BLE001  (qui interessa qualunque errore, con il suo dettaglio)
        return {"errore": f"{type(e).__name__}: {e}", "dettaglio": str(getattr(e, "dettaglio", ""))[:2000],
                "secondi": round(time.monotonic() - inizio, 1)}, (grezza[-1] if grezza else "")
    return {"secondi": round(time.monotonic() - inizio, 1), "primo_testo_dopo": round(primo[0], 1) if primo else None}, grezza[-1]


def main() -> int:
    def opzione(nome: str) -> str:
        return sys.argv[sys.argv.index(nome) + 1] if nome in sys.argv and len(sys.argv) > sys.argv.index(nome) + 1 else ""

    argomento, salva = opzione("--da-zero"), opzione("--salva")
    sorgente = Path(opzione("--bozze")).expanduser() if opzione("--bozze") else dv.cartella() / "bozze.json"
    dati = {opzione(n) for n in ("--da-zero", "--salva", "--bozze")}
    indicato = next((a for a in sys.argv[1:] if not a.startswith("--") and a not in dati), "")
    if not argomento and not sorgente.exists():
        print(f"Non trovo {sorgente}")
        return 2
    with tempfile.TemporaryDirectory() as tmp:
        copia = Path(tmp) / "divulgazione"
        copia.mkdir()
        if sorgente.exists():
            shutil.copy(sorgente, copia / "bozze.json")
        with (mock.patch.object(dv, "cartella", lambda: copia),
              mock.patch.object(dv, "cartella_immagini", lambda: Path(tmp) / "Divulgazione"),
              mock.patch.object(impostazioni, "salva", lambda *_a, **_k: None)):
            if argomento:
                origine = {"tipo": "nuovo", "argomento": argomento, "note": ""}
            else:
                adatti = [p for p in bozze.bozze()["post"] if p.get("stato") not in dv.VUOTI and len(p.get("slide") or []) >= 4
                          and not p.get("solo_copertina")]
                if not adatti:
                    print("Nessun post con almeno quattro schede da cui partire: usa --da-zero \"argomento\".")
                    return 2
                scelto = next((p for p in adatti if p["id"] == indicato), adatti[0])
                origine = {"tipo": "post", "sid": dv.BOZZE, "pid": scelto["id"]}
            pr = presenza.crea("reel", origine)
            claude = shutil.which("claude")
            versione = subprocess.run([claude, "--version"], capture_output=True, text=True, timeout=30).stdout.strip() if claude else "?"
            scrivi({"parte_da": pr["origine"], "testata": pr.get("testata"), "fonti": pr.get("fonti"),
                    "motore": "simulato (nessuna richiesta a Claude)" if os.environ.get("ABA_MOTORE_SIMULATO") == "1" else "Claude",
                    "modello": dv.modello_scrittura(), "claude_code": versione, "lavoro_su": str(copia)})
            r, grezza = chiedi(pr["id"])
            r = {"prova": "script del reel scritto da Claude", **r}
            note: list[str] = []
            if not r.get("errore"):
                pr = presenza.leggi(pr["id"])
                r.update(misura=presenza.misura(pr["copione"]), titolo=pr.get("titolo"), risposta=pr.get("risposta"),
                         didascalia=pr.get("didascalia"),
                         scene=[{k: ([b["testo"] for b in v] if k == "battute" else v) for k, v in s.items() if k != "id"}
                                for s in pr["copione"]["scene"]])
                note = rileggi(pr, grezza)
                try:                                         # quello che la pagina mostrerebbe: deve reggere
                    presenza.per_pagina(pr)
                except Exception as e:  # noqa: BLE001
                    note.append(f"la pagina non riuscirebbe a mostrarlo: {type(e).__name__}: {e}")
            if salva:
                dove = Path(salva).expanduser()
                dove.mkdir(parents=True, exist_ok=True)
                (dove / "script-risposta-di-claude.txt").write_text(grezza, encoding="utf-8")
                if not r.get("errore"):
                    (dove / "script-salvato.json").write_text(json.dumps(pr, ensure_ascii=False, indent=1), encoding="utf-8")
                r["salvato_in"] = str(dove)
            r.update({"esito": "errore" if r.get("errore") else "da guardare" if note else "ok", "note": note})
            scrivi(r)
    print(f"\nRIASSUNTO: script {r['esito']} in {r.get('secondi', '?')} s"
          + (f", {r['misura']['battute']} battute, {r['misura']['parole']} parole, circa {r['misura']['secondi']} secondi di video"
             if r.get("misura") else "") + (f"; {len(note)} note" if note else "") + ".")
    return 0 if r["esito"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
