"""Le due liste di Andrea: «Letti» e «Da studiare».

- **Letti**: ogni articolo con almeno una lettura terminata nella modalità Focus dello Studio
  (vedi lettura.py). Non si salva niente di nuovo: la lista si ricava da `dati/letture.json`.
- **Da studiare**: articoli col PDF che si mettono in lista dal tasto «Da studiare» (libreria,
  scheda dell'articolo, ricerca). Il segno sta in `metadati.json` dell'articolo, campo
  `da_studiare` (data e ora in cui l'ho aggiunto), così segue l'articolo se cambia cartella e
  sopravvive a una ricostruzione del catalogo. La pagina li divide per argomento: la raccolta
  dell'articolo oppure, a scelta, i suoi tag.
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


def _articoli_da_studiare() -> list[dict]:
    with lib.connetti() as con:
        uids = [r[0] for r in con.execute("SELECT uid FROM articoli WHERE da_studiare IS NOT NULL ORDER BY da_studiare DESC")]
    out = []
    for u in uids:
        a = lib.articolo(u)
        if a:
            out.append(a)
    return out


def da_studiare(per: str = "raccolta") -> dict:
    """Gli articoli da studiare divisi per argomento: `per` = "raccolta" o "tag"."""
    letti_uid = {x["uid"]: x for x in letti()}
    articoli = []
    for a in _articoli_da_studiare():
        l = letti_uid.get(a["uid"])
        articoli.append({**a, "aggiunto": a["da_studiare"], "letto": l, "ha_pdf": not a.get("da_procurare")})
    gruppi: dict[str, list] = {}
    for a in articoli:
        if per == "tag":
            chiavi = a["tags"] or ["Senza tag"]
        else:
            chiavi = [a.get("topic") or lib.TOPIC_DEFAULT]
        for k in chiavi:
            gruppi.setdefault(k, []).append(a)
    # prima gli argomenti con più articoli, «Senza tag» sempre in fondo
    ordine = sorted(gruppi, key=lambda k: (k == "Senza tag", -len(gruppi[k]), k.lower()))
    return {"per": per, "n": len(articoli), "n_letti": sum(1 for a in articoli if a["letto"]),
            "gruppi": [{"nome": k, "articoli": gruppi[k], "letti": sum(1 for a in gruppi[k] if a["letto"])} for k in ordine]}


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
    out = []
    for x in per_uid.values():
        a = lib.articolo(x["uid"])
        if not a:                     # articolo tolto dalla libreria
            continue
        x["ppm"] = round(sum(x["ppm"]) / len(x["ppm"])) if x["ppm"] else None
        x["versioni"] = sorted(x["versioni"])
        x["quando"] = datetime.fromtimestamp(x["ultima"] / 1000)
        x["fino_a"] = 1.0 if x["finito"] else (min(1.0, (x["pagina_max"] + 1) / x["npag"]) if x["npag"] else None)
        out.append({**a, **x})
    out.sort(key=lambda x: -x["ultima"])
    return out


MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre",
        "novembre", "dicembre"]


def letti_per_mese() -> dict:
    elenco = letti()
    mesi: list[dict] = []
    for x in elenco:
        nome = f"{MESI[x['quando'].month - 1].capitalize()} {x['quando'].year}"
        if not mesi or mesi[-1]["nome"] != nome:
            mesi.append({"nome": nome, "articoli": []})
        mesi[-1]["articoli"].append(x)
    return {"n": len(elenco), "finiti": sum(1 for x in elenco if x["finito"]),
            "ore": sum(x["secondi"] for x in elenco) / 3600, "mesi": mesi}


def conta_letti() -> int:
    uids = set()
    for s in lettura.tutte().values():
        if s.get("stato") == "finita" and s.get("uid") not in uids and lettura.misure(s)["lettura"] >= MIN_SECONDI:
            uids.add(s["uid"])
    return len(uids)
