"""Divulgazione: tre caroselli a settimana per Instagram, scritti da Claude a partire dagli articoli.

Come funziona
- Ogni settimana (col report delle 20:00 del primo giorno utile, o col tasto «Prepara») l'agente guarda
  i candidati: gli articoli che Andrea ha letto nello Studio («Letti») e le novità dalle riviste seguite
  delle ultime due settimane. Ne sceglie tre, vari per tema e utili a chi lo segue.
- Per ognuno scrive in italiano il testo delle slide (copertina, 4-6 slide, «In pratica») e la didascalia
  con gli hashtag. La slide con la fonte la compone l'app dai metadati, così la citazione è sempre giusta.
- Andrea rivede, corregge e approva. Le immagini (1080×1350, la grafica di Postilla) le disegna il browser
  (static/divulgazione.js): l'anteprima è già l'immagine finale. Si scaricano, si condividono dal telefono
  o si salvano nella cartella Divulgazione sul Mac. La pubblicazione su Instagram resta a mano.

Dove sta
    dati/divulgazione/AAAA-Wnn.json        la settimana: post, candidati, stato
    Divulgazione/AAAA-Wnn/1-titolo/        le immagini salvate dal Mac + didascalia.txt
"""

from __future__ import annotations

import json
import re
import subprocess
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, JSONResponse

import impostazioni
import libreria as lib
import motori
from motori import ErroreMotore

N_POST = 3
GIORNI_NOVITA = 14            # novità dalle riviste: le ultime due settimane
MAX_CANDIDATI = 40
MAX_TESTO = 40_000            # caratteri dell'articolo letto passati a Claude per scrivere il post
COLORI = ["lilla", "menta", "pesca", "limone", "cielo", "rosa"]
STATI = {"bozza", "approvato", "pubblicato"}
PUBBLICO_PREDEFINITO = "genitori, insegnanti e colleghi che lavorano con l'ABA"
MAX_IMMAGINE = 8 * 1024 * 1024

_blocco = threading.Lock()


class NonSiPuo(ValueError):
    pass


def _ora() -> str:
    return datetime.now().isoformat(timespec="seconds")


def cartella() -> Path:
    return lib.DB_PATH.parent / "divulgazione"


def cartella_immagini() -> Path:
    return lib.DB_PATH.parent.parent / "Divulgazione"


def settimana_di(d: date | None = None) -> str:
    a, s, _ = (d or date.today()).isocalendar()
    return f"{a}-W{s:02d}"


def lunedi(sid: str) -> date:
    a, s = sid.split("-W")
    return date.fromisocalendar(int(a), int(s), 1)


def etichetta_settimana(sid: str) -> str:
    mesi = ["gen", "feb", "mar", "apr", "mag", "giu", "lug", "ago", "set", "ott", "nov", "dic"]
    lu = lunedi(sid)
    do = lu + timedelta(days=6)
    if lu.month == do.month:
        return f"{lu.day}–{do.day} {mesi[do.month - 1]}"
    return f"{lu.day} {mesi[lu.month - 1]} – {do.day} {mesi[do.month - 1]}"


def _valido(sid: str) -> bool:
    return bool(re.fullmatch(r"\d{4}-W\d{2}", sid or ""))


# --------------------------------------------------------------------------- #
# Impostazioni della sezione
# --------------------------------------------------------------------------- #

def preferenze() -> dict:
    s = impostazioni.leggi()
    return {"profilo": str(s.get("divulgazione_profilo") or "").strip(),
            "pubblico": str(s.get("divulgazione_pubblico") or "").strip() or PUBBLICO_PREDEFINITO,
            "auto": bool(s.get("divulgazione_auto", True))}


def salva_preferenze(d: dict) -> dict:
    profilo = re.sub(r"[^\w.]", "", str(d.get("profilo") or "").strip().lstrip("@"))[:30]
    impostazioni.salva({"divulgazione_profilo": profilo,
                        "divulgazione_pubblico": str(d.get("pubblico") or "").strip()[:200],
                        "divulgazione_auto": bool(d.get("auto", True))})
    return preferenze()


# --------------------------------------------------------------------------- #
# Archivio delle settimane
# --------------------------------------------------------------------------- #

def _file(sid: str) -> Path:
    if not _valido(sid):
        raise NonSiPuo("Settimana non valida")
    return cartella() / f"{sid}.json"


def leggi(sid: str) -> dict | None:
    try:
        return json.loads(_file(sid).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _scrivi(s: dict) -> None:
    cartella().mkdir(parents=True, exist_ok=True)
    s["modificata"] = _ora()
    tmp = _file(s["id"]).with_suffix(".tmp")
    tmp.write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(_file(s["id"]))


def settimane() -> list[dict]:
    out = []
    for p in sorted(cartella().glob("*-W*.json"), reverse=True):
        s = leggi(p.stem)
        if s:
            out.append({"id": s["id"], "etichetta": etichetta_settimana(s["id"]), "n": len(s.get("post") or []),
                        "approvati": sum(x.get("stato") in ("approvato", "pubblicato") for x in s.get("post") or [])})
    return out


def _gia_usati(tranne: str = "") -> set[str]:
    """Articoli già raccontati in altre settimane (DOI o id), per non ripeterli."""
    usati = set()
    for p in cartella().glob("*-W*.json"):
        if p.stem == tranne:
            continue
        for x in (leggi(p.stem) or {}).get("post") or []:
            usati.update(k for k in (x["articolo"].get("doi"), x["articolo"].get("uid")) if k)
    return usati


# --------------------------------------------------------------------------- #
# Candidati: letti nello Studio + novità dalle riviste
# --------------------------------------------------------------------------- #

def _articolo_da_libreria(a: dict, fonte: str) -> dict:
    return {"fonte": fonte, "uid": a["uid"], "doi": (a.get("doi") or "").lower(), "titolo": a.get("title") or "",
            "autori": lib.nomi_autori(a.get("authors")), "anno": a.get("year"), "rivista": a.get("journal") or "",
            "abstract": a.get("abstract") or ""}


def candidati(oggi: date | None = None, escludi: set[str] | None = None) -> list[dict]:
    import liste
    import report
    oggi = oggi or date.today()
    escludi = escludi or set()
    out, visti = [], set()

    def aggiungi(c: dict) -> None:
        chiavi = {k for k in (c.get("doi"), c.get("uid")) if k}
        if not c["titolo"] or chiavi & (escludi | visti):
            return
        visti.update(chiavi)
        out.append(c)

    try:
        for a in liste.letti()[:20]:
            c = _articolo_da_libreria(a, "letto")
            c["letto_tutto"] = bool(a.get("finito"))
            aggiungi(c)
    except Exception:          # senza dati di lettura si va avanti con le novità
        pass
    novita = []
    for r in report.elenco_report():
        try:
            giorno = date.fromisoformat(r["data"])
        except ValueError:
            continue
        if (oggi - giorno).days > GIORNI_NOVITA:
            break
        for x in (report.leggi_report(r["data"]) or {}).get("articoli") or []:
            if not x.get("abstract"):          # senza abstract non c'è niente di serio da raccontare
                continue
            novita.append({"fonte": "novita", "uid": x.get("in_libreria") or "", "doi": (x.get("doi") or "").lower(),
                           "titolo": x.get("title") or "", "autori": lib.nomi_autori(x.get("authors")),
                           "anno": x.get("year"), "rivista": x.get("rivista") or x.get("journal") or "",
                           "abstract": x.get("abstract") or "", "uscito": r["data"],
                           "interessi": bool(x.get("interessi")), "sintesi_it": x.get("sintesi_it") or ""})
    novita.sort(key=lambda c: (not c["interessi"], -date.fromisoformat(c["uscito"]).toordinal()))
    for c in novita:
        aggiungi(c)
    return out[:MAX_CANDIDATI]


# --------------------------------------------------------------------------- #
# Claude: scelta e scrittura
# --------------------------------------------------------------------------- #

def _motore():
    m = motori.qualcuno_collegato()
    if not m:
        raise ErroreMotore("non_collegato", "Claude non è collegato: collegalo dalle Impostazioni e riprova.")
    return m


def _json(risposta: str) -> dict:
    m = re.search(r"\{.*\}", risposta or "", re.DOTALL)
    if not m:
        return {}
    try:
        return json.loads(m.group(0))
    except ValueError:
        return {}


def scegli(cands: list[dict], n: int = N_POST, motore=None) -> list[dict]:
    """Claude sceglie `n` candidati. Ritorna [{n (indice), perche}]."""
    if len(cands) <= n:
        return [{"n": i, "perche": ""} for i in range(len(cands))]
    motore = motore or _motore()
    pref = preferenze()
    voci = []
    for i, c in enumerate(cands):
        origine = "LETTO DA ANDREA nello Studio" if c["fonte"] == "letto" else f"NOVITÀ uscita il {c.get('uscito', '')}"
        voci.append(f"N: {i}\nOrigine: {origine}\nTitolo: {c['titolo']}\nRivista: {c['rivista']} {c.get('anno') or ''}\n"
                    f"Abstract: {(c.get('abstract') or 'non disponibile')[:700]}")
    ha_letti = any(c["fonte"] == "letto" for c in cands)
    ha_novita = any(c["fonte"] == "novita" for c in cands)
    regola_mix = (" Prendine almeno uno tra quelli letti da Andrea e almeno uno tra le novità."
                  if ha_letti and ha_novita else "")
    prompt = ("<documento>\n" + "\n\n".join(voci) + "\n</documento>\n\n"
              "FORMATO_JSON_DIVULGA_SCELTA. Andrea è un analista del comportamento italiano e cura un profilo Instagram "
              f"divulgativo sull'ABA, seguito da {pref['pubblico']}. Questa settimana pubblica {n} caroselli, uno per "
              f"articolo. Scegli i {n} articoli più adatti: utili nella pratica, con risultati chiari, comprensibili "
              "anche a chi non è del mestiere, e diversi tra loro per tema." + regola_mix +
              " Evita articoli troppo tecnici o di nicchia metodologica. Rispondi SOLO con un oggetto JSON valido: "
              "{\"scelte\": [{\"n\": numero, \"perche\": \"una frase in italiano\"}]}")
    dati = _json(motore.chiedi(prompt, timeout=600, etichetta="divulgazione · scelta degli articoli"))
    scelte, presi = [], set()
    for s in dati.get("scelte") or []:
        try:
            i = int(s.get("n"))
        except (TypeError, ValueError, AttributeError):
            continue
        if 0 <= i < len(cands) and i not in presi:
            presi.add(i)
            scelte.append({"n": i, "perche": str(s.get("perche") or "")[:300]})
    for i in range(len(cands)):            # se Claude ne ha indicati meno, completo coi primi
        if len(scelte) >= n:
            break
        if i not in presi:
            presi.add(i)
            scelte.append({"n": i, "perche": ""})
    return scelte[:n]


def _materiale(c: dict) -> tuple[str, str]:
    """(testo per Claude, da dove viene). Per un articolo in libreria col PDF uso il testo completo."""
    if c.get("uid"):
        try:
            import ia
            a = lib.articolo(c["uid"])
            if a:
                testo, pdf, fonte = ia._materiale(a, lib.LIBRERIA / a["cartella"], MAX_TESTO)
                if not pdf:
                    return testo, fonte
        except Exception:
            pass
    if c.get("abstract"):
        return f"ABSTRACT:\n{c['abstract']}", "solo abstract"
    raise NonSiPuo("Di questo articolo non ho né il testo né l'abstract.")


def _pulisci(x, massimo: int) -> str:
    return re.sub(r"\s+", " ", str(x or "")).strip()[:massimo]


def scrivi(c: dict, motore=None) -> dict:
    """Testo del carosello per un articolo: copertina, slide, «In pratica», didascalia, hashtag."""
    motore = motore or _motore()
    pref = preferenze()
    materiale, fonte = _materiale(c)
    solo_abstract = fonte == "solo abstract"
    prompt = (
        f"Titolo: {c['titolo']}\nAutori: {', '.join(c['autori'][:6]) or 'non indicati'}\n"
        f"Rivista: {c['rivista'] or 'non indicata'} ({c.get('anno') or 's.d.'})\n\n<documento>\n{materiale}\n</documento>\n\n"
        "FORMATO_JSON_DIVULGA_POST. Scrivi in italiano un carosello Instagram divulgativo su questo articolo per il "
        f"profilo di Andrea, analista del comportamento. Pubblico: {pref['pubblico']}. "
        "Regole: tono chiaro, caldo e rigoroso; frasi brevi; niente promesse di cura, niente esagerazioni, niente "
        "linguaggio che patologizza; usa linguaggio rispettoso delle persone autistiche. Spiega i termini tecnici ABA "
        "la prima volta (per esempio 'rinforzo: una conseguenza che rende più probabile un comportamento'). "
        "Riporta solo ciò che c'è nell'articolo: numeri di partecipanti e risultati solo se presenti; se lo studio ha "
        "pochi partecipanti dillo. "
        + ("Hai solo l'abstract: resta sulle informazioni dell'abstract e non inventare dettagli della procedura. "
           if solo_abstract else "")
        + "Rispondi SOLO con un oggetto JSON valido con questi campi: "
        "\"gancio\": titolo della copertina, una domanda o affermazione che incuriosisce, al massimo 9 parole; "
        "\"sottotitolo\": al massimo 16 parole, cosa si impara; "
        "\"slide\": da 4 a 6 oggetti {\"titolo\": al massimo 6 parole, \"testo\": al massimo 45 parole} che raccontano "
        "in ordine il problema, cosa hanno fatto, cosa hanno trovato, perché conta, i limiti; "
        "\"in_pratica\": il messaggio da portarsi a casa, al massimo 30 parole; "
        "\"didascalia\": la didascalia del post, 80-150 parole, che riassume e invita a salvare o commentare, senza "
        "hashtag e senza emoji in eccesso (al massimo 2); "
        "\"hashtag\": da 8 a 12 hashtag pertinenti, metà in italiano e metà in inglese, senza il simbolo #."
    )
    dati = _json(motore.chiedi(prompt, timeout=900, etichetta=f"divulgazione · post · {c['titolo'][:60]}"))
    slide = [{"titolo": _pulisci(s.get("titolo"), 80), "testo": _pulisci(s.get("testo"), 420)}
             for s in dati.get("slide") or [] if isinstance(s, dict) and (s.get("titolo") or s.get("testo"))][:6]
    if not dati.get("gancio") or not slide:
        raise ErroreMotore("altro", "Claude non ha scritto il carosello nel formato atteso: riprova.",
                           (str(dati) or "risposta vuota")[:500])
    hashtag = []
    for h in dati.get("hashtag") or []:
        h = re.sub(r"[^\w]", "", str(h).lstrip("#"))
        if h and h.lower() not in {x.lower() for x in hashtag}:
            hashtag.append(h)
    return {"gancio": _pulisci(dati["gancio"], 90), "sottotitolo": _pulisci(dati.get("sottotitolo"), 160),
            "slide": slide, "in_pratica": _pulisci(dati.get("in_pratica"), 260),
            "didascalia": str(dati.get("didascalia") or "").strip()[:2000], "hashtag": hashtag[:15],
            "basato_su": fonte, "motore": motore.nome}


def _nuovo_post(c: dict, testo: dict, perche: str, colore: str) -> dict:
    return {"id": uuid.uuid4().hex[:8], "stato": "bozza", "colore": colore, "perche": perche, "creato": _ora(),
            "articolo": {k: c.get(k) for k in ("fonte", "uid", "doi", "titolo", "autori", "anno", "rivista", "uscito")},
            **testo}


# --------------------------------------------------------------------------- #
# Settimana
# --------------------------------------------------------------------------- #

def prepara(sid: str | None = None, avanzamento=None) -> dict:
    """Sceglie gli articoli e scrive i caroselli della settimana. Rifà la settimana se esiste già (solo le bozze)."""
    sid = sid or settimana_di()
    with _blocco:
        vecchia = leggi(sid) or {}
        tenuti = [p for p in vecchia.get("post") or [] if p.get("stato") != "bozza"]
        escludi = _gia_usati(tranne=sid) | {k for p in tenuti for k in (p["articolo"].get("doi"), p["articolo"].get("uid")) if k}
    if avanzamento:
        avanzamento(0.05, "Raccolgo gli articoli letti e le novità dalle riviste…")
    cands = candidati(lunedi(sid) + timedelta(days=6) if sid != settimana_di() else None, escludi)
    quanti = N_POST - len(tenuti)
    if quanti <= 0:
        raise NonSiPuo("I post di questa settimana sono già tutti approvati.")
    if not cands:
        raise NonSiPuo("Non ho articoli da raccontare: servono letture terminate nello Studio o novità dalle riviste "
                       "con l'abstract (ultime due settimane).")
    motore = _motore()
    if avanzamento:
        avanzamento(0.15, f"{motore.nome} sceglie {quanti} articoli tra {len(cands)}…")
    scelte = scegli(cands, quanti, motore)
    if avanzamento:
        avanzamento(0.35, f"{motore.nome} scrive {len(scelte)} caroselli…")
    usati = {p.get("colore") for p in tenuti}
    colori = [c for c in COLORI if c not in usati] + COLORI
    with ThreadPoolExecutor(max_workers=3) as ex:
        testi = list(ex.map(lambda s: _prova(lambda: scrivi(cands[s["n"]], motore)), scelte))
    nuovi, errori = [], []
    for s, t in zip(scelte, testi):
        if isinstance(t, Exception):
            errori.append(f"{cands[s['n']]['titolo'][:60]}: {getattr(t, 'messaggio', None) or t}")
            continue
        nuovi.append(_nuovo_post(cands[s["n"]], t, s["perche"], colori[len(nuovi)]))
    if not nuovi:
        e = next(t for t in testi if isinstance(t, Exception))
        raise e
    with _blocco:
        s = {"id": sid, "creata": vecchia.get("creata") or _ora(), "post": tenuti + nuovi,
             "candidati": [c for c in cands if not any(p["articolo"].get("titolo") == c["titolo"] for p in nuovi)][:20],
             "errori": errori}
        _scrivi(s)
    if avanzamento:
        avanzamento(1, "Fatto")
    return {"settimana": sid, "post": len(s["post"]), "errori": errori}


def _prova(f):
    try:
        return f()
    except Exception as e:  # un post non riuscito non blocca gli altri
        return e


def _trova(s: dict, pid: str) -> dict:
    for p in s.get("post") or []:
        if p["id"] == pid:
            return p
    raise NonSiPuo("Post non trovato")


def rifai(sid: str, pid: str, candidato: int | None = None, avanzamento=None) -> dict:
    """Riscrive un post: sullo stesso articolo, o su un altro dei candidati (indice in s['candidati'])."""
    s = leggi(sid)
    if not s:
        raise NonSiPuo("Settimana non trovata")
    p = _trova(s, pid)
    if candidato is not None:
        try:
            c = s["candidati"][int(candidato)]
        except (IndexError, ValueError, TypeError, KeyError):
            raise NonSiPuo("Articolo non trovato tra i candidati")
    else:
        c = dict(p["articolo"])
        a = lib.articolo(c["uid"]) if c.get("uid") else None
        if a:
            c["abstract"] = a.get("abstract") or ""
        else:
            c["abstract"] = next((x.get("abstract") for x in s.get("candidati") or [] if x.get("doi") == c.get("doi")), "") \
                or _abstract_da_report(c.get("doi"))
    if avanzamento:
        avanzamento(0.3, "Claude riscrive il carosello…")
    testo = scrivi(c, _motore())
    with _blocco:
        s = leggi(sid)
        vecchio = _trova(s, pid)
        nuovo = _nuovo_post(c, testo, vecchio.get("perche", "") if candidato is None else "Scelto da te", vecchio["colore"])
        nuovo["id"] = pid
        s["post"] = [nuovo if x["id"] == pid else x for x in s["post"]]
        if candidato is not None:
            vecchio_art = {**vecchio["articolo"], "abstract": vecchio["articolo"].get("abstract") or _abstract_da_report(vecchio["articolo"].get("doi"))}
            s["candidati"] = [x for x in s["candidati"] if x.get("titolo") != c["titolo"]]
            if vecchio_art.get("abstract") or vecchio_art.get("uid"):
                s["candidati"].insert(0, vecchio_art)
        _scrivi(s)
    if avanzamento:
        avanzamento(1, "Fatto")
    return {"settimana": sid, "post": pid}


def _abstract_da_report(doi: str | None) -> str:
    if not doi:
        return ""
    import report
    for r in report.elenco_report()[:30]:
        for x in (report.leggi_report(r["data"]) or {}).get("articoli") or []:
            if (x.get("doi") or "").lower() == doi:
                return x.get("abstract") or ""
    return ""


def modifica(sid: str, pid: str, d: dict) -> dict:
    """Salva le correzioni di Andrea (testi, colore, stato)."""
    with _blocco:
        s = leggi(sid)
        if not s:
            raise NonSiPuo("Settimana non trovata")
        p = _trova(s, pid)
        for campo, massimo in (("gancio", 90), ("sottotitolo", 160), ("in_pratica", 260)):
            if campo in d:
                p[campo] = _pulisci(d[campo], massimo)
        if "didascalia" in d:
            p["didascalia"] = str(d["didascalia"] or "").strip()[:2200]
        if "hashtag" in d:
            voci = d["hashtag"] if isinstance(d["hashtag"], list) else re.split(r"[\s,]+", str(d["hashtag"] or ""))
            p["hashtag"] = [h for h in (re.sub(r"[^\w]", "", str(x).lstrip("#")) for x in voci) if h][:30]
        if "slide" in d and isinstance(d["slide"], list):
            slide = [{"titolo": _pulisci(x.get("titolo"), 80), "testo": _pulisci(x.get("testo"), 420)}
                     for x in d["slide"] if isinstance(x, dict) and (x.get("titolo") or x.get("testo"))][:8]
            if not slide:
                raise NonSiPuo("Serve almeno una slide con del testo.")
            p["slide"] = slide
        if d.get("colore") in COLORI:
            p["colore"] = d["colore"]
        if "stato" in d:
            if d["stato"] not in STATI:
                raise NonSiPuo("Stato non valido")
            p["stato"] = d["stato"]
            p[d["stato"] + "_il"] = _ora()
        p["modificato"] = _ora()
        _scrivi(s)
    return p


def togli(sid: str, pid: str) -> None:
    with _blocco:
        s = leggi(sid)
        if not s:
            raise NonSiPuo("Settimana non trovata")
        p = _trova(s, pid)
        s["post"] = [x for x in s["post"] if x["id"] != pid]
        s.setdefault("candidati", []).insert(0, {**p["articolo"], "abstract": _abstract_da_report(p["articolo"].get("doi"))})
        _scrivi(s)


def citazione(art: dict) -> str:
    autori = art.get("autori") or []
    if len(autori) > 3:
        chi = ", ".join(autori[:3]) + " et al."
    else:
        chi = ", ".join(autori)
    parti = [x for x in (chi, f"({art['anno']})" if art.get("anno") else "", art.get("titolo"),
                         art.get("rivista")) if x]
    return ". ".join(p.rstrip(".") for p in parti) + "."


def testo_da_copiare(p: dict) -> str:
    """Didascalia + fonte + hashtag, pronta da incollare su Instagram."""
    fonte = "📄 Fonte: " + citazione(p["articolo"]) + (f" https://doi.org/{p['articolo']['doi']}" if p["articolo"].get("doi") else "")
    tag = " ".join("#" + h for h in p.get("hashtag") or [])
    return "\n\n".join(x for x in (p.get("didascalia", "").strip(), fonte, tag) if x)


# --------------------------------------------------------------------------- #
# Immagini salvate sul Mac
# --------------------------------------------------------------------------- #

def salva_immagini(sid: str, pid: str, immagini: list[bytes]) -> Path:
    s = leggi(sid)
    if not s:
        raise NonSiPuo("Settimana non trovata")
    p = _trova(s, pid)
    if not immagini or len(immagini) > 12:
        raise NonSiPuo("Nessuna immagine da salvare")
    for b in immagini:
        if not b.startswith(b"\x89PNG\r\n\x1a\n") or len(b) > MAX_IMMAGINE:
            raise NonSiPuo("Immagine non valida")
    n = [x["id"] for x in s["post"]].index(pid) + 1
    nome = f"{n}-" + (lib.pulisci_nome(p["gancio"], 50) or "post")
    dest = cartella_immagini() / sid / nome
    dest.mkdir(parents=True, exist_ok=True)
    for vecchia in dest.glob("slide-*.png"):
        vecchia.unlink()
    for i, b in enumerate(immagini, 1):
        (dest / f"slide-{i:02d}.png").write_bytes(b)
    (dest / "didascalia.txt").write_text(testo_da_copiare(p) + "\n", encoding="utf-8")
    return dest


# --------------------------------------------------------------------------- #
# Ogni settimana, col report della sera
# --------------------------------------------------------------------------- #

def prepara_se_serve(log=None) -> dict | None:
    """Chiamato dal report giornaliero: se questa settimana non ha ancora i post, li prepara."""
    if not preferenze()["auto"]:
        return None
    sid = settimana_di()
    if leggi(sid):
        return None
    if not motori.qualcuno_collegato():
        if log:
            log.info("Divulgazione: Claude non è collegato, post della settimana rimandati")
        return None
    try:
        return prepara(sid)
    except NonSiPuo as e:
        if log:
            log.info("Divulgazione: %s", e)
        return None


# --------------------------------------------------------------------------- #
# Pagine e API (incluse da server.py)
# --------------------------------------------------------------------------- #

def info_attivita(etichetta: str) -> dict:
    return {"tipo": "divulgazione", "etichetta": etichetta, "uid": None, "titolo": "", "motore": "Postilla"}


def crea_router(pagina, lavoro, solo_mac):
    """`pagina` e `lavoro` sono le funzioni di server.py; `solo_mac` la dipendenza per le azioni sul Mac."""
    r = APIRouter()
    in_corso: dict[str, str] = {}

    def errore(e: Exception):
        return JSONResponse({"errore": str(e)}, status_code=400)

    @r.get("/divulgazione", response_class=HTMLResponse)
    def pagina_divulgazione(request: Request, s: str = ""):
        sid = s if _valido(s) else settimana_di()
        sett = leggi(sid)
        elenco = settimane()
        if not any(x["id"] == sid for x in elenco):
            elenco.insert(0, {"id": sid, "etichetta": etichetta_settimana(sid), "n": 0, "approvati": 0})
        post = (sett or {}).get("post") or []
        for p in post:
            p["citazione"] = citazione(p["articolo"])
            p["da_copiare"] = testo_da_copiare(p)
        return pagina(request, "divulgazione.html", attivo="divulgazione", sid=sid, settimana=sett, post=post,
                      etichetta=etichetta_settimana(sid), corrente=sid == settimana_di(), settimane=elenco,
                      pref=preferenze(), colori=COLORI, lavoro_in_corso=in_corso.get(sid),
                      candidati=(sett or {}).get("candidati") or [])

    @r.post("/api/divulgazione/prepara")
    async def avvia(request: Request):
        d = await request.json() if (await request.body()) else {}
        sid = str(d.get("settimana") or settimana_di())
        if not _valido(sid):
            return errore(NonSiPuo("Settimana non valida"))
        if sid in in_corso:
            return {"lavoro": in_corso[sid]}

        def esegui(avanzamento=None):
            try:
                return prepara(sid, avanzamento)
            finally:
                in_corso.pop(sid, None)
        in_corso[sid] = jid = lavoro(esegui, ia_info=info_attivita(f"Post Instagram della settimana {etichetta_settimana(sid)}"))
        return {"lavoro": jid}

    @r.post("/api/divulgazione/preferenze")
    async def preferenze_salva(request: Request):
        return salva_preferenze(await request.json())

    @r.post("/api/divulgazione/{sid}/{pid}")
    async def salva(sid: str, pid: str, request: Request):
        try:
            p = modifica(sid, pid, await request.json())
        except NonSiPuo as e:
            return errore(e)
        return {"ok": True, "da_copiare": testo_da_copiare(p), "stato": p["stato"]}

    @r.post("/api/divulgazione/{sid}/{pid}/togli")
    def togli_post(sid: str, pid: str):
        try:
            togli(sid, pid)
        except NonSiPuo as e:
            return errore(e)
        return {"ok": True}

    @r.post("/api/divulgazione/{sid}/{pid}/rifai")
    async def rifai_post(sid: str, pid: str, request: Request):
        d = await request.json() if (await request.body()) else {}
        s = leggi(sid) if _valido(sid) else None
        if not s or not any(p["id"] == pid for p in s.get("post") or []):
            return errore(NonSiPuo("Post non trovato"))
        cand = d.get("candidato")
        cand = int(cand) if str(cand).isdigit() else None
        etichetta = "Riscrittura di un post Instagram" if cand is None else "Nuovo articolo per un post Instagram"
        return {"lavoro": lavoro(rifai, sid, pid, cand, ia_info=info_attivita(etichetta))}

    @r.post("/api/divulgazione/{sid}/{pid}/immagini", dependencies=[Depends(solo_mac)])
    async def immagini(sid: str, pid: str, request: Request):
        form = await request.form()
        files = [f for k, f in form.multi_items() if k == "slide" and hasattr(f, "read")]
        try:
            dest = salva_immagini(sid, pid, [await f.read() for f in files])
        except NonSiPuo as e:
            return errore(e)
        try:
            subprocess.run(["open", str(dest)], check=False)   # la cartella nel Finder
        except OSError:
            pass
        return {"ok": True, "cartella": str(dest)}

    return r
