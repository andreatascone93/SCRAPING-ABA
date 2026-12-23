"""Bozze e banco del post (sezione Divulgazione).

Le bozze sono i post senza data: quelli che Andrea toglie da una settimana per rifinirli con calma, le varianti,
le idee ancora da scrivere, le serie preparate fuori dall'app. Hanno la stessa forma di una settimana
(dati/divulgazione/bozze.json, id «bozze»): così ogni azione sui post di divulgazione.py (correggere, chiedere una
modifica, riscrivere, salvare le immagini) funziona uguale nelle bozze e nelle settimane.

- «Sposta nelle bozze»: il post lascia la settimana; al suo posto torna il riquadro vuoto del piano.
- «Programma»: dalle bozze a una settimana, al posto di un riquadro (o di un post, che va nelle bozze) o in più.
  Il N° della rubrica lo prende lì (le serie hanno quello dell'episodio).
- «Crea una variante»: una copia nelle bozze, per provare un'altra strada senza toccare l'originale.
- Cestino: i post tolti restano 30 giorni (dati/divulgazione/cestino.json) e si rimettono nelle bozze.
- Ritagli: slide o pezzi di testo messi da parte per riusarli in un altro post (dati/divulgazione/ritagli.json).
- Banco del post (/divulgazione/post/{settimana o bozze}/{id}): un post solo, con le fonti, le slide grandi e le
  azioni sulla singola slide (riscrivi solo questa, blocca, sposta, duplica, ai ritagli), le versioni precedenti.
"""

from __future__ import annotations

import copy
import json
import shutil
import uuid
import re
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

import divulgazione as dv
import impostazioni
import libreria as lib
import schede
import strutture
from divulgazione import BOZZE, CESTINO, NonSiPuo
from motori import ErroreMotore

GIORNI_CESTINO = 30
MAX_RITAGLI = 200
SETTIMANE_PROGRAMMA = 8
STATI_BOZZE = {"idea": "Spunto", "bozza": "Da rivedere", "approvato": "Approvato", "pubblicato": "Pubblicato"}


def _vuoto(sid: str) -> dict:
    return {"id": sid, "creata": dv._ora(), "post": [], "candidati": [], "errori": []}


def bozze() -> dict:
    return dv.leggi(BOZZE) or _vuoto(BOZZE)


def cestino() -> dict:
    return dv.leggi(CESTINO) or _vuoto(CESTINO)


def svuota_cestino_vecchio() -> int:
    """Toglie dal cestino i post che ci stanno da più di 30 giorni."""
    with dv._blocco:
        c = dv.leggi(CESTINO)
        if not c:
            return 0
        tenuti = [p for p in c["post"] if not dv._piu_vecchio_di(p.get("cestinato_il"), GIORNI_CESTINO * 24 * 60)]
        tolti = len(c["post"]) - len(tenuti)
        if tolti:
            c["post"] = tenuti
            dv._scrivi(c)
    return tolti


def _per_le_bozze(p: dict, da: str = "") -> dict:
    """Il post come sta nelle bozze: senza giorno né posto nel piano; il N° lo riprende quando lo programmi
    (lo tengono le serie e i post importati, che hanno il numero dell'episodio)."""
    p = copy.deepcopy(p)
    for k in ("slot", "giorno", "ora", "quando", "cestinato_il", "cestinato_da"):
        p.pop(k, None)
    if not p.get("serie") and not p.get("importato") and p.get("numero"):
        p["numero_era"] = p.pop("numero")       # se torna in calendario e il numero è ancora libero, lo riprende
    if dv._valido(da):
        p["da_settimana"] = da
    if p.get("stato") == "pubblicato":
        p["stato"] = "approvato"
    return p


def _numero_preso(s: dict, rubrica: str, numero: int, tranne: str) -> bool:
    """C'è già un post della rubrica con quel N°, in questa settimana (`s`, non ancora salvata) o in un'altra?"""
    altri = [x for sid in dv._file_con_post(con_bozze=False) if sid != s["id"] for x in (dv.leggi(sid) or {}).get("post") or []]
    return any(x.get("numero") == numero and x["id"] != tranne and dv.rubrica_di(x) == rubrica and not x.get("serie")
               for x in [*altri, *s["post"]])


def _scheda_posto(sid: str, p: dict) -> dict:
    """Un posto di una settimana, per il menu «Programma»."""
    vuoto = p.get("stato") in ("da_scrivere", "da_scegliere")
    if p.get("stato") == "da_scegliere":
        testo = "Articoli che scegli tu"
    elif vuoto:
        testo = dv.descrivi_voce({"tipo": dv.rubrica_di(p), "argomento": p.get("argomento") or "",
                                  **({"serie": p["serie"], "episodio": p.get("episodio")} if p.get("serie") else {})})
    else:
        testo = f"{dv.RUBRICHE[dv.rubrica_di(p)]['nome']}: {(p.get('gancio') or p['articolo'].get('titolo') or '')[:70]}"
    return {"id": p["id"], "slot": p.get("slot"), "quando": _quando(sid, p.get("giorno")), "testo": testo,
            "vuoto": vuoto, "pubblicato": p.get("stato") == "pubblicato"}


def _quando(sid: str, giorno) -> str:
    if not isinstance(giorno, int):
        return "Fuori piano"
    d = dv.data_slot(sid, giorno)
    return f"{dv.GIORNI[giorno][:3].capitalize()} {d.day}/{d.month}"


def settimane_per_programmare(n: int = SETTIMANE_PROGRAMMA) -> list[dict]:
    """Questa settimana e le prossime, con i loro posti (o quelli del piano, se non è ancora preparata)."""
    oggi = dv.settimana_di()
    out = []
    for k in range(n):
        sid = dv.settimana_di(dv.lunedi(oggi) + timedelta(weeks=k))
        s = dv.leggi(sid)
        if s and s.get("post"):
            posti = [_scheda_posto(sid, p) for p in s["post"]]
        else:
            posti = [{"id": "", "slot": i, "quando": _quando(sid, v["giorno"]), "testo": dv.descrivi_voce(v),
                      "vuoto": True, "pubblicato": False} for i, v in enumerate(dv.piano_risolto(sid))]
        out.append({"id": sid, "etichetta": dv.etichetta_settimana(sid), "preparata": bool(s and s.get("post")),
                    "posti": posti})
    return out


# --------------------------------------------------------------------------- #
# Spostare i post
# --------------------------------------------------------------------------- #

def _ferma_su_metricool(sid: str, pid: str) -> None:
    """Un post già mandato a Metricool non può lasciare il calendario restando programmato là: prima lo fermo.
    Se non ci riesco il post resta dov'è, e lo dico: meglio che vederlo uscire a sorpresa."""
    import metricool
    if not metricool.serve_fermare(sid, pid):
        return
    try:
        metricool.ferma_tutto(sid, pid)          # il carosello, e anche il reel e le storie ricavati da lui
    except NonSiPuo as e:
        raise NonSiPuo(f"Questo post è programmato su Metricool e non riesco a fermarlo ({e}) Fermalo dal sito di Metricool, "
                       "poi dal banco del post scegli «Scollega da Metricool» e riprova.")


def sposta_in_bozze(sid: str, pid: str, rimetti_vuoto: bool = False) -> dict:
    """Dalla settimana alle bozze. Con `rimetti_vuoto` (il vecchio piano settimanale), se il post aveva un posto nel
    piano lì torna il riquadro vuoto; dal 20/12 il piano fisso non c'è più e il giorno resta libero."""
    if not dv._valido(sid):
        raise NonSiPuo("Settimana non valida")
    _ferma_su_metricool(sid, pid)
    with dv._blocco:
        s = dv.leggi(sid)
        if not s:
            raise NonSiPuo("Settimana non trovata")
        p = dv._trova(s, pid)
        if p.get("stato") in ("da_scrivere", "da_scegliere"):
            raise NonSiPuo("Questo post è ancora vuoto: non c'è niente da mettere da parte.")
        if p.get("stato") == "pubblicato":
            raise NonSiPuo("Questo post è già pubblicato e resta nella sua settimana: per riusarlo crea una variante.")
        b = bozze()
        b["post"].insert(0, _per_le_bozze(p, sid))
        dv._scrivi(b)
        i = [x["id"] for x in s["post"]].index(pid)
        s["post"].pop(i)
        dv._scrivi(s)
        nuovo = None
        if rimetti_vuoto and p.get("slot") is not None:
            piano = dv.piano_risolto(sid)          # l'episodio messo nelle bozze conta come già preso
            if p["slot"] < len(piano) and not any(x.get("slot") == p["slot"] for x in s["post"]):
                v = piano[p["slot"]]
                nuovo = (dv._segnaposto(p["slot"], v["giorno"], p.get("colore") or "lilla") if v["tipo"] == "scelti"
                         else dv._da_scrivere(p["slot"], v, p.get("colore") or "lilla"))
                s["post"].insert(i, nuovo)
                dv._scrivi(s)
    return {"post": pid, "posto": nuovo["id"] if nuovo else None}


def programma(pid: str, sid: str, al_posto_di: str | None = None, slot: int | None = None,
              giorno: int | None = None) -> dict:
    """Dalle bozze alla settimana `sid`: al posto di un riquadro o di un post (che va nelle bozze), al posto `slot`
    del piano (la settimana si prepara da sola, senza Claude), oppure in più, fuori piano, nel giorno scelto."""
    if not dv._valido(sid):
        raise NonSiPuo("Scegli una settimana.")
    if slot is not None and not al_posto_di:
        s = dv.leggi(sid)
        if not s or not any(x.get("slot") == slot for x in s.get("post") or []):
            try:
                dv.imposta(sid)
            except NonSiPuo:
                pass
        s = dv.leggi(sid) or {}
        posto = next((x for x in s.get("post") or [] if x.get("slot") == slot), None)
        if not posto:
            raise NonSiPuo("Quel posto del piano non c'è più: ricarica la pagina.")
        al_posto_di = posto["id"]
    with dv._blocco:
        b = bozze()
        p = dv._trova(b, pid)
        s = dv.leggi(sid) or _vuoto(sid)
        post = copy.deepcopy(p)
        post.pop("da_settimana", None)
        if post.get("stato") == "idea":                  # un'idea diventa un riquadro da scrivere in quel giorno
            post["stato"], post["tipo"] = "da_scrivere", "slot"
        messo_da_parte = None
        if al_posto_di:
            vecchio = dv._trova(s, al_posto_di)
            if vecchio.get("stato") == "pubblicato":
                raise NonSiPuo("Quel post è già pubblicato: scegli un altro posto.")
            post["slot"], post["giorno"] = vecchio.get("slot"), vecchio.get("giorno")
            if vecchio.get("stato") not in ("da_scrivere", "da_scegliere"):
                messo_da_parte = _per_le_bozze(vecchio, sid)
            s["post"] = [post if x["id"] == al_posto_di else x for x in s["post"]]
        else:
            post["slot"] = None
            post["giorno"] = giorno if isinstance(giorno, int) and 0 <= giorno <= 6 else None
            s["post"].append(post)
        era = post.pop("numero_era", None)
        if not post.get("serie") and not post.get("importato"):
            post.pop("numero", None)
            if era and not _numero_preso(s, dv.rubrica_di(post), era, pid):
                post["numero"] = era
        dv._numera(s, post)
        b["post"] = ([messo_da_parte] if messo_da_parte else []) + [x for x in b["post"] if x["id"] != pid]
        dv._scrivi(s)
        dv._scrivi(b)
    return {"settimana": sid, "post": pid, "messo_da_parte": messo_da_parte["id"] if messo_da_parte else None}



# --------------------------------------------------------------------------- #
# Calendario (20/12/2026): i post programmati, mese per mese
# --------------------------------------------------------------------------- #
# Un post programmato è un post di una settimana (dati/divulgazione/AAAA-Wnn.json) con «giorno» (0 = lunedì) e,
# se Andrea la indica, «ora» («18:30»). Il piano fisso non c'è più: si programma solo dalle bozze, scegliendo la
# data, e dal calendario si sposta, si toglie (torna nelle bozze) o si segna come pubblicato.

MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre",
        "novembre", "dicembre"]
RE_ORA = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")


def _ora_valida(ora) -> str:
    m = RE_ORA.match(str(ora or "").strip())
    return f"{int(m.group(1)):02d}:{m.group(2)}" if m else ""


def _data(x) -> date:
    try:
        return date.fromisoformat(str(x)[:10])
    except ValueError:
        raise NonSiPuo("Scegli una data.")


def _stato_metricool() -> dict:
    import metricool
    return metricool.stato()


def _metricool(p: dict, sid: str) -> dict | None:
    import metricool
    return metricool.stato_post(p, sid)


def _scheda_calendario(sid: str, p: dict) -> dict:
    dv.arricchisci(p, sid)
    vuoto = p.get("stato") in dv.VUOTI
    return {"sid": sid, "id": p["id"], "stato": p.get("stato"), "vuoto": vuoto, "colore": p.get("colore") or "lilla",
            "titolo": (p.get("gancio") or p.get("argomento") or p["articolo"].get("titolo") or
                       ("Da scrivere" if vuoto else "Senza titolo"))[:110],
            "rubrica": p.get("rubrica_nome") or "", "numero": p.get("numero"), "ora": p.get("ora") or "",
            "metricool": _metricool(p, sid),
            "data": dv.data_slot(sid, p["giorno"]).isoformat() if isinstance(p.get("giorno"), int) else ""}


def calendario_mese(anno: int, mese: int) -> dict:
    """La griglia del mese (settimane intere, da lunedì) con i post di ogni giorno; e i post delle stesse
    settimane senza giorno."""
    primo = date(anno, mese, 1)
    inizio = primo - timedelta(days=primo.weekday())
    fine = (date(anno + (mese == 12), mese % 12 + 1, 1) - timedelta(days=1))
    fine = fine + timedelta(days=6 - fine.weekday())
    per_giorno: dict[str, list[dict]] = {}
    senza: list[dict] = []
    d = inizio
    while d <= fine:
        sid = dv.settimana_di(d)
        for p in (dv.leggi(sid) or {}).get("post") or []:
            x = _scheda_calendario(sid, copy.deepcopy(p))
            if x["data"]:
                per_giorno.setdefault(x["data"], []).append(x)
            else:
                senza.append(x)
        d += timedelta(days=7)
    oggi = date.today()
    giorni = []
    d = inizio
    while d <= fine:
        voci = sorted(per_giorno.get(d.isoformat(), []), key=lambda x: (x["ora"] or "99", x["titolo"]))
        giorni.append({"data": d.isoformat(), "n": d.day, "nel_mese": d.month == mese, "oggi": d == oggi,
                       "passato": d < oggi, "post": voci})
        d += timedelta(days=1)
    prec = date(anno - (mese == 1), (mese - 2) % 12 + 1, 1)
    succ = date(anno + (mese == 12), mese % 12 + 1, 1)
    return {"anno": anno, "mese": mese, "titolo": f"{MESI[mese - 1].capitalize()} {anno}", "giorni": giorni,
            "senza_giorno": senza, "prec": f"{prec.year}-{prec.month:02d}", "succ": f"{succ.year}-{succ.month:02d}",
            "corrente": oggi.year == anno and oggi.month == mese}


def prossimi(n: int = 6) -> list[dict]:
    """I prossimi post in calendario, da oggi."""
    oggi = date.today()
    out = []
    for k in range(10):
        sid = dv.settimana_di(oggi + timedelta(weeks=k))
        for p in (dv.leggi(sid) or {}).get("post") or []:
            x = _scheda_calendario(sid, copy.deepcopy(p))
            if x["data"] and x["data"] >= oggi.isoformat() and x["stato"] != "pubblicato":
                out.append(x)
    out.sort(key=lambda x: (x["data"], x["ora"] or "99"))
    return out[:n]


def metti_in_calendario(pid: str, quando, ora: str = "") -> dict:
    """Dalle bozze al calendario: il post esce nel giorno scelto. Va prima segnato come pronto (approvato)."""
    d = _data(quando)
    b = bozze()
    p = dv._trova(b, pid)
    if p.get("stato") == "idea":
        raise NonSiPuo("Questa è ancora un'idea: prima fai scrivere il carosello e approvalo.")
    if p.get("stato") == "bozza":
        raise NonSiPuo("Prima approvalo: «Approva» nel banco del post, poi scegli la data.")
    sid = dv.settimana_di(d)
    r = programma(pid, sid, giorno=d.weekday())
    imposta_ora(sid, pid, ora)
    return {**r, "data": d.isoformat()}


def imposta_ora(sid: str, pid: str, ora: str) -> None:
    with dv._blocco:
        s = dv.leggi(sid)
        if not s:
            raise NonSiPuo("Settimana non trovata")
        p = dv._trova(s, pid)
        o = _ora_valida(ora)
        if o:
            p["ora"] = o
        else:
            p.pop("ora", None)
        dv._scrivi(s)


def sposta_data(sid: str, pid: str, quando, ora=None) -> dict:
    """Sposta un post del calendario in un altro giorno (anche di un'altra settimana)."""
    d = _data(quando)
    nuova = dv.settimana_di(d)
    with dv._blocco:
        s = dv.leggi(sid)
        if not s:
            raise NonSiPuo("Post non trovato")
        p = dv._trova(s, pid)
        p["giorno"], p["slot"] = d.weekday(), None
        if ora is not None:
            o = _ora_valida(ora)
            if o:
                p["ora"] = o
            else:
                p.pop("ora", None)
        if nuova != sid:
            s["post"] = [x for x in s["post"] if x["id"] != pid]
            t = dv.leggi(nuova) or _vuoto(nuova)
            if any(x["id"] == pid for x in t["post"]):
                p["id"] = uuid.uuid4().hex[:8]
            t["post"].append(p)
            dv._scrivi(t)
        dv._scrivi(s)
    return {"settimana": nuova, "post": p["id"], "data": d.isoformat()}


def togli_dal_calendario(sid: str, pid: str) -> dict:
    """Il post torna nelle bozze (com'è, con il suo stato); un riquadro vuoto del vecchio piano va nel cestino."""
    s = dv.leggi(sid)
    if not s:
        raise NonSiPuo("Post non trovato")
    p = dv._trova(s, pid)
    if p.get("stato") in ("da_scrivere", "da_scegliere"):
        dv.togli(sid, pid)
        return {"post": pid, "cestino": True}
    if p.get("stato") == "pubblicato":
        raise NonSiPuo("È già pubblicato: prima segnalo come non pubblicato.")
    return sposta_in_bozze(sid, pid)


def variante(sid: str, pid: str) -> dict:
    """Una copia del post nelle bozze, per provare un'altra strada senza toccare l'originale."""
    if not dv.modificabile(sid):
        raise NonSiPuo("Post non trovato")
    with dv._blocco:
        s = dv.leggi(sid)
        if not s:
            raise NonSiPuo("Post non trovato")
        p = dv._trova(s, pid)
        if p.get("stato") in ("da_scrivere", "da_scegliere"):
            raise NonSiPuo("Questo post è ancora vuoto.")
        copia = _per_le_bozze(p, sid)
        for k in ("versioni", "revisioni", "approvato_il", "pubblicato_il", "bozza_il", "modificato", "importato",
                  "reel_video", "reel_proposta", "reel_prima", "storie_proposta"):   # reel e storie sì, il video esportato no
            copia.pop(k, None)
        copia.update({"id": uuid.uuid4().hex[:8], "creato": dv._ora(),
                      "stato": "idea" if p.get("stato") == "idea" else "bozza",
                      "variante_di": {"sid": sid, "pid": pid, "gancio": (p.get("gancio") or p.get("appunto") or "")[:90]}})
        b = s if sid == BOZZE else bozze()
        posizione = [x["id"] for x in b["post"]].index(pid) + 1 if sid == BOZZE else 0
        b["post"].insert(posizione, copia)
        dv._scrivi(b)
    return {"post": copia["id"]}


def ripristina(pid: str) -> dict:
    """Dal cestino alle bozze."""
    with dv._blocco:
        c = cestino()
        p = dv._trova(c, pid)
        c["post"] = [x for x in c["post"] if x["id"] != pid]
        b = bozze()
        nuovo = _per_le_bozze(p, p.get("cestinato_da") or "")
        if any(x["id"] == nuovo["id"] for x in b["post"]):
            nuovo["id"] = uuid.uuid4().hex[:8]
        b["post"].insert(0, nuovo)
        dv._scrivi(b)
        dv._scrivi(c)
    return {"post": nuovo["id"]}


def nuova_idea(d: dict) -> dict:
    """Un post ancora da scrivere, nelle bozze: cosa vuoi dire, rubrica, tema, articoli, indicazioni per Claude."""
    rub = d.get("rubrica") if d.get("rubrica") in dv.RUBRICHE else "singolo"
    appunto = dv._pulisci(d.get("appunto"), 600)
    argomento = dv._pulisci(d.get("argomento"), 120)
    uids = [u for u in dict.fromkeys(str(x) for x in d.get("uids") or []) if lib.articolo(u)][:dv.MAX_DEL_GRUPPO]
    if not (appunto or argomento or uids):
        raise NonSiPuo("Scrivi almeno cosa vuoi dire, un tema o un articolo.")
    with dv._blocco:
        b = bozze()
        presi = {x.get("colore") for x in b["post"][:5]}
        p = {"id": uuid.uuid4().hex[:8], "stato": "idea", "tipo": "slot", "rubrica": rub, "argomento": argomento,
             "appunto": appunto, "indicazioni": dv._pulisci(d.get("indicazioni"), 600), "uids": uids,
             "colore": next((c for c in dv.COLORI if c not in presi), dv.COLORI[0]), "creato": dv._ora(),
             "layout": dv.RUBRICHE[rub]["layout"], "articolo": {"fonte": "", "titolo": "", "autori": []},
             "gancio": "", "sottotitolo": "", "slide": [], "in_pratica": "", "didascalia": "", "hashtag": []}
        b["post"].insert(0, p)
        dv._scrivi(b)
    return {"post": p["id"]}


def migra_importati() -> int:
    """Una volta sola: i post preparati fuori dall'app e messi «fuori piano» in una settimana (campo «importato»)
    passano nelle bozze, dove Andrea li voleva. Prima copia la settimana in dati/divulgazione/backup/."""
    if impostazioni.leggi().get("divulgazione_bozze_migrate"):
        return 0
    n = 0
    with dv._blocco:
        b = bozze()
        for sid in dv._file_con_post(con_bozze=False):
            s = dv.leggi(sid) or {}
            via = [p for p in s.get("post") or [] if p.get("importato") and p.get("slot") is None
                   and p.get("stato") in ("bozza", "approvato")]
            if not via:
                continue
            cartella = dv.cartella() / "backup"
            cartella.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dv._file(sid), cartella / f"{sid}-prima-delle-bozze.json")
            s["post"] = [p for p in s["post"] if p not in via]
            b["post"].extend(_per_le_bozze(p, sid) for p in via)
            dv._scrivi(s)
            n += len(via)
        if n:
            dv._scrivi(b)
    impostazioni.salva({"divulgazione_bozze_migrate": True})
    return n


# --------------------------------------------------------------------------- #
# Ritagli: slide e pezzi di testo da riusare
# --------------------------------------------------------------------------- #

def _file_ritagli():
    return dv.cartella() / "ritagli.json"


def ritagli() -> list[dict]:
    try:
        return json.loads(_file_ritagli().read_text(encoding="utf-8")).get("ritagli") or []
    except (OSError, json.JSONDecodeError):
        return []


def _salva_ritagli(voci: list[dict]) -> None:
    dv.cartella().mkdir(parents=True, exist_ok=True)
    tmp = _file_ritagli().with_suffix(".tmp")
    tmp.write_text(json.dumps({"ritagli": voci[:MAX_RITAGLI]}, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(_file_ritagli())


def ritaglia(sid: str, pid: str, indice: int | None = None, testo: str = "") -> dict:
    """Mette da parte una slide (indice tra le slide di testo) o un pezzo di testo del post."""
    s = dv.leggi(sid) if dv.modificabile(sid) else None
    if not s:
        raise NonSiPuo("Post non trovato")
    p = dv._trova(s, pid)
    voce = {"id": uuid.uuid4().hex[:8], "creato": dv._ora(),
            "da": {"sid": sid, "pid": pid, "gancio": (p.get("gancio") or p.get("appunto") or "")[:90]}}
    if indice is not None:
        try:
            sl = p["slide"][int(indice)]
        except (IndexError, ValueError, TypeError):
            raise NonSiPuo("Slide non trovata")
        voce.update(tipo="slide", slide={k: v for k, v in dv._slide_pulita(sl).items() if k != "bloccata"})
    else:
        testo = str(testo or "").strip()[:600]
        if not testo:
            raise NonSiPuo("Seleziona prima il testo da mettere da parte.")
        voce.update(tipo="testo", testo=testo)
    with dv._blocco:
        _salva_ritagli([voce, *ritagli()])
    return voce


def togli_ritaglio(rid: str) -> None:
    with dv._blocco:
        _salva_ritagli([x for x in ritagli() if x["id"] != rid])


def usa_ritaglio(sid: str, pid: str, rid: str, dopo: int | None = None) -> dict:
    """Inserisce il ritaglio come slide nel post, dopo la slide `dopo` (in fondo se manca). Il ritaglio resta."""
    voce = next((x for x in ritagli() if x["id"] == rid), None)
    if not voce:
        raise NonSiPuo("Ritaglio non trovato")
    nuova = dict(voce["slide"]) if voce.get("tipo") == "slide" else {"titolo": "", "testo": voce.get("testo", "")}
    nuova.pop("id", None)                  # nel post è una scheda nuova: prende un id suo
    if not dv.modificabile(sid):
        raise NonSiPuo("Post non trovato")
    with dv._blocco:
        s = dv.leggi(sid)
        p = dv._trova(s, pid)
        if p.get("stato") in dv.VUOTI:
            raise NonSiPuo("Questo post non ha ancora le slide: fallo scrivere prima.")
        if len(p.get("slide") or []) >= dv.MAX_SLIDE:
            raise NonSiPuo(f"Il post ha già {dv.MAX_SLIDE} schede: togline una prima.")
        dv._versione(p, "Prima di inserire un ritaglio", "mano")
        pos = len(p["slide"]) if dopo is None else max(0, min(int(dopo) + 1, len(p["slide"])))
        p["slide"].insert(pos, dv._slide_pulita(nuova))
        schede.assicura_id(p["slide"])
        p["modificato"] = dv._ora()
        dv._scrivi(s)
    return {"post": pid, "posizione": pos, "scheda": p["slide"][pos]["id"]}


# --------------------------------------------------------------------------- #
# Banco del post: una slide sola, le versioni
# --------------------------------------------------------------------------- #

def _fonti_brevi(p: dict) -> str:
    """Le fonti del post in poche righe (abstract compresi), perché Claude riscriva una slide senza inventare."""
    if p.get("tipo") == "gruppo":
        righe = [f"[{i}] {dv.citazione(a)}" for i, a in enumerate(p.get("articoli") or [], 1)]
        return "FONTI DEL POST (numerate come nei rimandi)\n" + "\n".join(righe) + "\n\n" if righe else ""
    art = p.get("articolo") or {}
    if not art.get("titolo"):
        return ""
    a = lib.articolo(art["uid"]) if art.get("uid") else None
    abstract = (a or {}).get("abstract") or art.get("abstract") or ""
    if abstract:
        return f"FONTE DEL POST\n{dv.citazione(art)}\nAbstract: {abstract[:2500]}\n\n"
    try:                                     # senza abstract: l'inizio del testo dell'articolo
        testo, _ = dv._materiale({**art, "abstract": ""})
    except Exception:
        testo = ""
    return f"FONTE DEL POST\n{dv.citazione(art)}\n" + (f"Dall'articolo:\n{testo[:8000]}\n" if testo else "") + "\n"


def riscrivi_slide(sid: str, pid: str, indice: int, richiesta: str = "", avanzamento=None) -> dict:
    """Claude riscrive una sola slide di testo, lasciando le altre come sono."""
    s = dv.leggi(sid) if dv.modificabile(sid) else None
    if not s:
        raise NonSiPuo("Post non trovato")
    p = dv._trova(s, pid)
    slide = p.get("slide") or []
    if not 0 <= indice < len(slide):
        raise NonSiPuo("Slide non trovata")
    if slide[indice].get("bloccata"):
        raise NonSiPuo("Questa slide è bloccata: sbloccala per farla riscrivere.")
    richiesta = dv._pulisci(richiesta, 3000)
    motore = dv._motore()
    if avanzamento:
        avanzamento(0.2, f"{motore.nome} (Opus) riscrive la slide {indice + 2}…")
    attuale = {k: p.get(k) for k in dv.CAMPI_TESTO if k != "didascalia"}
    n_fonti = len(p.get("articoli") or [])
    prompt = (
        "<documento>\n" + json.dumps(attuale, ensure_ascii=False, indent=1) + "\n</documento>\n\n" + _fonti_brevi(p)
        + "FORMATO_JSON_DIVULGA_SLIDE. Questo è un carosello Instagram del profilo di Andrea, analista del comportamento "
        f"in formazione (pubblico: {dv.preferenze()['pubblico']}). Riscrivi SOLO la slide di testo numero {indice + 1} "
        f"dell'elenco «slide» (titolo attuale: «{slide[indice].get('titolo') or 'senza titolo'}»). "
        + (f"Andrea chiede: «{richiesta}». " if richiesta else
           "Rendila più chiara, concreta e scorrevole, senza cambiarne il contenuto. ")
        + "Le altre slide restano come sono: la nuova deve legarsi a quella prima e a quella dopo, senza ripeterle. "
        "Non aggiungere fatti, numeri o studi che non siano già nel carosello o nelle fonti qui sopra."
        + (f" I rimandi alle fonti tra parentesi quadre vanno da [1] a [{n_fonti}]." if n_fonti else "")
        + dv.regole()
        + "\nFORMATO\nRispondi SOLO con un oggetto JSON valido: {\"titolo\": titolo informativo (al massimo 60 "
        "caratteri), \"testo\": il testo della slide (al massimo 380 caratteri)}")
    dati = dv._chiedi(motore, prompt, 420, f"divulgazione · una slide · {(p.get('gancio') or '')[:40]}")
    testo = dv._rinumera(str(dati.get("testo") or ""), {i: i for i in range(1, n_fonti + 1)})   # rimandi inventati: via
    nuova = dv._slide_pulita({**slide[indice], "titolo": dati.get("titolo") or slide[indice].get("titolo"), "testo": testo})
    if not nuova["testo"]:
        raise ErroreMotore("altro", "Claude non ha riscritto la slide nel formato atteso: riprova.", str(dati)[:500])
    with dv._blocco:
        s = dv.leggi(sid)
        p = dv._trova(s, pid)
        if indice >= len(p.get("slide") or []):
            raise NonSiPuo("Le slide sono cambiate nel frattempo: riprova.")
        dv._versione(p, f"Prima di riscrivere la slide {indice + 2}")
        p["slide"][indice] = nuova
        p["revisioni"] = [*(p.get("revisioni") or []),
                          {"richiesta": f"Slide {indice + 2}: {richiesta or 'riscritta più chiara'}", "il": dv._ora()}][-10:]
        p["modificato"] = dv._ora()
        if p.get("stato") == "approvato":
            p["stato"] = "bozza"
        dv._scrivi(s)
    if avanzamento:
        avanzamento(1, "Fatto")
    return {"settimana": sid, "post": pid}


def torna_a_versione(sid: str, pid: str, k: int) -> dict:
    if not dv.modificabile(sid):
        raise NonSiPuo("Post non trovato")
    with dv._blocco:
        s = dv.leggi(sid)
        p = dv._trova(s, pid)
        vers = p.get("versioni") or []
        if not 0 <= k < len(vers):
            raise NonSiPuo("Versione non trovata")
        v = vers[k]
        dv._versione(p, "Prima di tornare a una versione precedente", "ripristino")
        p.update(copy.deepcopy(v["testo"]))
        p["modificato"] = dv._ora()
        dv._scrivi(s)
    return p


# --------------------------------------------------------------------------- #
# Pagine e API (incluse da server.py)
# --------------------------------------------------------------------------- #

# --------------------------------------------------------------------------- #
# Spunti in costruzione: la bibliografia che si accumula su un argomento
# --------------------------------------------------------------------------- #
# Andrea (22/12): spunti da tenere «in fase di costruzione man mano che aggiungo bibliografia in merito a
# quell'argomento». Un post può seguire uno o più argomenti (i tag della libreria, campo `segue`): quando in
# libreria arriva un articolo con quel tag, il post lo propone; Andrea lo aggiunge alle fonti o dice che non serve.

def _fonti_note(p: dict) -> tuple[set[str], set[str]]:
    arts = [*(p.get("articoli") or []), p.get("articolo") or {}, *(p.get("fonti_scaletta") or [])]
    return ({str(u) for u in [*(p.get("uids") or []), *(a.get("uid") for a in arts)] if u},
            {str(a["doi"]).lower() for a in arts if a.get("doi")})


def bibliografia_nuova(p: dict, massimo: int = 12) -> list[dict]:
    """Gli articoli della libreria sugli argomenti che il post segue e che non sono ancora tra le sue fonti."""
    if not p.get("segue"):
        return []
    uids, doi = _fonti_note(p)
    visti = set(p.get("visti") or [])
    trovati: dict[str, dict] = {}
    for tag in p["segue"]:
        try:
            righe = lib.cerca_articoli(tags=[tag])
        except Exception:
            righe = []
        for a in righe:
            if a["uid"] in uids or a["uid"] in visti or (a.get("doi") or "").lower() in doi:
                continue
            v = trovati.setdefault(a["uid"], {
                "uid": a["uid"], "titolo": a.get("title") or "Senza titolo", "argomenti": [],
                "aggiunto": (a.get("imported_at") or "")[:10], "riassunto": bool(a.get("ha_riassunto")),
                "breve": dv.citazione_breve({"autori": lib.nomi_autori(a.get("authors")), "anno": a.get("year"),
                                             "rivista": a.get("journal") or ""})})
            v["argomenti"].append(tag)
    return sorted(trovati.values(), key=lambda v: v["aggiunto"], reverse=True)[:massimo]


def segui(sid: str, pid: str, argomenti) -> dict:
    import redazione
    with dv._blocco:
        s = dv.leggi(sid) if dv.modificabile(sid) else None
        if not s:
            raise NonSiPuo("Post non trovato")
        p = dv._trova(s, pid)
        p["segue"] = redazione._segue(argomenti)
        dv._scrivi(s)
    return {"segue": p["segue"], "nuovi": bibliografia_nuova(p)}


def fonte(sid: str, pid: str, uid: str, aggiungi: bool = True) -> dict:
    """Un articolo proposto entra tra le fonti del post (`aggiungi`) oppure non viene più proposto."""
    a = lib.articolo(uid)
    if not a:
        raise NonSiPuo("Questo articolo non è più in libreria.")
    with dv._blocco:
        s = dv.leggi(sid) if dv.modificabile(sid) else None
        if not s:
            raise NonSiPuo("Post non trovato")
        p = dv._trova(s, pid)
        if not aggiungi:
            p["visti"] = list(dict.fromkeys([*(p.get("visti") or []), uid]))[-200:]
        elif uid not in _fonti_note(p)[0]:
            p["uids"] = [*(p.get("uids") or []), uid][:dv.MAX_DEL_GRUPPO]
            if p.get("stato") != "idea":       # post già con le schede: l'articolo diventa una fonte citabile, l'ultima
                art = dv._articolo_da_libreria(a, "scelto")
                if p.get("tipo") != "gruppo":      # aveva una fonte sola (o nessuna): diventa un post con più fonti
                    prima = p.get("articolo") or {}
                    p["articoli"] = [dict(prima)] if prima.get("titolo") and prima.get("fonte") != "gruppo" else []
                    p["tipo"] = "gruppo"
                    p["gruppo"] = {"tipo": "scelti", "valore": [], "nome": p.get("argomento") or p.get("gancio") or "Articoli scelti"}
                p["articoli"] = [*(p.get("articoli") or []), art]
                anni = [x["anno"] for x in p["articoli"] if x.get("anno")]
                p["articolo"] = {"fonte": "gruppo", "uid": "", "doi": "", "titolo": p["gruppo"].get("nome") or "", "autori": [],
                                 "anno": (f"{min(anni)}–{max(anni)}" if min(anni) != max(anni) else str(anni[0])) if anni else "",
                                 "rivista": f"{len(p['articoli'])} studi"}
        p["modificato"] = dv._ora()
        dv._scrivi(s)
    return {"post": _per_js(_per_pagina(json.loads(json.dumps(p)), sid))}


def _titoli(uids: list[str]) -> list[dict]:
    out = []
    for u in uids or []:
        a = lib.articolo(u)
        if a:
            out.append({"uid": u, "titolo": a.get("title") or "Senza titolo",
                        "breve": dv.citazione_breve({"autori": lib.nomi_autori(a.get("authors")), "anno": a.get("year"),
                                                     "rivista": a.get("journal") or ""})})
    return out


def in_costruzione(p: dict) -> bool:
    """Una bozza con schede ancora da scrivere (hanno solo la nota): è «in costruzione»."""
    return p.get("stato") == "bozza" and any(not (x.get("testo") or "").strip() for x in p.get("slide") or [])


def _per_pagina(p: dict, sid: str) -> dict:
    dv.arricchisci(p, sid)
    p["scelti"] = _titoli(p.get("uids") or [])
    p["stato_nome"] = "In costruzione" if in_costruzione(p) else STATI_BOZZE.get(p.get("stato"), "Da scrivere")
    p["in_costruzione"] = in_costruzione(p)
    p["nuovi"] = bibliografia_nuova(p)
    p["metricool_stato"] = _metricool(p, sid)
    if p.get("da_settimana") and dv._valido(p["da_settimana"]):
        p["da_etichetta"] = dv.etichetta_settimana(p["da_settimana"])
    if p.get("cestinato_da"):
        p["da_etichetta"] = ("le bozze" if p["cestinato_da"] == BOZZE else
                             f"la settimana {dv.etichetta_settimana(p['cestinato_da'])}" if dv._valido(p["cestinato_da"]) else "")
    return p


def _argomenti() -> list[str]:
    """I tag della libreria, i più usati prima: gli argomenti che uno spunto può seguire."""
    try:
        import tag as tg
        return [n for n, _ in sorted(tg.conteggi().items(), key=lambda x: (-x[1], x[0]))][:150]
    except Exception:
        return []


def _catalogo_js() -> list[dict]:
    """Disegni e simboli attivi, per sceglierli a vista dal banco."""
    return [{"id": k, "tipo": dv.CATALOGO_VISIVI[k][0], "nome": dv.CATALOGO_VISIVI[k][1]} for k in dv.visivi_attivi()]


def _per_js(p: dict) -> dict:
    """Il post per il disegno delle slide nel browser (senza le versioni, che pesano)."""
    return {k: v for k, v in p.items() if k not in ("versioni",)}


def crea_router(pagina, lavoro):
    r = APIRouter()

    def errore(e: Exception):
        return JSONResponse({"errore": str(e)}, status_code=400)

    def info(etichetta: str) -> dict:
        return dv.info_attivita(etichetta)

    @r.get("/divulgazione/bozze", response_class=HTMLResponse)
    def pagina_bozze(request: Request):
        migra_importati()
        svuota_cestino_vecchio()
        post = [_per_pagina(p, BOZZE) for p in bozze()["post"]]
        nel_cestino = [_per_pagina(p, CESTINO) for p in reversed(cestino()["post"])]
        rubriche = sorted({p["rubrica"] for p in post}, key=lambda k: list(dv.RUBRICHE).index(k))
        serie = sorted({p["serie_nome"] for p in post if p.get("serie_nome")})
        pref = dv.preferenze()
        return pagina(request, "divulgazione_bozze.html", attivo="divulgazione", post=post, cestino=nel_cestino,
                      ritagli=ritagli(), rubriche=dv.RUBRICHE, rubriche_presenti=rubriche, serie_presenti=serie,
                      stati=STATI_BOZZE, giorni_cestino=GIORNI_CESTINO, pref=pref, scheda="bozze", n_bozze=len(post),
                      dati_js={"sid": BOZZE, "profilo": pref["profilo"], "post": [_per_js(p) for p in post],
                               "giorni": dv.GIORNI, "gruppi": dv.gruppi_disponibili(),
                               "fonti": {k: v["fonte"] for k, v in dv.RUBRICHE.items()}})

    @r.get("/divulgazione/post/{sid}/{pid}", response_class=HTMLResponse)
    def pagina_banco(request: Request, sid: str, pid: str):
        s = dv.leggi(sid) if dv.modificabile(sid) else None
        p = next((x for x in (s or {}).get("post") or [] if x["id"] == pid), None)
        if not p:
            return RedirectResponse("/divulgazione/bozze" if sid == BOZZE else f"/divulgazione?s={sid}", status_code=303)
        if p.get("stato") in ("da_scrivere", "da_scegliere"):
            return RedirectResponse(f"/divulgazione?s={sid}", status_code=303)
        if p.get("solo_copertina"):          # un post singolo «con te presente» non ha schede: si rivede nella sua pagina
            return RedirectResponse(f"/divulgazione/presente/foto/{sid}/{pid}", status_code=303)
        if schede.assicura_id(p.get("slide") or []):       # ogni scheda con il suo id, scritto una volta sola
            p = schede.prepara_post(sid, pid)
        _per_pagina(p, sid)
        n = [x["id"] for x in s["post"]].index(pid)
        dove = "Nelle bozze" if sid == BOZZE else f"Settimana {dv.etichetta_settimana(sid)} · {p.get('quando') or 'fuori piano'}"
        pref = dv.preferenze()
        return pagina(request, "divulgazione_banco.html", attivo="divulgazione", sid=sid, p=p, dove=dove,
                      etichetta=dv.etichetta_settimana(sid) if dv._valido(sid) else "", colori=dv.COLORI,
                      layout=dv.LAYOUT, layout_nomi=dv.LAYOUT_NOMI, rubriche=dv.RUBRICHE, ritagli=ritagli(), stati=STATI_BOZZE,
                      approfondimento=dv._approfondimenti().get(f"{sid}/{pid}"),
                      precedente=s["post"][n - 1]["id"] if n > 0 else None,
                      successivo=s["post"][n + 1]["id"] if n + 1 < len(s["post"]) else None,
                      versioni=list(enumerate(p.get("versioni") or []))[::-1], metricool=_stato_metricool(),
                      dati_js={"sid": sid, "profilo": pref["profilo"], "post": _per_js(p), "giorni": dv.GIORNI,
                               "visivi": dv.VISIVI, "max_schede": dv.MAX_SLIDE, "catalogo": _catalogo_js(),
                               "percorsi": strutture.per_pagina(), "argomenti": _argomenti(), "layout": dv.LAYOUT})

    @r.post("/api/banco/{sid}/{pid}/segui")
    async def api_segui(request: Request, sid: str, pid: str):
        try:
            return segui(sid, pid, (await _corpo(request)).get("argomenti"))
        except NonSiPuo as e:
            return errore(e)

    @r.post("/api/banco/{sid}/{pid}/fonte")
    async def api_fonte(request: Request, sid: str, pid: str):
        d = await _corpo(request)
        try:
            return fonte(sid, pid, str(d.get("uid") or ""), d.get("aggiungi", True) is not False)
        except NonSiPuo as e:
            return errore(e)

    @r.get("/api/bozze/settimane")
    def api_settimane():
        return {"settimane": settimane_per_programmare()}

    async def _corpo(request: Request) -> dict:
        return await request.json() if (await request.body()) else {}

    @r.post("/api/bozze/sposta")
    async def api_sposta(request: Request):
        d = await _corpo(request)
        try:
            return sposta_in_bozze(str(d.get("settimana") or ""), str(d.get("post") or ""))
        except NonSiPuo as e:
            return errore(e)

    @r.post("/api/bozze/programma")
    async def api_programma(request: Request):
        d = await _corpo(request)
        slot, giorno = d.get("slot"), d.get("giorno")
        try:
            return programma(str(d.get("post") or ""), str(d.get("settimana") or ""),
                             al_posto_di=str(d.get("al_posto_di") or "") or None,
                             slot=int(slot) if str(slot).isdigit() else None,
                             giorno=int(giorno) if str(giorno).isdigit() else None)
        except NonSiPuo as e:
            return errore(e)

    @r.post("/api/bozze/variante")
    async def api_variante(request: Request):
        d = await _corpo(request)
        try:
            return variante(str(d.get("settimana") or BOZZE), str(d.get("post") or ""))
        except NonSiPuo as e:
            return errore(e)

    @r.post("/api/bozze/idea")
    async def api_idea(request: Request):
        try:
            return nuova_idea(await _corpo(request))
        except NonSiPuo as e:
            return errore(e)

    @r.post("/api/bozze/ripristina")
    async def api_ripristina(request: Request):
        d = await _corpo(request)
        try:
            return ripristina(str(d.get("post") or ""))
        except NonSiPuo as e:
            return errore(e)

    @r.post("/api/bozze/ritaglio")
    async def api_ritaglio(request: Request):
        d = await _corpo(request)
        i = d.get("slide")
        try:
            return ritaglia(str(d.get("settimana") or ""), str(d.get("post") or ""),
                            int(i) if str(i).isdigit() else None, str(d.get("testo") or ""))
        except NonSiPuo as e:
            return errore(e)

    @r.post("/api/bozze/ritaglio/{rid}/togli")
    def api_togli_ritaglio(rid: str):
        togli_ritaglio(rid)
        return {"ok": True}

    @r.post("/api/banco/{sid}/{pid}/ritaglio/{rid}")
    async def api_usa_ritaglio(sid: str, pid: str, rid: str, request: Request):
        d = await _corpo(request)
        dopo = d.get("dopo")
        try:
            return usa_ritaglio(sid, pid, rid, int(dopo) if str(dopo).lstrip("-").isdigit() else None)
        except NonSiPuo as e:
            return errore(e)

    @r.post("/api/banco/{sid}/{pid}/slide/{indice}/riscrivi")
    async def api_riscrivi_slide(sid: str, pid: str, indice: int, request: Request):
        d = await _corpo(request)
        s = dv.leggi(sid) if dv.modificabile(sid) else None
        if not s or not any(x["id"] == pid for x in s.get("post") or []):
            return errore(NonSiPuo("Post non trovato"))
        return {"lavoro": lavoro(riscrivi_slide, sid, pid, indice, str(d.get("richiesta") or "")[:600],
                                 ia_info=info(f"Una slide di un post Instagram (slide {indice + 2})"))}

    @r.post("/api/banco/{sid}/{pid}/versione/{k}")
    def api_versione(sid: str, pid: str, k: int):
        try:
            torna_a_versione(sid, pid, k)
        except NonSiPuo as e:
            return errore(e)
        return {"ok": True}

    return r
