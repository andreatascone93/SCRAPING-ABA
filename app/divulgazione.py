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
TITOLO_ESEMPIO = "Un esempio dalla pratica"
PUBBLICO_PREDEFINITO = "genitori, insegnanti e colleghi che lavorano con l'ABA"
MAX_IMMAGINE = 8 * 1024 * 1024
MAX_DEL_GRUPPO = 25           # articoli del gruppo mostrati a Claude
MIN_GRUPPO = 2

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

GIORNI = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]
TIPI_SLOT = {"singolo": "Un articolo singolo", "argomento": "Un argomento (sintesi)",
             "scelti": "Articoli che scegli tu"}
PIANO_PREDEFINITO = [{"giorno": 0, "tipo": "singolo", "argomento": ""},
                     {"giorno": 2, "tipo": "argomento", "argomento": ""},
                     {"giorno": 4, "tipo": "singolo", "argomento": ""}]
MAX_SLOT = 7


def piano_pulito(x) -> list[dict]:
    """Il piano editoriale: un elemento per post della settimana, in ordine di giorno.
    argomento: "" (lo sceglie Claude tra i tuoi interessi) oppure "tag|Nome", "tema|id", "ricerca|id"."""
    out = []
    for v in x if isinstance(x, list) else []:
        if not isinstance(v, dict) or v.get("tipo") not in TIPI_SLOT:
            continue
        try:
            giorno = max(0, min(6, int(v.get("giorno") or 0)))
        except (TypeError, ValueError):
            giorno = 0
        arg = str(v.get("argomento") or "") if v["tipo"] == "argomento" else ""
        if arg and arg.split("|", 1)[0] not in ("tag", "tema", "ricerca"):
            arg = ""
        out.append({"giorno": giorno, "tipo": v["tipo"], "argomento": arg[:200]})
    out.sort(key=lambda v: v["giorno"])
    return out[:MAX_SLOT]


def preferenze() -> dict:
    s = impostazioni.leggi()
    return {"profilo": str(s.get("divulgazione_profilo") or "").strip(),
            "pubblico": str(s.get("divulgazione_pubblico") or "").strip() or PUBBLICO_PREDEFINITO,
            "auto": bool(s.get("divulgazione_auto", True)),
            "piano": piano_pulito(s.get("divulgazione_piano")) or [dict(v) for v in PIANO_PREDEFINITO]}


def salva_preferenze(d: dict) -> dict:
    profilo = re.sub(r"[^\w.]", "", str(d.get("profilo") or "").strip().lstrip("@"))[:30]
    valori = {"divulgazione_profilo": profilo, "divulgazione_pubblico": str(d.get("pubblico") or "").strip()[:200],
              "divulgazione_auto": bool(d.get("auto", True))}
    if "piano" in d:
        piano = piano_pulito(d["piano"])
        if not piano:
            raise NonSiPuo("Il piano deve avere almeno un post a settimana.")
        valori["divulgazione_piano"] = piano
    impostazioni.salva(valori)
    return preferenze()


def spec_argomento(arg: str) -> dict | None:
    if not arg or "|" not in arg:
        return None
    tipo, valore = arg.split("|", 1)
    return {"tipo": tipo, "valore": valore} if tipo in ("tag", "tema", "ricerca") and valore else None


def data_slot(sid: str, giorno: int) -> date:
    return lunedi(sid) + timedelta(days=giorno)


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
            if x.get("tipo") == "gruppo":
                continue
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
            novita.append({"fonte": "novita", "uid": lib.uid_da_cartella(x["in_libreria"]) or "" if x.get("in_libreria") else "", "doi": (x.get("doi") or "").lower(),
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
        "in ordine il problema, cosa hanno fatto, cosa hanno trovato, perché conta, i limiti; una di queste slide, "
        f"intitolata \"{TITOLO_ESEMPIO}\", porta un esempio concreto di come si applica in terapia, a casa o a scuola "
        "(situazione, cosa fa l'operatore o il genitore, cosa succede), presentato come esempio illustrativo e non "
        "come dato dello studio, senza nomi reali; "
        "\"in_pratica\": il messaggio da portarsi a casa, al massimo 30 parole; "
        "\"didascalia\": la didascalia del post, 80-150 parole, che riassume e invita a salvare o commentare, senza "
        "hashtag e senza emoji in eccesso (al massimo 2); "
        "\"hashtag\": da 8 a 12 hashtag pertinenti, metà in italiano e metà in inglese, senza il simbolo #."
    )
    dati = _json(motore.chiedi(prompt, timeout=900, etichetta=f"divulgazione · post · {c['titolo'][:60]}"))
    return {**_testo_post(dati, motore), "basato_su": fonte}


def _testo_post(dati: dict, motore) -> dict:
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
            "motore": motore.nome}


def _nuovo_post(c: dict, testo: dict, perche: str, colore: str) -> dict:
    return {"id": uuid.uuid4().hex[:8], "stato": "bozza", "colore": colore, "perche": perche, "creato": _ora(),
            "articolo": {k: c.get(k) for k in ("fonte", "uid", "doi", "titolo", "autori", "anno", "rivista", "uscito")},
            **testo}



# --------------------------------------------------------------------------- #
# Post di sintesi su un gruppo di articoli
# --------------------------------------------------------------------------- #
# Un gruppo è {"tipo": "tag" | "tema" | "ricerca", "valore": ..., "nome": ...}:
#   tag      una raccolta della libreria (articoli col tag)
#   tema     un tema seguito in «Novità dalle riviste» (temi.py)
#   ricerca  una Nuova ricerca fatta con l'agente (agente.py), solo gli articoli pertinenti

def _da_risultato(x: dict) -> dict:
    return {"fonte": "gruppo", "uid": x.get("uid") or "", "doi": (x.get("doi") or "").lower(),
            "titolo": x.get("title") or x.get("titolo") or "", "autori": lib.nomi_autori(x.get("authors") or x.get("autori")),
            "anno": x.get("year") or x.get("anno"), "rivista": x.get("journal") or x.get("rivista") or "",
            "abstract": x.get("abstract") or ""}


def gruppi_disponibili() -> dict:
    """Le scelte per il menu «Post su un gruppo»: raccolte, temi seguiti, ricerche con l'agente."""
    import agente
    import tag as tg
    import temi
    conta = tg.conteggi()
    interessi = set(tg.interessi()["tag"])
    tags = sorted(((n, c) for n, c in conta.items() if c >= MIN_GRUPPO), key=lambda x: (x[0] not in interessi, -x[1], x[0]))
    return {"tag": [{"valore": n, "nome": n, "n": c, "interesse": n in interessi} for n, c in tags],
            "tema": [{"valore": t["id"], "nome": t["nome"], "n": t["n"]} for t in temi.elenco() if t["n"] >= MIN_GRUPPO],
            "ricerca": [{"valore": r["id"], "nome": r["tema"], "n": r["n"]} for r in agente.recenti(12) if r["n"] >= MIN_GRUPPO]}


def articoli_del_gruppo(g: dict) -> tuple[str, list[dict]]:
    tipo, valore = g.get("tipo"), g.get("valore") if isinstance(g.get("valore"), list) else str(g.get("valore") or "")
    if tipo == "tag":
        righe = lib.cerca_articoli(tags=[valore])
        righe.sort(key=lambda a: (not a.get("ha_riassunto"), not a.get("abstract"), -(a.get("year") or 0)))
        arts = [{**_da_risultato(a), "uid": a["uid"]} for a in righe]
        nome = valore
    elif tipo == "scelti":
        uids = g.get("valore") if isinstance(g.get("valore"), list) else str(g.get("valore") or "").split(",")
        arts = [{**_da_risultato(a), "uid": a["uid"]} for a in (lib.articolo(u) for u in uids if u) if a]
        nome = g.get("nome") or "Articoli scelti"
    elif tipo == "tema":
        import temi
        t = temi.leggi(valore)
        if not t:
            raise NonSiPuo("Questo tema non lo segui più.")
        arts = [_da_risultato(a) for a in t.get("articoli") or []]
        nome = t["nome"]
    elif tipo == "ricerca":
        import agente
        r = agente.leggi(valore)
        if not r:
            raise NonSiPuo("Questa ricerca non c'è più.")
        ris = sorted((x for x in r["risultati"] if x.get("p", 0) >= 2), key=lambda x: (-x.get("p", 0), -(x.get("citazioni") or 0)))
        arts = [_da_risultato(x) for x in ris]
        nome = r["analisi"].get("tema") or r.get("testo") or "Ricerca"
    else:
        raise NonSiPuo("Gruppo non valido")
    for a in arts:                       # se è in libreria lo riconosco, per usare il riassunto
        if not a["uid"] and a["doi"]:
            a["uid"] = lib.esiste_duplicato(a["doi"], None) or ""
            if a["uid"] and not lib.articolo(a["uid"]):
                a["uid"] = lib.uid_da_cartella(a["uid"]) or ""
    arts = [a for a in arts if a["titolo"] and (a["abstract"] or a["uid"])]
    if len(arts) < MIN_GRUPPO:
        raise NonSiPuo(f"In «{nome}» ci sono meno di {MIN_GRUPPO} articoli con abstract o riassunto: troppo pochi per una sintesi.")
    return nome, arts[:MAX_DEL_GRUPPO]


def _scheda_breve(a: dict) -> str:
    """Quello che Claude legge di ogni articolo del gruppo: il riassunto, se c'è, altrimenti l'abstract."""
    if a.get("uid"):
        x = lib.articolo(a["uid"])
        if x:
            f = lib.LIBRERIA / x["cartella"] / "riassunto.md"
            if f.exists():
                testo = re.sub(r"^#.*$|^>.*$", "", f.read_text(encoding="utf-8"), flags=re.MULTILINE)
                return "RIASSUNTO: " + re.sub(r"\s+", " ", testo).strip()[:1800]
            if not a.get("abstract"):
                a["abstract"] = x.get("abstract") or ""
    return "ABSTRACT: " + (a.get("abstract") or "non disponibile")[:1100]


def _rinumera(testo: str, mappa: dict[int, int]) -> str:
    """[3, 7] (numeri dell'elenco dato a Claude) → [1, 2] (numeri della slide delle fonti)."""
    def sost(m):
        nn = [mappa[int(x)] for x in re.findall(r"\d+", m.group(1)) if int(x) in mappa]
        return f"[{', '.join(str(x) for x in sorted(set(nn)))}]" if nn else ""
    return re.sub(r"\s?\[(\d+(?:\s*[,;]\s*\d+)*)\]", lambda m: (" " + sost(m)) if sost(m) else "", testo).strip()


def scrivi_gruppo(nome: str, arts: list[dict], motore=None) -> tuple[dict, list[dict]]:
    """Un carosello di sintesi «Cosa dice la ricerca su…». Ritorna (testo, articoli usati in ordine)."""
    motore = motore or _motore()
    pref = preferenze()
    voci = [f"N: {i}\nTitolo: {a['titolo']}\nAutori: {', '.join(a['autori'][:4]) or 'n.d.'}\n"
            f"Rivista: {a['rivista'] or 'n.d.'} ({a.get('anno') or 's.d.'})\n{_scheda_breve(a)}" for i, a in enumerate(arts, 1)]
    prompt = (
        "<documento>\n" + "\n\n".join(voci) + "\n</documento>\n\n"
        f"FORMATO_JSON_DIVULGA_GRUPPO. Tema: «{nome}». Scrivi in italiano un carosello Instagram di sintesi, "
        "«cosa dice la ricerca» su questo tema, per il profilo di Andrea, analista del comportamento. "
        f"Pubblico: {pref['pubblico']}. Scegli tra gli articoli qui sopra i 3-6 più solidi e utili e costruisci un "
        "racconto unico: di cosa si parla, cosa si fa in pratica, cosa concordano gli studi, dove divergono o cosa "
        "non sappiamo ancora. Regole: tono chiaro, caldo e rigoroso; frasi brevi; niente promesse di cura né "
        "esagerazioni; linguaggio rispettoso delle persone autistiche; spiega i termini tecnici la prima volta; "
        "riporta solo ciò che c'è nei testi. Quando una frase si basa su un articolo, cita il suo numero N tra "
        "parentesi quadre, per esempio [2] o [1, 4]. Rispondi SOLO con un oggetto JSON valido con: "
        "\"usati\": i numeri N degli articoli citati, in ordine di importanza; "
        "\"gancio\": titolo della copertina, al massimo 9 parole; \"sottotitolo\": al massimo 16 parole; "
        "\"tema\": il tema comune degli articoli usati, al massimo 6 parole; "
        "\"slide\": da 4 a 6 oggetti {\"titolo\": al massimo 6 parole, \"testo\": al massimo 45 parole, con le citazioni}; "
        f"una delle slide, intitolata \"{TITOLO_ESEMPIO}\", porta un esempio clinico concreto (situazione, cosa fa "
        "l'operatore o il genitore, cosa succede), presentato come esempio illustrativo e non come dato degli studi, "
        "senza nomi reali; "
        "\"in_pratica\": il messaggio da portarsi a casa, al massimo 30 parole; "
        "\"didascalia\": 80-150 parole, senza hashtag e con al massimo 2 emoji; "
        "\"hashtag\": da 8 a 12 hashtag, metà in italiano e metà in inglese, senza #."
    )
    dati = _json(motore.chiedi(prompt, timeout=900, etichetta=f"divulgazione · sintesi · {nome[:60]}"))
    usati = []
    for x in dati.get("usati") or []:
        try:
            i = int(x)
        except (TypeError, ValueError):
            continue
        if 1 <= i <= len(arts) and i not in usati:
            usati.append(i)
    for sl in dati.get("slide") or []:             # numeri citati ma non messi in «usati»
        if isinstance(sl, dict):
            citati = re.findall(r"\[(\d+(?:\s*[,;]\s*\d+)*)\]", str(sl.get("testo") or ""))
            for i in (int(n) for gruppo in citati for n in re.findall(r"\d+", gruppo)):
                if 1 <= i <= len(arts) and i not in usati:
                    usati.append(i)
    usati = usati[:8] or list(range(1, min(4, len(arts)) + 1))
    mappa = {n: k for k, n in enumerate(usati, 1)}
    for sl in dati.get("slide") or []:
        if isinstance(sl, dict):
            sl["testo"] = _rinumera(str(sl.get("testo") or ""), mappa)
    testo = _testo_post(dati, motore)
    testo["basato_su"] = "riassunti e abstract"
    testo["tema"] = _pulisci(dati.get("tema"), 60)
    return testo, [{k: arts[n - 1].get(k) for k in ("uid", "doi", "titolo", "autori", "anno", "rivista")} for n in usati]


def _nuovo_post_gruppo(g: dict, nome: str, testo: dict, usati: list[dict], perche: str, colore: str) -> dict:
    tema = testo.pop("tema", "")
    if g.get("tipo") == "scelti" and not g.get("nome"):
        nome = tema or nome
    anni = [a["anno"] for a in usati if a.get("anno")]
    periodo = (f"{min(anni)}–{max(anni)}" if min(anni) != max(anni) else str(anni[0])) if anni else ""
    return {"id": uuid.uuid4().hex[:8], "tipo": "gruppo", "stato": "bozza", "colore": colore, "perche": perche,
            "creato": _ora(), "gruppo": {**g, "nome": nome}, "articoli": usati,
            "articolo": {"fonte": "gruppo", "uid": "", "doi": "", "titolo": nome, "autori": [],
                         "anno": periodo, "rivista": f"{len(usati)} studi"}, **testo}


def scegli_argomento_auto(escludi: set[str]) -> tuple[dict, str, list[dict]] | None:
    """Argomento scelto da Postilla: una raccolta dei tuoi interessi (o la più ricca) non raccontata di recente."""
    for g in gruppi_disponibili()["tag"]:
        if g["nome"] in escludi or g["n"] < 3:
            continue
        spec = {"tipo": "tag", "valore": g["valore"]}
        try:
            return (spec, *articoli_del_gruppo(spec))
        except NonSiPuo:
            continue
    return None


def _gruppi_recenti(settimane_indietro: int = 6, tranne: str = "") -> set[str]:
    out = set()
    for p in sorted(cartella().glob("*-W*.json"), reverse=True)[:settimane_indietro]:
        if p.stem == tranne:
            continue
        for x in (leggi(p.stem) or {}).get("post") or []:
            if x.get("tipo") == "gruppo":
                out.add(x["gruppo"].get("nome") or "")
    return out


def _metti(sid: str, post: dict, slot: int | None, sostituisci: str | None = None) -> dict:
    """Mette il post nella settimana: al posto di `sostituisci` (id), oppure in fondo."""
    with _blocco:
        s = leggi(sid) or {"id": sid, "creata": _ora(), "post": [], "candidati": [], "errori": []}
        presi = {p.get("colore") for p in s["post"] if p["id"] != sostituisci}
        if not post.get("colore"):
            post["colore"] = next((c for c in COLORI if c not in presi), COLORI[len(s["post"]) % len(COLORI)])
        if slot is not None:
            post["slot"] = slot
            piano = preferenze()["piano"]
            if slot < len(piano):
                post["giorno"] = piano[slot]["giorno"]
        if sostituisci and any(p["id"] == sostituisci for p in s["post"]):
            vecchio = _trova(s, sostituisci)
            post["id"], post["slot"], post["giorno"] = vecchio["id"], vecchio.get("slot"), vecchio.get("giorno")
            post["colore"] = vecchio.get("colore") or post["colore"]
            s["post"] = [post if p["id"] == sostituisci else p for p in s["post"]]
        else:
            s["post"].append(post)
        _scrivi(s)
    return post


def aggiungi_gruppo(sid: str, g: dict, avanzamento=None, sostituisci: str | None = None) -> dict:
    """Post di sintesi su un argomento (raccolta, tema, ricerca) o su articoli scelti da Andrea."""
    if not _valido(sid):
        raise NonSiPuo("Settimana non valida")
    if avanzamento:
        avanzamento(0.1, "Raccolgo gli articoli…")
    nome, arts = articoli_del_gruppo(g)
    motore = _motore()
    if avanzamento:
        avanzamento(0.3, f"{motore.nome} legge {len(arts)} articoli e scrive la sintesi…")
    testo, usati = scrivi_gruppo(nome, arts, motore)
    post = _metti(sid, _nuovo_post_gruppo(g, nome, testo, usati, "Scelto da te", ""), None, sostituisci)
    if avanzamento:
        avanzamento(1, "Fatto")
    return {"settimana": sid, "post": post["id"]}


def aggiungi_scelti(sid: str, uids: list[str], avanzamento=None, sostituisci: str | None = None) -> dict:
    """Articoli scelti da Andrea: uno = post sull'articolo (testo completo), due o più = sintesi."""
    uids = [u for u in dict.fromkeys(str(u) for u in uids) if lib.articolo(u)]
    if not uids:
        raise NonSiPuo("Scegli almeno un articolo della libreria.")
    if len(uids) > 1:
        return aggiungi_gruppo(sid, {"tipo": "scelti", "valore": uids[:MAX_DEL_GRUPPO]}, avanzamento, sostituisci)
    c = _articolo_da_libreria(lib.articolo(uids[0]), "scelto")
    if avanzamento:
        avanzamento(0.3, "Claude legge l'articolo e scrive il carosello…")
    post = _metti(sid, _nuovo_post(c, scrivi(c, _motore()), "Scelto da te", ""), None, sostituisci)
    if avanzamento:
        avanzamento(1, "Fatto")
    return {"settimana": sid, "post": post["id"]}


def _segnaposto(slot: int, giorno: int, colore: str) -> dict:
    """Un post «articoli che scegli tu» del piano: aspetta che Andrea scelga."""
    return {"id": uuid.uuid4().hex[:8], "slot": slot, "giorno": giorno, "tipo": "scelti", "stato": "da_scegliere",
            "colore": colore, "creato": _ora(), "articolo": {"fonte": "scelto", "titolo": "", "autori": []},
            "gancio": "", "sottotitolo": "", "slide": [], "in_pratica": "", "didascalia": "", "hashtag": []}


def prepara(sid: str | None = None, avanzamento=None) -> dict:
    """Prepara la settimana seguendo il piano editoriale. Rifà solo le bozze: i post approvati, quelli sugli
    articoli scelti da Andrea e quelli aggiunti a mano restano."""
    sid = sid or settimana_di()
    piano = preferenze()["piano"]
    with _blocco:
        vecchia = leggi(sid) or {}
        vecchi = vecchia.get("post") or []
        extra = [p for p in vecchi if p.get("slot") is None]
        tenuti = {p["slot"]: p for p in vecchi if p.get("slot") is not None and p["slot"] < len(piano)
                  and (p.get("stato") in ("approvato", "pubblicato") or (piano[p["slot"]]["tipo"] == "scelti"))}
        escludi = _gia_usati(tranne=sid) | {k for p in [*tenuti.values(), *extra] if p.get("tipo") != "gruppo"
                                            for k in (p["articolo"].get("doi"), p["articolo"].get("uid")) if k}
    da_fare = [i for i in range(len(piano)) if i not in tenuti]
    if not da_fare:
        raise NonSiPuo("I post del piano di questa settimana sono già tutti approvati o scelti da te.")
    if avanzamento:
        avanzamento(0.05, "Guardo il piano editoriale e raccolgo gli articoli…")
    errori, argomenti, singoli = [], [], []
    usati_arg = _gruppi_recenti(tranne=sid) | {p["gruppo"].get("nome") for p in [*tenuti.values(), *extra] if p.get("gruppo")}
    for i in da_fare:
        v = piano[i]
        if v["tipo"] == "singolo":
            singoli.append(i)
        elif v["tipo"] == "argomento":
            spec = spec_argomento(v["argomento"])
            try:
                g = (spec, *articoli_del_gruppo(spec)) if spec else scegli_argomento_auto(usati_arg)
            except NonSiPuo as e:
                errori.append(f"{GIORNI[v['giorno']].capitalize()}: {e}")
                g = None
            if g:
                usati_arg.add(g[1])
                argomenti.append((i, g))
            else:
                if not spec:
                    errori.append(f"{GIORNI[v['giorno']].capitalize()}: nessuna raccolta con almeno 3 articoli da "
                                  "raccontare, al suo posto un articolo singolo.")
                singoli.append(i)
    cands = candidati(lunedi(sid) + timedelta(days=6) if sid != settimana_di() else None, escludi) if singoli else []
    if singoli and not cands:
        errori.append("Per i post su un articolo singolo non ho candidati: servono letture terminate nello Studio "
                      "o novità dalle riviste con l'abstract (ultime due settimane).")
    usati_col = {p.get("colore") for p in [*tenuti.values(), *extra]}
    colori = iter([c for c in COLORI if c not in usati_col] + COLORI * 2)
    segnaposti = {i: _segnaposto(i, piano[i]["giorno"], next(colori)) for i in da_fare if piano[i]["tipo"] == "scelti"}
    nuovi: dict[int, dict] = dict(segnaposti)
    if cands or argomenti:
        motore = _motore()
        scelte = []
        if cands:
            if avanzamento:
                avanzamento(0.15, f"{motore.nome} sceglie {len(singoli)} articoli tra {len(cands)}…")
            scelte = scegli(cands, len(singoli), motore)
        if avanzamento:
            avanzamento(0.35, f"{motore.nome} scrive {len(scelte) + len(argomenti)} caroselli…")
        lavori = [(singoli[k], "s", sc, (lambda sc=sc: scrivi(cands[sc["n"]], motore))) for k, sc in enumerate(scelte)]
        lavori += [(i, "g", g, (lambda g=g: scrivi_gruppo(g[1], g[2], motore))) for i, g in argomenti]
        with ThreadPoolExecutor(max_workers=3) as ex:
            testi = list(ex.map(lambda x: _prova(x[3]), lavori))
        for (i, tipo, dato, _), t in zip(lavori, testi):
            giorno = GIORNI[piano[i]["giorno"]].capitalize()
            if isinstance(t, Exception):
                errori.append(f"{giorno}: {getattr(t, 'messaggio', None) or t}")
                continue
            if tipo == "s":
                post = _nuovo_post(cands[dato["n"]], t, dato["perche"], next(colori))
            else:
                post = _nuovo_post_gruppo(dato[0], dato[1], t[0], t[1], "Argomento del piano editoriale"
                                          if spec_argomento(piano[i]["argomento"]) else
                                          "Una raccolta dei tuoi interessi che non raccontavi da un po'.", next(colori))
            post["slot"], post["giorno"] = i, piano[i]["giorno"]
            nuovi[i] = post
        if not any(i not in segnaposti for i in nuovi) and not segnaposti:
            e = next((t for t in testi if isinstance(t, Exception)), None)
            if e:
                raise e
    if not nuovi:
        raise NonSiPuo(errori[-1] if errori else "Non sono riuscito a preparare nessun post.")
    with _blocco:
        tutti = {**tenuti, **nuovi}
        s = {"id": sid, "creata": vecchia.get("creata") or _ora(),
             "post": [tutti[i] for i in sorted(tutti)] + extra,
             "candidati": [c for c in cands if not any(p["articolo"].get("titolo") == c["titolo"] for p in nuovi.values())][:20],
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
    if p.get("tipo") == "gruppo":
        if avanzamento:
            avanzamento(0.3, "Claude riscrive la sintesi…")
        nome, arts = articoli_del_gruppo(p["gruppo"])
        testo, usati = scrivi_gruppo(nome, arts, _motore())
        with _blocco:
            s = leggi(sid)
            vecchio = _trova(s, pid)
            nuovo = {**_nuovo_post_gruppo(p["gruppo"], nome, testo, usati, vecchio.get("perche", ""), vecchio["colore"]),
                     "id": pid, "slot": vecchio.get("slot"), "giorno": vecchio.get("giorno")}
            s["post"] = [nuovo if x["id"] == pid else x for x in s["post"]]
            _scrivi(s)
        return {"settimana": sid, "post": pid}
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
        nuovo["id"], nuovo["slot"], nuovo["giorno"] = pid, vecchio.get("slot"), vecchio.get("giorno")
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
        if p.get("tipo") != "gruppo":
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


def citazione_breve(a: dict) -> str:
    autori = a.get("autori") or []
    cognomi = [x.split()[-1] for x in autori if x.split()]
    chi = (cognomi[0] + (" et al." if len(cognomi) > 2 else f" e {cognomi[1]}" if len(cognomi) == 2 else "")) if cognomi else ""
    return ", ".join(x for x in (f"{chi} ({a['anno']})" if a.get("anno") else chi, a.get("rivista")) if x)


def testo_da_copiare(p: dict) -> str:
    """Didascalia + fonte + hashtag, pronta da incollare su Instagram."""
    if p.get("tipo") == "gruppo":
        fonte = "📄 Fonti:\n" + "\n".join(
            f"[{i}] {citazione_breve(a)}" + (f" doi.org/{a['doi']}" if a.get("doi") else "")
            for i, a in enumerate(p.get("articoli") or [], 1))
    else:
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
            if p.get("giorno") is not None:
                d = data_slot(sid, p["giorno"])
                p["quando"] = f"{GIORNI[p['giorno']].capitalize()} {d.day}"
            p["citazione"] = citazione(p["articolo"])
            for a in p.get("articoli") or []:
                a["breve"] = citazione_breve(a)
            p["da_copiare"] = testo_da_copiare(p)
        return pagina(request, "divulgazione.html", attivo="divulgazione", sid=sid, settimana=sett, post=post,
                      etichetta=etichetta_settimana(sid), corrente=sid == settimana_di(), settimane=elenco,
                      pref=preferenze(), colori=COLORI, lavoro_in_corso=in_corso.get(sid), gruppi=gruppi_disponibili(),
                      giorni=GIORNI, tipi=TIPI_SLOT,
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

    @r.post("/api/divulgazione/gruppo")
    async def gruppo_nuovo(request: Request):
        d = await request.json()
        sid = str(d.get("settimana") or settimana_di())
        g = spec_argomento(f"{d.get('tipo') or ''}|{d.get('valore') or ''}")
        if not _valido(sid) or not g:
            return errore(NonSiPuo("Scegli prima un argomento."))
        return {"lavoro": lavoro(aggiungi_gruppo, sid, g, sostituisci=str(d.get("sostituisci") or "") or None,
                                 ia_info=info_attivita("Post Instagram di sintesi su un argomento"))}

    @r.get("/api/divulgazione/articoli")
    def cerca_in_libreria(q: str = ""):
        righe = lib.cerca_articoli(testo=q) if q.strip() else lib.cerca_articoli()
        return {"articoli": [{"uid": a["uid"], "titolo": a.get("title") or "Senza titolo", "anno": a.get("year"),
                              "rivista": a.get("journal") or "", "autori": citazione_breve({"autori": lib.nomi_autori(a["authors"])}),
                              "pdf": not a.get("da_procurare"), "riassunto": bool(a.get("ha_riassunto")),
                              "leggibile": bool(a.get("abstract")) or not a.get("da_procurare")}
                             for a in righe[:40]]}

    @r.post("/api/divulgazione/scelti")
    async def scelti_nuovo(request: Request):
        d = await request.json()
        sid = str(d.get("settimana") or settimana_di())
        uids = [str(u) for u in d.get("uids") or [] if u][:MAX_DEL_GRUPPO]
        if not _valido(sid) or not uids:
            return errore(NonSiPuo("Scegli almeno un articolo."))
        etichetta = "Post Instagram su un articolo scelto" if len(uids) == 1 else f"Post Instagram di sintesi su {len(uids)} articoli scelti"
        return {"lavoro": lavoro(aggiungi_scelti, sid, uids, sostituisci=str(d.get("sostituisci") or "") or None,
                                 ia_info=info_attivita(etichetta))}

    @r.post("/api/divulgazione/preferenze")
    async def preferenze_salva(request: Request):
        try:
            return salva_preferenze(await request.json())
        except NonSiPuo as e:
            return errore(e)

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
