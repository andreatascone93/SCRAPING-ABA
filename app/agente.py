"""Nuova ricerca con l'agente: da un testo libero a una panoramica della letteratura.

1. analizza(): Claude legge cosa scrivi (una domanda, un caso, un paragrafo) e lo traduce in
   più ricerche in inglese, ognuna con uno scopo (fondamenti, review, clinica, confronti…).
2. cerca(): lancia quelle ricerche con il sistema di sempre (ricerca.py: PubMed, OpenAlex,
   ERIC, Crossref), unisce i doppioni e aggiunge le citazioni (OpenAlex).
3. classifica(): Claude legge titoli e abstract e mette ogni articolo in una o più liste.
4. panoramica(): Claude scrive la panoramica dell'argomento, con i rimandi [n] agli articoli.

Le ricerche fatte restano in dati/ricerche/<id>.json, per riaprirle senza rifarle.
"""

from __future__ import annotations

import json
import re
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import date, datetime
from pathlib import Path

import attivita
import libreria as lib
import motori
import ricerca
from importa import normalizza

# Le liste in cui Claude divide i risultati (id → nome e spiegazione mostrati nell'app)
LISTE = {
    "fondamenti": ("Fondamenti teorici", "Le basi concettuali e sperimentali da cui nasce l'argomento"),
    "concettuali": ("Concettualizzazioni", "Articoli teorici, modelli e modi diversi di definire e spiegare il fenomeno"),
    "review": ("Review e meta-analisi", "Rassegne, scoping review, revisioni sistematiche e meta-analisi"),
    "clinica": ("Implementazioni cliniche", "Come si applica in pratica: procedure, setting, popolazioni"),
    "confronti": ("Confronti tra interventi", "Studi che mettono a confronto procedure o forme di intervento"),
}
LISTE_CALCOLATE = {
    "citati": ("Più citati", "I più citati in letteratura secondo OpenAlex"),
    "nuovi": ("Nuovi contributi", "Gli articoli pertinenti degli ultimi 3 anni"),
}
SCOPI = {"generale", *LISTE}
MAX_RICERCHE = 7
MAX_DA_LEGGERE = 160        # risultati letti da Claude (i più pertinenti)
GRUPPO = 30                 # articoli per ogni chiamata di classificazione


def cartella() -> Path:
    return lib.DB_PATH.parent / "ricerche"


def _json(risposta: str) -> dict:
    m = re.search(r"\{.*\}", risposta or "", re.DOTALL)
    if not m:
        return {}
    try:
        return json.loads(m.group(0))
    except ValueError:
        return {}


def _motore():
    m = motori.qualcuno_collegato()
    if not m:
        raise motori.ErroreMotore("non_collegato", "Claude non è collegato: collegalo dalle Impostazioni "
                                                   "oppure usa la ricerca classica a parole chiave.")
    return m


# --------------------------------------------------------------------------- #
# 1. Analisi della richiesta
# --------------------------------------------------------------------------- #

def _pulisci_query(q: str) -> str:
    q = re.sub(r"[\"“”()\[\]]", " ", str(q or ""))
    q = re.sub(r"\b(AND|OR|NOT)\b", " ", q)
    return re.sub(r"\s+", " ", q).strip()[:120]


def analizza(testo: str) -> dict:
    """Testo libero → {tema, comprensione, aspetti, ricerche: [{q, scopo}], parole}."""
    testo = (testo or "").strip()
    if not testo:
        raise ValueError("Scrivi prima cosa cerchi.")
    prompt = (
        "<documento>\n" + testo[:4000] + "\n</documento>\n\n"
        "FORMATO_JSON_ANALISI. Sei un analista del comportamento (BCBA) esperto di ricerca bibliografica. "
        "Qui sopra un collega italiano descrive cosa vuole approfondire: può essere una domanda, un caso clinico o "
        "un paragrafo. Capisci di quale segmento della letteratura ha bisogno: vuole una panoramica che vada dalle "
        "fondamenta teoriche alle diverse concettualizzazioni, alle implementazioni cliniche e ai confronti tra "
        "forme di intervento. Prepara le ricerche per PubMed, OpenAlex, ERIC e Crossref.\n"
        "Rispondi SOLO con un oggetto JSON valido, senza testo prima o dopo, con:\n"
        "- \"tema\": nome breve del tema in italiano (massimo 5 parole);\n"
        "- \"comprensione\": 1-3 frasi in italiano che dicono cosa hai capito che cerca;\n"
        "- \"aspetti\": 3-6 aspetti da coprire, frasi brevi in italiano;\n"
        f"- \"ricerche\": da 4 a {MAX_RICERCHE} ricerche, ognuna {{\"q\": \"...\", \"scopo\": \"...\"}}. "
        "\"q\" è in inglese, 2-4 parole, senza operatori booleani né virgolette: ogni parola deve comparire nel "
        "titolo o nell'abstract degli articoli giusti, quindi usa i termini tecnici reali della letteratura ABA "
        "(es. \"vocal stereotypy\", \"response interruption redirection\"). Includi sinonimi e sigle come ricerche "
        "separate. \"scopo\" è uno tra: generale, fondamenti, concettuali, review, clinica, confronti. "
        "Per le review usa q come \"<tema> review\";\n"
        "- \"parole\": 3-8 espressioni chiave in inglese (1-3 parole) per riconoscere in futuro gli articoli nuovi "
        "su questo tema dal titolo o dall'abstract."
    )
    risposta = _motore().chiedi(prompt, timeout=240, etichetta="analisi della ricerca")
    d = _json(risposta)
    ricerche, viste = [], set()
    for r in d.get("ricerche") or []:
        if not isinstance(r, dict):
            continue
        q = _pulisci_query(r.get("q"))
        if q and normalizza(q) not in viste:
            viste.add(normalizza(q))
            ricerche.append({"q": q, "scopo": r.get("scopo") if r.get("scopo") in SCOPI else "generale"})
    if not ricerche:
        raise motori.ErroreMotore("altro", "Claude non è riuscito a ricavare delle parole chiave: prova a scrivere "
                                           "la richiesta in un altro modo.", (risposta or "")[:1000])
    parole = [p for p in (_pulisci_query(x) for x in d.get("parole") or []) if p][:8]
    return {
        "tema": str(d.get("tema") or ricerche[0]["q"]).strip()[:60],
        "comprensione": str(d.get("comprensione") or "").strip(),
        "aspetti": [str(x).strip() for x in d.get("aspetti") or [] if str(x).strip()][:6],
        "ricerche": ricerche[:MAX_RICERCHE],
        "parole": parole or [r["q"] for r in ricerche[:5]],
    }


# --------------------------------------------------------------------------- #
# 2. Ricerca con il sistema di sempre
# --------------------------------------------------------------------------- #

def cerca_tutto(ricerche: list[dict], anni: tuple[int, int], n: int, fonti: list[str], solo_aba: bool,
                avanzamento=None) -> tuple[list[ricerca.Risultato], dict[str, list[str]], dict[str, str]]:
    """Lancia ogni ricerca e unisce i risultati. Ritorna (risultati, ricerche che li hanno trovati, errori)."""
    avanza = avanzamento or (lambda f, m: None)
    per_chiave: dict[str, ricerca.Risultato] = {}
    trovato_da: dict[str, list[str]] = {}
    errori: dict[str, str] = {}
    for i, r in enumerate(ricerche):
        base = 0.1 + 0.45 * i / max(len(ricerche), 1)
        passo = 0.45 / max(len(ricerche), 1)

        def av(f, m, base=base, passo=passo, q=r["q"]):
            avanza(base + passo * f, f"Ricerca {i + 1} di {len(ricerche)} · “{q}” · {m}")
        try:
            risultati, err = ricerca.cerca(r["q"], anni, n, fonti, solo_aba, avanzamento=av, copie_pmc=False)
        except Exception as e:  # una ricerca che fallisce non blocca le altre
            errori[r["q"]] = f"{type(e).__name__}: {e}"[:300]
            continue
        for k, v in err.items():
            if not k.startswith("_"):
                errori[k] = v
        for x in risultati:
            chiave = x.chiave()
            doppio = per_chiave.get(chiave) or (per_chiave.get(x.doi.lower()) if x.doi else None) \
                or per_chiave.get("t:" + normalizza(x.title))
            if doppio:
                ricerca._unisci(doppio, x)
                chiave = doppio.chiave()
            else:
                per_chiave[chiave] = x
                if x.doi:
                    per_chiave.setdefault("t:" + normalizza(x.title), x)
            trovato_da.setdefault(chiave, [])
            if r["q"] not in trovato_da[chiave]:
                trovato_da[chiave].append(r["q"])
    unici = list({id(v): v for v in per_chiave.values()}.values())
    avanza(0.56, "Cerco copie gratuite su PubMed Central…")
    try:
        ricerca.arricchisci_europepmc(unici)
    except Exception as e:
        errori["PubMed Central"] = f"{type(e).__name__}: {e}"[:300]
    avanza(0.58, "Conto le citazioni (OpenAlex)…")
    senza = [x.doi for x in unici if x.doi and x.citazioni is None]
    if senza:
        try:
            cit = ricerca.citazioni_per_doi(senza)
            for x in unici:
                if x.doi and x.citazioni is None and x.doi.lower() in cit:
                    x.citazioni = cit[x.doi.lower()]
        except Exception as e:
            errori["Citazioni"] = f"{type(e).__name__}: {e}"[:300]
    return unici, {x.chiave(): trovato_da.get(x.chiave(), []) for x in unici}, errori


# --------------------------------------------------------------------------- #
# 3. Classificazione nelle liste
# --------------------------------------------------------------------------- #

def _classifica_gruppo(motore, analisi: dict, gruppo: list[tuple[int, ricerca.Risultato]]) -> dict:
    voci = []
    for n, r in gruppo:
        tipi = f"\nTipo dichiarato: {', '.join(r.tipi)}" if r.tipi else ""
        voci.append(f"N: {n}\nTitolo: {r.title}\nAnno: {r.year or ''} · Rivista: {r.journal or ''}{tipi}\n"
                    f"Abstract: {(r.abstract or 'non disponibile')[:700]}")
    prompt = (
        "<documento>\n" + "\n\n".join(voci) + "\n</documento>\n\n"
        f"FORMATO_JSON_CLASSIFICA. Tema della ricerca: «{analisi['tema']}». {analisi.get('comprensione') or ''}\n"
        "Sei un analista del comportamento (BCBA). Per ogni articolo qui sopra decidi, basandoti solo su titolo e "
        "abstract:\n"
        "- \"p\": pertinenza al tema, 0 = fuori tema, 1 = marginale, 2 = pertinente, 3 = centrale;\n"
        "- \"liste\": zero o più tra fondamenti (basi teoriche o sperimentali da cui nasce il tema, spesso studi di "
        "base o articoli storici), concettuali (articoli teorici e concettuali, modelli, definizioni, dibattiti), "
        "review (rassegne, revisioni sistematiche, scoping, meta-analisi), clinica (applicazione in pratica clinica "
        "o educativa: procedure, setting, popolazioni), confronti (confrontano due o più procedure o forme di "
        "intervento);\n"
        "- \"nota\": una frase in italiano, massimo 25 parole, che dice cosa porta questo articolo al tema.\n"
        "Rispondi SOLO con un oggetto JSON valido, senza testo prima o dopo, nella forma "
        "{\"articoli\": {\"<N>\": {\"p\": 2, \"liste\": [\"clinica\"], \"nota\": \"...\"}}}."
    )
    risposta = motore.chiedi(prompt, timeout=300, etichetta=f"classifica {len(gruppo)} risultati")
    return _json(risposta).get("articoli") or {}


def filtra_pertinenti(tema: str, descrizione: str, articoli: list[dict], minimo: int = 2) -> list[dict]:
    """Per i temi monitorati: tiene solo gli articoli che Claude giudica davvero sul tema.
    Senza Claude collegato (o se la risposta non arriva) li tiene tutti."""
    m = motori.qualcuno_collegato()
    if not m or not articoli:
        return articoli
    ris = [ricerca.Risultato(title=a.get("title") or "", abstract=a.get("abstract") or "", year=a.get("year"),
                             journal=a.get("journal") or "") for a in articoli]
    analisi = {"tema": tema, "comprensione": descrizione}
    tenuti = []
    for i in range(0, len(ris), GRUPPO):
        gruppo = list(enumerate(ris))[i:i + GRUPPO]
        try:
            risposta = _classifica_gruppo(m, analisi, gruppo)
        except motori.ErroreMotore:
            tenuti += articoli[i:i + GRUPPO]
            continue
        for n, _ in gruppo:
            v = risposta.get(str(n)) or {}
            try:
                p = int(v.get("p", minimo))
            except (TypeError, ValueError):
                p = minimo
            if p >= minimo:
                tenuti.append({**articoli[n], "sintesi_it": articoli[n].get("sintesi_it") or str(v.get("nota") or "")[:240]})
    return tenuti


def classifica(analisi: dict, risultati: list[ricerca.Risultato], avanzamento=None) -> dict[int, dict]:
    """Indice del risultato → {p, liste, nota}. I gruppi vanno a Claude tre alla volta."""
    motore = _motore()
    avanza = avanzamento or (lambda f, m: None)
    gruppi = [list(enumerate(risultati))[i:i + GRUPPO] for i in range(0, len(risultati), GRUPPO)]
    out: dict[int, dict] = {}
    fatti = 0
    with ThreadPoolExecutor(max_workers=3) as ex:
        for g, risposta in zip(gruppi, ex.map(lambda g: _classifica_gruppo(motore, analisi, g), gruppi)):
            fatti += 1
            avanza(0.62 + 0.23 * fatti / len(gruppi), f"Claude ha letto {min(fatti * GRUPPO, len(risultati))} "
                                                       f"articoli su {len(risultati)}…")
            for n, _ in g:
                v = risposta.get(str(n)) or {}
                try:
                    p = max(0, min(3, int(v.get("p", 1))))
                except (TypeError, ValueError):
                    p = 1
                liste = [x for x in v.get("liste") or [] if x in LISTE]
                out[n] = {"p": p, "liste": liste, "nota": str(v.get("nota") or "").strip()[:240]}
    return out


# --------------------------------------------------------------------------- #
# 4. Panoramica
# --------------------------------------------------------------------------- #

def panoramica(analisi: dict, voci: list[dict]) -> str:
    """Panoramica in Markdown. `voci` sono i risultati già classificati (con "n" = numero mostrato nell'app)."""
    scelti = sorted([v for v in voci if v["p"] >= 2], key=lambda v: (-v["p"], -(v.get("citazioni") or 0)))[:70]
    if not scelti:
        return ""
    righe = []
    for v in scelti:
        righe.append(f"[{v['n']}] {v['title']} ({v.get('year') or 's.d.'}; {v.get('journal') or ''}). "
                     f"Liste: {', '.join(v['liste']) or '-'}. Citazioni: {v.get('citazioni') if v.get('citazioni') is not None else '?'}. "
                     f"{v.get('nota') or ''} Abstract: {(v.get('abstract') or '')[:450]}")
    prompt = (
        "<documento>\n" + "\n".join(righe) + "\n</documento>\n\n"
        f"FORMATO_PANORAMICA. Tema: «{analisi['tema']}». {analisi.get('comprensione') or ''}\n"
        "Sei un analista del comportamento (BCBA). Basandoti SOLO sugli articoli qui sopra (titoli e abstract), "
        "scrivi in italiano una panoramica di questo segmento di letteratura per un collega clinico. Usa questi "
        "titoli Markdown di secondo livello (##), saltando quelli per cui non hai materiale: Fondamenti teorici; "
        "Concettualizzazioni; Implementazioni cliniche; Confronti tra interventi; Cosa c'è di nuovo; "
        "Da dove cominciare a leggere. Ogni sezione 2-5 frasi. Quando citi un articolo usa il suo numero tra "
        "parentesi quadre, es. [3] o [3, 12]. Mantieni i termini tecnici ABA. Non inventare nulla che non sia nei "
        "titoli e negli abstract; se una parte della letteratura sembra mancare, dillo."
    )
    return _motore().chiedi(prompt, timeout=600, etichetta=f"panoramica · {analisi['tema'][:50]}").strip()


# --------------------------------------------------------------------------- #
# Tutto insieme
# --------------------------------------------------------------------------- #

def esegui(testo: str = "", analisi: dict | None = None, anni: tuple[int, int] | None = None, n: int = 25,
           fonti: list[str] | None = None, solo_aba: bool = False, avanzamento=None) -> tuple[dict, list]:
    """Ritorna (ricerca salvata, risultati come Risultato nello stesso ordine di ricerca["risultati"])."""
    avanza = avanzamento or (lambda f, m: None)
    anni = anni or (1960, date.today().year)
    voce = attivita.inizia("ricerca", f"Nuova ricerca · {(testo or (analisi or {}).get('tema') or '')[:70]}",
                           motore="Claude")
    try:
        if not analisi:
            avanza(0.03, "Claude legge la tua richiesta e prepara le parole chiave…")
            analisi = analizza(testo)
        analisi["ricerche"] = [{"q": _pulisci_query(r["q"]), "scopo": r.get("scopo") or "generale"}
                               for r in analisi["ricerche"] if _pulisci_query(r.get("q"))][:MAX_RICERCHE + 3]
        risultati, trovato_da, errori = cerca_tutto(analisi["ricerche"], anni, n, fonti or ricerca.FONTI,
                                                    solo_aba, avanza)
        # i più pertinenti per primi: trovati da più ricerche, poi i più citati
        risultati.sort(key=lambda r: (-len(trovato_da.get(r.chiave(), [])), -(r.citazioni or 0)))
        da_leggere = risultati[:MAX_DA_LEGGERE]
        esclusi = len(risultati) - len(da_leggere)
        cl = classifica(analisi, da_leggere, avanza) if da_leggere else {}
        voci = []
        for i, r in enumerate(da_leggere):
            c = cl.get(i, {"p": 1, "liste": [], "nota": ""})
            if "Review" in r.tipi or "Systematic Review" in r.tipi or "Meta-Analysis" in r.tipi:
                c["liste"] = list(dict.fromkeys([*c["liste"], "review"]))
            voci.append((r, c))
        # fuori tema in fondo; poi pertinenza, citazioni
        voci.sort(key=lambda x: (-x[1]["p"], -(x[0].citazioni or 0)))
        risultati_finali = [r for r, _ in voci]
        dati = []
        for n_mostrato, (r, c) in enumerate(voci, start=1):
            dati.append({**asdict(r), "n": n_mostrato, **c, "trovato_da": trovato_da.get(r.chiave(), [])})
        avanza(0.88, "Claude scrive la panoramica dell'argomento…")
        try:
            testo_pan = panoramica(analisi, dati)
        except motori.ErroreMotore as e:
            testo_pan = ""
            errori["Panoramica"] = e.messaggio
        rid = uuid.uuid4().hex[:8]
        salvata = {
            "id": rid, "quando": datetime.now().isoformat(timespec="seconds"), "testo": testo,
            "analisi": analisi, "anni": list(anni), "panoramica": testo_pan, "errori": errori,
            "esclusi": esclusi, "liste": liste_calcolate(dati), "risultati": dati,
        }
        salva(salvata)
        attivita.concludi(voce, "fatto", f"Ricerca pronta: {len(dati)} articoli su «{analisi['tema']}»",
                          link=f"/cerca?r={rid}")
        avanza(1, "Fatto")
        return salvata, risultati_finali
    except motori.ErroreMotore as e:
        attivita.concludi(voce, "errore", e.messaggio, e.dettaglio)
        raise
    except Exception as e:
        attivita.concludi(voce, "errore", f"Ricerca non riuscita: {e}", repr(e))
        raise


def liste_calcolate(dati: list[dict]) -> dict[str, list[int]]:
    """Per ogni lista, i numeri "n" degli articoli che ne fanno parte (solo i pertinenti)."""
    pert = [d for d in dati if d["p"] >= 1]
    out = {k: [d["n"] for d in pert if k in d["liste"]] for k in LISTE}
    con_cit = sorted([d for d in pert if d.get("citazioni")], key=lambda d: -d["citazioni"])
    out["citati"] = [d["n"] for d in con_cit[:20]]
    anno = date.today().year
    nuovi = sorted([d for d in pert if d["p"] >= 2 and (d.get("year") or 0) >= anno - 2],
                   key=lambda d: (-(d.get("year") or 0), -d["p"]))
    out["nuovi"] = [d["n"] for d in nuovi]
    return out


# --------------------------------------------------------------------------- #
# Ricerche salvate
# --------------------------------------------------------------------------- #

def salva(r: dict) -> None:
    c = cartella()
    c.mkdir(parents=True, exist_ok=True)
    tmp = c / f"{r['id']}.tmp"
    tmp.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(c / f"{r['id']}.json")


def leggi(rid: str) -> dict | None:
    if not re.fullmatch(r"[0-9a-f]{8}", rid or ""):
        return None
    f = cartella() / f"{rid}.json"
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def recenti(n: int = 8) -> list[dict]:
    out = []
    for f in sorted(cartella().glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:n]:
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            out.append({"id": d["id"], "tema": d["analisi"]["tema"], "quando": d["quando"],
                        "n": len(d["risultati"])})
        except (OSError, ValueError, KeyError):
            continue
    return out


CAMPI_RISULTATO = set(ricerca.Risultato.__dataclass_fields__)


def risultati_da_salvata(r: dict) -> list[ricerca.Risultato]:
    return [ricerca.Risultato(**{k: v for k, v in d.items() if k in CAMPI_RISULTATO}) for d in r["risultati"]]
