"""Le due liste di Andrea: «Letti» e «Da studiare».

- **Letti**: ogni articolo con almeno una lettura terminata nella modalità Focus dello Studio
  (vedi lettura.py). Non si salva niente di nuovo: la lista si ricava da `dati/letture.json`.
- **Da studiare**: articoli col PDF che si mettono in lista col segnalibro (libreria, scheda
  dell'articolo, ricerca, copertine dello Studio). Il segno sta in `metadati.json` dell'articolo,
  campo `da_studiare` (data e ora in cui l'ho aggiunto), così segue l'articolo se cambia cartella e
  sopravvive a una ricostruzione del catalogo.

Entrambe sono filtri dello scaffale dello Studio, accanto a «Con appunti» e «In italiano»:
«Da studiare» divide gli articoli per raccolta, «Letti» li mette dal più recente.
"""

from __future__ import annotations

from datetime import datetime

import libreria as lib
import lettura

MIN_SECONDI = 30          # come nei dati di lettura: sotto, la lettura è stata avviata per sbaglio


class NonSiPuo(ValueError):
    pass


# --------------------------------------------------------------------------- #
# Da studiare
# --------------------------------------------------------------------------- #

def imposta_da_studiare(uid: str, si: bool) -> dict:
    a = lib.articolo(uid)
    if not a:
        raise NonSiPuo("Articolo non trovato")
    cartella = lib.LIBRERIA / a["cartella"]
    if si and not lib.trova_pdf(cartella):
        raise NonSiPuo("Questo articolo non ha ancora il PDF: procuralo e poi lo metti da studiare.")
    meta = lib.leggi_meta(cartella)
    if si:
        meta["da_studiare"] = meta.get("da_studiare") or datetime.now().isoformat(timespec="seconds")
    else:
        meta.pop("da_studiare", None)
    lib.scrivi_meta(cartella, meta)
    lib.registra(cartella, meta)
    return {"uid": uid, "da_studiare": bool(meta.get("da_studiare")), "n": conta_da_studiare()}


def conta_da_studiare() -> int:
    with lib.connetti() as con:
        return con.execute("SELECT COUNT(*) FROM articoli WHERE da_studiare IS NOT NULL").fetchone()[0]


# --------------------------------------------------------------------------- #
# Letti
# --------------------------------------------------------------------------- #

def letti() -> list[dict]:
    """Un elemento per articolo letto, dal più recente: sessioni, tempo, se finito, velocità."""
    per_uid: dict[str, dict] = {}
    for s in lettura.tutte().values():
        if s.get("stato") != "finita":
            continue
        m = lettura.misure(s)
        if m["lettura"] < MIN_SECONDI:
            continue
        x = per_uid.setdefault(s["uid"], {"uid": s["uid"], "sessioni": 0, "secondi": 0.0, "finito": False,
                                          "prima": s["inizio"], "ultima": s["inizio"], "ppm": [], "versioni": set(),
                                          "pagina_max": 0, "npag": 0})
        x["sessioni"] += 1
        x["secondi"] += m["lettura"]
        x["finito"] = x["finito"] or bool(s.get("finito"))
        x["prima"] = min(x["prima"], s["inizio"])
        x["ultima"] = max(x["ultima"], s.get("fine") or s["inizio"])
        x["versioni"].add(s.get("versione") or "or")
        x["pagina_max"] = max(x["pagina_max"], s.get("pagina_max") or 0)
        x["npag"] = max(x["npag"], s.get("npag") or 0)
        if m["ppm"]:
            x["ppm"].append(m["ppm"])
    sessioni = [s for s in lettura.tutte().values() if s.get("stato") == "finita"]
    out = []
    for x in per_uid.values():
        # letto tutto anche se le pagine lette in più volte (o fino alla bibliografia) coprono l'articolo
        cop = lettura.copertura(x["uid"], sessioni)
        x["finito"] = x["finito"] or cop["completo"]
        if not x["finito"] and cop.get("ultima") is not None:
            x["fino_a"] = len([p for p in cop["lette"] if p <= cop["ultima"]]) / (cop["ultima"] + 1)
        a = lib.articolo(x["uid"])
        if not a:                     # articolo tolto dalla libreria
            continue
        x["ppm"] = round(sum(x["ppm"]) / len(x["ppm"])) if x["ppm"] else None
        x["versioni"] = sorted(x["versioni"])
        x["quando"] = datetime.fromtimestamp(x["ultima"] / 1000)
        if x["finito"]:
            x["fino_a"] = 1.0
        elif "fino_a" not in x:
            x["fino_a"] = min(1.0, (x["pagina_max"] + 1) / x["npag"]) if x["npag"] else None
        out.append({**a, **x})
    out.sort(key=lambda x: -x["ultima"])
    return out


