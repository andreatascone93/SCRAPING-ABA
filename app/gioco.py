"""Il carosello-gioco: si legge una scena, si sceglie la risposta, si sfoglia per la soluzione.

Chiesto da Andrea il 28/12/2026, dopo lo studio dei top creator (il formato «trova la funzione» di ABA Visualized) e
dopo il primo esempio scritto a mano, «Torno subito»: tre scene, lo stesso gesto, tre funzioni. Qui il gioco diventa
un tipo di contenuto di «Nuovo contenuto»: Andrea sceglie il tema, la domanda che torna a ogni scena, le risposte tra
cui scegliere e quante scene; Claude scrive le scene, oppure Andrea parte dallo scheletro («Scrivo io»).

Com'è fatto un gioco, slide per slide:
    Come si gioca          cosa hanno in comune le scene, e le risposte possibili
    Scena N                la situazione con gli indizi, la domanda e i riquadri delle risposte (`scelte`)
    Risposta N             la soluzione nella slide DOPO: gli stessi riquadri, con quello giusto segnato (`giusta`)
    Che cosa insegna       la regola comune alle scene, e lo sguardo critico (nella pratica non si indovina)

Campi in più sul post: `carosello_gioco: true` e `gioco: {domanda, scelte, scene, filo}`.
Campi in più su una slide (divulgazione.scelte_pulite): `scelte` e, solo sulla soluzione, `giusta`.
"""

from __future__ import annotations

import re

import divulgazione as dv
import libreria as lib
import master
from divulgazione import NonSiPuo
from motori import ErroreMotore

MIN_SCENE, MAX_SCENE, SCENE = 2, 5, 3
STRUTTURA = "gioco"

# I giochi già pronti: la domanda e le risposte. Andrea può cambiarli o scriverne di suoi.
PREDEFINITI = {
    "funzione": {"nome": "Quale funzione?", "domanda": "Quale funzione?",
                 "scelte": ["Attenzione", "Fuga", "Accesso a tangibili", "Rinforzo automatico"],
                 "filo": "Lo stesso gesto in tutte le scene: cambiano solo ciò che viene prima e ciò che viene dopo."},
    "operante": {"nome": "Quale operante verbale?", "domanda": "Quale operante verbale?",
                 "scelte": ["Mand", "Tact", "Ecoico", "Intraverbale"],
                 "filo": "La stessa parola in tutte le scene: cambia ciò che la controlla."},
    "contingenza": {"nome": "Rinforzo o punizione?", "domanda": "Quale contingenza?",
                    "scelte": ["Rinforzo positivo", "Rinforzo negativo", "Punizione positiva", "Punizione negativa"],
                    "filo": "Si guarda che cosa succede dopo il comportamento, e che cosa fa il comportamento in futuro."},
    "programma": {"nome": "Quale programma di rinforzo?", "domanda": "Quale programma di rinforzo?",
                  "scelte": ["Rapporto fisso", "Rapporto variabile", "Intervallo fisso", "Intervallo variabile"],
                  "filo": "Scene di tutti i giorni: conta quando arriva il rinforzo, e che andamento ha il comportamento."},
    "vero_falso": {"nome": "È un esempio, oppure no?", "domanda": "È un esempio?",
                   "scelte": ["Sì", "No"], "filo": "Un concetto solo: ogni scena lo mette alla prova con un caso al confine."},
}


def e_gioco(p: dict) -> bool:
    import strutture
    return bool(p.get("carosello_gioco")) or strutture.trova(p.get("struttura"))[0] == STRUTTURA


def impostazioni(d) -> dict:
    """Le scelte di Andrea sul gioco, ripulite. Quello che manca viene dal gioco «Quale funzione?»."""
    d = d if isinstance(d, dict) else {}
    base = PREDEFINITI.get(str(d.get("tipo") or ""), PREDEFINITI["funzione"])
    scelte = dv.scelte_pulite({"scelte": d.get("scelte")}).get("scelte") or list(base["scelte"])
    try:
        scene = int(d.get("scene") or SCENE)
    except (TypeError, ValueError):
        scene = SCENE
    domanda = dv._pulisci(d.get("domanda"), 80) or base["domanda"]
    if not domanda.endswith("?"):
        domanda += "?"
    return {"domanda": domanda, "scelte": scelte, "scene": max(MIN_SCENE, min(MAX_SCENE, scene)),
            "filo": dv._pulisci(d.get("filo"), 300)}


def del_post(p: dict) -> dict:
    return impostazioni(p.get("gioco"))


def per_pagina() -> dict:
    return {"predefiniti": [{"id": k, **v} for k, v in PREDEFINITI.items()], "min": MIN_SCENE, "max": MAX_SCENE,
            "scene": SCENE, "max_scelte": dv.MAX_SCELTE}


def prepara_idea(p: dict, d: dict) -> None:
    """Segna un'idea nuova delle bozze come gioco (redazione.nuovo_post)."""
    import strutture
    p.update({"carosello_gioco": True, "gioco": impostazioni(d.get("gioco")),
              "obiettivo": strutture.obiettivo_di(STRUTTURA), "struttura": strutture.STRUTTURE[STRUTTURA]["nome"]})


# --------------------------------------------------------------------------- #
# Le slide
# --------------------------------------------------------------------------- #

def _domanda(testo: str, imp: dict) -> str:
    testo = dv._testo_slide(testo)
    if re.search(r"(?m)^\?\s", testo):
        return testo
    return (testo + "\n" if testo else "") + f"? Domanda: {imp['domanda'][0].lower()}{imp['domanda'][1:]}"


def scheletro(imp: dict) -> list[dict]:
    """«Scrivo io»: le schede del gioco ancora da scrivere, con i riquadri delle risposte già al loro posto."""
    scelte = imp["scelte"]
    slide = [{"titolo": "Come si gioca", "testo": "", "simbolo": "dado", "scelte": scelte,
              "nota": "Che cosa hanno in comune le scene, quante sono, e che per ognuna si sceglie una risposta e poi si "
                      "sfoglia." + (f" Il filo: {imp['filo']}" if imp["filo"] else "")}]
    for n in range(1, imp["scene"] + 1):
        ultima = n == imp["scene"] and n > 1
        slide.append({"titolo": f"Scena {n}", "testo": _domanda("", imp), "scelte": scelte,
                      "nota": "La situazione in 3-4 frasi. Gli indizi stanno in ciò che viene prima del comportamento e in "
                              "ciò che viene dopo" + (": qui uno esclude la risposta che sembra ovvia." if ultima else ".")})
        slide.append({"titolo": "Risposta: ", "testo": "", "scelte": scelte, "giusta": 0,
                      "nota": f"La soluzione della scena {n}: quale risposta, e da quali indizi della scena si ricava. "
                              "Scegli qui sotto il riquadro giusto."})
    slide.append({"titolo": "", "testo": "", "simbolo": "lente",
                  "nota": "Che cosa insegna il gioco: la regola che vale per tutte le scene."})
    slide.append({"titolo": "", "testo": "", "simbolo": "attenzione",
                  "nota": "Lo sguardo critico: nella pratica la risposta non si indovina, si ricava dai dati. Con la fonte."})
    return slide


def _giusta(x, scelte: list[str]):
    """La posizione della risposta giusta, detta da Claude per nome o per numero (da 1)."""
    v = str(x if x is not None else "").strip()
    if v.isdigit():
        return int(v) - 1 if 1 <= int(v) <= len(scelte) else None
    piano = lambda s: re.sub(r"[^a-z0-9àèéìòù]", "", s.lower())
    return next((i for i, s in enumerate(scelte) if piano(s) == piano(v)), None) if v else None


def monta(dati: dict, imp: dict) -> list[dict]:
    """Le slide del gioco da ciò che ha scritto Claude: come si gioca, scena e soluzione a coppie, ciò che insegna."""
    scelte = imp["scelte"]
    slide = [{"titolo": dv._pulisci(dati.get("come_titolo"), 60) or "Come si gioca", "simbolo": "dado",
              "testo": dati.get("come_si_gioca") or "", "scelte": scelte}]
    scene = [x for x in dati.get("scene") or [] if isinstance(x, dict) and str(x.get("testo") or "").strip()]
    for n, x in enumerate(scene[:MAX_SCENE], 1):
        g = _giusta(x.get("giusta"), scelte)
        if g is None:
            raise ErroreMotore("altro", f"Claude non ha detto qual è la risposta giusta della scena {n}: riprova.",
                               str(x)[:300])
        quando = dv._pulisci(x.get("quando"), 60)
        slide.append({"titolo": f"Scena {n}" + (f": {quando}" if quando else ""), "testo": _domanda(x.get("testo"), imp),
                      "scelte": scelte, **({"simbolo": x["simbolo"]} if x.get("simbolo") else {})})
        nome = scelte[g]
        slide.append({"titolo": "Risposta: " + (nome if nome[1:2].isupper() else nome[0].lower() + nome[1:]),
                      "testo": x.get("perche") or "", "scelte": scelte, "giusta": g})
    if len(scene) < MIN_SCENE:
        raise ErroreMotore("altro", "Claude non ha scritto le scene del gioco nel formato atteso: riprova.", str(dati)[:400])
    for x, simbolo in zip([x for x in dati.get("dopo") or [] if isinstance(x, dict) and (x.get("titolo") or x.get("testo"))][:3],
                          ("lente", "attenzione", "idea")):
        slide.append({"titolo": x.get("titolo") or "", "testo": x.get("testo") or "", "simbolo": x.get("simbolo") or simbolo})
    import schede
    slide = [dv._slide_pulita(s) for s in slide][:dv.MAX_SLIDE]
    schede.assicura_id(slide)
    return slide


# --------------------------------------------------------------------------- #
# Claude scrive il gioco
# --------------------------------------------------------------------------- #

REGOLE_GIOCO = (
    "\nCOME SI COSTRUISCE IL GIOCO\n"
    "1. Le scene sono di tutti i giorni e con adulti (lavoro, casa, bar, palestra, telefono): niente scene cliniche e "
    "niente bambini. Hanno un filo comune che si dice nella slide «Come si gioca»: lo stesso gesto, la stessa frase o "
    "lo stesso posto, così che a cambiare sia solo ciò che decide la risposta. Stessi personaggi in tutte le scene, "
    "con un nome proprio.\n"
    "2. Ogni scena dà gli indizi e non la soluzione: non nomina mai le risposte e non usa il loro lessico tecnico. "
    "Gli indizi stanno in ciò che viene prima del comportamento (quando compare, e quando no) e in ciò che viene dopo "
    "(che cosa produce). Chi legge deve poter arrivare alla risposta giusta ragionando, e una sola risposta deve "
    "reggere: se due risposte restano possibili, aggiungi l'indizio che ne esclude una.\n"
    "3. Le scene vanno dalla più facile alla più difficile. Nell'ultima un indizio esclude la risposta che sembra "
    "ovvia. Se le risposte sono più delle scene, ogni scena ha una risposta giusta diversa, e almeno una risposta non "
    "è mai giusta: la soluzione di una scena dice da quale indizio la si esclude.\n"
    "4. La soluzione («perche») parte dagli indizi della scena e arriva alla risposta, con il termine tecnico giusto "
    "(per esempio rinforzo negativo, operazione motivante). Non ripete la scena.\n"
    "5. Dopo le scene, due slide: la regola che vale per tutte le scene, e uno sguardo critico (qui gli indizi erano "
    "scritti nella scena; nella pratica la risposta non si indovina, si ricava dai dati raccolti: come).\n"
    "6. Copertina: una frase di tutti i giorni presa dalle scene, tra virgolette caporali «», e un sottotitolo che "
    "dice che cosa se ne fa e che si gioca (per esempio «Tre scene, lo stesso gesto, tre funzioni. Da indovinare prima "
    "di sfogliare.»). Mai un gancio che comincia con «non è» o «non vuol dire».\n"
    "7. È l'unico formato in cui le slide possono dire, in forma impersonale, che «si sceglie» e che «si sfoglia per "
    "la risposta». Restano vietati «tu», «voi» e gli imperativi.\n")


def _formato(imp: dict) -> str:
    n = imp["scene"]
    return (
        "\"usati\": i numeri delle fonti citate, in ordine; "
        "\"idea\": l'idea centrale, una frase (non va sulle slide); "
        "\"gancio\": titolo della copertina, al massimo 8 parole; "
        "\"sottotitolo\": al massimo 18 parole; "
        "\"come_si_gioca\": 25-40 parole: il filo comune delle scene, che per ogni scena si sceglie una risposta e poi si "
        "sfoglia. Non elencare le risposte: i riquadri li mette la grafica; "
        f"\"scene\": esattamente {n} oggetti {{\"quando\": l'etichetta della scena in 2-5 parole, per esempio «lunedì, "
        "9:40» o «al bar, di sabato», \"testo\": la scena in 30-45 parole, senza la domanda finale (la aggiunge la "
        "grafica), \"giusta\": la risposta giusta, scritta ESATTAMENTE come nell'elenco delle risposte, \"perche\": la "
        "soluzione in 30-45 parole}; "
        "\"dopo\": 2 oggetti {\"titolo\": una frase informativa di al massimo 9 parole, \"testo\": 30-45 parole}: la regola "
        "comune e lo sguardo critico; "
        "\"in_pratica\": il testo della slide finale «In sintesi», al massimo 45 parole, in 3-4 punti brevi, uno per riga; "
        "\"didascalia\": 90-150 parole: la prima riga riprende il gancio; poi come si gioca e dove stanno gli indizi; poi "
        "che nella pratica la risposta si ricava dai dati; chiude ricordando la slide finale da salvare. Senza hashtag e "
        "con al massimo 1 emoji; "
        "\"hashtag\": 5 hashtag pertinenti, in italiano e in inglese, senza il simbolo #.")


def _richiesta_gioco(imp: dict) -> str:
    return ("\nIL GIOCO\n"
            f"Domanda che torna a ogni scena: {imp['domanda']}\n"
            "Risposte tra cui scegliere (sono queste, nell'ordine, e non si cambiano): " + "; ".join(imp["scelte"]) + "\n"
            f"Scene: {imp['scene']}\n" + (f"Il filo comune voluto da Andrea: {imp['filo']}\n" if imp["filo"] else ""))


def scrivi(pid: str, avanzamento=None) -> dict:
    """Claude scrive il carosello-gioco di un'idea delle bozze: legge le fonti e scrive scene e soluzioni."""
    import bozze
    import redazione as red
    b = bozze.bozze()
    p = dv._trova(b, pid)
    if p.get("stato") != "idea":
        raise NonSiPuo("Questo post è già scritto: per cambiarlo usa «Chiedi a Claude».")
    imp = del_post(p)
    fonti = red.fonti_di(p)
    n = len(fonti)
    motore = dv._motore()
    if avanzamento:
        avanzamento(0.1, f"{motore.nome} legge {n} {'fonte' if n == 1 else 'fonti'} e scrive le {imp['scene']} scene del gioco…")
    citare = (("Nelle soluzioni e nelle due slide dopo le scene, quando una frase si basa su una fonte cita il suo numero "
               "tra parentesi quadre, per esempio [2]: usa solo i numeri delle fonti. Nelle scene non si cita. ") if n > 1 else
              "C'è una sola fonte: non mettere numeri tra parentesi quadre. " if n == 1 else
              "Non ci sono fonti dalla libreria: non citare autori né numeri, resta su definizioni consolidate. ")
    prompt = (
        red._testo_fonti(fonti)
        + "FORMATO_JSON_DIVULGA_GIOCO. Scrivi in italiano un carosello-gioco per il profilo Instagram di Andrea, analista "
        f"del comportamento in formazione (pubblico: {dv.preferenze()['pubblico']}). Chi sfoglia legge una scena, "
        "sceglie una risposta tra quelle date e trova la soluzione nella slide dopo. Le scene le inventi tu: le "
        "definizioni e i criteri con cui si decide la risposta vengono dalle fonti e dalle slide del master.\n"
        + red._richiesta(p) + _richiesta_gioco(imp) + red._note(p, fonti)
        + master.blocco_prompt(" ".join([p.get("argomento") or "", p.get("appunto") or "", imp["domanda"], *imp["scelte"],
                                         *(a["titolo"] for a in fonti)]))
        + REGOLE_GIOCO + dv.regole() + "\nFONTI\n" + citare + "\n"
        + "\nPrima di rispondere rileggi ogni scena da chi non conosce la soluzione: con quegli indizi si arriva a una "
        "risposta sola? La scena nomina la risposta? Correggi, poi rispondi.\n"
        + "\nFORMATO\nRispondi SOLO con un oggetto JSON valido con: " + _formato(imp))
    dati = dv._chiedi(motore, prompt, 1500, f"divulgazione · carosello-gioco · {(p.get('argomento') or imp['domanda'])[:40]}")
    slide = monta(dati, imp)
    if n > 1:
        usati = red._numeri(dati.get("usati"), n)
        for sl in slide:
            for gr in re.findall(r"\[(\d+(?:\s*[,;]\s*\d+)*)\]", sl["testo"]):
                for i in red._numeri(re.findall(r"\d+", gr), n):
                    if i not in usati:
                        usati.append(i)
        usati = usati or list(range(1, n + 1))
        mappa = {k: j for j, k in enumerate(usati, 1)}
        for sl in slide:
            sl["testo"] = dv._rinumera(sl["testo"], mappa)
    else:
        usati = [1] if n == 1 else []
        for sl in slide:
            sl["testo"] = re.sub(r"\s?\[\d+(?:\s*[,;]\s*\d+)*\]", "", sl["testo"]).strip()
    testo = dv._testo_post({**dati, "slide": slide, "titolo_chiusura": "In sintesi"}, motore)
    testo["slide"] = slide               # _testo_post le ripulisce: restano uguali, con i loro id
    post = _post(p, testo, [fonti[i - 1] for i in usati], fonti, "dalle fonti" if usati else "senza fonti",
                 "Carosello-gioco creato da te")
    with dv._blocco:
        b = bozze.bozze()
        vecchio = dv._trova(b, pid)
        post.update({k: vecchio[k] for k in TIENI if k in vecchio})
        post["stato"] = "bozza"
        b["post"] = [post if x["id"] == pid else x for x in b["post"]]
        dv._numera(b, post)
        dv._scrivi(b)
    if avanzamento:
        avanzamento(1, "Carosello-gioco pronto nelle bozze")
    return {"settimana": "bozze", "post": pid}


def _post(p: dict, testo: dict, usati: list[dict], fonti: list[dict], basato_su: str, perche: str) -> dict:
    rub = p.get("rubrica") if p.get("rubrica") in dv.RUBRICHE else "glossario"
    nome = p.get("argomento") or testo.get("gancio") or "Carosello-gioco"
    g = {"tipo": "scelti", "valore": [a.get("uid") for a in fonti if a.get("uid")], "nome": nome}
    return dv._nuovo_post_gruppo(g, nome, {**testo, "basato_su": basato_su}, usati, perche, p["colore"], rub)


def scrivo_io(pid: str) -> dict:
    """«Scrivo io»: il gioco nasce con le schede da riempire, già in coppie scena e soluzione."""
    import bozze
    import redazione as red
    import schede
    with dv._blocco:
        b = bozze.bozze()
        p = dv._trova(b, pid)
        if p.get("stato") != "idea":
            raise NonSiPuo("Questo post ha già le sue schede.")
        imp = del_post(p)
        slide = [dv._slide_pulita(x) for x in scheletro(imp)][:dv.MAX_SLIDE]
        schede.assicura_id(slide)
        fonti = [dv._articolo_da_libreria(lib.articolo(u), "scelto") for u in p.get("uids") or [] if lib.articolo(u)]
        testo = {"idea": dv._pulisci(p.get("appunto"), 300), "gancio": p.get("argomento") or "", "sottotitolo": "",
                 "slide": slide, "in_pratica": "", "didascalia": "", "hashtag": [], "titolo_chiusura": "In sintesi"}
        post = _post(p, testo, fonti, fonti, "scritto a mano", "Scritto da te")
        post.update({k: p[k] for k in TIENI if k in p})
        post["stato"] = "bozza"
        b["post"] = [post if x["id"] == pid else x for x in b["post"]]
        dv._numera(b, post)
        dv._scrivi(b)
    return {"settimana": "bozze", "post": pid}


TIENI = ("id", "colore", "layout", "chiusura_scura", "serie", "episodio", "appunto", "indicazioni", "annotazioni", "usa_note",
         "uids", "argomento", "variante_di", "obiettivo", "struttura", "segue", "visti", "creato", "carosello_gioco", "gioco")
