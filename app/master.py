"""Le slide del master di Andrea (Principi del comportamento) come riferimento per Claude nella Divulgazione.

Andrea mette i file (PDF, PowerPoint .pptx o Word .docx; Keynote va esportato in PDF) nella cartella
«Materiali del master» accanto alla libreria. Postilla ne estrae il testo slide per slide e lo tiene in
dati/master.json (si rifà da solo quando i file cambiano). Per ogni post sceglie le slide più vicine al tema
con un punteggio sulle parole in comune (niente Claude: costa zero) e le passa nel prompt come riferimento
per definizioni e terminologia coerenti con la formazione di Andrea. Non sono fonti da citare.
"""

from __future__ import annotations

import json
import logging
import math
import re
import threading
import zipfile
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree

import libreria as lib

ESTENSIONI = {".pdf", ".pptx", ".docx"}
MAX_RIFERIMENTI = 7000        # caratteri di slide nel prompt
MAX_SLIDE = 14
_blocco = threading.Lock()
logging.getLogger("pypdf").setLevel(logging.ERROR)

PAROLE_VUOTE = set("""
a ad al alla alle allo agli ai anche che chi ci con come cosa da dal dalla dalle dei del della delle dello degli di
e ed è era essere fa gli ha hanno i il in la le lo ma mi ne nei nel nella nelle non o per più può quando quanto
se si sia sono su sua sue suo sui tra tu un una uno vi questo questa questi queste quello quella loro molto
the of and to in for on with by an is are be as at or from that this these those it its not no can was were
""".split())


def cartella() -> Path:
    return lib.DB_PATH.parent.parent / "Materiali del master"


def _cache() -> Path:
    return lib.DB_PATH.parent / "master.json"


def _parole(testo: str) -> list[str]:
    out = []
    for w in re.findall(r"[a-zà-ÿ]{3,}", (testo or "").lower()):
        if w in PAROLE_VUOTE:
            continue
        out.append(w[:7])          # radice grossolana: rinforzo/rinforzi/rinforzatore, reinforcement/reinforcer
    return out


def _testo_pptx(f: Path) -> list[tuple[int, str]]:
    ns = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
    with zipfile.ZipFile(f) as z:
        numeri = sorted(int(m.group(1)) for m in (re.fullmatch(r"ppt/slides/slide(\d+)\.xml", n) for n in z.namelist()) if m)
        slide = []
        for n in numeri:
            radice = ElementTree.fromstring(z.read(f"ppt/slides/slide{n}.xml"))
            paragrafi = []
            for p in radice.iter(ns + "p"):
                riga = "".join(t.text or "" for t in p.iter(ns + "t")).strip()
                if riga:
                    paragrafi.append(riga)
            slide.append((n, "\n".join(paragrafi)))
    return slide


def _testo_docx(f: Path) -> list[tuple[int, str]]:
    """Un documento Word (per esempio una study guide): diviso in blocchi di circa 1200 caratteri, uno per «pagina»."""
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    with zipfile.ZipFile(f) as z:
        radice = ElementTree.fromstring(z.read("word/document.xml"))
    blocchi, attuale = [], ""
    for p in radice.iter(ns + "p"):
        riga = "".join(t.text or "" for t in p.iter(ns + "t")).strip()
        if not riga:
            continue
        if attuale and len(attuale) + len(riga) > 1200:
            blocchi.append(attuale)
            attuale = ""
        attuale = f"{attuale}\n{riga}" if attuale else riga
    if attuale:
        blocchi.append(attuale)
    return list(enumerate(blocchi, 1))


def _testo_pdf(f: Path) -> list[tuple[int, str]]:
    from pypdf import PdfReader
    return [(n, (p.extract_text() or "").strip()) for n, p in enumerate(PdfReader(str(f)).pages, 1)]


def _senza_ripetute(testi: list[tuple[int, str]]) -> list[tuple[int, str]]:
    """Toglie le righe che si ripetono su molte slide dello stesso file (piè di pagina, avvisi, date) e i numeri soli."""
    righe = [[r.strip() for r in t.splitlines()] for _, t in testi]
    conta = Counter(r for rr in righe for r in set(rr) if r)
    soglia = max(3, len(testi) * 0.3)
    out = []
    for (n, _), rr in zip(testi, righe):
        tenute = [r for r in rr if r and conta[r] < soglia and not re.fullmatch(r"[\d/.\-\s]+", r)]
        out.append((n, "\n".join(tenute)))
    return out


def _file() -> list[Path]:
    c = cartella()
    if not c.is_dir():
        return []
    return sorted(f for f in c.rglob("*") if f.suffix.lower() in ESTENSIONI and not f.name.startswith((".", "~$")))


def indice() -> dict:
    """{"file": {nome: firma}, "slide": [{"file", "n", "testo"}]}, rifatto se i file sono cambiati."""
    with _blocco:
        file = _file()
        firme = {str(f.relative_to(cartella())): f"{f.stat().st_mtime_ns}-{f.stat().st_size}" for f in file}
        try:
            vecchio = json.loads(_cache().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            vecchio = {}
        if vecchio.get("file") == firme:
            return vecchio
        slide, errori = [], []
        for f in file:
            nome = str(f.relative_to(cartella()))
            try:
                testi = {".pptx": _testo_pptx, ".docx": _testo_docx}.get(f.suffix.lower(), _testo_pdf)(f)
            except Exception as e:  # un file rovinato non blocca gli altri
                errori.append(f"{nome}: {e.__class__.__name__}")
                continue
            testi = _senza_ripetute([(n, t.encode("utf-8", "ignore").decode("utf-8")) for n, t in testi])
            for n, t in testi:
                t = re.sub(r"[ \t]+", " ", t).strip()
                if len(t) >= 40:
                    slide.append({"file": nome, "n": n, "testo": t[:2500]})
        nuovo = {"file": firme, "slide": slide, "errori": errori}
        try:
            _cache().parent.mkdir(parents=True, exist_ok=True)
            _cache().write_text(json.dumps(nuovo, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
        return nuovo


def stato() -> dict:
    i = indice()
    return {"cartella": str(cartella()), "file": len(i.get("file") or {}), "slide": len(i.get("slide") or []),
            "errori": i.get("errori") or []}


def pertinenti(argomento: str, massimo: int = MAX_SLIDE) -> list[dict]:
    """Le slide più vicine all'argomento (titolo, tema, abstract…), in ordine di file e pagina."""
    slide = indice().get("slide") or []
    domanda = Counter(_parole(argomento))
    if not slide or not domanda:
        return []
    df = Counter(w for s in slide for w in set(_parole(s["testo"])))
    tot = len(slide)
    punti = []
    for k, s in enumerate(slide):
        parole = Counter(_parole(s["testo"]))
        p = sum(min(c, 3) * math.log(1 + tot / df[w]) for w, c in parole.items() if w in domanda)
        if p > 0:
            punti.append((p / math.sqrt(10 + sum(parole.values())), k))
    punti.sort(reverse=True)
    scelte, car = [], 0
    for _, k in punti[:massimo]:
        if car + len(slide[k]["testo"]) > MAX_RIFERIMENTI:
            continue
        scelte.append(k)
        car += len(slide[k]["testo"])
    return [slide[k] for k in sorted(scelte)]


def blocco_prompt(argomento: str) -> str:
    """Il pezzo di prompt con le slide del master pertinenti, o "" se non ce ne sono."""
    try:
        scelte = pertinenti(argomento)
    except Exception:
        return ""
    if not scelte:
        return ""
    testo = "\n\n".join(f"[{s['file']} · slide {s['n']}]\n{s['testo']}" for s in scelte)
    return ("\n\nSLIDE DEL MASTER DI ANDREA (Principi del comportamento)\n<documento>\n" + testo + "\n</documento>\n"
            "Sono le slide del corso in cui Andrea si sta formando. Usale come riferimento per le definizioni, la "
            "terminologia e l'impostazione concettuale, così che il carosello sia coerente con la sua formazione. "
            "Non sono una fonte da citare e non vanno copiate parola per parola; i dati e i risultati vengono "
            "solo dagli articoli. Se una slide e un articolo non coincidono, vale l'articolo.\n")
