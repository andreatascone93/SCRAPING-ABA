"""Nuovo contenuto: la redazione di un carosello (o di una serie) a partire dalle scelte di Andrea.

Chiesto il 20/12/2026: niente più piano settimanale automatico. Andrea apre «Nuovo contenuto» e decide la linea di
ogni post: formato (rubrica), tema, cosa vuole dire, articoli da citare, annotazioni, note del taccuino, grafica.
Tutto finisce nelle Bozze; da lì rivede, approva e mette la data nel calendario.

Il motore lavora in due passi, ognuno con Opus:
1. dossier e scaletta (`prepara_scaletta`): legge le fonti intere (testo dei PDF, riassunti, note del taccuino,
   annotazioni) e tiene solo quello che serve al carosello: definizioni, dati, passi della procedura, limiti,
   questioni etiche, esempi dalle note di Andrea, ognuno con la sua fonte. Poi propone la scaletta: una riga per
   slide con il punto da dire e le fonti. Andrea la può correggere nel banco prima di far scrivere.
2. carosello (`scrivi_da_scaletta`): scrive le slide seguendo la scaletta e usando SOLO il dossier, nella voce di
   Andrea (voce.py), con le regole di registro di sempre.

Campi in più di un'idea delle bozze (stato «idea»):
    annotazioni   testo libero: cose da considerare, dubbi, esempi dalla pratica
    usa_note      bool: passare a Claude le note del taccuino degli articoli scelti (e dell'argomento)
    n_slide       quante slide di contenuto (4-8; 0 = decide Claude)
    dossier       [{punto, tipo, fonti: [n]}]           scaletta  [{titolo, punti, fonti: [n], visivo}]
    scaletta_idea l'idea centrale proposta              scaletta_il quando è stata preparata
    fonti_scaletta gli articoli numerati del dossier: [{uid, doi, titolo, autori, anno, rivista}]
"""

from __future__ import annotations

import re
import uuid

import divulgazione as dv
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse
import libreria as lib
import master
from divulgazione import NonSiPuo
from motori import ErroreMotore

MAX_FONTI = 8
BUDGET_TESTO = 90_000          # caratteri di testo delle fonti passati a Claude per il dossier, in tutto
MIN_PER_FONTE = 9_000
MAX_NOTE = 40
TIPI_DOSSIER = ("definizione", "dato", "procedura", "risultato", "limite", "etica", "esempio", "nota")


def _pulisci(x, n: int) -> str:
    return dv._pulisci(x, n)


def _uids(x) -> list[str]:
    return [u for u in dict.fromkeys(str(v) for v in (x or []) if v) if lib.articolo(u)][:MAX_FONTI]


def _grafica(d: dict, rubrica: str) -> dict:
    g = d.get("grafica") if isinstance(d.get("grafica"), dict) else d
    layout = g.get("layout") if g.get("layout") in dv.LAYOUT else dv.LAYOUT_VECCHI.get(g.get("layout")) or dv.RUBRICHE[rubrica]["layout"]
    out = {"layout": dv.LAYOUT_VECCHI.get(layout, layout)}
    if g.get("colore") in dv.COLORI:
        out["colore"] = g["colore"]
    if "chiusura_scura" in g:
        out["chiusura_scura"] = bool(g["chiusura_scura"])
    return out


def _percorso(d: dict) -> dict:
    """Obiettivo e struttura scelti per il post (strutture.py), se validi."""
    import strutture
    chiave, st = strutture.trova(d.get("struttura"))
    if not st:
        ob = strutture.OBIETTIVI.get(str(d.get("obiettivo") or ""))
        return {"obiettivo": ob["nome"]} if ob else {}
    return {"obiettivo": strutture.obiettivo_di(chiave), "struttura": st["nome"]}


def _segue(x) -> list[str]:
    """Gli argomenti (tag della libreria) che uno spunto segue: quando arrivano articoli nuovi, li propone."""
    voci = x if isinstance(x, list) else re.split(r"[,;\n]+", str(x or ""))
    return list(dict.fromkeys(v for v in (_pulisci(v, 60) for v in voci) if v))[:6]


def _idea(d: dict, rubrica: str, argomento: str, colore: str) -> dict:
    try:
        n_slide = max(0, min(dv.MAX_SLIDE, int(d.get("n_slide") or 0)))
    except (TypeError, ValueError):
        n_slide = 0
    p = {"id": uuid.uuid4().hex[:8], "stato": "idea", "tipo": "slot", "rubrica": rubrica, "argomento": argomento,
         "appunto": _pulisci(d.get("appunto"), 1200), "indicazioni": _pulisci(d.get("indicazioni"), 1200),
         "annotazioni": str(d.get("annotazioni") or "").strip()[:4000], "usa_note": d.get("usa_note", True) is not False,
         "n_slide": n_slide, "uids": _uids(d.get("uids")), "colore": colore, "creato": dv._ora(),
         "articolo": {"fonte": "", "titolo": "", "autori": []},
         "gancio": "", "sottotitolo": "", "slide": [], "in_pratica": "", "didascalia": "", "hashtag": []}
    p.update(_grafica(d, rubrica))
    p.update(_percorso(d))
    if _segue(d.get("segue")):
        p["segue"] = _segue(d["segue"])
    p.setdefault("colore", colore)
    return p


def _colore_libero(b: dict, k: int = 0) -> str:
    presi = [x.get("colore") for x in b["post"][:5]]
    liberi = [c for c in dv.COLORI if c not in presi] or dv.COLORI
    return liberi[k % len(liberi)]


def nuovo_post(d: dict) -> dict:
    """Un contenuto nuovo nelle bozze (stato «idea»). Se `serie` è una serie esistente, diventa il suo prossimo
    episodio (il tema si aggiunge in fondo agli episodi della serie)."""
    rub = d.get("rubrica") if d.get("rubrica") in dv.RUBRICHE else "singolo"
    argomento = _pulisci(d.get("argomento"), 160)
    if not (argomento or _pulisci(d.get("appunto"), 10) or _uids(d.get("uids"))):
        raise NonSiPuo("Scrivi almeno il tema, cosa vuoi dire o scegli un articolo.")
    import bozze
    se = dv.serie_di(str(d.get("serie") or "")) if d.get("serie") else None
    with dv._blocco:
        b = bozze.bozze()
        p = _idea(d, se["rubrica"] if se and rub not in dv.FORMATI_SERIE else rub, argomento, d.get("colore") or _colore_libero(b))
        import gioco
        if isinstance(d.get("gioco"), dict) or gioco.e_gioco(p):      # il carosello-gioco: scene, risposte, soluzione
            gioco.prepara_idea(p, d)
        if se:
            usati = dv.episodi_usati().get(se["id"], {})
            k = next((i for i, e in enumerate(se["episodi"]) if i not in usati and e.lower() == argomento.lower()), None)
            if k is None:
                k = len(se["episodi"])
                se["episodi"].append(argomento or f"Episodio {k + 1}")
                dv.salva_serie(se)
            p.update({"serie": se["id"], "episodio": k})
        b["post"].insert(0, p)
        dv._scrivi(b)
    return {"post": p["id"]}


def nuova_serie(d: dict, avanzamento=None) -> dict:
    """Una serie di contenuti: la serie (nome, formato, episodi) e un'idea nelle bozze per ogni episodio, con le
    stesse specifiche, fonti e grafica. Senza episodi scritti da Andrea, li propone Claude."""
    import bozze
    nome = _pulisci(d.get("nome"), 60)
    if not nome:
        raise NonSiPuo("Dai un nome alla serie.")
    rub = d.get("rubrica") if d.get("rubrica") in dv.FORMATI_SERIE else "glossario"
    episodi = d.get("episodi")
    if isinstance(episodi, str):
        episodi = episodi.splitlines()
    episodi = [_pulisci(re.sub(r"^\s*(\d+[.)]|[-•*])\s*", "", str(e)), 120) for e in episodi or []]
    episodi = [e for e in episodi if e]
    descrizione = _pulisci(d.get("descrizione") or d.get("appunto"), 400)
    if not episodi:
        prop = dv.proponi_episodi({"nome": nome, "rubrica": rub, "descrizione": descrizione,
                                   "quanti": d.get("quanti") or 8}, avanzamento)
        episodi, descrizione = prop["episodi"], descrizione or prop["descrizione"]
    se = dv.salva_serie({"nome": nome, "rubrica": rub, "descrizione": descrizione, "episodi": episodi})
    ids = []
    with dv._blocco:
        b = bozze.bozze()
        colore = d.get("colore") if d.get("colore") in dv.COLORI else _colore_libero(b)
        nuovi = []
        for k, tema in enumerate(se["episodi"]):
            p = _idea({**d, "colore": colore}, rub, tema, colore)
            p.update({"serie": se["id"], "episodio": k})
            nuovi.append(p)
            ids.append(p["id"])
        b["post"] = nuovi + b["post"]
        dv._scrivi(b)
    if avanzamento:
        avanzamento(1, "Fatto")
    return {"serie": se["id"], "post": ids}


# --------------------------------------------------------------------------- #
# Il materiale: testi delle fonti, note del taccuino, annotazioni
# --------------------------------------------------------------------------- #

def _note(p: dict, fonti: list[dict]) -> str:
    if not p.get("usa_note"):
        return ""
    try:
        import taccuino
    except ImportError:
        return ""
    righe, viste = [], set()
    for i, a in enumerate(fonti, 1):
        if not a.get("uid"):
            continue
        for n in taccuino.note_articolo(a["uid"]):
            if n["id"] in viste:
                continue
            viste.add(n["id"])
            cit = (n.get("citazione") or {}).get("testo") or ""
            pag = f", p. {n['pagina'] + 1}" if isinstance(n.get("pagina"), int) else ""
            righe.append(f"- [{i}{pag}] {('(' + n['tipo_nome'] + ') ') if n.get('tipo_nome') else ''}{_pulisci(n.get('testo'), 700)}"
                         + (f" — passaggio citato: «{_pulisci(cit, 400)}»" if cit else ""))
    if p.get("argomento"):
        for n in taccuino.note_argomento(p["argomento"])[:MAX_NOTE]:
            if n["id"] in viste:
                continue
            viste.add(n["id"])
            righe.append(f"- [{n.get('titolo') or 'taccuino'}] {_pulisci(n.get('testo'), 700)}")
    if not righe:
        return ""
    return ("\nNOTE DI ANDREA DAL TACCUINO (il suo punto di vista: usale, soprattutto i dubbi e gli esempi dalla "
            "pratica, che vanno generalizzati e mai riferiti a persone riconoscibili)\n" + "\n".join(righe[:MAX_NOTE]) + "\n")


def fonti_di(p: dict) -> list[dict]:
    """Gli articoli del dossier: quelli scelti da Andrea; senza, quelli della libreria che parlano del tema."""
    if p.get("uids"):
        return [dv._articolo_da_libreria(lib.articolo(u), "scelto") for u in p["uids"] if lib.articolo(u)]
    if p.get("argomento"):
        parole = [w for w in re.findall(r"\w{4,}", p["argomento"])][:6]
        return dv.cerca_in_libreria_per_parole(parole, massimo=5) if parole else []
    return []


def _testo_fonti(fonti: list[dict]) -> str:
    if not fonti:
        return ""
    per = max(MIN_PER_FONTE, BUDGET_TESTO // len(fonti))
    blocchi = []
    for i, a in enumerate(fonti, 1):
        try:
            testo, da = dv._materiale(a) if a.get("uid") else (dv._scheda_breve(a), "abstract")
        except NonSiPuo:
            testo, da = dv._scheda_breve(a), "abstract"
        blocchi.append(f"FONTE [{i}] {dv.citazione(a)} (letto: {da})\n<documento>\n{testo[:per]}\n</documento>")
    return "\n\n".join(blocchi) + "\n\n"


def _richiesta(p: dict) -> str:
    """Le scelte di Andrea per questo contenuto, in un blocco con la precedenza."""
    r = dv.RUBRICHE.get(p.get("rubrica")) or dv.RUBRICHE["singolo"]
    se = dv.serie_di(p["serie"]) if p.get("serie") else None
    righe = [f"Formato: «{r['nome']}» — {r['descrizione']}"]
    if p.get("argomento"):
        righe.append(f"Tema: {p['argomento']}")
    if se:
        ep = p.get("episodio")
        righe.append(f"Serie: «{se['nome']}»" + (f", episodio {ep + 1} di {len(se['episodi'])}" if isinstance(ep, int) else "")
                     + (f". La serie: {se['descrizione']}" if se.get("descrizione") else "")
                     + (". Episodi della serie, per non sovrapporsi: " + "; ".join(se["episodi"]) if se["episodi"] else ""))
    if p.get("appunto"):
        righe.append(f"Cosa vuole dire Andrea: {p['appunto']}")
    if p.get("indicazioni"):
        righe.append(f"Specifiche: {p['indicazioni']}")
    if p.get("annotazioni"):
        righe.append(f"Annotazioni da considerare: {p['annotazioni']}")
    if p.get("n_slide"):
        righe.append(f"Slide di contenuto: {p['n_slide']}")
    return "\nLE SCELTE DI ANDREA PER QUESTO CONTENUTO (hanno la precedenza su tutto il resto)\n" + "\n".join(righe) + "\n"


def _numeri(x, n: int) -> list[int]:
    out = []
    for v in x if isinstance(x, list) else re.findall(r"\d+", str(x or "")):
        try:
            i = int(v)
        except (TypeError, ValueError):
            continue
        if 1 <= i <= n and i not in out:
            out.append(i)
    return out


def prepara_scaletta(pid: str, avanzamento=None, poi_scrivi: bool = False) -> dict:
    """Passo 1: dossier e scaletta di un'idea delle bozze."""
    import bozze
    import strutture
    b = bozze.bozze()
    p = dv._trova(b, pid)
    if p.get("stato") != "idea":
        raise NonSiPuo("Questo post è già scritto: per cambiarlo usa «Chiedi a Claude».")
    import gioco
    if gioco.e_gioco(p):                 # il gioco non passa dalla scaletta: Claude scrive scene e soluzioni
        return gioco.scrivi(pid, avanzamento)
    fonti = fonti_di(p)
    motore = dv._motore()
    if avanzamento:
        avanzamento(0.1, f"{motore.nome} (Opus) legge {len(fonti)} {'fonte' if len(fonti) == 1 else 'fonti'} e prepara il dossier…")
    r = dv.RUBRICHE.get(p.get("rubrica")) or dv.RUBRICHE["singolo"]
    n_slide = p.get("n_slide") or 0
    prompt = (
        _testo_fonti(fonti)
        + "FORMATO_JSON_DIVULGA_SCALETTA. Andrea, analista del comportamento in formazione, prepara un carosello "
        f"Instagram divulgativo (pubblico: {dv.preferenze()['pubblico']}). Prima di scrivere serve il lavoro di "
        "redazione, ed è il tuo compito adesso.\n"
        + _richiesta(p)
        + "\nCOMPITO DEL FORMATO\n" + r["compito"].replace("{tema}", p.get("argomento") or "il tema") + "\n"
        + (("\n" + strutture.descrizione(p) + "\n") if strutture.descrizione(p) else "")
        + _note(p, fonti)
        + master.blocco_prompt(" ".join([p.get("argomento") or "", p.get("appunto") or "", *(a["titolo"] for a in fonti)]))
        + "\nCOME LAVORARE\n"
        "1. Dossier: rileggi le fonti e tieni SOLO ciò che serve a questo carosello, secondo le scelte di Andrea. "
        "Per ogni punto: una frase precisa (definizione con le parole tecniche giuste, dato con i numeri esatti, passo "
        "della procedura, risultato, limite, questione etica, esempio), il tipo e i numeri delle fonti da cui viene. "
        "Scarta il resto: dettagli di metodo che non servono, digressioni, ciò che ripete. Dalle note di Andrea "
        "prendi soprattutto dubbi ed esempi. Niente di inventato: se una cosa non è nelle fonti, non entra.\n"
        "2. Idea centrale: la frase che deve restare a chi arriva in fondo.\n"
        f"3. Scaletta: {'esattamente ' + str(n_slide) if n_slide else 'le slide che chiede il percorso scelto da Andrea' if p.get('struttura') else 'da 4 a 7'} slide di contenuto, in ordine di "
        "ragionamento. Per ognuna il titolo informativo (una frase che dice il punto), cosa dire in una o due "
        "frasi, le fonti e, se aiuta, un disegno dal catalogo. Una slide verso la fine è critica o etica.\n"
        "4. Da verificare: ciò che nelle fonti è ambiguo o manca e Andrea dovrebbe controllare.\n"
        "\nFORMATO\nRispondi SOLO con un oggetto JSON valido: {\"idea\": \"...\", \"gancio\": \"una proposta di "
        "copertina, al massimo 10 parole\", \"dossier\": [{\"punto\": \"...\", \"tipo\": \"" + "|".join(TIPI_DOSSIER)
        + "\", \"fonti\": [numeri]}], \"scaletta\": [{\"titolo\": \"...\", \"punti\": \"...\", \"fonti\": [numeri], "
        "\"visivo\": \"una chiave del catalogo o vuoto\"}], \"da_verificare\": [\"...\"]}. Catalogo dei disegni: "
        + ", ".join(dv.visivi_attivi()) + ".")
    dati = dv._chiedi(motore, prompt, 1500, f"divulgazione · dossier e scaletta · {(p.get('argomento') or p.get('appunto') or '')[:40]}")
    n = len(fonti)
    dossier = [{"punto": _pulisci(x.get("punto"), 600), "tipo": x.get("tipo") if x.get("tipo") in TIPI_DOSSIER else "nota",
                "fonti": _numeri(x.get("fonti"), n)}
               for x in dati.get("dossier") or [] if isinstance(x, dict) and str(x.get("punto") or "").strip()][:40]
    scaletta = [{"titolo": _pulisci(x.get("titolo"), 120), "punti": _pulisci(x.get("punti"), 500),
                 "fonti": _numeri(x.get("fonti"), n),
                 "visivo": x.get("visivo") if x.get("visivo") in dv.visivi_attivi() else ""}
                for x in dati.get("scaletta") or [] if isinstance(x, dict) and str(x.get("titolo") or "").strip()][:dv.MAX_SLIDE]
    if not scaletta:
        raise ErroreMotore("altro", "Claude non ha preparato la scaletta nel formato atteso: riprova.", str(dati)[:400])
    with dv._blocco:
        b = bozze.bozze()
        p = dv._trova(b, pid)
        p.update({"dossier": dossier, "scaletta": scaletta, "scaletta_idea": _pulisci(dati.get("idea"), 300),
                  "scaletta_gancio": _pulisci(dati.get("gancio"), 90),
                  "da_verificare": [_pulisci(x, 300) for x in dati.get("da_verificare") or [] if str(x).strip()][:8],
                  "fonti_scaletta": [{k: a.get(k) for k in ("uid", "doi", "titolo", "autori", "anno", "rivista")} for a in fonti],
                  "scaletta_il": dv._ora()})
        dv._scrivi(b)
    if poi_scrivi:
        return scrivi_da_scaletta(pid, avanzamento, inizio=0.5)
    if avanzamento:
        avanzamento(1, "Scaletta pronta")
    return {"settimana": "bozze", "post": pid}


def salva_scaletta(pid: str, d: dict) -> dict:
    """Le correzioni di Andrea alla scaletta (e al dossier: può togliere dei punti)."""
    import bozze
    with dv._blocco:
        b = bozze.bozze()
        p = dv._trova(b, pid)
        n = len(p.get("fonti_scaletta") or [])
        if isinstance(d.get("scaletta"), list):
            p["scaletta"] = [{"titolo": _pulisci(x.get("titolo"), 120), "punti": _pulisci(x.get("punti"), 500),
                              "fonti": _numeri(x.get("fonti"), n),
                              "visivo": x.get("visivo") if x.get("visivo") in dv.VISIVI else ""}
                             for x in d["scaletta"] if isinstance(x, dict) and str(x.get("titolo") or x.get("punti") or "").strip()][:dv.MAX_SLIDE]
        if isinstance(d.get("dossier"), list):
            p["dossier"] = [x for x in (p.get("dossier") or []) if _pulisci(x.get("punto"), 600) in
                            {_pulisci(y, 600) for y in d["dossier"]}]
        if "scaletta_idea" in d:
            p["scaletta_idea"] = _pulisci(d["scaletta_idea"], 300)
        for k, m in (("appunto", 1200), ("indicazioni", 1200), ("argomento", 160)):
            if k in d:
                p[k] = _pulisci(d[k], m)
        if "annotazioni" in d:
            p["annotazioni"] = str(d["annotazioni"] or "").strip()[:4000]
        if "usa_note" in d:
            p["usa_note"] = bool(d["usa_note"])
        if "n_slide" in d:
            try:
                p["n_slide"] = max(0, min(dv.MAX_SLIDE, int(d["n_slide"] or 0)))
            except (TypeError, ValueError):
                pass
        if isinstance(d.get("uids"), list):
            p["uids"] = _uids(d["uids"])
        if d.get("rubrica") in dv.RUBRICHE:
            p["rubrica"] = d["rubrica"]
        if d.get("layout") in dv.LAYOUT:
            p["layout"] = d["layout"]
        if d.get("colore") in dv.COLORI:
            p["colore"] = d["colore"]
        if "chiusura_scura" in d:
            p["chiusura_scura"] = bool(d["chiusura_scura"])
        if "struttura" in d or "obiettivo" in d:
            p.pop("obiettivo", None)
            p.pop("struttura", None)
            p.update(_percorso(d))
        if "segue" in d:
            p["segue"] = _segue(d["segue"])
        p["modificato"] = dv._ora()
        dv._scrivi(b)
    return {"ok": True}


TIENI_DALL_IDEA = ("id", "colore", "layout", "chiusura_scura", "serie", "episodio", "appunto", "indicazioni", "annotazioni",
                   "usa_note", "n_slide", "uids", "argomento", "dossier", "scaletta", "scaletta_idea", "fonti_scaletta",
                   "da_verificare", "variante_di", "importato", "obiettivo", "struttura", "segue", "visti", "creato")


def scrivo_io(pid: str, struttura: str = "") -> dict:
    """«Scrivo io»: lo spunto diventa una bozza con le schede ancora da scrivere, ognuna con la sua nota. Le
    schede vengono dalla scaletta, se Claude l'ha già preparata, altrimenti dallo scheletro della struttura scelta;
    senza struttura, una scheda vuota. Poi Andrea scrive a mano, o chiede a Claude scheda per scheda."""
    import bozze
    import gioco
    import schede
    import strutture
    if not struttura and gioco.e_gioco(dv._trova(bozze.bozze(), pid)):
        return gioco.scrivo_io(pid)
    with dv._blocco:
        b = bozze.bozze()
        p = dv._trova(b, pid)
        if p.get("stato") != "idea":
            raise NonSiPuo("Questo post ha già le sue schede.")
        if struttura:
            p.update(_percorso({"struttura": struttura}))
        chiave, st = strutture.trova(p.get("struttura"))
        if p.get("scaletta"):
            slide = [{"titolo": x.get("titolo") or "", "testo": "", "nota": x.get("punti") or "", "visivo": x.get("visivo")}
                     for x in p["scaletta"]]
        elif st:
            slide = strutture.scheletro(chiave)
        else:
            slide = [{"titolo": "", "testo": "", "nota": "La prima scheda: cosa deve dire?"}]
        slide = [dv._slide_pulita(x) for x in slide][:dv.MAX_SLIDE]
        schede.assicura_id(slide)
        fonti = p.get("fonti_scaletta") or [dv._articolo_da_libreria(lib.articolo(u), "scelto")
                                            for u in p.get("uids") or [] if lib.articolo(u)]
        testo = {"idea": p.get("scaletta_idea") or _pulisci(p.get("appunto"), 300),
                 "gancio": p.get("scaletta_gancio") or p.get("argomento") or "", "sottotitolo": "", "slide": slide,
                 "in_pratica": "", "didascalia": "", "hashtag": [], "basato_su": "scritto a mano",
                 **({"titolo_chiusura": st["chiusura"]} if st and st["chiusura"] != dv.CHIUSURE[0] else {})}
        rub = p.get("rubrica") if p.get("rubrica") in dv.RUBRICHE else "singolo"
        if len(fonti) == 1:
            post = dv._nuovo_post({**fonti[0], "fonte": "scelto"}, testo, "Scritto da te", p["colore"], rub)
        else:
            nome = p.get("argomento") or "Contenuto nuovo"
            g = {"tipo": "scelti", "valore": [a.get("uid") for a in fonti if a.get("uid")], "nome": nome}
            post = dv._nuovo_post_gruppo(g, nome, testo, fonti, "Scritto da te", p["colore"], rub)
        post.update({k: p[k] for k in TIENI_DALL_IDEA if k in p})
        post["stato"] = "bozza"
        b["post"] = [post if x["id"] == pid else x for x in b["post"]]
        dv._numera(b, post)
        dv._scrivi(b)
    return {"settimana": "bozze", "post": pid}


def scrivi_da_scaletta(pid: str, avanzamento=None, inizio: float = 0.1) -> dict:
    """Passo 2: il carosello dalla scaletta e dal dossier."""
    import bozze
    b = bozze.bozze()
    p = dv._trova(b, pid)
    if p.get("stato") != "idea":
        raise NonSiPuo("Questo post è già scritto.")
    import gioco
    if gioco.e_gioco(p):
        return gioco.scrivi(pid, avanzamento)
    if not p.get("scaletta"):
        return prepara_scaletta(pid, avanzamento, poi_scrivi=True)
    fonti = p.get("fonti_scaletta") or []
    n = len(fonti)
    motore = dv._motore()
    if avanzamento:
        avanzamento(inizio + 0.05, f"{motore.nome} (Opus) scrive il carosello dalla scaletta…")
    dossier = "\n".join(f"- ({x['tipo']}) {x['punto']}" + (f" [{', '.join(map(str, x['fonti']))}]" if x.get("fonti") else "")
                        for x in p.get("dossier") or [])
    scaletta = "\n".join(f"{i}. {x['titolo']}" + (f" — {x['punti']}" if x.get("punti") else "")
                         + (f" [{', '.join(map(str, x['fonti']))}]" if x.get("fonti") else "")
                         + (f" (disegno: {x['visivo']})" if x.get("visivo") else "")
                         for i, x in enumerate(p["scaletta"], 1))
    elenco = "\n".join(f"[{i}] {dv.citazione(a)}" for i, a in enumerate(fonti, 1))
    citare = (("Quando una frase si basa su una fonte, cita il suo numero tra parentesi quadre, per esempio [2] o "
               "[1, 3]: usa solo i numeri dell'elenco. ") if n > 1 else
              "C'è una sola fonte: non mettere numeri tra parentesi quadre. " if n == 1 else
              "Non ci sono fonti dalla libreria: non citare, resta su conoscenze consolidate e sii prudente. ")
    r = dv.RUBRICHE.get(p.get("rubrica")) or dv.RUBRICHE["singolo"]
    prompt = (
        (f"FONTI\n{elenco}\n\n" if fonti else "")
        + f"<documento>\nDOSSIER (l'unico materiale da usare)\n{dossier or '(vuoto)'}\n\nSCALETTA APPROVATA DA ANDREA\n{scaletta}\n"
        + (f"\nIDEA CENTRALE: {p['scaletta_idea']}\n" if p.get("scaletta_idea") else "") + "</documento>\n\n"
        "FORMATO_JSON_DIVULGA_DALLA_SCALETTA. Scrivi in italiano il carosello Instagram di Andrea seguendo la scaletta: "
        "una slide per voce, nello stesso ordine e con lo stesso punto (puoi migliorare la forma dei titoli). Usa solo "
        "il dossier: niente fatti che non ci sono." + _richiesta(p)
        + ("\n" + dv.ESEMPIO if r["esempio"] and not any("esempio" in (x.get("titolo") or "").lower() for x in p["scaletta"]) else "")
        + dv.regole() + dv.STRUTTURA + "\nFONTI\n" + citare + "\n"
        + "\nFORMATO\nRispondi SOLO con un oggetto JSON valido con: \"usati\": i numeri delle fonti citate, in ordine; "
        + dv.formato_uscita(max(6, len(p["scaletta"]))))
    dati = dv._chiedi(motore, prompt, 1500, f"divulgazione · carosello dalla scaletta · {(p.get('argomento') or '')[:40]}")
    if n > 1:
        usati = _numeri(dati.get("usati"), n)
        for sl in dati.get("slide") or []:
            if isinstance(sl, dict):
                for gr in re.findall(r"\[(\d+(?:\s*[,;]\s*\d+)*)\]", str(sl.get("testo") or "")):
                    for i in _numeri(re.findall(r"\d+", gr), n):
                        if i not in usati:
                            usati.append(i)
        usati = usati or list(range(1, n + 1))
        mappa = {k: j for j, k in enumerate(usati, 1)}
        for sl in dati.get("slide") or []:
            if isinstance(sl, dict):
                sl["testo"] = dv._rinumera(str(sl.get("testo") or ""), mappa)
    else:
        usati = [1] if n == 1 else []
        for sl in dati.get("slide") or []:
            if isinstance(sl, dict):
                sl["testo"] = re.sub(r"\s?\[\d+(?:\s*[,;]\s*\d+)*\]", "", str(sl.get("testo") or "")).strip()
    # i disegni della scaletta restano, se Claude non ne ha messi altri
    for sl, voce in zip(dati.get("slide") or [], p["scaletta"]):
        if isinstance(sl, dict) and not sl.get("visivo") and voce.get("visivo"):
            sl["visivo"] = voce["visivo"]
    testo = dv._testo_post(dati, motore)
    rub = p.get("rubrica") if p.get("rubrica") in dv.RUBRICHE else "singolo"
    if n == 1:
        a = {**fonti[0], "fonte": "scelto"}
        post = dv._nuovo_post(a, {**testo, "basato_su": "dossier e scaletta"}, "Scelto da te", p["colore"], rub)
    else:
        arts = [fonti[i - 1] for i in usati]
        nome = p.get("argomento") or testo.get("gancio") or "Articoli scelti"
        g = {"tipo": "scelti", "valore": [a.get("uid") for a in fonti if a.get("uid")], "nome": nome}
        post = dv._nuovo_post_gruppo(g, nome, {**testo, "basato_su": "dossier e scaletta" if arts else "senza fonti"},
                                     arts, "Contenuto creato da te", p["colore"], rub)
    with dv._blocco:
        b = bozze.bozze()
        vecchio = dv._trova(b, pid)
        post.update({k: vecchio[k] for k in TIENI_DALL_IDEA if k in vecchio})
        post["stato"] = "bozza"
        b["post"] = [post if x["id"] == pid else x for x in b["post"]]
        dv._numera(b, post)
        dv._scrivi(b)
    if avanzamento:
        avanzamento(1, "Carosello pronto nelle bozze")
    return {"settimana": "bozze", "post": pid}


# --------------------------------------------------------------------------- #
# Pagine e API: calendario (/divulgazione), nuovo contenuto, impostazioni
# --------------------------------------------------------------------------- #

def _visivi_per_pagina() -> list[dict]:
    attivi = set(dv.visivi_attivi())
    return [{"k": k, "gruppo": g, "nome": n, "descrizione": d, "attivo": k in attivi}
            for k, (g, n, d) in dv.CATALOGO_VISIVI.items()]


def _metricool():
    import metricool
    return metricool


def crea_router(pagina, lavoro, solo_mac):
    from datetime import date


    import bozze
    import strutture
    import voce

    r = APIRouter()

    def errore(e: Exception):
        return JSONResponse({"errore": str(e)}, status_code=400)

    async def corpo(request: Request) -> dict:
        return await request.json() if (await request.body()) else {}

    def info(etichetta: str) -> dict:
        return dv.info_attivita(etichetta)

    def comuni() -> dict:
        pref = dv.preferenze()
        return {"pref": pref, "n_bozze": len(bozze.bozze()["post"]), "rubriche": dv.RUBRICHE, "colori": dv.COLORI,
                "layout_nomi": dv.LAYOUT_NOMI}

    @r.get("/divulgazione", response_class=HTMLResponse)
    def pagina_calendario(request: Request, m: str = "", s: str = ""):
        oggi = date.today()
        anno, mese = oggi.year, oggi.month
        if re.fullmatch(r"\d{4}-\d{2}", m or "") and 1 <= int(m[5:]) <= 12:
            anno, mese = int(m[:4]), int(m[5:])
        elif dv._valido(s):                       # i vecchi collegamenti alla settimana
            lu = dv.lunedi(s)
            anno, mese = lu.year, lu.month
        cal = bozze.calendario_mese(anno, mese)
        pronti = [bozze._per_pagina(p, dv.BOZZE) for p in bozze.bozze()["post"] if p.get("stato") == "approvato"]
        c = comuni()
        return pagina(request, "divulgazione_calendario.html", attivo="divulgazione", scheda="calendario", cal=cal,
                      pronti=pronti, prossimi=bozze.prossimi(), metricool=_metricool().stato(), **c,
                      dati_js={"profilo": c["pref"]["profilo"], "pronti": [bozze._per_js(p) for p in pronti],
                               "metricool": _metricool().stato()["collegato"]})

    @r.get("/divulgazione/nuovo", response_class=HTMLResponse)
    def pagina_nuovo(request: Request, serie: str = ""):
        c = comuni()
        usati = dv.episodi_usati()
        elenco = [{**x, "usati": len(usati.get(x["id"], {})), "formato": dv.RUBRICHE[x["rubrica"]]["nome"]}
                  for x in dv.serie_tutte()]
        return pagina(request, "divulgazione_nuovo.html", attivo="divulgazione", scheda="nuovo", serie=elenco,
                      serie_scelta=serie, formati_serie=dv.FORMATI_SERIE, master=master.stato(), **c,
                      dati_js={"profilo": c["pref"]["profilo"], "percorsi": strutture.per_pagina(), "argomenti": bozze._argomenti(),
                               "gioco": __import__("gioco").per_pagina(),
                               "layout_rubriche": {k: dv.LAYOUT_VECCHI.get(v["layout"], v["layout"]) for k, v in dv.RUBRICHE.items()}})

    @r.get("/divulgazione/impostazioni", response_class=HTMLResponse)
    def pagina_impostazioni(request: Request):
        c = comuni()
        return pagina(request, "divulgazione_impostazioni.html", attivo="divulgazione", scheda="impostazioni",
                      voce=voce.profilo(), correzioni=list(enumerate(voce.correzioni()))[::-1], visivi=_visivi_per_pagina(),
                      master=master.stato(), modelli=dv.MODELLI, metricool=_metricool().stato(), **c,
                      dati_js={"profilo": c["pref"]["profilo"]})

    # ---- calendario
    @r.post("/api/calendario/metti")
    async def api_metti(request: Request):
        d = await corpo(request)
        try:
            return bozze.metti_in_calendario(str(d.get("post") or ""), d.get("data"), str(d.get("ora") or ""))
        except NonSiPuo as e:
            return errore(e)

    @r.post("/api/calendario/sposta")
    async def api_sposta(request: Request):
        d = await corpo(request)
        try:
            esito = bozze.sposta_data(str(d.get("settimana") or ""), str(d.get("post") or ""), d.get("data"),
                                      d.get("ora") if "ora" in d else None)
        except NonSiPuo as e:
            return errore(e)
        import metricool                       # se il post è già su Metricool, lo sposto anche là
        seguito = metricool.segui_data(esito["settimana"], esito["post"])
        return {**esito, "metricool": seguito} if seguito else esito

    @r.post("/api/calendario/togli")
    async def api_togli(request: Request):
        d = await corpo(request)
        try:
            return bozze.togli_dal_calendario(str(d.get("settimana") or ""), str(d.get("post") or ""))
        except NonSiPuo as e:
            return errore(e)

    @r.post("/api/calendario/pubblicato")
    async def api_pubblicato(request: Request):
        d = await corpo(request)
        sid = str(d.get("settimana") or "")
        if not dv._valido(sid):
            return errore(NonSiPuo("Post non trovato"))
        try:
            p = dv.modifica(sid, str(d.get("post") or ""), {"stato": "pubblicato" if d.get("pubblicato", True) else "approvato"})
        except NonSiPuo as e:
            return errore(e)
        return {"ok": True, "stato": p["stato"]}

    # ---- nuovo contenuto
    @r.post("/api/redazione/post")
    async def api_nuovo_post(request: Request):
        d = await corpo(request)
        try:
            pid = nuovo_post(d)["post"]
        except NonSiPuo as e:
            return errore(e)
        subito = d.get("subito")
        if subito == "io":                 # «Scrivo io»: subito al banco, con le schede dello scheletro da riempire
            try:
                return scrivo_io(pid)
            except NonSiPuo as e:
                return errore(e)
        if subito in ("scaletta", "scrivi"):
            return {"post": pid, "lavoro": lavoro(prepara_scaletta, pid, poi_scrivi=subito == "scrivi",
                                                  ia_info=info("Dossier e scaletta di un post Instagram" if subito == "scaletta"
                                                               else "Un carosello-gioco per Instagram" if d.get("gioco")
                                                               else "Un post Instagram nuovo"))}
        return {"post": pid}

    @r.post("/api/redazione/serie")
    async def api_nuova_serie(request: Request):
        d = await corpo(request)
        if not _pulisci(d.get("nome"), 60):
            return errore(NonSiPuo("Dai un nome alla serie."))
        return {"lavoro": lavoro(nuova_serie, d, ia_info=info(f"Serie Instagram «{_pulisci(d.get('nome'), 40)}»"))}

    def _idea_esiste(pid: str) -> bool:
        return any(x["id"] == pid and x.get("stato") == "idea" for x in bozze.bozze()["post"])

    @r.post("/api/redazione/{pid}/scaletta")
    def api_scaletta(pid: str):
        if not _idea_esiste(pid):
            return errore(NonSiPuo("Idea non trovata nelle bozze"))
        return {"lavoro": lavoro(prepara_scaletta, pid, ia_info=info("Dossier e scaletta di un post Instagram"))}

    @r.post("/api/redazione/{pid}/scaletta/salva")
    async def api_salva_scaletta(pid: str, request: Request):
        try:
            return salva_scaletta(pid, await corpo(request))
        except NonSiPuo as e:
            return errore(e)

    @r.post("/api/redazione/{pid}/scrivi")
    def api_scrivi(pid: str):
        if not _idea_esiste(pid):
            return errore(NonSiPuo("Idea non trovata nelle bozze"))
        return {"lavoro": lavoro(scrivi_da_scaletta, pid, ia_info=info("Un post Instagram dalla scaletta"))}

    @r.post("/api/redazione/{pid}/scrivo-io")
    async def api_scrivo_io(pid: str, request: Request):
        d = await corpo(request)
        try:
            return scrivo_io(pid, str(d.get("struttura") or ""))
        except NonSiPuo as e:
            return errore(e)

    # ---- impostazioni: voce e disegni
    @r.post("/api/divulgazione/voce")
    async def api_voce(request: Request):
        return voce.salva_profilo(await corpo(request))

    @r.post("/api/divulgazione/voce/correzione/{i}/togli")
    def api_togli_correzione(i: int):
        voce.togli_correzione(i)
        return {"ok": True}

    @r.post("/api/divulgazione/visivi")
    async def api_visivi(request: Request):
        d = await corpo(request)
        import impostazioni
        scelti = [k for k in dv.VISIVI if k in (d.get("visivi") or [])]
        impostazioni.salva({"divulgazione_visivi": scelti})
        return {"visivi": scelti}

    return r
