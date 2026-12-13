"""Modalità Focus dello Studio: le sessioni di lettura e i dati che se ne ricavano.

Nel lettore (static/lettura.js) si tocca «Avvia lettura», si può mettere in pausa (ogni pausa è
un'interruzione, con la sua durata) e alla fine si tocca «Termina». Il lettore tiene la sessione su
questo dispositivo e la manda intera al Mac a ogni cambiamento: qui si controlla e si salva in
`dati/letture.json`, accanto al catalogo. Per ogni sessione vince la versione col `t` più recente.

Una sessione:

    {"id": "l-1765...-ab12", "uid": "<articolo>", "versione": "or"|"it", "t": <ms ultima modifica>,
     "inizio": <ms>, "fine": <ms>|null, "stato": "lettura"|"pausa"|"finita",
     "pause": [{"da": <ms>, "a": <ms>|null, "motivo": "pausa"|"uscita"}],
     "pagina_inizio": 0, "pagina_max": 7, "npag": 12, "finito": true,
     "parole": 5230, "parole_doc": 7400, "lingua": "en"|"it"|null, "chiusa": "io"|"automatico",
     "pagine_viste": [0, 1, 2], "ultima_utile": 9, "completa": false}

`pagine_viste` sono le pagine aperte durante la lettura (le sessioni vecchie non ce l'hanno: vale
l'intervallo da pagina_inizio a pagina_max). `ultima_utile` è l'ultima pagina col testo dell'articolo,
prima della bibliografia: per dire che un articolo è letto per intero bastano le pagine fino a lì.
`completa` segna una lettura avviata con «Completa lettura», per le pagine che mancavano.

`parole` sono le parole delle pagine lette (da quella d'inizio alla più avanzata), senza la
bibliografia, contate dal lettore sul PDF che si stava leggendo: originale o italiano.
`lingua` la riconosce il lettore dal testo (parole frequenti inglesi o italiane); per le sessioni
che non ce l'hanno vale la versione: italiano se "it", altrimenti inglese.
"""

from __future__ import annotations

import json
import re
import threading
from datetime import date, datetime, timedelta
from pathlib import Path

import libreria as lib

RE_ID = re.compile(r"^l-\d{10,14}-[a-z0-9]{2,8}$")
MAX_PAUSE = 500
MAX_SESSIONI = 20000
MIN_SECONDI_VELOCITA = 120        # sotto i 2 minuti di lettura la velocità non è affidabile
MAX_PPM = 900                     # oltre: sfogliato, non letto
_scrittura = threading.Lock()
LINGUE = {"en": "inglese", "it": "italiano"}
MEDIA_MOBILE = 5                  # la linea della velocità è la media delle ultime 5 letture

FASCE = [("notte", 0, 6, "di notte"), ("mattina", 6, 12, "di mattina"), ("pomeriggio", 12, 18, "di pomeriggio"),
         ("sera", 18, 24, "di sera")]
GIORNI = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]
MESI_BREVI = ["gen", "feb", "mar", "apr", "mag", "giu", "lug", "ago", "set", "ott", "nov", "dic"]


def file_letture() -> Path:
    return lib.DB_PATH.parent / "letture.json"


def tutte() -> dict:
    try:
        d = json.loads(file_letture().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


class SessioneNonValida(ValueError):
    pass


def _intero(x, nome, minimo=0, massimo=10**14, nullo=False):
    if x is None and nullo:
        return None
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        raise SessioneNonValida(f"{nome} mancante")
    x = int(x)
    if not minimo <= x <= massimo:
        raise SessioneNonValida(f"{nome} fuori misura")
    return x


def controlla(s) -> dict:
    if not isinstance(s, dict):
        raise SessioneNonValida("sessione non valida")
    sid = s.get("id")
    if not isinstance(sid, str) or not RE_ID.match(sid):
        raise SessioneNonValida("id non valido")
    uid = s.get("uid")
    if not isinstance(uid, str) or not lib.articolo(uid):
        raise SessioneNonValida("articolo sconosciuto")
    stato = s.get("stato")
    if stato not in ("lettura", "pausa", "finita", "scartata"):
        raise SessioneNonValida("stato non valido")
    inizio = _intero(s.get("inizio"), "inizio", 10**12)
    fine = _intero(s.get("fine"), "fine", 10**12, nullo=True)
    if fine is not None and fine < inizio:
        raise SessioneNonValida("fine prima dell'inizio")
    pause = []
    for p in (s.get("pause") or [])[:MAX_PAUSE]:
        if not isinstance(p, dict):
            raise SessioneNonValida("pausa non valida")
        da = _intero(p.get("da"), "pausa", inizio)
        a = _intero(p.get("a"), "pausa", da, nullo=True)
        pause.append({"da": da, "a": a, "motivo": "uscita" if p.get("motivo") == "uscita" else "pausa"})
    npag = _intero(s.get("npag") or 0, "pagine", 0, 5000)
    return {
        "id": sid, "uid": uid, "versione": "it" if s.get("versione") == "it" else "or",
        "t": _intero(s.get("t"), "t", 10**12), "inizio": inizio, "fine": fine, "stato": stato, "pause": pause,
        "pagina_inizio": _intero(s.get("pagina_inizio") or 0, "pagina", 0, 5000),
        "pagina_max": _intero(s.get("pagina_max") or 0, "pagina", 0, 5000), "npag": npag,
        "finito": bool(s.get("finito")),
        "parole": _intero(s.get("parole"), "parole", 0, 10**7, nullo=True),
        "parole_doc": _intero(s.get("parole_doc"), "parole", 0, 10**7, nullo=True),
        "lingua": s.get("lingua") if s.get("lingua") in LINGUE else None,
        "pagine_viste": sorted({_intero(x, "pagina", 0, 5000) for x in (s.get("pagine_viste") or [])[:5000]}) or None,
        "ultima_utile": _intero(s.get("ultima_utile"), "pagina", 0, 5000, nullo=True),
        "completa": bool(s.get("completa")),
        "chiusa": "automatico" if s.get("chiusa") == "automatico" else "io",
    }


def salva(corpo) -> dict:
    s = controlla(corpo)
    with _scrittura:
        d = tutte()
        vecchia = d.get(s["id"])
        if vecchia and vecchia.get("uid") != s["uid"]:
            raise SessioneNonValida("id già usato")
        if not vecchia or s["t"] >= vecchia.get("t", 0):
            if s["stato"] == "scartata":
                d.pop(s["id"], None)
            else:
                d[s["id"]] = s
            if len(d) > MAX_SESSIONI:
                for k in sorted(d, key=lambda k: d[k]["inizio"])[: len(d) - MAX_SESSIONI]:
                    del d[k]
            f = file_letture()
            f.parent.mkdir(parents=True, exist_ok=True)
            tmp = f.with_suffix(".tmp")
            tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
            tmp.replace(f)
        return d.get(s["id"]) or s


# --------------------------------------------------------------------------- #
# Pagine lette di ogni articolo: cosa manca per finirlo
# --------------------------------------------------------------------------- #

def pagine_di(s: dict) -> set:
    if s.get("pagine_viste"):
        return set(s["pagine_viste"])
    return set(range(s.get("pagina_inizio") or 0, (s.get("pagina_max") or 0) + 1))


def intervalli(pagine) -> str:
    """[4, 5, 6, 9] -> 'pagine 5–7 e 10' (numerate da 1)."""
    pagine = sorted(pagine)
    if not pagine:
        return ""
    pezzi, da = [], pagine[0]
    for a, b in zip(pagine, pagine[1:] + [None]):
        if b != a + 1:
            pezzi.append(f"{da + 1}" if da == a else f"{da + 1}–{a + 1}")
            da = b
    testo = pezzi[0] if len(pezzi) == 1 else ", ".join(pezzi[:-1]) + " e " + pezzi[-1]
    return ("pagina " if len(pagine) == 1 else "pagine ") + testo


def copertura(uid: str, sessioni: list | None = None) -> dict:
    """Pagine lette di un articolo, sommando tutte le letture finite, e pagine che mancano."""
    if sessioni is None:
        sessioni = [s for s in tutte().values() if s.get("uid") == uid and s.get("stato") == "finita"]
    sessioni = [s for s in sessioni if s.get("uid") == uid]
    if not sessioni:
        return {"uid": uid, "letture": 0, "npag": 0, "lette": [], "mancanti": [], "completo": False}
    npag = max(s.get("npag") or 0 for s in sessioni)
    utili = [s["ultima_utile"] for s in sessioni if s.get("ultima_utile") is not None]
    ultima = min(min(utili) if utili else npag - 1, npag - 1)
    lette = set().union(*(pagine_di(s) for s in sessioni))
    mancanti = sorted(set(range(0, ultima + 1)) - lette)
    completo = any(s.get("finito") for s in sessioni) or not mancanti
    if completo:
        mancanti = []
    return {"uid": uid, "letture": len(sessioni), "npag": npag, "ultima": ultima, "lette": sorted(lette),
            "mancanti": mancanti, "completo": completo, "testo_mancanti": intervalli(mancanti),
            "ultima_volta": max(s["inizio"] for s in sessioni)}


def da_completare() -> list:
    """Gli articoli letti a metà, dal più recente."""
    per_uid: dict = {}
    for s in tutte().values():
        if s.get("stato") == "finita" and misure(s)["lettura"] >= 30:
            per_uid.setdefault(s["uid"], []).append(s)
    out = []
    for uid, ss in per_uid.items():
        c = copertura(uid, ss)
        a = lib.articolo(uid)
        if c["completo"] or not a:
            continue
        out.append({**c, "titolo": a.get("title") or "Senza titolo", "quando": _giorno(c["ultima_volta"]),
                    "perc": round(len([p for p in c["lette"] if p <= c["ultima"]]) / (c["ultima"] + 1) * 100)})
    return sorted(out, key=lambda x: -x["ultima_volta"])


# --------------------------------------------------------------------------- #
# Conti
# --------------------------------------------------------------------------- #

def misure(s: dict, ora_ms: int | None = None) -> dict:
    """Secondi totali, di lettura e di pausa; interruzioni; parole al minuto (se affidabile)."""
    fine = s.get("fine") or ora_ms or s["t"]
    totale = max(0, fine - s["inizio"]) / 1000
    pause = [p for p in s.get("pause", []) if p["da"] < fine]
    durate = [max(0, min(p["a"] or fine, fine) - p["da"]) / 1000 for p in pause]
    in_pausa = sum(durate)
    lettura = max(0.0, totale - in_pausa)
    # il tratto più lungo letto di fila, senza interruzioni
    blocchi, da = [], s["inizio"]
    for p in sorted(pause, key=lambda p: p["da"]):
        blocchi.append(max(0, p["da"] - da) / 1000)
        da = p["a"] or fine
    blocchi.append(max(0, fine - da) / 1000)
    ppm = None
    if s.get("parole") and lettura >= MIN_SECONDI_VELOCITA:
        v = s["parole"] / (lettura / 60)
        ppm = round(v) if v <= MAX_PPM else None
    return {"totale": totale, "lettura": lettura, "pausa": in_pausa, "interruzioni": len(pause),
            "durate_pause": durate, "di_fila": max(blocchi) if blocchi else lettura, "ppm": ppm,
            "focus": (lettura / totale) if totale else 1.0}


def _giorno(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000)


def _lunedi(d: date) -> date:
    return d - timedelta(days=d.weekday())


def _media(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def _settimana_etichetta(lun: date) -> str:
    return f"{lun.day} {MESI_BREVI[lun.month - 1]}"


def lingua_di(s: dict) -> str:
    return s.get("lingua") or ("it" if s.get("versione") == "it" else "en")


def _lingue(righe: list) -> dict:
    """Inglese e italiano a confronto: velocità all'inizio e adesso, e la serie per il grafico."""
    out = {}
    for lg, nome in LINGUE.items():
        dentro = [r for r in righe if r["lingua"] == lg]
        con = [r for r in dentro if r["ppm"]]
        k = min(MEDIA_MOBILE, len(con) // 2) if len(con) >= 4 else 0
        inizio, adesso = (_media([r["ppm"] for r in con[:k]]), _media([r["ppm"] for r in con[-k:]])) if k else (None, None)
        serie = []
        for i, r in enumerate(con):
            fin = con[max(0, i - MEDIA_MOBILE + 1): i + 1]
            serie.append({"ppm": r["ppm"], "media": round(_media([x["ppm"] for x in fin])), "quando": r["quando"],
                          "titolo": r["titolo"], "ms": r["inizio"]})
        out[lg] = {"nome": nome, "n": len(dentro), "con_ppm": len(con), "ppm": _media([r["ppm"] for r in con[-MEDIA_MOBILE:]]),
                   "inizio": inizio, "adesso": adesso, "guadagno": (adesso - inizio) if k else None, "k": k,
                   "ore": sum(r["lettura"] for r in dentro) / 3600,
                   "interruzioni": _media([r["interruzioni"] for r in dentro[-20:]]),
                   "focus": _media([r["focus"] for r in dentro[-20:]]), "serie": serie}
    en, it = out["en"], out["it"]
    confronto = None
    if en["ppm"] and it["ppm"]:
        confronto = {"rapporto": en["ppm"] / it["ppm"]}
        if en["k"] and it["k"]:
            confronto["rapporto_inizio"] = en["inizio"] / it["inizio"]
            confronto["rapporto_adesso"] = en["adesso"] / it["adesso"]
    return {"per": out, "confronto": confronto}


def _grafico(lingue: dict, scelte: list) -> dict | None:
    """Coordinate (0-1000 in orizzontale per il tempo, 0-1 in verticale) per il grafico della velocità."""
    punti = [p for lg in scelte for p in lingue["per"][lg]["serie"][-60:]]
    if len(punti) < 2:
        return None
    t0, t1 = min(p["ms"] for p in punti), max(p["ms"] for p in punti)
    alto = max(max(p["ppm"] for p in punti) * 1.12, 300)
    span = max(1, t1 - t0)
    serie = []
    for lg in scelte:
        pts = [{**p, "x": (p["ms"] - t0) / span * 1000, "y": p["ppm"] / alto, "ym": p["media"] / alto}
               for p in lingue["per"][lg]["serie"][-60:]]
        if pts:
            serie.append({"lingua": lg, "nome": LINGUE[lg], "punti": pts})
    giorni = (t1 - t0) / 86400000
    tacche = []
    passi = 4 if giorni > 3 else 1
    for i in range(passi + 1):
        d = _giorno(t0 + span * i / passi)
        tacche.append({"x": i / passi * 100, "testo": f"{d.day} {MESI_BREVI[d.month - 1]}"})
    return {"serie": serie, "alto": alto, "tacche": tacche}


def riepilogo(oggi: date | None = None, settimane: int = 12, lingua: str | None = None) -> dict:
    """Tutto quello che mostra la pagina «I tuoi dati di lettura». Con `lingua` ("en" o "it") conta
    solo le letture in quella lingua; il confronto tra le lingue usa sempre tutte le letture."""
    oggi = oggi or date.today()
    lingua = lingua if lingua in LINGUE else None
    sessioni = sorted((s for s in tutte().values() if s.get("stato") == "finita"), key=lambda s: s["inizio"])
    titoli: dict = {}

    def titolo(uid):
        if uid not in titoli:
            a = lib.articolo(uid) or {}
            titoli[uid] = a.get("title") or "Articolo non più in libreria"
        return titoli[uid]

    righe = []
    for s in sessioni:
        m = misure(s)
        if m["lettura"] < 30:              # avviata per sbaglio
            continue
        righe.append({**s, **m, "quando": _giorno(s["inizio"]), "titolo": titolo(s["uid"]), "lingua": lingua_di(s)})
    lingue = _lingue(righe)
    tutte_righe = righe
    if lingua:
        righe = [r for r in righe if r["lingua"] == lingua]

    # settimane, da lunedì a domenica
    lun_oggi = _lunedi(oggi)
    sett = []
    for i in range(settimane - 1, -1, -1):
        lun = lun_oggi - timedelta(weeks=i)
        dentro = [r for r in righe if _lunedi(r["quando"].date()) == lun]
        sett.append({"lunedi": lun, "etichetta": _settimana_etichetta(lun), "corrente": i == 0,
                     "minuti": round(sum(r["lettura"] for r in dentro) / 60),
                     "sessioni": len(dentro), "articoli": len({r["uid"] for r in dentro if r["finito"]})})
    piene = [w for w in sett[:-1] if w["sessioni"]]
    # settimane di fila con almeno una lettura (la corrente conta se c'è già qualcosa)
    di_fila = 0
    for w in reversed(sett if sett[-1]["sessioni"] else sett[:-1]):
        if not w["sessioni"]:
            break
        di_fila += 1
    ultime8 = sett[-9:-1]

    con_ppm = [r for r in righe if r["ppm"]]
    recenti_ppm = con_ppm[-10:]
    prima_ppm = con_ppm[-20:-10]
    ppm_ora, ppm_prima = _media([r["ppm"] for r in recenti_ppm]), _media([r["ppm"] for r in prima_ppm])
    per_versione = {v: _media([r["ppm"] for r in con_ppm if r["versione"] == v]) for v in ("or", "it")}

    recenti = righe[-20:]
    tutte_pause = [d for r in recenti for d in r["durate_pause"]]
    fasce = []
    for nome, da, a, frase in FASCE:
        dentro = [r for r in righe if da <= r["quando"].hour < a]
        if dentro:
            fasce.append({"nome": nome, "frase": frase, "sessioni": len(dentro),
                          "ppm": _media([r["ppm"] for r in dentro]),
                          "interruzioni_ora": sum(r["interruzioni"] for r in dentro) / max(1 / 60, sum(r["lettura"] for r in dentro) / 3600)})
    migliore = None
    valide = [f for f in fasce if f["sessioni"] >= 2]
    if len(valide) >= 2:
        migliore = min(valide, key=lambda f: (f["interruzioni_ora"], -(f["ppm"] or 0)))

    questa = sett[-1]
    punti_ppm = [{"ppm": r["ppm"], "titolo": r["titolo"], "quando": r["quando"], "versione": r["versione"]} for r in con_ppm[-30:]]
    return {
        "n": len(righe), "n_tutte": len(tutte_righe), "lingua": lingua, "lingue": lingue,
        "grafico": _grafico(lingue, [lingua] if lingua else ["en", "it"]),
        "questa": questa,
        "settimane": sett,
        "max_minuti": max([w["minuti"] for w in sett] + [1]),
        "media_articoli_sett": _media([w["articoli"] for w in ultime8]) if piene else None,
        "media_sessioni_sett": _media([w["sessioni"] for w in ultime8]) if piene else None,
        "media_minuti_sett": _media([w["minuti"] for w in ultime8]) if piene else None,
        "di_fila": di_fila,
        "ppm": ppm_ora, "ppm_prima": ppm_prima, "ppm_versione": per_versione, "punti_ppm": punti_ppm,
        "max_ppm": max([p["ppm"] for p in punti_ppm] + [300]),
        "interruzioni_media": _media([r["interruzioni"] for r in recenti]),
        "pausa_media": _media(tutte_pause),
        "di_fila_media": _media([r["di_fila"] for r in recenti]),
        "di_fila_record": max([r["di_fila"] for r in righe] + [0]),
        "focus": _media([r["focus"] for r in recenti]),
        "minuti_sessione": _media([r["lettura"] / 60 for r in recenti]),
        "fasce": fasce, "migliore": migliore,
        "finiti": len({r["uid"] for r in righe if r["finito"]}),
        "ore_totali": sum(r["lettura"] for r in righe) / 3600,
        "parole_totali": sum(r["parole"] or 0 for r in righe),
        "sessioni": list(reversed(righe[-15:])),
        "da_completare": [x for x in da_completare() if not lingua or any(r["uid"] == x["uid"] for r in righe)],
        "completi": {uid for uid in {r["uid"] for r in righe} if copertura(uid)["completo"]},
    }


def breve(oggi: date | None = None) -> dict:
    """I tre numeri per lo scaffale dello Studio."""
    r = riepilogo(oggi, settimane=9)
    return {"n": r["n"], "minuti": r["questa"]["minuti"], "articoli": r["questa"]["articoli"], "ppm": r["ppm"],
            "di_fila": r["di_fila"]}


# --------------------------------------------------------------------------- #
# Per le pagine
# --------------------------------------------------------------------------- #

def tempo(secondi) -> str:
    """'45 s', '12 min', '1 h 05 min': per i tempi di lettura bastano i minuti."""
    try:
        s = max(0, int(round(float(secondi))))
    except (TypeError, ValueError):
        return "–"
    if s < 60:
        return f"{s} s"
    if s < 3600:
        return f"{round(s / 60)} min"
    return f"{s // 3600} h {s % 3600 // 60:02d} min"


def numero(x, decimali: int = 0) -> str:
    """1.234 o 2,5 all'italiana; '–' se manca."""
    if x is None:
        return "–"
    t = f"{x:,.{decimali}f}"
    return t.replace(",", "§").replace(".", ",").replace("§", ".")


def giorno_breve(d: datetime) -> str:
    oggi = date.today()
    g = (oggi - d.date()).days
    if g == 0:
        return f"oggi, {d:%H:%M}"
    if g == 1:
        return f"ieri, {d:%H:%M}"
    if g < 7:
        return f"{GIORNI[d.weekday()]}, {d:%H:%M}"
    return f"{d.day} {MESI_BREVI[d.month - 1]}, {d:%H:%M}"
