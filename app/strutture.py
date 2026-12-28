"""Le strutture dei caroselli, scelte a partire dall'obiettivo del post (ricerca del 20/12/2026).

Andrea (20/12): la struttura si sceglie caso per caso, e il percorso parte dall'OBIETTIVO del post, che suggerisce
le strutture adatte. Qui ogni struttura ha il suo scheletro: le schede che servono, in ordine, ognuna con una
nota che dice cosa deve dire. Lo scheletro serve in tre momenti:
- «Scrivo io» (Nuovo contenuto): il post nasce già con le schede vuote e le note, da riempire a mano o con Claude;
- la scaletta proposta da Claude: parte dallo scheletro e lo adatta al tema e alle fonti;
- la revisione: Claude sa quale percorso segue il post e non lo snatura.

Le note sono indicazioni di lavoro, non testi da pubblicare: sulle slide non compaiono mai.
"""

from __future__ import annotations

OBIETTIVI = {
    "capire": {"nome": "Capire", "descrizione": "Far capire un concetto o un modello",
               "strutture": ["esempi", "schema", "confronto", "domanda"]},
    "correggere": {"nome": "Correggere", "descrizione": "Correggere un fraintendimento o un errore ricorrente",
                   "strutture": ["mito", "errori", "pericoli"]},
    "applicare": {"nome": "Applicare", "descrizione": "Mostrare come si fa, e come si ragiona mentre si fa",
                  "strutture": ["procedura", "caso", "albero", "gioco"]},
    "prove": {"nome": "Confrontare le prove", "descrizione": "Dire cosa mostra la ricerca, e con quale certezza",
              "strutture": ["studio", "evidenza", "pratiche"]},
    "riflettere": {"nome": "Riflettere", "descrizione": "Aprire una questione etica o raccontare cosa si sta studiando",
                   "strutture": ["dilemma", "studiando"]},
}

# copertina: cosa deve fare la copertina; schede: (nota) in ordine; chiusura: il titolo dell'ultima slide
STRUTTURE = {
    "esempi": {
        "nome": "Concetto per esempi e non-esempi", "chiusura": "In sintesi",
        "quando": "Un termine tecnico da far capire davvero, non solo da definire.",
        "copertina": "Il termine e una frase che dice perché conta.",
        "schede": ["Definizione tecnica: le parole precise e la fonte.",
                   "In parole semplici: la stessa cosa detta senza gergo.",
                   "Esempio quotidiano.",
                   "Esempio clinico.",
                   "Non-esempio che sembra un esempio: cosa NON è, e perché.",
                   "Caso di confine: perché rientra o non rientra nel concetto.",
                   "Perché conta: cosa cambia nella pratica, con uno sguardo critico."],
        "attenzione": "Rischia di diventare enciclopedico: ogni scheda deve portare avanti il ragionamento."},
    "schema": {
        "nome": "Schema che si costruisce", "chiusura": "In sintesi",
        "quando": "Un modello fatto di parti (una contingenza, una catena, una matrice).",
        "copertina": "Lo schema intero in una frase: cosa si avrà in mano alla fine.",
        "schede": ["Primo elemento dello schema: cos'è, con un esempio.",
                   "Secondo elemento, aggiunto al primo.",
                   "Terzo elemento: come cambia il quadro.",
                   "Lo schema completo, con un esempio che lo attraversa tutto.",
                   "Dove lo schema si complica: i limiti del modello."],
        "attenzione": "Lo stesso disegno ripetuto stanca: ogni scheda aggiunge un pezzo solo."},
    "confronto": {
        "nome": "Confronto X vs Y", "chiusura": "In sintesi",
        "quando": "Due concetti o procedure che si confondono.",
        "copertina": "La coppia che si confonde, nominata.",
        "schede": ["La differenza in una frase.",
                   "Primo criterio: come si definisce l'uno e come l'altro.",
                   "Secondo criterio: cosa controlla o cosa si rinforza, nell'uno e nell'altro.",
                   "Terzo criterio: quando si usa l'uno e quando l'altro.",
                   "Lo stesso caso visto con l'uno e con l'altro.",
                   "Come distinguerli quando il caso è dubbio."],
        "attenzione": "Niente falsa simmetria: se i due non sono sullo stesso piano, va detto."},
    "domanda": {
        "nome": "Domanda e risposta rivelata", "chiusura": "In sintesi",
        "quando": "Un ragionamento da far fare prima di dare la risposta.",
        "copertina": "Una domanda tecnica precisa, impersonale.",
        "schede": ["Il materiale: la situazione, il grafico o la vignetta su cui ragionare.",
                   "Le risposte possibili, o cosa guardare per decidere.",
                   "La risposta.",
                   "Il ragionamento che porta alla risposta.",
                   "Una variante più difficile o un caso di confine.",
                   "Cosa insegna questo caso."],
        "attenzione": "La risposta non troppo presto (toglie la tensione) né troppo tardi (si abbandona)."},
    "gioco": {
        "nome": "Carosello-gioco", "chiusura": "In sintesi",
        "quando": "Un concetto da allenare: si legge una scena, si sceglie la risposta e si sfoglia per la soluzione.",
        "copertina": "Una frase di tutti i giorni presa dalle scene, e un sottotitolo che dice che si gioca.",
        "schede": ["Come si gioca: che cosa hanno in comune le scene, la domanda e le risposte tra cui scegliere.",
                   "Scena 1: la situazione, con gli indizi in ciò che viene prima e in ciò che viene dopo. In fondo la domanda.",
                   "Risposta alla scena 1: quale, e da quali indizi si capisce.",
                   "Scena 2: stessa cosa in superficie, indizi diversi. In fondo la domanda.",
                   "Risposta alla scena 2: quale, e da quali indizi si capisce.",
                   "Scena 3: la più difficile, con un indizio che esclude la risposta che sembra ovvia. In fondo la domanda.",
                   "Risposta alla scena 3: quale, e da quali indizi si capisce.",
                   "Che cosa insegna il gioco: la regola che vale per tutte le scene.",
                   "Lo sguardo critico: nella pratica la risposta non si indovina, si ricava dai dati."],
        "attenzione": "Ogni soluzione deve potersi ricavare dagli indizi scritti nella scena; la soluzione sta sempre nella slide dopo."},
    "mito": {
        "nome": "Confutazione (mito e fatto)", "chiusura": "In sintesi",
        "quando": "Una convinzione diffusa che la ricerca smentisce.",
        "copertina": "La frase comune, tra virgolette, come la direbbe chi ci crede.",
        "schede": ["Il fatto in una frase, ben in vista: è la seconda copertina.",
                   "Da dove nasce l'idea e cosa ha di vero.",
                   "Perché è fuorviante: il salto logico o il dato letto male.",
                   "Cosa dice la ricerca: i dati, con la fonte.",
                   "Il fatto ribadito, con ciò che ne segue nella pratica."],
        "attenzione": "Solo miti che questo pubblico ha davvero; niente confutazioni nette su questioni aperte."},
    "errori": {
        "nome": "Errori comuni", "chiusura": "In pratica",
        "quando": "Tre o quattro errori ricorrenti nello stesso ambito.",
        "copertina": "L'ambito in cui si sbaglia, senza tono da lezione.",
        "schede": ["Primo errore: cosa si fa, perché è un errore, e la versione corretta in evidenza.",
                   "Secondo errore: cosa si fa, perché è un errore, e la versione corretta in evidenza.",
                   "Terzo errore: cosa si fa, perché è un errore, e la versione corretta in evidenza.",
                   "Il principio comune ai tre errori."],
        "attenzione": "La versione corretta deve pesare più dell'errore; niente generalizzazioni senza fonte."},
    "pericoli": {
        "nome": "Pericoli della pratica", "chiusura": "Da ricordare",
        "quando": "Una procedura valida applicata dove non serve, e dove può nuocere.",
        "copertina": "La procedura e il contesto in cui viene fraintesa.",
        "schede": ["A cosa serve davvero la procedura e in quali condizioni è indicata.",
                   "Il fraintendimento: come viene applicata fuori da quelle condizioni.",
                   "Cosa mostrano i dati quando la si applica lì: inefficacia o effetti indesiderati, con la fonte.",
                   "Cosa può nuocere alla persona: assenso, dignità, qualità della vita.",
                   "Come riconoscere che non è il caso di usarla.",
                   "Cosa fare al suo posto."],
        "attenzione": "Non è una critica alla pratica: si portano dati, e si dice dove invece funziona."},
    "procedura": {
        "nome": "Procedura guidata", "chiusura": "In pratica",
        "quando": "Una procedura da mostrare passo per passo.",
        "copertina": "Lo scopo clinico della procedura.",
        "schede": ["A cosa serve e per chi.",
                   "Prerequisiti e valutazione prima di cominciare.",
                   "Primo passo: cosa si fa, un esempio, e perché.",
                   "Secondo passo: cosa si fa, un esempio, e perché.",
                   "Terzo passo: cosa si fa, un esempio, e perché.",
                   "Come si misura se funziona.",
                   "Errori tipici di esecuzione.",
                   "Quando non farla da soli: i limiti e la supervisione."],
        "attenzione": "Il «perché» di ogni passo è il contrappeso all'applicazione meccanica."},
    "caso": {
        "nome": "Caso clinico ragionato", "chiusura": "In pratica",
        "quando": "Un ragionamento clinico da seguire dall'inizio alla scelta.",
        "copertina": "La situazione in una frase.",
        "schede": ["Il contesto e il comportamento, definito in modo operazionale. Caso inventato, dichiarato come tale.",
                   "Le ipotesi sulla funzione.",
                   "I dati raccolti.",
                   "Il punto di decisione: quale intervento? La domanda resta aperta.",
                   "La scelta e il perché.",
                   "Cosa ci si aspetta e come si verificherà.",
                   "Lo sguardo critico: cosa poteva andare diversamente, l'assenso."],
        "attenzione": "Un caso inventato si dichiara; niente dettagli che rendano riconoscibile una persona."},
    "albero": {
        "nome": "Albero decisionale", "chiusura": "In pratica",
        "quando": "Una scelta tra due strade, con il criterio per decidere.",
        "copertina": "La decisione da prendere.",
        "schede": ["Il criterio principale: la domanda da farsi per prima.",
                   "Primo ramo: quando si va di qua, e a quali condizioni.",
                   "Secondo ramo: quando si va di là, e a quali condizioni.",
                   "Quando l'albero non basta: i casi che chiedono un'analisi in più.",
                   "Da dove viene il criterio: la fonte."],
        "attenzione": "È la forma più vicina all'applicazione meccanica: la scheda «quando non basta» è indispensabile."},
    "studio": {
        "nome": "Dallo studio alla pratica", "chiusura": "In pratica",
        "quando": "Un singolo studio da raccontare bene.",
        "copertina": "Il problema clinico che lo studio affronta.",
        "schede": ["Il problema in un caso concreto: è la seconda copertina.",
                   "Il contesto: le definizioni che servono, con la fonte.",
                   "Lo studio in breve: partecipanti, disegno, cosa si misura.",
                   "Primo passo dell'intervento: cosa si fa, un esempio, e perché.",
                   "Secondo passo dell'intervento: cosa si fa, un esempio, e perché.",
                   "I risultati e il limite principale.",
                   "La riflessione critica o etica."],
        "attenzione": "Si allunga facilmente: una domanda aperta all'inizio dà la ragione per arrivare in fondo."},
    "evidenza": {
        "nome": "Stato dell'evidenza", "chiusura": "In pratica",
        "quando": "Più studi sulla stessa domanda.",
        "copertina": "La domanda a cui gli studi rispondono.",
        "schede": ["La risposta breve, con il livello di certezza: è la seconda copertina.",
                   "Cosa si intende e come lo si misura.",
                   "Dove gli studi concordano.",
                   "Dove divergono, e perché: popolazioni, disegni, misure.",
                   "Cosa non sappiamo ancora."],
        "attenzione": "Il criterio di certezza si dichiara, non si inventa una scala."},
    "pratiche": {
        "nome": "Pratiche a confronto", "chiusura": "In pratica",
        "quando": "Due procedure con lo stesso obiettivo: in quali contesti rende meglio l'una o l'altra.",
        "copertina": "Le due procedure e l'obiettivo che hanno in comune.",
        "schede": ["Come funziona la prima, in breve.",
                   "Come funziona la seconda, in breve.",
                   "Cosa mostrano gli studi che le confrontano, con la fonte.",
                   "In quali contesti rende meglio la prima.",
                   "In quali contesti rende meglio la seconda.",
                   "Cosa resta aperto, e cosa guardare per scegliere."],
        "attenzione": "Si confrontano dati, non si fa il tifo: i contesti contano più del vincitore."},
    "dilemma": {
        "nome": "Dilemma etico", "chiusura": "Da ricordare",
        "quando": "Una questione in cui valori diversi tirano in direzioni diverse.",
        "copertina": "Il dilemma in una frase, senza risposta.",
        "schede": ["Lo scenario.",
                   "I valori in tensione: dignità, efficacia, autodeterminazione, sicurezza.",
                   "Cosa dicono il Codice e la letteratura.",
                   "Le opzioni e i loro costi.",
                   "La posizione di Andrea, in prima persona e dichiarata come tale.",
                   "Le domande che un professionista dovrebbe porsi."],
        "attenzione": "Niente casi riconoscibili; la chiusura lascia aperta la discussione."},
    "studiando": {
        "nome": "Cosa sto studiando", "chiusura": "Da ricordare",
        "quando": "Una lettura che ha cambiato un modo di pensare, in prima persona.",
        "copertina": "La lettura e la domanda con cui è stata aperta.",
        "schede": ["Cosa pensavo prima.",
                   "Cosa dice la lettura: l'idea principale, con la fonte.",
                   "Il passaggio che ha cambiato le cose.",
                   "Cosa cambia nel modo di lavorare.",
                   "Cosa resta da capire."],
        "attenzione": "Serve una tesi: senza, è un riassunto."},
}


def trova(valore) -> tuple[str, dict] | tuple[None, None]:
    """La struttura dalla sua chiave o dal suo nome (i post del 20/12 hanno il nome scritto per esteso)."""
    v = str(valore or "").strip().lower()
    if not v:
        return None, None
    for k, s in STRUTTURE.items():
        if v in (k, s["nome"].lower()):
            return k, s
    return None, None


def obiettivo_di(chiave: str) -> str:
    return next((o["nome"] for o in OBIETTIVI.values() if chiave in o["strutture"]), "")


def scheletro(chiave: str) -> list[dict]:
    """Le schede vuote di una struttura, ognuna con la sua nota."""
    _, s = trova(chiave)
    return [{"titolo": "", "testo": "", "nota": n} for n in (s or {}).get("schede", [])]


def descrizione(p: dict) -> str:
    """Per i prompt: il percorso che il post segue (vuoto se non ne ha uno)."""
    k, s = trova(p.get("struttura"))
    if not s:
        return f"Obiettivo del post: {p['obiettivo']}" if p.get("obiettivo") else ""
    return (f"PERCORSO SCELTO DA ANDREA\nObiettivo: {p.get('obiettivo') or obiettivo_di(k)}. Struttura: «{s['nome']}» "
            f"({s['quando']})\nCopertina: {s['copertina']}\nSchede, in ordine: " + " | ".join(s["schede"])
            + f"\nChiusura: «{s['chiusura']}». Attenzione: {s['attenzione']}\n"
            "È una traccia, non una gabbia: le schede si adattano al tema, ma il ragionamento segue questo ordine.")


def per_pagina() -> dict:
    """Obiettivi e strutture per i menu delle pagine."""
    return {"obiettivi": [{"id": k, "nome": o["nome"], "descrizione": o["descrizione"], "strutture": o["strutture"]}
                          for k, o in OBIETTIVI.items()],
            "strutture": {k: {"nome": s["nome"], "quando": s["quando"], "copertina": s["copertina"], "schede": s["schede"],
                              "chiusura": s["chiusura"], "attenzione": s["attenzione"]} for k, s in STRUTTURE.items()}}
