"""Estrazione del testo dei PDF, pagina per pagina, salvata in `testo.json` nella cartella dell'articolo.

I numeri di pagina servono al passo 4 (chat con citazioni). I PDF scansionati (solo immagini,
senza testo) vengono riconosciuti e segnalati.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime
from pathlib import Path

from pypdf import PdfReader

import libreria as lib

logging.getLogger("pypdf").setLevel(logging.ERROR)
FILE = "testo.json"
MIN_CARATTERI_PAGINA = 200  # sotto questa media il PDF è considerato scansionato


def _pulisci(t: str) -> str:
    t = t.replace("­", "")                       # trattini morbidi
    t = re.sub(r"(\w)-\n(\w)", r"\1\2", t)            # parole spezzate a fine riga
    t = re.sub(r"[ \t]+", " ", t)
    return re.sub(r"\n{3,}", "\n\n", t).strip()


def estrai(cartella: Path, forza: bool = False) -> dict:
    """Ritorna {"pagine": [{"n", "testo"}], "scansionato": bool, ...}; usa la copia salvata se aggiornata."""
    pdf = lib.trova_pdf(cartella)
    if not pdf:
        return {"pagine": [], "scansionato": False, "senza_pdf": True}
    cache = cartella / FILE
    firma = f"{pdf.name}:{pdf.stat().st_size}:{int(pdf.stat().st_mtime)}"
    if cache.exists() and not forza:
        try:
            d = json.loads(cache.read_text(encoding="utf-8"))
            if d.get("firma") == firma:
                return d
        except (OSError, json.JSONDecodeError):
            pass
    pagine = []
    try:
        for i, p in enumerate(PdfReader(str(pdf)).pages, 1):
            try:
                pagine.append({"n": i, "testo": _pulisci(p.extract_text() or "")})
            except Exception:
                pagine.append({"n": i, "testo": ""})
    except Exception as e:
        return {"pagine": [], "scansionato": False, "errore": f"PDF illeggibile: {e}"}
    caratteri = sum(len(p["testo"]) for p in pagine)
    d = {
        "firma": firma,
        "estratto_il": datetime.now().isoformat(timespec="seconds"),
        "n_pagine": len(pagine),
        "caratteri": caratteri,
        "scansionato": bool(pagine) and caratteri / len(pagine) < MIN_CARATTERI_PAGINA,
        "pagine": pagine,
    }
    cache.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    return d


RE_BIBLIO = re.compile(r"^\s*(references|reference list|bibliography|literature cited|riferimenti bibliografici|bibliografia)\s*$",
                       re.IGNORECASE | re.MULTILINE)


def senza_bibliografia(pagine: list[dict]) -> list[dict]:
    """Toglie la bibliografia finale (dalla riga "References" in poi, se è nell'ultima parte del testo)."""
    totale = sum(len(p["testo"]) for p in pagine) or 1
    letti = 0
    for i, p in enumerate(pagine):
        m = RE_BIBLIO.search(p["testo"])
        if m and (letti + m.start()) / totale > 0.5:
            tagliata = {"n": p["n"], "testo": p["testo"][:m.start()].strip()}
            return pagine[:i] + ([tagliata] if tagliata["testo"] else [])
        letti += len(p["testo"])
    return pagine


def con_pagine(pagine: list[dict], max_caratteri: int | None = None) -> str:
    """Testo unico con i segnaposto [p. N], troncato a max_caratteri."""
    parti, tot = [], 0
    for p in pagine:
        blocco = f"[p. {p['n']}]\n{p['testo']}"
        if max_caratteri and tot + len(blocco) > max_caratteri:
            parti.append(blocco[: max(0, max_caratteri - tot)] + "\n[…testo troncato…]")
            break
        parti.append(blocco)
        tot += len(blocco)
    return "\n\n".join(parti)


def blocchi(pagine: list[dict], dimensione: int = 9000) -> list[dict]:
    """Divide il testo in blocchi di circa `dimensione` caratteri, rispettando i paragrafi."""
    out, corrente, pag = [], "", []
    for p in pagine:
        for par in re.split(r"\n\s*\n", p["testo"]):
            if corrente and len(corrente) + len(par) > dimensione:
                out.append({"testo": corrente.strip(), "pagine": sorted(set(pag))})
                corrente, pag = "", []
            corrente += par + "\n\n"
            pag.append(p["n"])
    if corrente.strip():
        out.append({"testo": corrente.strip(), "pagine": sorted(set(pag))})
    return out
