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
    dati/divulgazione/bozze.json           i post senza data (stessa forma di una settimana, id «bozze»)
    dati/divulgazione/cestino.json         i post tolti, per 30 giorni (id «cestino»); vedi bozze.py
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
import master
import motori
import sistema
from motori import ErroreMotore

N_POST = 3
GIORNI_NOVITA = 14            # novità dalle riviste: le ultime due settimane
MAX_CANDIDATI = 40
MAX_TESTO = 40_000            # caratteri dell'articolo letto passati a Claude per scrivere il post
COLORI = ["lilla", "menta", "pesca", "limone", "cielo", "rosa", "corallo"]
STATI = {"bozza", "approvato", "pubblicato"}
BOZZE, CESTINO = "bozze", "cestino"      # contenitori senza data, con la stessa forma di una settimana
CONTENITORI = (BOZZE, CESTINO)
VUOTI = ("da_scegliere", "da_scrivere", "idea")   # post ancora senza testo
MAX_VERSIONI = 15
TITOLO_ESEMPIO = "Un esempio dalla pratica"
PUBBLICO_PREDEFINITO = "studenti e professionisti dell'analisi del comportamento"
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
# Le istruzioni sono divise in blocchi con un titolo: un unico paragrafo lungo faceva perdere a Claude
# la struttura del carosello (Andrea, 14/12: bozze «incomprensibili e mal strutturate»).
REGOLE = (
    "\n\nLINEA DEL PROFILO\n"
    "Cura scientifica, bibliografia, esempi dalla pratica clinica e uno sguardo etico e critico sulle procedure: "
    "quando ha senso, i rischi di applicarle in modo meccanico o acritico, le questioni di assenso, dignità e "
    "qualità della vita, e cosa serve per usarle bene. Lo sguardo critico si mostra con un dubbio concreto e "
    "argomentato, mai con slogan o frasi a effetto.\n"
    "\nREGISTRO\n"
    "- Tecnico ma leggero: il lessico preciso dell'analisi del comportamento (variabile indipendente, comportamento "
    "target, funzione, rinforzo, baseline, disegno a soggetto singolo), dentro frasi semplici e scorrevoli.\n"
    "- Il pubblico conosce le basi: spiega in poche parole, tra parentesi o in una frase, solo i termini meno "
    "comuni. Le sigle inglesi (RIRD, FCT, NCR…) alla prima comparsa vanno sciolte: nome per esteso e cosa fa.\n"
    "- Frasi complete, con soggetto e verbo, al massimo 20-25 parole. Niente stile telegrafico, niente elenchi di "
    "parole separati da virgole o barre, niente frecce.\n"
    "- Una slide = un passo del ragionamento. Ogni slide nasce dalla precedente: tra una e l'altra deve poter stare "
    "un «quindi», un «ma» o un «perché».\n"
    "- Niente promesse di cura né esagerazioni, niente linguaggio che patologizza, linguaggio rispettoso delle "
    "persone autistiche. Niente giochi di parole e niente battute.\n"
    "- Scrivi per un pubblico, mai rivolgendoti a chi legge: niente «tu», «voi», «ti», «vi», «tuo», «vostro» e "
    "niente imperativi (salva, scorri, segui, commenta, prova). Usa forme impersonali o la prima persona di "
    "Andrea.\n"
    "- Niente numeri di slide o di pagina nel testo («slide 3», «1/7», «nella prossima»): li gestisce la grafica.\n"
    "- Riporta solo ciò che c'è nei testi forniti: mai inventare riferimenti bibliografici, autori, numeri, "
    "percentuali o linee guida. Se un dato non c'è, non scriverlo.\n")


def regole() -> str:
    """La voce di Andrea (voce.py) e poi le regole di registro: in ogni prompt che scrive testi pubblicati."""
    import voce
    return voce.blocco_prompt() + REGOLE


ESEMPIO = ("\nESEMPIO\nUno solo per tutto il carosello: quello del gancio, ripreso nei passi dove serve, così il filo non "
           "si perde. È illustrativo, non un dato degli studi: niente nomi reali. Una slide dedicata, con il titolo "
           f"\"{TITOLO_ESEMPIO}\", ci va solo se è un passo del ragionamento.\n")
# La linea argomentativa (Andrea, 29-30/12/2026): i caroselli erano «un insieme di informazioni messe insieme un po'
# male», costruiti per tema e per schema di slide. Ora partono da una domanda con la sua risposta, e gli studi su
# procedure si raccontano con variabile dipendente e variabile indipendente. Vedi docs/linea-argomentativa.md.
STRUTTURA = (
    "\nLINEA ARGOMENTATIVA (viene prima di tutto il resto)\n"
    "1. Prima di scrivere compila la scheda dell'argomento: la DOMANDA del post, una sola, che un analista del "
    "comportamento si farebbe davvero; la RISPOSTA in una frase, senza «dipende»; che cosa chi legge sa già e che cosa "
    "di nuovo riceve; da 3 a 5 PASSI che portano dalla domanda alla risposta, ognuno legato al precedente da «quindi», "
    "«ma» o «perché»; un solo ESEMPIO, quello del gancio. Se la risposta non sta in una frase, il materiale non basta: "
    "resta su ciò che le fonti permettono di rispondere.\n"
    "2. Entra solo ciò che serve per andare dalla domanda alla risposta. Un secondo studio che dice la stessa cosa, "
    "una tassonomia, una nota storica, un caso di confine restano fuori, anche se corretti: sono un altro post. Il "
    "numero di slide viene dai passi, non il contrario. Pochi studi spiegati bene, non molte citazioni.\n"
    "3. Niente slide messe per abitudine: la slide critica o etica, l'esempio dalla pratica e il «Perché» ci sono solo "
    "quando sono un passo del ragionamento. Il limite di uno studio lo è quasi sempre: dice fin dove vale la risposta.\n"
    "\nCOME COSTRUIRE IL CAROSELLO\n"
    "1. Copertina: il gancio è una scena o una frase di tutti i giorni, oppure nomina l'argomento in modo concreto; "
    "si capisce senza aver letto altro e non comincia con «non è». Il sottotitolo dice la domanda o il termine "
    "tecnico, non l'elenco dei contenuti.\n"
    "2. Prima slide dopo la copertina: la domanda e, subito, la risposta, con il termine tecnico e la sua definizione. "
    "Chi si ferma qui ha già la tesi. Unica eccezione: il post che analizza una scena passo per passo; lì la domanda "
    "è scritta in questa slide e la risposta si costruisce nelle successive.\n"
    "3. Slide successive: una per passo, nell'ordine del ragionamento. Ognuna sostiene la risposta: la spiega, la "
    "prova con uno studio, ne mostra una condizione o un limite. L'esempio del gancio torna nei passi.\n"
    "4. Titoli delle slide: affermazioni che dicono il punto, non etichette. Sì: «Interrompere la stereotipia ha "
    "ridotto le vocalizzazioni». No: «Cosa hanno trovato», «Di cosa parliamo», «Il punto». Letti in fila, con "
    "«quindi», «ma» o «perché» tra l'uno e l'altro, i soli titoli devono dare il ragionamento intero. Se tra due "
    "titoli ci sta solo «inoltre», la seconda slide è un'aggiunta: toglila.\n"
    "5. Testo delle slide: spiega e motiva il titolo. Non ripeterlo con altre parole. Dei numeri resta quello che "
    "regge il ragionamento, con il suo termine di confronto; campione e dettagli vanno in didascalia.\n"
    "6. Slide finale: «In sintesi» (o «In pratica» se il post dà indicazioni operative). È la slide da salvare per "
    "ripassare (sotto c'è la scritta «Salvala per ripassare»): la domanda, la risposta e i passi in 3-5 punti brevi, "
    "uno per riga, che si capiscano anche senza le altre slide. Niente auguri, morali, battute o frasi che commentano: "
    "quando il ragionamento è finito, il carosello è finito.\n"
    "7. Didascalia: prima riga che riprende il gancio; poi 2-4 frasi che contestualizzano e dicono cosa aggiunge "
    "il post; poi il limite principale; chiude con una riga che ricorda la slide finale da salvare (per esempio "
    "«🔖 Alla slide 10 trovi la sintesi: salva il post per ripassarla.», con il numero giusto). Niente inviti a "
    "commentare: ad Andrea non piacciono.\n"
    "\nSTUDI SU PROCEDURE: VARIABILE DIPENDENTE E VARIABILE INDIPENDENTE\n"
    "Quando il post racconta uno studio su una procedura, o confronta procedure, lo studio si presenta con i termini "
    "del metodo, scritti per esteso anche nei titoli («Variabile dipendente: …», «Variabile indipendente: …»). È "
    "anche il nome del profilo.\n"
    "- Variabile dipendente: il comportamento target, definito in modo operazionale, e come è stato misurato. Viene "
    "PRIMA della procedura, perché dice a che cosa serve tutto il resto.\n"
    "- Variabile indipendente: la procedura con il suo nome e le sue componenti in ordine (una slide per fase, se ne "
    "ha più d'una). Per ogni componente: che cosa si fa, quale contingenza cambia e PERCHÉ dovrebbe funzionare, cioè "
    "il principio sottostante (per esempio: una conseguenza seleziona il comportamento solo se ha valore per quella "
    "persona, quindi contano le operazioni motivazionali). Dal principio discende per chi la procedura funziona e "
    "quali alternative restano da esplorare. Il perché è un'interpretazione: se le fonti non lo dicono, scrivilo come "
    "ipotesi, non come risultato.\n"
    "- Disegno, in una riga: come lo studio mostra che il cambiamento dipende dalla procedura.\n"
    "- Risultato: come cambia la variabile dipendente quando entra la variabile indipendente.\n"
    "- Limite: che cosa il disegno non permette di concludere (per esempio quale componente ha prodotto l'effetto).\n"
    "- Nei confronti tra procedure la variabile dipendente è la stessa e si dichiara una volta; poi le variabili "
    "indipendenti stanno una accanto all'altra: che cosa cambia tra l'una e l'altra, che cosa resta uguale.\n"
    "- Nei post su un concetto, senza uno studio sperimentale al centro, le due etichette non si usano: lì si dice "
    "quali variabili controllano il comportamento di cui si parla.\n"
    "\nCITAZIONI\n"
    "Sempre in stile APA: nel testo «Autore (anno)» o «(Autore, anno)»; due autori con «e»; da tre autori in su "
    "«Primo autore et al. (anno)». Mai «e colleghi».\n"
    "\nPRIMA DI RISPONDERE, la prova del filo: 1) la domanda si scrive in una riga? 2) la risposta è entro la prima "
    "slide dopo la copertina? 3) i titoli in fila, con «quindi», «ma», «perché», danno il ragionamento? 4) tolta una "
    "slide il ragionamento si rompe? se no, toglila; 5) per ogni studio ci sono variabile dipendente, variabile "
    "indipendente con il suo principio, disegno, risultato e limite? 6) un analista del comportamento impara qualcosa "
    "che non sapeva? Poi i controlli di forma: niente «tu», «voi» o imperativi, ogni numero è nel materiale, ogni "
    "sigla è sciolta. Correggi, poi rispondi.\n")

# Le rubriche del profilo. fonte: da dove vengono i testi che Claude legge
#   articolo  un articolo singolo (letti nello Studio + novità)       procedura  un articolo con una procedura
#   gruppo    un argomento: raccolta, tema seguito, ricerca             scelti     articoli scelti da Andrea
#   tema      un tema libero (lo scrive Andrea o lo propone Claude), fonti cercate nella libreria
#   uscite    le novità dalle riviste dell'ultimo mese                  letture    i Letti delle ultime settimane
RUBRICHE = {
    "singolo": {"nome": "Dalla letteratura", "fonte": "articolo", "layout": "riquadro", "esempio": True,
                "descrizione": "Claude lo sceglie tra quelli che hai letto e le novità delle riviste.",
                "compito": "parti dalla domanda a cui lo studio risponde e dalla risposta; poi la variabile dipendente, la "
                           "variabile indipendente con il perché di ogni componente, il risultato e il limite."},
    "argomento": {"nome": "Cosa dice la ricerca", "fonte": "gruppo", "layout": "riquadro", "esempio": True,
                  "descrizione": "Sintesi su un argomento di cui hai letteratura: una raccolta, un tema che segui, una ricerca.",
                  "compito": "scegli i 3-6 articoli più solidi e utili e costruisci un racconto unico: di cosa si parla, cosa "
                             "si fa in pratica, cosa concordano gli studi, dove divergono o cosa non sappiamo ancora."},
    "scelti": {"nome": "Dalla letteratura", "fonte": "scelti", "layout": "riquadro", "esempio": True,
               "descrizione": "Uno solo diventa un post sull'articolo, più di uno una sintesi.",
               "compito": ""},
    "procedura": {"nome": "Procedura in pillole", "fonte": "procedura", "layout": "quadretti", "esempio": True,
                  "descrizione": "Una procedura spiegata passo per passo, da un articolo della tua libreria.",
                  "compito": "trasforma la procedura descritta in una guida pratica: a cosa serve, cosa serve prima "
                             "(valutazione, prerequisiti), i passi in ordine (titoli delle slide numerati: «Passo 1…»), "
                             "come si misura se funziona, quando non usarla da soli e chiedere a un professionista."},
    "glossario": {"nome": "Glossario ABA", "fonte": "tema", "layout": "quaderno", "esempio": True,
                  "descrizione": "Un termine dell'analisi del comportamento: definizione, esempi, confusioni frequenti.",
                  "compito": "spiega il termine «{tema}»: la definizione tecnica, la stessa cosa in parole semplici, un "
                             "esempio di vita quotidiana, cosa NON è (le confusioni più frequenti), perché conta."},
    "mito": {"nome": "Mito o evidenza?", "fonte": "tema", "layout": "poster", "esempio": True,
             "descrizione": "Una frase che si sente spesso e cosa dice davvero la ricerca.",
             "compito": "parti da un'affermazione diffusa su «{tema}», scritta come la direbbe una persona qualunque (il "
                        "gancio è quella frase, con il punto interrogativo); poi cosa dice la ricerca, dove il mito ha un "
                        "fondo di verità, cosa fare in pratica."},
    "caso": {"nome": "Caso clinico", "fonte": "tema", "layout": "quaderno", "esempio": False,
             "descrizione": "Un caso illustrativo inventato: come si ragiona, dalla funzione all'intervento.",
             "compito": "costruisci un caso illustrativo INVENTATO su «{tema}» (dillo chiaramente nella prima slide, "
                        "nessun dato reale): la situazione, le ipotesi sulla funzione, come si raccolgono i dati, "
                        "l'intervento scelto e perché, cosa ci si aspetta. Collega le scelte agli studi forniti."},
    "errori": {"nome": "Errori comuni", "fonte": "tema", "layout": "poster", "esempio": False,
               "descrizione": "3-5 errori frequenti su un tema, ognuno con la versione corretta.",
               "compito": "elenca 3-5 errori frequenti su «{tema}»: una slide per errore, con il titolo che nomina "
                          "l'errore e il testo che spiega perché è un errore e come si fa correttamente."},
    "genitori": {"nome": "Per genitori e scuola", "fonte": "tema", "layout": "matita", "esempio": True,
                 "descrizione": "Una scheda pratica da salvare: cosa fare, cosa evitare, quando chiedere aiuto.",
                 "compito": "scrivi una scheda pratica su «{tema}» per genitori e insegnanti, con un linguaggio "
                            "semplicissimo e senza gergo: cosa fare, cosa evitare, quando chiedere aiuto a un professionista."},
    "uscite": {"nome": "Le uscite del mese", "fonte": "uscite", "layout": "riquadro", "esempio": False,
               "descrizione": "Le novità più interessanti delle riviste che segui nell'ultimo mese.",
               "compito": "presenta i 4-6 studi più interessanti appena usciti: una slide per studio, il titolo dice di "
                          "cosa parla in parole semplici, il testo cosa hanno trovato e perché è interessante."},
    "studio": {"nome": "Cosa sto studiando", "fonte": "letture", "layout": "quaderno", "esempio": False,
               "descrizione": "Le tue letture delle ultime settimane, raccontate in prima persona.",
               "compito": "scrivi in prima persona, come Andrea: cosa ha letto nelle ultime settimane e perché, una "
                          "slide per lettura, e cosa gli ha insegnato per la pratica."},
    "etica": {"nome": "Etica e professione", "fonte": "tema", "layout": "riquadro", "esempio": True,
              "descrizione": "Consenso, dignità, pratica basata sull'assenso: le questioni etiche del lavoro quotidiano.",
              "compito": "affronta «{tema}»: perché è una questione etica, cosa dicono gli studi forniti, come si traduce "
                         "nel lavoro quotidiano, le domande che un professionista dovrebbe farsi."},
    "lettura": {"nome": "Come si legge uno studio", "fonte": "tema", "layout": "grafico", "esempio": False,
                "descrizione": "Un aspetto del metodo di ricerca spiegato a chi non fa ricerca (baseline, disegni, grafici).",
                "compito": "spiega «{tema}», un aspetto del metodo di ricerca in analisi del comportamento, a chi non fa "
                           "ricerca, usando come esempio uno degli studi forniti."},
}
TIPI_SLOT = {k: v["nome"] if k not in ("singolo", "scelti") else
             ("Un articolo singolo" if k == "singolo" else "Articoli che scegli tu") for k, v in RUBRICHE.items()}
TIPI_SLOT["argomento"] = "Cosa dice la ricerca (argomento)"
# Le impaginazioni. «postit» (e la vecchia «scheda») non c'è più: ad Andrea non piaceva (20/12), diventa «matita».
LAYOUT_NOMI = {"riquadro": "Riquadro", "quaderno": "Quaderno a righe", "poster": "Poster",
               "matita": "Carta e matita", "quadretti": "Quadretti", "margini": "Nota a margine",
               "grafico": "Asse del grafico", "taccuino": "Taccuino a spirale", "schedario": "Scheda d'archivio",
               "appunto": "Foglio appuntato", "rivista": "Rivista"}
LAYOUT = list(LAYOUT_NOMI)
LAYOUT_VECCHI = {"postit": "matita", "scheda": "matita"}


def layout_di(p: dict) -> str:
    l = LAYOUT_VECCHI.get(p.get("layout"), p.get("layout"))
    return l if l in LAYOUT_NOMI else "riquadro"


# Disegni stilizzati che Claude può mettere su una slide (static/carosello.js li disegna a matita). Andrea sceglie
# in Impostazioni quali può usare (divulgazione_visivi). gruppo: grafico (illustrativo, metà slide), schema
# (metà slide), simbolo (piccolo, accanto al titolo).
CATALOGO_VISIVI = {
    "calo": ("grafico", "Un comportamento cala", "grafico a fasi, baseline e intervento, con un comportamento che diminuisce"),
    "aumento": ("grafico", "Un'abilità aumenta", "grafico a fasi: un'abilità che aumenta con l'intervento"),
    "alternanza": ("grafico", "Disegno ABAB", "disegno ABAB: il comportamento cambia quando si introduce e si toglie l'intervento"),
    "linee_multiple": ("grafico", "Linee di base multiple", "tre pannelli sfalsati: l'intervento entra in momenti diversi e il cambiamento lo segue"),
    "trattamenti_alternati": ("grafico", "Trattamenti alternati", "due condizioni alternate nelle stesse sedute: una linea si stacca dall'altra"),
    "burst": ("grafico", "Esplosione da estinzione", "in estinzione il comportamento prima aumenta (burst) e poi cala"),
    "criterio_variabile": ("grafico", "Criterio variabile", "il criterio sale a gradini e il comportamento lo segue"),
    "cumulativo": ("grafico", "Registro cumulativo", "registrazione cumulativa: la pendenza dice la velocità di risposta"),
    "smerlo": ("grafico", "Intervallo fisso (smerlo)", "registro cumulativo a smerlo tipico dell'intervallo fisso: pausa dopo il rinforzo, poi accelera"),
    "variabilita": ("grafico", "Variabilità", "risposte molto variabili prima, più stabili dopo (o il contrario se si rinforza la variabilità)"),
    "gradiente": ("grafico", "Gradiente di generalizzazione", "curva a campana: si risponde di più agli stimoli simili a quello addestrato"),
    "abc": ("schema", "Antecedente, comportamento, conseguenza", "tre riquadri collegati: A → B → C"),
    "contingenza4": ("schema", "Contingenza a quattro termini", "operazione motivante e stimolo discriminativo → risposta → conseguenza"),
    "selezione": ("schema", "Selezione per conseguenze", "un ramo di varianti: alcune rinforzate continuano, altre si interrompono"),
    "ciclo": ("schema", "Ciclo", "frecce in cerchio: un processo che si ripete (per esempio valutazione, intervento, misura)"),
    "confronto": ("schema", "Confronto", "due colonne affiancate a confronto (per esempio regole e contingenze)"),
    "passi": ("schema", "Passi in ordine", "tre gradini numerati: una sequenza di passi"),
    "bilancia": ("schema", "Bilancia", "una bilancia: costi e benefici, una scelta etica"),
    "vero": ("simbolo", "Vero", "segno di spunta: un'affermazione corretta"),
    "falso": ("simbolo", "Falso", "una x: un'affermazione sbagliata o un errore"),
    "domanda": ("simbolo", "Domanda", "punto interrogativo: un dubbio aperto"),
    "attenzione": ("simbolo", "Attenzione", "punto esclamativo: un rischio o una cautela"),
    "idea": ("simbolo", "Idea", "lampadina: un'intuizione o un suggerimento pratico"),
    "fumetto": ("simbolo", "Fumetto", "un fumetto: comportamento verbale, ciò che si dice"),
    "orecchio": ("simbolo", "Orecchio", "un orecchio: l'ascoltatore, ciò che si sente"),
    "occhio": ("simbolo", "Occhio", "un occhio: osservazione, misura diretta"),
    "mano": ("simbolo", "Mano", "una mano: prompt fisico, aiuto"),
    "stella": ("simbolo", "Stella", "una stella: rinforzo, token"),
    "cronometro": ("simbolo", "Cronometro", "un cronometro: tempo, latenza, durata, intervalli"),
    "lente": ("simbolo", "Lente", "una lente: ricerca, analisi, guardare da vicino"),
    "libro": ("simbolo", "Libro", "un libro aperto: la letteratura, una definizione"),
    "persone": ("simbolo", "Due persone", "due figure: relazione, operatore e persona, ascoltatore e parlante"),
    "cuore": ("simbolo", "Cuore", "un cuore: assenso, benessere, qualità della vita"),
    "bersaglio": ("simbolo", "Bersaglio", "un bersaglio: il comportamento target, l'obiettivo"),
    # aggiunti il 20/12 (Andrea: «aumenta disegni e schemi e soprattutto i simboli»)
    "mantenimento": ("grafico", "Mantenimento", "baseline, intervento e follow-up: il cambiamento resta nel tempo"),
    "barre": ("grafico", "Barre prima e dopo", "due barre: il livello prima e dopo l'intervento"),
    "scalini": ("grafico", "Rapporto fisso", "registro cumulativo a scalini: pausa dopo il rinforzo, poi corsa (rapporto fisso)"),
    "tendenza": ("grafico", "Linea di tendenza", "punti con la loro linea di tendenza: la direzione dei dati"),
    "catena": ("schema", "Catena di comportamenti", "anelli numerati: una catena di risposte (task analysis, concatenamento)"),
    "rispondente": ("schema", "Condizionamento rispondente", "stimolo neutro, stimolo incondizionato, stimolo condizionato e risposte"),
    "matrice": ("schema", "Rinforzo e punizione", "la tabella 2x2: si aggiunge/si toglie, il comportamento aumenta/diminuisce"),
    "scala_aiuti": ("schema", "Gerarchia degli aiuti", "gradini che scendono: dal prompt fisico all'autonomia (sfumare gli aiuti)"),
    "albero": ("schema", "Decisione sì/no", "un bivio: una domanda e due strade (un criterio decisionale)"),
    "venn": ("schema", "Due insiemi", "due cerchi che si sovrappongono: cosa hanno in comune due concetti"),
    "linea_tempo": ("schema", "Linea del tempo", "tappe su una freccia: valutazione, obiettivi, intervento, verifica"),
    "avanti": ("simbolo", "Freccia avanti", "una freccia: conseguenza, passaggio, «quindi»"),
    "su": ("simbolo", "Freccia su", "una freccia in salita: aumento"),
    "giu": ("simbolo", "Freccia giù", "una freccia in discesa: diminuzione"),
    "calendario": ("simbolo", "Calendario", "un calendario: sedute, frequenza, tempi dell'intervento"),
    "matita": ("simbolo", "Matita", "una matita: registrare i dati, prendere nota"),
    "chiave": ("simbolo", "Chiave", "una chiave: il punto chiave, la variabile che spiega"),
    "puzzle": ("simbolo", "Puzzle", "un tassello: un pezzo del quadro, una componente"),
    "ingranaggio": ("simbolo", "Ingranaggio", "un ingranaggio: un meccanismo, una procedura"),
    "casa": ("simbolo", "Casa", "una casa: il contesto domestico, la famiglia"),
    "scuola": ("simbolo", "Scuola", "un edificio scolastico: la scuola, gli insegnanti"),
    "fulmine": ("simbolo", "Fulmine", "un fulmine: un comportamento problema intenso, una crisi"),
    "documento": ("simbolo", "Documento", "un foglio: un protocollo, una scheda, il consenso informato"),
    "campanella": ("simbolo", "Campanella", "una campanella: un segnale, uno stimolo"),
    "stop": ("simbolo", "Stop", "un segnale di stop: interrompere, un limite, quando fermarsi"),
    "semaforo": ("simbolo", "Semaforo", "un semaforo: controllo di stimolo, segnali discriminativi"),
    "pianta": ("simbolo", "Pianta", "una pianta: crescita, apprendimento graduale"),
    "checklist": ("simbolo", "Lista di controllo", "una lista con le spunte: criteri, passaggi da verificare"),
    "clessidra": ("simbolo", "Clessidra", "una clessidra: attesa, ritardo del rinforzo, tolleranza"),
    "dado": ("simbolo", "Dado", "un dado: variabilità, programmi variabili, imprevedibilità"),
    "ponte": ("simbolo", "Ponte", "un ponte: generalizzazione, passare da un contesto all'altro"),
    "bandiera": ("simbolo", "Bandiera", "una bandiera: obiettivo raggiunto, criterio di padronanza"),
    "megafono": ("simbolo", "Megafono", "un megafono: comunicazione, divulgazione"),
    "pollice": ("simbolo", "Pollice su", "un pollice in su: approvazione, rinforzo sociale"),
    "palla": ("simbolo", "Palla", "una palla: il gioco, attività preferite"),
    "mela": ("simbolo", "Mela", "una mela: rinforzatori primari, cibo"),
    "grafico_mini": ("simbolo", "Piccolo grafico", "un piccolo grafico: i dati, la misura"),
}
VISIVI = list(CATALOGO_VISIVI)


def visivi_attivi() -> list[str]:
    scelti = impostazioni.leggi().get("divulgazione_visivi")
    if not isinstance(scelti, list):
        return list(VISIVI)
    return [k for k in VISIVI if k in scelti]


def _descrizione_visivi() -> str:
    attivi = visivi_attivi()
    if not attivi:
        return "\"visivo\": non usarlo (Andrea non vuole disegni)}; "
    per = {"grafico": [], "schema": [], "simbolo": []}
    for k in attivi:
        per[CATALOGO_VISIVI[k][0]].append(f"\"{k}\" ({CATALOGO_VISIVI[k][2]})")
    pezzi = []
    if per["grafico"]:
        pezzi.append("grafici illustrativi, metà slide: " + ", ".join(per["grafico"]))
    if per["schema"]:
        pezzi.append("schemi, metà slide: " + ", ".join(per["schema"]))
    testo = ""
    if pezzi:
        testo = ("\"visivo\": facoltativo, un grafico o uno schema stilizzato a matita (occupa metà slide), in 2-3 slide al "
                 "massimo, solo se aiuta a capire: " + "; ".join(pezzi) + ". Un grafico solo se l'andamento è proprio quello "
                 "descritto dalle fonti: è un disegno illustrativo, non i dati dello studio. Con un grafico o uno schema il "
                 "testo sta sotto le 20 parole; ")
    if per["simbolo"]:
        testo += ("\"simbolo\": un simbolo piccolo accanto al titolo, in quasi tutte le slide, scelto perché dice "
                  "qualcosa del contenuto (non decorativo), senza ripetere lo stesso simbolo in slide vicine. Simboli: "
                  + ", ".join(per["simbolo"]) + ". I simboli si possono usare anche come voci di un elenco nel testo: "
                  "un paragrafo per voce, separati da a capo, che comincia con :nome: (per esempio \":vero: Si misura "
                  "direttamente\" e \":falso: Si deduce\"), al massimo 3 voci per slide e non in ogni slide")
    return (testo or "\"visivo\" e \"simbolo\": non usarli (Andrea non vuole disegni)") + "}; "


def simboli() -> list[str]:
    return [k for k, v in CATALOGO_VISIVI.items() if v[0] == "simbolo"]


# Fino al 21/12 il testo di una slide era tagliato a 480 caratteri in silenzio, anche quello scritto a mano da
# Andrea («…Diversamente diremo che»). Ora il limite è solo una protezione: se il testo non sta nella slide lo
# dice il banco, che lo vede dal disegno, e decide Andrea se accorciare o dividere la scheda.
MAX_TESTO_SLIDE = 1500
MAX_TITOLO_SLIDE = 140
MAX_NOTA_SLIDE = 500
ID_SCHEDA = re.compile(r"[a-z0-9]{4,10}")


def _testo_slide(x, massimo: int = MAX_TESTO_SLIDE) -> str:
    """Il testo di una slide: spazi puliti ma con gli a capo, che servono agli elenchi con i simboli."""
    righe = [re.sub(r"[ \t]+", " ", r).strip() for r in str(x or "").splitlines()]
    return "\n".join(r for r in righe if r)[:massimo]


def _slide_pulita(x: dict) -> dict:
    out = {"titolo": _pulisci(x.get("titolo"), MAX_TITOLO_SLIDE), "testo": _testo_slide(x.get("testo"))}
    if ID_SCHEDA.fullmatch(str(x.get("id") or "")):      # l'id della scheda (schede.py): resta lo stesso per sempre
        out["id"] = x["id"]
    if str(x.get("nota") or "").strip():                 # cosa deve dire la scheda (la riga della scaletta)
        out["nota"] = _pulisci(x["nota"], MAX_NOTA_SLIDE)
    if x.get("visivo") in VISIVI:
        out["visivo"] = x["visivo"]
    if x.get("simbolo") in simboli() and not (out.get("visivo") in simboli()):
        out["simbolo"] = x["simbolo"]
    if x.get("bloccata"):              # «Blocca» nel banco del post: Claude non la tocca
        out["bloccata"] = True
    return out


def rubrica_di(p: dict) -> str:
    return p.get("rubrica") or ("argomento" if p.get("tipo") == "gruppo" else "singolo")


PIANO_PREDEFINITO = [{"giorno": 0, "tipo": "singolo", "argomento": ""},
                     {"giorno": 2, "tipo": "argomento", "argomento": ""},
                     {"giorno": 4, "tipo": "singolo", "argomento": ""}]
MAX_SLOT = 7


def piano_pulito(x) -> list[dict]:
    """Il piano editoriale: un elemento per post della settimana, in ordine di giorno.
    argomento: "" (lo sceglie Claude tra i tuoi interessi) oppure "tag|Nome", "tema|id", "ricerca|id"."""
    out = []
    ids_serie = {x["id"] for x in serie_tutte()}
    for v in x if isinstance(x, list) else []:
        if not isinstance(v, dict):
            continue
        try:
            giorno = max(0, min(6, int(v.get("giorno") or 0)))
        except (TypeError, ValueError):
            giorno = 0
        if v.get("tipo") == "serie":
            if str(v.get("serie") or "") in ids_serie:
                out.append({"giorno": giorno, "tipo": "serie", "argomento": "", "serie": str(v["serie"])})
            continue
        if v.get("tipo") not in RUBRICHE:
            continue
        fonte = RUBRICHE[v["tipo"]]["fonte"]
        arg = re.sub(r"\s+", " ", str(v.get("argomento") or "")).strip() if fonte in ("gruppo", "tema", "procedura") else ""
        if fonte == "gruppo" and arg and arg.split("|", 1)[0] not in ("tag", "tema", "ricerca"):
            arg = ""
        out.append({"giorno": giorno, "tipo": v["tipo"], "argomento": arg[:200]})
    out.sort(key=lambda v: v["giorno"])
    return out[:MAX_SLOT]


def preferenze() -> dict:
    s = impostazioni.leggi()
    return {"profilo": str(s.get("divulgazione_profilo") or "").strip(),
            "pubblico": str(s.get("divulgazione_pubblico") or "").strip() or PUBBLICO_PREDEFINITO,
            "auto": bool(s.get("divulgazione_automatica", False)),
            "modello": s.get("divulgazione_modello") if s.get("divulgazione_modello") in MODELLI else "opus",
            "piano": piano_pulito(s.get("divulgazione_piano")) or [dict(v) for v in PIANO_PREDEFINITO]}


def salva_preferenze(d: dict) -> dict:
    valori = {}
    if "profilo" in d or "pubblico" in d or "auto" in d or "piano" in d:   # chi salva solo il modello non tocca il resto
        profilo = re.sub(r"[^\w.]", "", str(d.get("profilo") or "").strip().lstrip("@"))[:30]
        valori = {"divulgazione_profilo": profilo, "divulgazione_pubblico": str(d.get("pubblico") or "").strip()[:200],
                  "divulgazione_automatica": bool(d.get("auto", False))}
    if d.get("modello") in MODELLI:
        valori["divulgazione_modello"] = d["modello"]
    if "piano" in d:
        piano = piano_pulito(d["piano"])
        if not piano:
            raise NonSiPuo("Il piano deve avere almeno un post a settimana.")
        valori["divulgazione_piano"] = piano
    impostazioni.salva(valori)
    return preferenze()


# --------------------------------------------------------------------------- #
# Linea editoriale lunga: serie tematiche e calendario delle settimane
# --------------------------------------------------------------------------- #
# Andrea (15/12): non lo stesso formato ripetuto ogni settimana, ma una linea editoriale su più settimane, con
# serie dedicate (per esempio «Operanti verbali» nel Glossario, «Programmi di rinforzo»).
#   serie       impostazione divulgazione_serie: [{id, nome, rubrica (il formato), descrizione, episodi: [tema]}]
#               Ogni post di una serie porta serie/episodio: l'episodio successivo è il primo non ancora usato.
#   calendario  impostazione divulgazione_calendario: {"AAAA-Wnn": [voci come nel piano]} per le settimane
#               diverse dal piano fisso. Una voce del piano può essere {"tipo": "serie", "serie": id}.

FORMATI_SERIE = [k for k, v in RUBRICHE.items() if v["fonte"] in ("tema", "procedura")]
MAX_EPISODI = 60
SETTIMANE_CALENDARIO = 10


def _serie_pulita(x: dict) -> dict | None:
    if not isinstance(x, dict):
        return None
    nome = _pulisci(x.get("nome"), 60)
    if not nome:
        return None
    sid = re.sub(r"[^a-z0-9]", "", str(x.get("id") or "").lower())[:16] or uuid.uuid4().hex[:8]
    rubrica = x.get("rubrica") if x.get("rubrica") in FORMATI_SERIE else "glossario"
    episodi = x.get("episodi")
    if isinstance(episodi, str):
        episodi = episodi.splitlines()
    episodi = [e for e in (_pulisci(re.sub(r"^\s*(\d+[.)]|[-•*])\s*", "", str(e)), 120) for e in episodi or []) if e]
    return {"id": sid, "nome": nome, "rubrica": rubrica, "descrizione": _pulisci(x.get("descrizione"), 400),
            "episodi": episodi[:MAX_EPISODI]}


def serie_tutte() -> list[dict]:
    out = []
    for x in impostazioni.leggi().get("divulgazione_serie") or []:
        p = _serie_pulita(x)
        if p and p["id"] not in {y["id"] for y in out}:
            out.append(p)
    return out


def serie_di(sid_serie: str) -> dict | None:
    return next((x for x in serie_tutte() if x["id"] == sid_serie), None)


def salva_serie(d: dict) -> dict:
    nuova = _serie_pulita(d)
    if not nuova:
        raise NonSiPuo("Dai un nome alla serie.")
    tutte = serie_tutte()
    if any(x["id"] == nuova["id"] for x in tutte):
        tutte = [nuova if x["id"] == nuova["id"] else x for x in tutte]
    else:
        tutte.append(nuova)
    impostazioni.salva({"divulgazione_serie": tutte})
    return nuova


def elimina_serie(sid_serie: str) -> None:
    impostazioni.salva({"divulgazione_serie": [x for x in serie_tutte() if x["id"] != sid_serie]})
    s = impostazioni.leggi()      # tolgo la serie dal piano fisso e dal calendario
    impostazioni.salva({"divulgazione_piano": piano_pulito(s.get("divulgazione_piano")),
                        "divulgazione_calendario": {k: piano_pulito(v) for k, v in (s.get("divulgazione_calendario") or {}).items()}})


def episodi_usati() -> dict[str, dict[int, dict]]:
    """{serie: {episodio: {"stato", "settimana"}}} da tutti i post di tutte le settimane (anche quelli da scrivere)."""
    out: dict[str, dict[int, dict]] = {}
    for sid in _file_con_post():          # anche le bozze: un episodio messo da parte è già preso
        for x in (leggi(sid) or {}).get("post") or []:
            if x.get("serie") and isinstance(x.get("episodio"), int):
                if sid == BOZZE and x["episodio"] in out.get(x["serie"], {}):
                    continue                   # in calendario conta la settimana, non la bozza
                out.setdefault(x["serie"], {})[x["episodio"]] = {"stato": "nelle bozze" if sid == BOZZE else x.get("stato"),
                                                                 "settimana": sid}
    return out


def calendario_voci(sid: str) -> list[dict] | None:
    v = (impostazioni.leggi().get("divulgazione_calendario") or {}).get(sid)
    return piano_pulito(v) if isinstance(v, list) else None


def salva_calendario(sid: str, voci) -> None:
    """Le voci di una settimana diversa dal piano fisso; None torna al piano fisso."""
    if not _valido(sid):
        raise NonSiPuo("Settimana non valida")
    cal = {k: v for k, v in (impostazioni.leggi().get("divulgazione_calendario") or {}).items()
           if _valido(k) and lunedi(k) >= lunedi(settimana_di()) - timedelta(weeks=8)}
    if voci is None:
        cal.pop(sid, None)
    else:
        pulite = piano_pulito(voci)
        if not pulite:
            raise NonSiPuo("La settimana deve avere almeno un post.")
        cal[sid] = pulite
    impostazioni.salva({"divulgazione_calendario": cal})


def _risolvi(voci: list[dict], usati: dict[str, set[int]]) -> list[dict]:
    """Le voci «serie» diventano la rubrica della serie con il tema dell'episodio successivo (e lo segnano usato)."""
    out = []
    for v in voci:
        if v.get("tipo") != "serie":
            out.append(dict(v))
            continue
        se = serie_di(v["serie"])
        presi = usati.setdefault(v["serie"], set())
        i = next((k for k in range(len(se["episodi"])) if k not in presi), None) if se else None
        if i is None:
            out.append({"giorno": v["giorno"], "tipo": se["rubrica"] if se else "glossario", "argomento": "",
                        "serie": v["serie"], "finita": True, "serie_nome": se["nome"] if se else ""})
            continue
        presi.add(i)
        out.append({"giorno": v["giorno"], "tipo": se["rubrica"], "argomento": se["episodi"][i], "serie": se["id"],
                    "episodio": i, "serie_nome": se["nome"]})
    return out


def piano_di(sid: str) -> list[dict]:
    """Le voci della settimana: quelle del calendario se è diversa dal piano fisso, sennò il piano fisso.
    Le voci «serie» restano da risolvere (vedi _risolvi)."""
    return calendario_voci(sid) or preferenze()["piano"]


def piano_risolto(sid: str) -> list[dict]:
    """Il piano della settimana con l'episodio giusto per ogni serie, tenendo conto dei post già esistenti
    (quelli di questa settimana che hanno già la loro serie restano con il loro episodio)."""
    usati = {k: set(v) for k, v in episodi_usati().items()}
    voci = piano_di(sid)
    gia = {p.get("slot"): p for p in (leggi(sid) or {}).get("post") or [] if p.get("serie")}
    out = []
    for i, v in enumerate(voci):
        p = gia.get(i)
        if v.get("tipo") == "serie" and p and p.get("serie") == v.get("serie") and isinstance(p.get("episodio"), int):
            se = serie_di(v["serie"]) or {}
            out.append({"giorno": v["giorno"], "tipo": p.get("rubrica") or se.get("rubrica", "glossario"),
                        "argomento": p.get("argomento") or "", "serie": v["serie"], "episodio": p["episodio"],
                        "serie_nome": se.get("nome", "")})
        else:
            out.extend(_risolvi([v], usati))
    return out


def descrivi_voce(v: dict) -> str:
    if v.get("serie") and not v.get("argomento") and isinstance(v.get("episodio"), int):
        se = serie_di(v["serie"]) or {}
        eps = se.get("episodi") or []
        v = {**v, "argomento": eps[v["episodio"]] if v["episodio"] < len(eps) else "", "serie_nome": se.get("nome", "")}
    if v.get("serie"):
        if v.get("finita"):
            return f"{v.get('serie_nome') or 'Serie'}: episodi finiti"
        return f"{v.get('serie_nome')} · ep. {v['episodio'] + 1}: {v['argomento']}"
    r = RUBRICHE.get(v.get("tipo")) or RUBRICHE["singolo"]
    nome = TIPI_SLOT.get(v.get("tipo"), r["nome"])
    arg = v.get("argomento") or ""
    if arg and "|" in arg:
        arg = arg.split("|", 1)[1]
    return f"{nome}: {arg}" if arg else nome


def calendario(settimane_avanti: int = SETTIMANE_CALENDARIO) -> list[dict]:
    """Le prossime settimane: cosa esce ogni giorno, con gli episodi delle serie previsti in ordine."""
    usati = {k: set(v) for k, v in episodi_usati().items()}
    oggi = settimana_di()
    out = []
    for k in range(settimane_avanti):
        sid = settimana_di(lunedi(oggi) + timedelta(weeks=k))
        sett = leggi(sid)
        if sett and sett.get("post"):
            voci = [{"giorno": p.get("giorno"), "testo": descrivi_voce(
                        {**p, "tipo": rubrica_di(p), "serie_nome": (serie_di(p["serie"]) or {}).get("nome", "")}
                        if p.get("serie") else {"tipo": rubrica_di(p), "argomento": ""})
                     + (f" ({p['articolo']['titolo'][:60]})" if p.get("stato") not in ("da_scrivere", "da_scegliere")
                        and not p.get("serie") and p["articolo"].get("titolo") else ""),
                     "stato": p.get("stato")} for p in sett["post"] if p.get("giorno") is not None]
        else:
            voci = [{"giorno": v["giorno"], "testo": descrivi_voce(v), "stato": ""} for v in _risolvi(piano_di(sid), usati)]
        for v in voci:
            d = data_slot(sid, v["giorno"])
            v["quando"] = f"{GIORNI[v['giorno']][:3].capitalize()} {d.day}/{d.month}"
        out.append({"id": sid, "etichetta": etichetta_settimana(sid), "preparata": bool(sett and sett.get("post")),
                    "personalizzata": calendario_voci(sid) is not None, "voci": voci, "piano": piano_di(sid)})
    return out


def stato_serie() -> list[dict]:
    usati = episodi_usati()
    out = []
    for se in serie_tutte():
        u = usati.get(se["id"], {})
        out.append({**se, "formato": RUBRICHE[se["rubrica"]]["nome"],
                    "stati": [(u.get(i) or {}).get("stato") or "" for i in range(len(se["episodi"]))],
                    "pubblicati": sum((u.get(i) or {}).get("stato") == "pubblicato" for i in range(len(se["episodi"])))})
    return out


def proponi_episodi(d: dict, avanzamento=None) -> dict:
    """Claude (Opus) propone l'ordine degli episodi di una serie, partendo dalle slide del master se ci sono."""
    se = _serie_pulita({**d, "nome": d.get("nome") or "Serie"})
    motore = _motore()
    if avanzamento:
        avanzamento(0.2, f"{motore.nome} (Opus) progetta gli episodi della serie…")
    r = RUBRICHE[se["rubrica"]]
    quanti = max(4, min(20, int(d.get("quanti") or 8)))
    prompt = (
        "FORMATO_JSON_DIVULGA_SERIE. Andrea, analista del comportamento in formazione, progetta per il suo profilo "
        f"Instagram divulgativo (pubblico: {preferenze()['pubblico']}) una serie di caroselli: «{se['nome']}», nel "
        f"formato «{r['nome']}» ({r['descrizione']})."
        + (f" Descrizione della serie: {se['descrizione']}." if se["descrizione"] else "")
        + (" Episodi già previsti (tienili, nello stesso ordine, e completa la serie): " + "; ".join(se["episodi"]) + "."
           if se["episodi"] else "")
        + f" Proponi da {quanti - 2} a {quanti} episodi in un ordine didattico: dai concetti di base a quelli che "
        "li presuppongono, ogni episodio un solo concetto, con il termine tecnico corretto (in italiano, con "
        "l'inglese tra parentesi quando nel campo si usa quello, per esempio «Tatto (tact)»). Niente episodi "
        "doppi o troppo generici."
        + master.blocco_prompt(" ".join([se["nome"], se["descrizione"], *se["episodi"]]))
        + "\nRispondi SOLO con un oggetto JSON valido: {\"episodi\": [\"tema dell'episodio, al massimo 8 parole\"], "
          "\"descrizione\": \"la serie in una frase\"}")
    dati = _chiedi(motore, prompt, 600, f"divulgazione · episodi della serie · {se['nome'][:40]}")
    episodi = [_pulisci(e, 120) for e in dati.get("episodi") or [] if str(e).strip()][:MAX_EPISODI]
    if not episodi:
        raise ErroreMotore("altro", "Claude non ha proposto episodi: riprova.", str(dati)[:300])
    if avanzamento:
        avanzamento(1, "Fatto")
    return {"episodi": episodi, "descrizione": _pulisci(dati.get("descrizione"), 400)}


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
    if not _valido(sid) and sid not in CONTENITORI:
        raise NonSiPuo("Settimana non valida")
    return cartella() / f"{sid}.json"


def _file_con_post(con_bozze: bool = True) -> list[str]:
    """Gli id di tutte le settimane (e delle bozze): dove cercare i post già scritti."""
    ids = [p.stem for p in sorted(cartella().glob("*-W*.json")) if _valido(p.stem)]
    return ids + ([BOZZE] if con_bozze and (cartella() / f"{BOZZE}.json").exists() else [])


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
    """Articoli già raccontati in altre settimane o messi nelle bozze (DOI o id), per non ripeterli."""
    usati = set()
    for sid in _file_con_post():
        if sid == tranne:
            continue
        for x in (leggi(sid) or {}).get("post") or []:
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

_motore_visto: dict = {}


def _motore():
    """Il motore collegato. Chiedere a Claude Code se è collegato costa un secondo o due: lo ricordo per dieci
    minuti (se nel frattempo l'accesso scade, la richiesta fallisce comunque con il suo messaggio)."""
    import time
    if _motore_visto.get("m") is not None and time.monotonic() - _motore_visto.get("t", 0) < 600 \
            and motori.os.environ.get("ABA_MOTORE_SIMULATO") != "1":
        return _motore_visto["m"]
    m = motori.qualcuno_collegato()
    if not m:
        _motore_visto.clear()
        raise ErroreMotore("non_collegato", "Claude non è collegato: collegalo dalle Impostazioni e riprova.")
    _motore_visto.update(m=m, t=time.monotonic())
    return m


def _json(risposta: str) -> dict:
    """L'oggetto JSON dentro la risposta di Claude, letto con tolleranza: recinti ```json, a capo veri dentro le
    stringhe, virgole di troppo, testo prima o dopo. Il 22/12 due «Riscrivi questa» di fila erano fallite perché
    la lettura era rigida. Se proprio non si legge, {}."""
    testo = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", (risposta or "").strip())
    inizio = testo.find("{")
    if inizio < 0:
        return {}
    candidati = [testo[inizio:testo.rfind("}") + 1], re.sub(r",\s*([}\]])", r"\1", testo[inizio:testo.rfind("}") + 1])]
    for c in candidati:
        try:
            d = json.loads(c, strict=False)
            return d if isinstance(d, dict) else {}
        except ValueError:
            pass
    try:                               # testo dopo l'oggetto: prendo il primo oggetto completo
        d, _ = json.JSONDecoder(strict=False).raw_decode(testo[inizio:])
        return d if isinstance(d, dict) else {}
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
              f"articolo. Scegli i {n} articoli più adatti: utili nella pratica clinica, con risultati chiari e un "
              "disegno solido, che offrano uno spunto critico o etico, diversi tra loro per tema." + regola_mix +
              " Evita gli articoli di nicchia metodologica che non dicono nulla a chi lavora. Rispondi SOLO con un oggetto JSON valido: "
              "{\"scelte\": [{\"n\": numero, \"perche\": \"una frase in italiano\"}]}")
    dati = _chiedi(motore, prompt, 600, "divulgazione · scelta degli articoli", scrittura=False)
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


# Le slide di contenuto possono essere più di 8: la lunghezza segue il dossier (ricerca sulle strutture, 20/12).
# Instagram accetta 20 immagini per carosello: copertina, chiusura e fonte ne prendono 3.
MAX_SLIDE = 17
# Il titolo della slide finale. «In pratica» per i post operativi; per quelli che spiegano un concetto Andrea lo
# trova scorretto (20/12): lì la chiusura è una sintesi.
CHIUSURE = ("In pratica", "In sintesi", "Da ricordare")


MAX_GANCIO, MAX_SOTTOTITOLO, MAX_CHIUSURA = 120, 220, 420


def titolo_chiusura(p: dict) -> str:
    return p.get("titolo_chiusura") if p.get("titolo_chiusura") in CHIUSURE else CHIUSURE[0]


def formato_uscita(max_slide: int = 6) -> str:
    return (
        "\"idea\": l'idea centrale del carosello, una frase (non va sulle slide, serve ad Andrea per la revisione); "
        "\"gancio\": titolo della copertina, al massimo 10 parole; "
        "\"sottotitolo\": al massimo 18 parole, cosa si capisce leggendo il carosello; "
        f"\"slide\": da 4 a {max_slide} oggetti {{\"titolo\": una frase informativa di al massimo 9 parole, \"testo\": 25-45 "
        "parole in 2-3 frasi complete, " + _descrizione_visivi() +
        "\"in_pratica\": il testo della slide finale, al massimo 50 parole (in punti brevi, uno per riga, se è «In sintesi»); "
        "\"titolo_chiusura\": il titolo della slide finale, «In pratica» se il post dà indicazioni operative (una "
        "procedura, uno studio applicato), «In sintesi» se spiega un concetto o corregge un fraintendimento: in quel "
        "caso il testo riassume l'idea centrale, senza consigli operativi; "
        + ("\"simbolo\": il simbolo della copertina, uno dei simboli sopra, il più adatto al tema; "
           "\"simbolo_pratica\": il simbolo della slide «In pratica»; " if any(CATALOGO_VISIVI[k][0] == "simbolo" for k in visivi_attivi()) else "")
        + "\"didascalia\": 90-160 parole, costruita come detto sopra, senza hashtag e con al massimo 1 emoji; "
        "\"hashtag\": 5 hashtag pertinenti, in italiano e in inglese, senza il simbolo #.")


# Il modello per la Divulgazione: Opus, indipendente dalla velocità scelta nelle Impostazioni (lì di solito c'è
# Sonnet, giusto per riassunti e traduzioni). Scegliere gli articoli o un tema è un lavoro più semplice.
MODELLO_SCRITTURA = ("opus", "high")
MODELLO_SCELTA = ("opus", "medium")
# Il modello si può cambiare in Divulgazione → Impostazioni. I nomi sono quelli che Claude Code capisce.
MODELLI = {"opus": "Opus (consigliato)", "fable": "Fable (il più capace: più lento, consuma di più)",
           "sonnet": "Sonnet (più veloce, meno accurato)"}


def modello_scrittura() -> str:
    m = str(impostazioni.leggi().get("divulgazione_modello") or "")
    return m if m in MODELLI else MODELLO_SCRITTURA[0]


def chiedi_testo(motore, prompt: str, timeout: int, etichetta: str, sforzo: str = "high", ascolta=None) -> str:
    """Una richiesta di scrittura col modello scelto per la Divulgazione. Se quel modello questa versione di Claude
    Code non lo conosce, ripiega su Opus invece di fallire. `ascolta(testo)`: il testo mentre arriva."""
    modello = modello_scrittura()
    extra = {"ascolta": ascolta} if ascolta else {}
    try:
        return motore.chiedi(prompt, timeout=timeout, etichetta=etichetta, modello=modello, sforzo=sforzo, **extra)
    except ErroreMotore as e:
        if modello == MODELLO_SCRITTURA[0] or e.tipo != "altro" or "model" not in f"{e} {e.dettaglio}".lower():
            raise
        motori.registro().warning("Divulgazione: il modello «%s» non è disponibile, ripiego su Opus", modello)
        return motore.chiedi(prompt, timeout=timeout, etichetta=etichetta, modello=MODELLO_SCRITTURA[0], sforzo=sforzo, **extra)


def _chiedi(motore, prompt: str, timeout: int, etichetta: str, scrittura: bool = True) -> dict:
    if not scrittura:
        return _json(motore.chiedi(prompt, timeout=timeout, etichetta=etichetta, modello=MODELLO_SCELTA[0], sforzo=MODELLO_SCELTA[1]))
    dati = _json(chiedi_testo(motore, prompt, timeout, etichetta, MODELLO_SCRITTURA[1]))
    if not dati:        # risposta che non si legge come JSON: una seconda richiesta, più esplicita, prima di arrendersi
        motori.registro().warning("Divulgazione: %s, risposta non leggibile come JSON: riprovo una volta", etichetta)
        dati = _json(chiedi_testo(motore, prompt + "\n\nATTENZIONE: la risposta deve essere SOLO l'oggetto JSON valido, "
                                  "senza testo prima o dopo; dentro le stringhe le virgolette doppie vanno scritte \\\" e "
                                  "gli a capo \\n.", timeout, etichetta + " · secondo tentativo", MODELLO_SCRITTURA[1]))
    return dati


def _indicazioni(testo: str) -> str:
    """Le indicazioni che Andrea scrive per un post («concentrati sull'assenso»): vengono prima delle altre."""
    testo = _pulisci(testo, 1300)
    return f"\nINDICAZIONI DI ANDREA PER QUESTO POST (hanno la precedenza)\n{testo}\n" if testo else ""


def _compito(rubrica: str, tema: str = "") -> str:
    r = RUBRICHE.get(rubrica) or RUBRICHE["singolo"]
    return ("\n\nCOMPITO\n" + f"Rubrica «{r['nome']}»: " + r["compito"].replace("{tema}", tema or "il tema") + "\n"
            + (ESEMPIO if r["esempio"] else ""))


def scrivi(c: dict, motore=None, rubrica: str = "singolo", indicazioni: str = "") -> dict:
    """Testo del carosello per un articolo: copertina, slide, «In pratica», didascalia, hashtag."""
    motore = motore or _motore()
    pref = preferenze()
    materiale, fonte = _materiale(c)
    solo_abstract = fonte == "solo abstract"
    prompt = (
        f"Titolo: {c['titolo']}\nAutori: {', '.join(c['autori'][:6]) or 'non indicati'}\n"
        f"Rivista: {c['rivista'] or 'non indicata'} ({c.get('anno') or 's.d.'})\n\n<documento>\n{materiale}\n</documento>\n\n"
        "FORMATO_JSON_DIVULGA_POST. Scrivi in italiano un carosello Instagram divulgativo su questo articolo per il "
        f"profilo di Andrea, analista del comportamento in formazione. Pubblico: {pref['pubblico']}. "
        + _compito(rubrica) + regole() + STRUTTURA
        + master.blocco_prompt(f"{c['titolo']} {c.get('abstract') or ''} {indicazioni}") + _indicazioni(indicazioni)
        + "\nNumeri di partecipanti e risultati solo se presenti; se lo studio ha pochi partecipanti dillo. "
        + ("Hai solo l'abstract: resta sulle informazioni dell'abstract e non inventare dettagli della procedura. "
           if solo_abstract else "")
        + "\n\nFORMATO\nRispondi SOLO con un oggetto JSON valido con questi campi: " + formato_uscita()
    )
    dati = _chiedi(motore, prompt, 1200, f"divulgazione · {RUBRICHE[rubrica]['nome']} · {c['titolo'][:50]}")
    return {**_testo_post(dati, motore), "basato_su": fonte}


def _testo_post(dati: dict, motore) -> dict:
    slide = [_slide_pulita(s) for s in dati.get("slide") or [] if isinstance(s, dict) and (s.get("titolo") or s.get("testo"))][:MAX_SLIDE]
    if not dati.get("gancio") or not slide:
        raise ErroreMotore("altro", "Claude non ha scritto il carosello nel formato atteso: riprova.",
                           (str(dati) or "risposta vuota")[:500])
    hashtag = []
    for h in dati.get("hashtag") or []:
        h = re.sub(r"[^\w]", "", str(h).lstrip("#"))
        if h and h.lower() not in {x.lower() for x in hashtag}:
            hashtag.append(h)
    return {"idea": _pulisci(dati.get("idea"), 300),
            "gancio": _pulisci(dati["gancio"], MAX_GANCIO), "sottotitolo": _pulisci(dati.get("sottotitolo"), MAX_SOTTOTITOLO),
            "slide": slide, "in_pratica": _testo_slide(dati.get("in_pratica"), MAX_CHIUSURA),
            **({"titolo_chiusura": dati["titolo_chiusura"]} if dati.get("titolo_chiusura") in CHIUSURE else {}),
            **{k: dati[k] for k in ("simbolo", "simbolo_pratica") if dati.get(k) in simboli()},
            "didascalia": str(dati.get("didascalia") or "").strip()[:2000], "hashtag": hashtag[:15],
            "motore": motore.nome}


def _nuovo_post(c: dict, testo: dict, perche: str, colore: str, rubrica: str = "singolo") -> dict:
    return {"id": uuid.uuid4().hex[:8], "stato": "bozza", "colore": colore, "perche": perche, "creato": _ora(),
            "rubrica": rubrica, "layout": RUBRICHE[rubrica]["layout"],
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


def cerca_in_libreria_per_parole(parole: list[str], massimo: int = 15) -> list[dict]:
    """Articoli della libreria che parlano di un tema: titolo, abstract o tag contengono una delle parole."""
    punti: dict[str, tuple[int, dict]] = {}
    for parola in parole[:8]:
        parola = parola.strip()
        if len(parola) < 3:
            continue
        for a in lib.cerca_articoli(testo=parola) + lib.cerca_articoli(tags=[parola]):
            n, _ = punti.get(a["uid"], (0, a))
            punti[a["uid"]] = (n + 1, a)
    righe = sorted(punti.values(), key=lambda x: (-x[0], not x[1].get("ha_riassunto"), -(x[1].get("year") or 0)))
    return [{**_da_risultato(a), "uid": a["uid"]} for _, a in righe if a.get("abstract") or a.get("ha_riassunto")][:massimo]


def novita_recenti(giorni: int = 30) -> list[dict]:
    import report
    import tag as tg
    out, visti = [], set()
    scelti = tg.interessi()["tag"]
    for r in report.elenco_report():
        try:
            if (date.today() - date.fromisoformat(r["data"])).days > giorni:
                break
        except ValueError:
            continue
        for x in (report.leggi_report(r["data"]) or {}).get("articoli") or []:
            if x.get("abstract") and x.get("doi") not in visti:
                visti.add(x.get("doi"))
                a = _da_risultato({**x, "journal": x.get("rivista") or x.get("journal")})
                a["interessi"] = bool(x.get("interessi")) or tg.corrisponde_testo(f"{x['title']} {x['abstract']}", scelti)
                out.append(a)
    out.sort(key=lambda a: not a.pop("interessi"))
    return out[:MAX_DEL_GRUPPO]


def letture_recenti(giorni: int = 21) -> list[dict]:
    import liste
    out = []
    for a in liste.letti():
        quando = a.get("quando")
        if isinstance(quando, datetime) and (datetime.now() - quando).days > giorni:
            continue
        out.append({**_da_risultato(a), "uid": a["uid"]})
    return out[:10]


def scegli_tema(rubrica: str, argomento: str, motore) -> tuple[str, list[str]]:
    """Per le rubriche a tema: il tema (quello scritto da Andrea o uno proposto da Claude) e le parole chiave
    in inglese per cercarne le fonti in libreria."""
    import tag as tg
    r = RUBRICHE[rubrica]
    gia = sorted(_temi_usati(rubrica))[-30:]
    prompt = (
        "FORMATO_JSON_DIVULGA_TEMA. Andrea è un analista del comportamento e cura il profilo Instagram divulgativo. "
        f"Rubrica «{r['nome']}»: {r['descrizione']} "
        + (f"Il tema di questo post è «{argomento}». " if argomento else
           "Proponi tu il tema del prossimo post: concreto, utile, diverso da quelli già trattati"
           + (f" ({'; '.join(gia)})" if gia else "") + ". Interessi di Andrea: "
           + (", ".join(tg.interessi()["tag"]) or "analisi del comportamento applicata") + ". ")
        + "Rispondi SOLO con un oggetto JSON valido: {\"tema\": \"il tema in italiano, al massimo 6 parole\", "
          "\"parole\": [3-6 parole chiave in inglese e in italiano per cercare articoli su questo tema]}")
    dati = _chiedi(motore, prompt, 300, f"divulgazione · tema · {r['nome']}", scrittura=False)
    tema = argomento or _pulisci(dati.get("tema"), 80)
    if not tema:
        raise ErroreMotore("altro", "Claude non ha proposto un tema: riprova.", str(dati)[:300])
    parole = [_pulisci(x, 60) for x in dati.get("parole") or [] if str(x).strip()][:6]
    return tema, parole or [tema]


def _temi_usati(rubrica: str) -> set[str]:
    out = set()
    for f in cartella().glob("*-W*.json"):
        for x in (leggi(f.stem) or {}).get("post") or []:
            if rubrica_di(x) == rubrica and x.get("stato") not in ("da_scegliere", "da_scrivere"):
                out.add(x["articolo"].get("titolo") or "")
    return out - {""}


def articoli_del_gruppo(g: dict, minimo: int = MIN_GRUPPO) -> tuple[str, list[dict]]:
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
    elif tipo == "rubrica":            # un tema libero: cerco in libreria con le parole chiave preparate da Claude
        arts = cerca_in_libreria_per_parole([str(x) for x in g.get("parole") or []] or [str(valore)])
        nome = str(valore)
    elif tipo == "uscite":
        arts = novita_recenti(30)
        nome = "Le uscite del mese"
    elif tipo == "letture":
        arts = letture_recenti(21)
        nome = "Cosa sto studiando"
    else:
        raise NonSiPuo("Gruppo non valido")
    for a in arts:                       # se è in libreria lo riconosco, per usare il riassunto
        if not a["uid"] and a["doi"]:
            a["uid"] = lib.esiste_duplicato(a["doi"], None) or ""
            if a["uid"] and not lib.articolo(a["uid"]):
                a["uid"] = lib.uid_da_cartella(a["uid"]) or ""
    arts = [a for a in arts if a["titolo"] and (a["abstract"] or a["uid"])]
    if len(arts) < minimo:
        if tipo == "letture":
            raise NonSiPuo("Nelle ultime tre settimane non hai finito letture nello Studio: niente «Cosa sto studiando».")
        if tipo == "uscite":
            raise NonSiPuo("Nell'ultimo mese non ci sono novità dalle riviste con l'abstract.")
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


def scrivi_gruppo(nome: str, arts: list[dict], motore=None, rubrica: str = "argomento",
                  indicazioni: str = "") -> tuple[dict, list[dict]]:
    """Carosello su più articoli (sintesi, rubriche a tema, uscite, letture), con le fonti numerate.
    `arts` può essere vuoto per le rubriche a tema senza fonti in libreria: allora niente citazioni.
    Ritorna (testo, articoli usati in ordine)."""
    motore = motore or _motore()
    pref = preferenze()
    voci = [f"N: {i}\nTitolo: {a['titolo']}\nAutori: {', '.join(a['autori'][:4]) or 'n.d.'}\n"
            f"Rivista: {a['rivista'] or 'n.d.'} ({a.get('anno') or 's.d.'})\n{_scheda_breve(a)}" for i, a in enumerate(arts, 1)]
    fonti = ("Quando una frase si basa su un articolo, cita il suo numero N tra parentesi quadre, per esempio [2] o "
             "[1, 4]: usa solo i numeri dell'elenco. " if arts else
             "Non hai articoli della libreria su questo tema: non citare fonti, resta su conoscenze consolidate e "
             "generali dell'analisi del comportamento e sii prudente. ")
    prompt = (
        ("<documento>\n" + "\n\n".join(voci) + "\n</documento>\n\n" if arts else "")
        + f"FORMATO_JSON_DIVULGA_GRUPPO. Tema: «{nome}». Scrivi in italiano un carosello Instagram per il profilo di "
        f"Andrea, analista del comportamento in formazione. Pubblico: {pref['pubblico']}. " + _compito(rubrica, nome)
        + regole() + STRUTTURA + "\nFONTI\n" + fonti + "\n"
        + master.blocco_prompt(" ".join([nome, indicazioni, *(a["titolo"] for a in arts[:12])])) + _indicazioni(indicazioni)
        + "\nFORMATO\nRispondi SOLO con un oggetto JSON valido con: "
        "\"usati\": i numeri N degli articoli citati, in ordine di importanza (vuoto se non ne citi); "
        "\"tema\": il tema del post, al massimo 6 parole; " + formato_uscita()
    )
    dati = _chiedi(motore, prompt, 1200, f"divulgazione · {RUBRICHE[rubrica]['nome']} · {nome[:50]}")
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
    if not usati and RUBRICHE[rubrica]["fonte"] in ("gruppo", "scelti", "uscite", "letture"):
        usati = list(range(1, min(4, len(arts)) + 1))     # senza citazioni: i primi del gruppo come fonti
    usati = usati[:8]
    mappa = {n: k for k, n in enumerate(usati, 1)}
    for sl in dati.get("slide") or []:
        if isinstance(sl, dict):
            sl["testo"] = _rinumera(str(sl.get("testo") or ""), mappa)
    testo = _testo_post(dati, motore)
    testo["basato_su"] = "riassunti e abstract" if arts else "senza fonti"
    testo["tema"] = _pulisci(dati.get("tema"), 60)
    return testo, [{k: arts[n - 1].get(k) for k in ("uid", "doi", "titolo", "autori", "anno", "rivista")} for n in usati]


def _nuovo_post_gruppo(g: dict, nome: str, testo: dict, usati: list[dict], perche: str, colore: str,
                       rubrica: str = "argomento") -> dict:
    tema = testo.pop("tema", "")
    if g.get("tipo") == "scelti" and not g.get("nome"):
        nome = tema or nome
    anni = [a["anno"] for a in usati if a.get("anno")]
    periodo = (f"{min(anni)}–{max(anni)}" if min(anni) != max(anni) else str(anni[0])) if anni else ""
    return {"id": uuid.uuid4().hex[:8], "tipo": "gruppo", "stato": "bozza", "colore": colore, "perche": perche,
            "creato": _ora(), "rubrica": rubrica, "layout": RUBRICHE[rubrica]["layout"],
            "gruppo": {**g, "nome": nome}, "articoli": usati,
            "articolo": {"fonte": "gruppo", "uid": "", "doi": "", "titolo": nome, "autori": [],
                         "anno": periodo, "rivista": f"{len(usati)} studi" if usati else ""}, **testo}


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


def fonte_procedura(argomento: str, escludi: set[str]) -> dict:
    """Un articolo della libreria con una procedura: prima quelli con la scheda procedura, poi quelli letti."""
    righe = lib.cerca_articoli(testo=argomento) if argomento else lib.cerca_articoli(con_scheda=True)
    righe = [a for a in righe if not a.get("da_procurare") and a["uid"] not in escludi]
    righe.sort(key=lambda a: (not a.get("ha_scheda"), not a.get("ha_riassunto"), -(a.get("year") or 0)))
    if not righe and not argomento:
        import liste
        righe = [a for a in liste.letti() if a["uid"] not in escludi and not a.get("da_procurare")]
    if not righe:
        raise NonSiPuo("Non trovo in libreria un articolo con il PDF per la «Procedura in pillole»"
                       + (f" su «{argomento}»." if argomento else ": estrai una scheda procedura da un articolo."))
    return _articolo_da_libreria(righe[0], "procedura")


def scrivi_rubrica(rubrica: str, argomento: str = "", motore=None, gruppo: tuple | None = None,
                   indicazioni: str = "") -> dict:
    """Scrive un post di una rubrica (tutte tranne «singolo» e «scelti», che passano dai candidati o dalla scelta).
    `gruppo`: per «argomento», (spec, nome, articoli) già scelti. Ritorna il post (senza colore né posto nel piano)."""
    motore = motore or _motore()
    r = RUBRICHE[rubrica]
    if r["fonte"] == "procedura":
        c = fonte_procedura(argomento, {x for x in _usati_in_rubrica("procedura")})
        return _nuovo_post(c, scrivi(c, motore, "procedura", indicazioni), "Dalla tua libreria", "", "procedura")
    if r["fonte"] == "gruppo":
        spec, nome, arts = gruppo or (spec_argomento(argomento), *articoli_del_gruppo(spec_argomento(argomento)))
    elif r["fonte"] == "tema":
        tema, parole = scegli_tema(rubrica, argomento, motore)
        spec = {"tipo": "rubrica", "valore": tema, "parole": parole}
        nome, arts = articoli_del_gruppo(spec, minimo=0)
    elif r["fonte"] in ("uscite", "letture"):
        spec = {"tipo": r["fonte"]}
        nome, arts = articoli_del_gruppo(spec, minimo=1)
    else:
        raise NonSiPuo("Rubrica non valida")
    testo, usati = scrivi_gruppo(nome, arts, motore, rubrica, indicazioni)
    perche = ("Tema scelto da te" if argomento else "Tema proposto da Claude") if r["fonte"] == "tema" else ""
    return _nuovo_post_gruppo(spec, nome, testo, usati, perche, "", rubrica)


def _usati_in_rubrica(rubrica: str) -> set[str]:
    out = set()
    for f in cartella().glob("*-W*.json"):
        for x in (leggi(f.stem) or {}).get("post") or []:
            if rubrica_di(x) == rubrica and x["articolo"].get("uid"):
                out.add(x["articolo"]["uid"])
    return out


def _numera(s: dict, post: dict) -> None:
    """Numero progressivo della rubrica (N°), contando tutte le settimane. Nelle bozze niente numero (salvo le
    serie, che hanno quello dell'episodio): lo prende quando lo programmi in una settimana."""
    if post.get("numero") or post.get("stato") in VUOTI:
        return
    if s.get("id") in CONTENITORI and not post.get("serie"):
        return
    if post.get("serie") and isinstance(post.get("episodio"), int):
        post["numero"] = post["episodio"] + 1
        return
    rubrica = rubrica_di(post)
    altri = [x for f in cartella().glob("*-W*.json") if f.stem != s["id"] for x in (leggi(f.stem) or {}).get("post") or []]
    massimo = max([0, *(x.get("numero") or 0 for x in [*altri, *s["post"]] if rubrica_di(x) == rubrica and not x.get("serie"))])
    post["numero"] = massimo + 1


def aggiungi_rubrica(sid: str, rubrica: str, argomento: str = "", avanzamento=None, sostituisci: str | None = None) -> dict:
    if rubrica not in RUBRICHE or RUBRICHE[rubrica]["fonte"] in ("articolo", "scelti"):
        raise NonSiPuo("Rubrica non valida")
    if avanzamento:
        avanzamento(0.2, f"Claude prepara «{RUBRICHE[rubrica]['nome']}»…")
    post = _metti(sid, scrivi_rubrica(rubrica, argomento), None, sostituisci)
    if avanzamento:
        avanzamento(1, "Fatto")
    return {"settimana": sid, "post": post["id"]}


def _metti(sid: str, post: dict, slot: int | None, sostituisci: str | None = None) -> dict:
    """Mette il post nella settimana: al posto di `sostituisci` (id), oppure in fondo."""
    with _blocco:
        s = leggi(sid) or {"id": sid, "creata": _ora(), "post": [], "candidati": [], "errori": []}
        presi = {p.get("colore") for p in s["post"] if p["id"] != sostituisci}
        if not post.get("colore"):
            post["colore"] = next((c for c in COLORI if c not in presi), COLORI[len(s["post"]) % len(COLORI)])
        if slot is not None:
            post["slot"] = slot
            piano = piano_di(sid)
            if slot < len(piano):
                post["giorno"] = piano[slot]["giorno"]
        _numera(s, post)
        if sostituisci and any(p["id"] == sostituisci for p in s["post"]):
            vecchio = _trova(s, sostituisci)
            post["id"], post["slot"], post["giorno"] = vecchio["id"], vecchio.get("slot"), vecchio.get("giorno")
            post["colore"] = vecchio.get("colore") or post["colore"]
            s["post"] = [post if p["id"] == sostituisci else p for p in s["post"]]
        else:
            s["post"].append(post)
        _scrivi(s)
    return post


def aggiungi_gruppo(sid: str, g: dict, avanzamento=None, sostituisci: str | None = None, indicazioni: str = "") -> dict:
    """Post di sintesi su un argomento (raccolta, tema, ricerca) o su articoli scelti da Andrea."""
    if not _valido(sid):
        raise NonSiPuo("Settimana non valida")
    if avanzamento:
        avanzamento(0.1, "Raccolgo gli articoli…")
    nome, arts = articoli_del_gruppo(g)
    motore = _motore()
    if avanzamento:
        avanzamento(0.3, f"{motore.nome} legge {len(arts)} articoli e scrive la sintesi…")
    testo, usati = scrivi_gruppo(nome, arts, motore, indicazioni=indicazioni)
    post = _nuovo_post_gruppo(g, nome, testo, usati, "Scelto da te", "")
    if indicazioni.strip():
        post["indicazioni"] = _pulisci(indicazioni, 600)
    post = _metti(sid, post, None, sostituisci)
    if avanzamento:
        avanzamento(1, "Fatto")
    return {"settimana": sid, "post": post["id"]}


def aggiungi_scelti(sid: str, uids: list[str], avanzamento=None, sostituisci: str | None = None,
                    indicazioni: str = "") -> dict:
    """Articoli scelti da Andrea: uno = post sull'articolo (testo completo), due o più = sintesi."""
    uids = [u for u in dict.fromkeys(str(u) for u in uids) if lib.articolo(u)]
    if not uids:
        raise NonSiPuo("Scegli almeno un articolo della libreria.")
    if len(uids) > 1:
        return aggiungi_gruppo(sid, {"tipo": "scelti", "valore": uids[:MAX_DEL_GRUPPO]}, avanzamento, sostituisci,
                               indicazioni)
    c = _articolo_da_libreria(lib.articolo(uids[0]), "scelto")
    if avanzamento:
        avanzamento(0.3, "Claude legge l'articolo e scrive il carosello…")
    post = _nuovo_post(c, scrivi(c, _motore(), indicazioni=indicazioni), "Scelto da te", "")
    if indicazioni.strip():
        post["indicazioni"] = _pulisci(indicazioni, 600)
    post = _metti(sid, post, None, sostituisci)
    if avanzamento:
        avanzamento(1, "Fatto")
    return {"settimana": sid, "post": post["id"]}


def _segnaposto(slot: int, giorno: int, colore: str) -> dict:
    """Un post «articoli che scegli tu» del piano: aspetta che Andrea scelga."""
    return {"id": uuid.uuid4().hex[:8], "slot": slot, "giorno": giorno, "tipo": "scelti", "stato": "da_scegliere",
            "colore": colore, "creato": _ora(), "articolo": {"fonte": "scelto", "titolo": "", "autori": []},
            "gancio": "", "sottotitolo": "", "slide": [], "in_pratica": "", "didascalia": "", "hashtag": []}


def prepara(sid: str | None = None, avanzamento=None, solo_da_scrivere: bool = False) -> dict:
    """Prepara la settimana seguendo il piano editoriale. Rifà solo le bozze: i post approvati, quelli sugli
    articoli scelti da Andrea e quelli aggiunti a mano restano. `solo_da_scrivere`: scrive solo i post ancora
    vuoti («Scrivi tutti i post»), le bozze restano come sono."""
    sid = sid or settimana_di()
    piano = piano_risolto(sid)
    with _blocco:
        vecchia = leggi(sid) or {}
        vecchi = vecchia.get("post") or []
        extra = [p for p in vecchi if p.get("slot") is None]
        tenuti = {p["slot"]: p for p in vecchi if p.get("slot") is not None and p["slot"] < len(piano)
                  and (p.get("stato") in ("approvato", "pubblicato") or (piano[p["slot"]]["tipo"] == "scelti")
                       or (solo_da_scrivere and p.get("stato") != "da_scrivere"))}
        escludi = _gia_usati(tranne=sid) | {k for p in [*tenuti.values(), *extra] if p.get("tipo") != "gruppo"
                                            for k in (p["articolo"].get("doi"), p["articolo"].get("uid")) if k}
    da_fare = [i for i in range(len(piano)) if i not in tenuti]
    if not da_fare:
        raise NonSiPuo("Non c'è nessun post da scrivere: le bozze si riscrivono una per una dal tasto Claude."
                       if solo_da_scrivere else
                       "I post del piano di questa settimana sono già tutti approvati o scelti da te.")
    if avanzamento:
        avanzamento(0.05, "Guardo il piano editoriale e raccolgo gli articoli…")
    errori, argomenti, singoli, rubriche = [], [], [], []
    usati_arg = _gruppi_recenti(tranne=sid) | {p["gruppo"].get("nome") for p in [*tenuti.values(), *extra] if p.get("gruppo")}
    for i in da_fare:
        v = piano[i]
        if v["tipo"] == "singolo":
            singoli.append(i)
        elif v["tipo"] not in ("argomento", "scelti"):
            rubriche.append(i)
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
    if cands or argomenti or rubriche:
        motore = _motore()
        scelte = []
        if cands:
            if avanzamento:
                avanzamento(0.15, f"{motore.nome} sceglie {len(singoli)} articoli tra {len(cands)}…")
            scelte = scegli(cands, len(singoli), motore)
        if avanzamento:
            avanzamento(0.35, f"{motore.nome} scrive {len(scelte) + len(argomenti) + len(rubriche)} caroselli…")
        lavori = [(singoli[k], "s", sc, (lambda sc=sc: scrivi(cands[sc["n"]], motore))) for k, sc in enumerate(scelte)]
        lavori += [(i, "p", None, (lambda g=g: scrivi_rubrica("argomento", "", motore, g))) for i, g in argomenti]
        lavori += [(i, "p", None, (lambda i=i: scrivi_rubrica(piano[i]["tipo"], piano[i]["argomento"], motore)))
                   for i in rubriche]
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
                post = t
                post["colore"] = next(colori)
                if piano[i]["tipo"] == "argomento":
                    post["perche"] = ("Argomento del piano editoriale" if spec_argomento(piano[i]["argomento"]) else
                                      "Una raccolta dei tuoi interessi che non raccontavi da un po'.")
            post["slot"], post["giorno"] = i, piano[i]["giorno"]
            if isinstance(piano[i].get("episodio"), int):
                post["serie"], post["episodio"] = piano[i]["serie"], piano[i]["episodio"]
            nuovi[i] = post
        if len(nuovi) == len(segnaposti) and not segnaposti:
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
        for i in sorted(nuovi):
            _numera(s, nuovi[i])
        _scrivi(s)
    if avanzamento:
        avanzamento(1, "Fatto")
    return {"settimana": sid, "post": len(s["post"]), "errori": errori}


# --------------------------------------------------------------------------- #
# Settimana gestita a mano: prima i post vuoti, poi Claude li scrive uno alla volta
# --------------------------------------------------------------------------- #
# Andrea (14/12): con Opus si spende di più, quindi niente preparazione automatica e più controllo. «Prepara la
# settimana» mette un riquadro vuoto per ogni post del piano, senza chiamare Claude; in ognuno Andrea sceglie
# l'articolo, l'argomento o il tema, scrive le sue indicazioni e fa scrivere quel post solo.

def _da_scrivere(slot: int, v: dict, colore: str) -> dict:
    return {"id": uuid.uuid4().hex[:8], "slot": slot, "giorno": v["giorno"], "tipo": "slot", "stato": "da_scrivere",
            "rubrica": v["tipo"], "argomento": v.get("argomento") or "", "colore": colore, "creato": _ora(),
            **({"serie": v["serie"], "episodio": v["episodio"]} if isinstance(v.get("episodio"), int) else {}),
            "articolo": {"fonte": "", "titolo": "", "autori": []},
            "gancio": "", "sottotitolo": "", "slide": [], "in_pratica": "", "didascalia": "", "hashtag": []}


def imposta(sid: str | None = None) -> dict:
    """Mette nella settimana un post vuoto per ogni voce del piano che non ha ancora il suo post. Non usa Claude."""
    sid = sid or settimana_di()
    piano = piano_risolto(sid)
    with _blocco:
        vecchia = leggi(sid) or {}
        vecchi = vecchia.get("post") or []
        presenti = {p["slot"] for p in vecchi if p.get("slot") is not None and p["slot"] < len(piano)}
        mancanti = [i for i in range(len(piano)) if i not in presenti]
        if not mancanti:
            raise NonSiPuo("Tutti i post del piano di questa settimana ci sono già.")
        cands = vecchia.get("candidati") or []
        if any(piano[i]["tipo"] == "singolo" for i in mancanti):
            escludi = _gia_usati(tranne=sid) | {k for p in vecchi if p.get("tipo") not in ("gruppo", "slot")
                                                for k in (p["articolo"].get("doi"), p["articolo"].get("uid")) if k}
            cands = candidati(lunedi(sid) + timedelta(days=6) if sid != settimana_di() else None, escludi) or cands
        presi = {p.get("colore") for p in vecchi}
        colori = iter([c for c in COLORI if c not in presi] + COLORI * 2)
        nuovi = [(_segnaposto(i, piano[i]["giorno"], next(colori)) if piano[i]["tipo"] == "scelti"
                  else _da_scrivere(i, piano[i], next(colori))) for i in mancanti]
        tutti = sorted([*vecchi, *nuovi], key=lambda p: (p.get("slot") is None, p.get("slot") or 0))
        s = {"id": sid, "creata": vecchia.get("creata") or _ora(), "post": tutti, "candidati": cands[:20],
             "errori": [] if cands or not any(piano[i]["tipo"] == "singolo" for i in mancanti) else
             ["Per i post su un articolo singolo non ho candidati: servono letture terminate nello Studio o novità "
              "dalle riviste con l'abstract (ultime due settimane)."]}
        _scrivi(s)
    return {"settimana": sid, "post": len(nuovi)}


def scrivi_slot(sid: str, pid: str, scelta: dict, avanzamento=None) -> dict:
    """Scrive un solo post vuoto: un riquadro del piano o un'idea delle bozze. `scelta`: {"candidato": indice o None
    (lo sceglie Claude), "argomento": "tag|Nome"… o "" (lo sceglie Postilla), "tema": testo o "" (lo propone Claude),
    "uids": articoli della libreria scelti da Andrea, "indicazioni": testo}."""
    s = leggi(sid)
    if not s:
        raise NonSiPuo("Settimana non trovata")
    p = _trova(s, pid)
    if p.get("stato") not in ("da_scrivere", "idea"):
        raise NonSiPuo("Questo post è già scritto: per cambiarlo usa «Chiedi una modifica» o «Riscrivi».")
    rub = p.get("rubrica") if p.get("rubrica") in RUBRICHE else "singolo"
    ind = str(scelta["indicazioni"] if "indicazioni" in scelta else p.get("indicazioni") or "")
    appunto = _pulisci(p.get("appunto"), 600)
    per_claude = "\n".join(x for x in (ind.strip(), f"L'idea di Andrea per questo post: {appunto}" if appunto else "") if x)
    uids = [u for u in dict.fromkeys(str(u) for u in (scelta.get("uids") or p.get("uids") or [])) if lib.articolo(u)]
    motore = _motore()
    usato = None
    if avanzamento:
        avanzamento(0.2, f"{motore.nome} (Opus) legge le fonti e scrive il post…")
    fonte_rub = RUBRICHE[rub]["fonte"]
    if uids and len(uids) == 1 and fonte_rub in ("articolo", "procedura", "scelti"):
        c = _articolo_da_libreria(lib.articolo(uids[0]), "scelto")
        r1 = "procedura" if fonte_rub == "procedura" else rub if fonte_rub == "articolo" else "singolo"
        post = _nuovo_post(c, scrivi(c, motore, r1, per_claude), "Scelto da te", p["colore"], r1)
    elif uids:
        g = {"tipo": "scelti", "valore": uids[:MAX_DEL_GRUPPO]}
        if p.get("argomento") and "|" not in p["argomento"]:
            g["nome"] = _pulisci(p["argomento"], 80)
        rg = rub if fonte_rub in ("tema", "gruppo", "uscite", "letture") else "argomento"
        nome, arts = articoli_del_gruppo(g, minimo=1)
        testo, usati = scrivi_gruppo(g.get("nome") or nome, arts, motore, rg, per_claude)
        post = _nuovo_post_gruppo(g, g.get("nome") or nome, testo, usati, "Articoli scelti da te", p["colore"], rg)
    elif fonte_rub == "articolo":
        cands = s.get("candidati") or []
        if not cands and sid in CONTENITORI:
            raise NonSiPuo("Scegli dalla libreria l'articolo da raccontare.")
        try:
            k = int(scelta["candidato"]) if str(scelta.get("candidato", "")).isdigit() else None
            c, perche = (cands[k], "Scelto da te") if k is not None else (None, "")
        except IndexError:
            raise NonSiPuo("Articolo non trovato tra i candidati")
        if c is None:
            if not cands:
                raise NonSiPuo("Non ho articoli candidati: servono letture terminate nello Studio o novità dalle riviste.")
            sc = scegli(cands, 1, motore)[0]
            c, perche = cands[sc["n"]], sc["perche"]
        post, usato = _nuovo_post(c, scrivi(c, motore, rub, ind), perche, p["colore"], rub), c
    elif RUBRICHE[rub]["fonte"] == "gruppo":
        spec = spec_argomento(str(scelta.get("argomento") if "argomento" in scelta else p.get("argomento") or ""))
        g = (spec, *articoli_del_gruppo(spec)) if spec else scegli_argomento_auto(_gruppi_recenti(tranne=sid))
        if not g:
            raise NonSiPuo("Nessuna raccolta con almeno 3 articoli da raccontare: scegline una tu.")
        post = scrivi_rubrica("argomento", "", motore, g, per_claude)
        post["perche"] = "Argomento scelto da te" if spec else "Una raccolta dei tuoi interessi che non raccontavi da un po'."
    else:
        tema = re.sub(r"\s+", " ", str(scelta.get("tema") if "tema" in scelta else p.get("argomento") or "")).strip()[:120]
        post = scrivi_rubrica(rub, tema, motore, indicazioni=per_claude)
    post["colore"] = p["colore"]
    if ind.strip():
        post["indicazioni"] = _pulisci(ind, 600)
    with _blocco:
        s = leggi(sid)
        vecchio = _trova(s, pid)
        post.update({k: vecchio.get(k) for k in ("id", "slot", "giorno")})
        post.update({k: vecchio[k] for k in ("appunto", "variante_di", "da_settimana", "importato") if vecchio.get(k)})
        if vecchio.get("serie"):
            post.update({"serie": vecchio["serie"], "episodio": vecchio.get("episodio")})
        s["post"] = [post if x["id"] == pid else x for x in s["post"]]
        _numera(s, post)
        if usato:
            s["candidati"] = [x for x in s.get("candidati") or [] if x.get("titolo") != usato.get("titolo")]
        _scrivi(s)
    if avanzamento:
        avanzamento(1, "Fatto")
    return {"settimana": sid, "post": pid}


CAMPI_TESTO = ("idea", "gancio", "sottotitolo", "slide", "in_pratica", "didascalia", "hashtag")
# Quando Claude riscrive un post, quello che c'era prima non si perde: è nel ritaglio, nella copia e qui
TENERE_RISCRIVENDO = ("id", "slot", "giorno", "numero", "layout", "serie", "episodio", "importato", "variante_di",
                      "da_settimana", "appunto", "indicazioni", "revisioni", "versioni")


def _istantanea(p: dict) -> dict:
    return json.loads(json.dumps({k: p[k] for k in (*CAMPI_TESTO, "colore", "layout") if k in p}))


def _versione(p: dict, motivo: str, tipo: str = "claude") -> None:
    """Mette da parte il testo del post com'è adesso, per poterci tornare (banco del post, «Versioni»)."""
    if p.get("stato") in VUOTI or not p.get("slide"):
        return
    testo = _istantanea(p)
    vers = p.get("versioni") or []
    if vers and vers[-1].get("testo") == testo:
        return
    p["versioni"] = [*vers, {"il": _ora(), "motivo": motivo, "tipo": tipo, "testo": testo}][-MAX_VERSIONI:]


def _rimetti_bloccate(vecchie: list[dict], nuove: list[dict]) -> list[dict]:
    """Le slide bloccate da Andrea tornano identiche e al loro posto, qualunque cosa abbia scritto Claude."""
    ferme = [(i, x) for i, x in enumerate(vecchie or []) if x.get("bloccata")]
    if not ferme:
        return nuove
    titoli = {x.get("titolo") for _, x in ferme}
    out = [x for x in nuove if x.get("titolo") not in titoli]
    for i, x in ferme:
        out.insert(min(i, len(out)), x)
    return out[:MAX_SLIDE]


def revisiona(sid: str, pid: str, richiesta: str, avanzamento=None) -> dict:
    """«Chiedi una modifica»: Claude corregge il post com'è adesso (con le modifiche di Andrea) seguendo la sua
    richiesta, senza riscriverlo da capo né rileggere le fonti."""
    richiesta = _pulisci(richiesta, 6000)      # a 800 caratteri una scaletta lunga arrivava a Claude troncata
    if not richiesta:
        raise NonSiPuo("Scrivi cosa cambiare.")
    s = leggi(sid)
    if not s:
        raise NonSiPuo("Settimana non trovata")
    p = _trova(s, pid)
    if not p.get("slide"):
        raise NonSiPuo("Questo post non ha ancora un testo da modificare.")
    motore = _motore()
    if avanzamento:
        avanzamento(0.2, f"{motore.nome} (Opus) applica la modifica…")
    attuale = {k: p.get(k) for k in CAMPI_TESTO}
    bloccate = [i + 1 for i, x in enumerate(p.get("slide") or []) if x.get("bloccata")]
    n_fonti = len(p.get("articoli") or [])
    prompt = (
        "<documento>\n" + json.dumps(attuale, ensure_ascii=False, indent=1) + "\n</documento>\n\n"
        "FORMATO_JSON_DIVULGA_REVISIONE. Questo è un carosello Instagram già scritto per il profilo di Andrea, "
        f"analista del comportamento in formazione (pubblico: {preferenze()['pubblico']}). Andrea lo ha riletto e "
        f"chiede questa modifica:\n«{richiesta}»\n\nApplica la richiesta e lascia il resto com'è, salvo ciò che "
        "va adattato per coerenza. Non aggiungere fatti, numeri o studi che non sono già nel testo."
        + (f" I rimandi alle fonti tra parentesi quadre vanno da [1] a [{n_fonti}]: tienili e non crearne di nuovi."
           if n_fonti else "")
        + (" Le slide con \"bloccata\": true (numero " + ", ".join(map(str, bloccate)) + ") Andrea le ha già "
           "sistemate: restano identiche e al loro posto." if bloccate else "")
        + " Le slide restano quante sono, salvo che la richiesta chieda di aggiungerne, toglierne o dividerle."
        + regole() + "\nFORMATO\nRispondi SOLO con il carosello completo, come oggetto JSON valido con questi campi: "
        + formato_uscita(MAX_SLIDE))
    dati = _chiedi(motore, prompt, 900, f"divulgazione · modifica · {(p.get('gancio') or '')[:50]}")
    mappa = {i: i for i in range(1, n_fonti + 1)}      # rimandi a fonti che non ci sono: tolti
    for sl in dati.get("slide") or []:
        if isinstance(sl, dict):
            sl["testo"] = _rinumera(str(sl.get("testo") or ""), mappa)
    testo = _testo_post(dati, motore)
    vecchie = {(x.get("titolo") or ""): x.get("visivo") for x in p.get("slide") or []}
    for sl in testo["slide"]:          # il disegno scelto da Andrea resta sulla slide con lo stesso titolo
        if "visivo" not in sl and vecchie.get(sl["titolo"]):
            sl["visivo"] = vecchie[sl["titolo"]]
    with _blocco:
        s = leggi(sid)
        p = _trova(s, pid)
        _versione(p, f"Prima della modifica «{richiesta[:80]}»")
        testo["slide"] = _rimetti_bloccate(p.get("slide"), testo["slide"])
        p.update({k: testo[k] for k in CAMPI_TESTO if k in testo})
        p["revisioni"] = [*(p.get("revisioni") or []), {"richiesta": richiesta, "il": _ora()}][-10:]
        p["modificato"] = _ora()
        if p.get("stato") == "approvato":
            p["stato"] = "bozza"
        _scrivi(s)
    if avanzamento:
        avanzamento(1, "Fatto")
    return {"settimana": sid, "post": pid}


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


def rifai(sid: str, pid: str, candidato: int | None = None, avanzamento=None, indicazioni: str = "") -> dict:
    """Riscrive un post: sullo stesso articolo, o su un altro dei candidati (indice in s['candidati'])."""
    s = leggi(sid)
    if not s:
        raise NonSiPuo("Settimana non trovata")
    p = _trova(s, pid)
    if p.get("tipo") == "gruppo":
        if avanzamento:
            avanzamento(0.3, "Claude riscrive la sintesi…")
        rub = rubrica_di(p)
        nome, arts = articoli_del_gruppo(p["gruppo"], minimo=0 if RUBRICHE[rub]["fonte"] == "tema" else 1)
        testo, usati = scrivi_gruppo(nome, arts, _motore(), rub, indicazioni)
        with _blocco:
            s = leggi(sid)
            vecchio = _trova(s, pid)
            _versione(vecchio, "Prima di riscriverlo da capo")
            nuovo = {**_nuovo_post_gruppo(p["gruppo"], nome, testo, usati, vecchio.get("perche", ""), vecchio["colore"], rub),
                     **{k: vecchio.get(k) for k in ("id", "slot", "giorno", "numero", "layout")},
                     **{k: vecchio[k] for k in TENERE_RISCRIVENDO if vecchio.get(k)}}
            nuovo["slide"] = _rimetti_bloccate(vecchio.get("slide"), nuovo["slide"])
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
    rub = rubrica_di(p)
    testo = scrivi(c, _motore(), rub, indicazioni)
    with _blocco:
        s = leggi(sid)
        vecchio = _trova(s, pid)
        _versione(vecchio, "Prima di riscriverlo da capo" if candidato is None else "Prima di cambiare articolo")
        nuovo = _nuovo_post(c, testo, vecchio.get("perche", "") if candidato is None else "Scelto da te", vecchio["colore"], rub)
        nuovo.update({k: vecchio.get(k) for k in ("id", "slot", "giorno", "numero", "layout")})
        nuovo.update({k: vecchio[k] for k in TENERE_RISCRIVENDO if vecchio.get(k)})
        if candidato is None:
            nuovo["slide"] = _rimetti_bloccate(vecchio.get("slide"), nuovo["slide"])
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
        prima = {k: p.get(k) for k in CAMPI_TESTO} if p.get("motore") and p.get("stato") not in VUOTI else None
        if any(k in d for k in CAMPI_TESTO):
            ult = (p.get("versioni") or [{}])[-1]
            if ult.get("tipo") != "mano" or _piu_vecchio_di(ult.get("il"), minuti=30):
                _versione(p, "Prima delle tue correzioni", "mano")
        for campo, massimo in (("appunto", 600), ("indicazioni", 600)):
            if campo in d:
                p[campo] = _pulisci(d[campo], massimo)
        if p.get("stato") in VUOTI:          # un'idea o un riquadro vuoto: rubrica, tema e articoli scelti
            if d.get("rubrica") in RUBRICHE:
                p["rubrica"] = d["rubrica"]
            if "argomento" in d:
                p["argomento"] = _pulisci(d["argomento"], 120)
            if isinstance(d.get("uids"), list):
                p["uids"] = [u for u in dict.fromkeys(str(x) for x in d["uids"]) if lib.articolo(u)][:MAX_DEL_GRUPPO]
        for campo, massimo in (("gancio", MAX_GANCIO), ("sottotitolo", MAX_SOTTOTITOLO), ("idea", 300)):
            if campo in d:
                p[campo] = _pulisci(d[campo], massimo)
        if "in_pratica" in d:                         # con gli a capo: la sintesi da salvare è un elenco (27/12)
            p["in_pratica"] = _testo_slide(d["in_pratica"], MAX_CHIUSURA)
        for campo in ("obiettivo", "struttura"):          # il percorso scelto per il post (strutture.py)
            if campo in d:
                p[campo] = _pulisci(d[campo], 60)
        if "didascalia" in d:
            p["didascalia"] = str(d["didascalia"] or "").strip()[:2200]
        if "hashtag" in d:
            voci = d["hashtag"] if isinstance(d["hashtag"], list) else re.split(r"[\s,]+", str(d["hashtag"] or ""))
            p["hashtag"] = [h for h in (re.sub(r"[^\w]", "", str(x).lstrip("#")) for x in voci) if h][:30]
        if "slide" in d and isinstance(d["slide"], list):
            # una scheda vuota resta se ha già il suo id: è appena stata aggiunta dal banco e si sta per scrivere
            slide = [_slide_pulita(x) for x in d["slide"]
                     if isinstance(x, dict) and (x.get("titolo") or x.get("testo") or x.get("nota")
                                                 or ID_SCHEDA.fullmatch(str(x.get("id") or "")))][:MAX_SLIDE]
            if not slide:
                raise NonSiPuo("Serve almeno una scheda con del testo.")
            import schede
            schede.assicura_id(slide)
            p["slide"] = slide
        if d.get("colore") in COLORI:
            p["colore"] = d["colore"]
        if d.get("layout") in LAYOUT:
            p["layout"] = d["layout"]
        elif d.get("layout") in LAYOUT_VECCHI:
            p["layout"] = LAYOUT_VECCHI[d["layout"]]
        for k in ("simbolo", "simbolo_pratica"):       # simbolo della copertina e della slide «In pratica»
            if k in d:
                if d[k] in simboli():
                    p[k] = d[k]
                else:
                    p.pop(k, None)
        if "titolo_chiusura" in d:           # «In pratica», «In sintesi» o «Da ricordare»
            if d["titolo_chiusura"] in CHIUSURE[1:]:
                p["titolo_chiusura"] = d["titolo_chiusura"]
            else:
                p.pop("titolo_chiusura", None)
        if "chiusura_scura" in d:            # la slide «In pratica» su fondo scuro: scelta per ogni carosello
            p["chiusura_scura"] = bool(d["chiusura_scura"])
        if "pillola_salva" in d:             # la pillola «Salvala per ripassare» sulla slide finale (c'è se non è False)
            p["pillola_salva"] = bool(d["pillola_salva"])
        if "stato" in d:
            if d["stato"] not in STATI:
                raise NonSiPuo("Stato non valido")
            p["stato"] = d["stato"]
            p[d["stato"] + "_il"] = _ora()
        p["modificato"] = _ora()
        _scrivi(s)
    if prima and any(k in d for k in CAMPI_TESTO):
        try:
            import voce
            voce.registra_post(prima, {k: p.get(k) for k in CAMPI_TESTO if k in d})
        except Exception:        # imparare lo stile non deve mai far fallire un salvataggio
            pass
    return p


def _piu_vecchio_di(quando: str | None, minuti: int) -> bool:
    try:
        return datetime.fromisoformat(str(quando)) < datetime.now() - timedelta(minutes=minuti)
    except ValueError:
        return True


def _al_cestino(p: dict, da: str) -> None:
    """Un post tolto resta nel cestino per 30 giorni (vedi bozze.py), salvo i riquadri ancora vuoti."""
    if p.get("stato") in ("da_scegliere", "da_scrivere") or (p.get("stato") != "idea" and not p.get("slide")):
        return
    c = leggi(CESTINO) or {"id": CESTINO, "creata": _ora(), "post": [], "candidati": [], "errori": []}
    c["post"] = [x for x in c["post"] if x["id"] != p["id"]] + [{**p, "cestinato_il": _ora(), "cestinato_da": da}]
    _scrivi(c)


def togli(sid: str, pid: str) -> None:
    if sid != CESTINO:               # un post già mandato a Metricool (o il suo reel, le sue storie) va prima fermato là
        import bozze
        bozze._ferma_su_metricool(sid, pid)
    with _blocco:
        s = leggi(sid)
        if not s:
            raise NonSiPuo("Settimana non trovata")
        p = _trova(s, pid)
        s["post"] = [x for x in s["post"] if x["id"] != pid]
        if p.get("tipo") != "gruppo" and sid not in CONTENITORI and p["articolo"].get("titolo"):
            s.setdefault("candidati", []).insert(0, {**p["articolo"], "abstract": _abstract_da_report(p["articolo"].get("doi"))})
        if sid != CESTINO:
            _al_cestino(p, sid)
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


def cognome_citato(nome: str) -> str:
    """Il cognome come si scrive in una citazione, con la sua particella minuscola: «F. degli Espinosa» è
    «degli Espinosa», «R. van Houten» è «van Houten». (Per i nomi delle cartelle resta `libreria.cognome`.)"""
    nome = str(nome or "").strip()
    if "," in nome:                                   # «Rossi, Mario»
        return nome.split(",")[0].strip()
    parti = nome.split()
    k = len(parti) - 1
    while k > 0 and len(parti[k - 1]) <= 5 and parti[k - 1].isalpha() and parti[k - 1].islower():
        k -= 1
    return " ".join(parti[max(k, 0):])


def citazione_breve(a: dict) -> str:
    autori = a.get("autori") or []
    cognomi = [c for c in (cognome_citato(x) for x in autori) if c]
    chi = (cognomi[0] + (" et al." if len(cognomi) > 2 else f" e {cognomi[1]}" if len(cognomi) == 2 else "")) if cognomi else ""
    return ", ".join(x for x in (f"{chi} ({a['anno']})" if a.get("anno") else chi, a.get("rivista")) if x)


def testo_da_copiare(p: dict, reel: bool = False) -> str:
    """Didascalia + fonte + hashtag, pronta da incollare su Instagram. Per il reel è la stessa senza la riga che manda
    alla slide della sintesi («🔖 Alla slide 10 trovi la sintesi…»): il reel sta in piedi da solo, e quella slide non ce l'ha."""
    if reel and str(p.get("reel_didascalia") or "").strip():     # la didascalia scritta per il reel: va com'è, fonte e hashtag compresi
        return str(p["reel_didascalia"]).strip()
    didascalia = p.get("didascalia", "").strip()
    if reel:
        didascalia = re.sub(r"\n{3,}", "\n\n", "\n".join(r for r in didascalia.split("\n") if not r.lstrip().startswith("🔖"))).strip()
    if p.get("tipo") == "gruppo":
        fonte = "📄 Fonti:\n" + "\n".join(
            f"[{i}] {citazione_breve(a)}" + (f" doi.org/{a['doi']}" if a.get("doi") else "")
            for i, a in enumerate(p.get("articoli") or [], 1))
    else:
        fonte = "📄 Fonte: " + citazione(p["articolo"]) + (f" https://doi.org/{p['articolo']['doi']}" if p["articolo"].get("doi") else "")
    tag = " ".join("#" + h for h in p.get("hashtag") or [])
    return "\n\n".join(x for x in (didascalia, fonte, tag) if x)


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
    jpeg = all(b.startswith(b"\xff\xd8\xff") for b in immagini)       # i post con le foto escono in JPEG: in PNG peserebbero troppo
    for b in immagini:
        if not (jpeg or b.startswith(b"\x89PNG\r\n\x1a\n")) or len(b) > MAX_IMMAGINE:
            raise NonSiPuo("Immagine non valida")
    n = [x["id"] for x in s["post"]].index(pid) + 1
    nome = f"{n}-" + (lib.pulisci_nome(p["gancio"], 50) or "post")
    dest = cartella_immagini() / sid / nome
    dest.mkdir(parents=True, exist_ok=True)
    for vecchia in [*dest.glob("slide-*.png"), *dest.glob("slide-*.jpg")]:
        vecchia.unlink()
    for i, b in enumerate(immagini, 1):
        (dest / f"slide-{i:02d}.{'jpg' if jpeg else 'png'}").write_bytes(b)
    (dest / "didascalia.txt").write_text(testo_da_copiare(p) + "\n", encoding="utf-8")
    return dest


# --------------------------------------------------------------------------- #
# Ogni settimana, col report della sera
# --------------------------------------------------------------------------- #

def prepara_se_serve(log=None) -> dict | None:
    """Chiamato dal report giornaliero. Dal 20/12/2026 non fa più niente: Andrea non vuole bozze automatiche, sceglie
    lui la linea di ogni contenuto da «Nuovo contenuto»."""
    return None


# --------------------------------------------------------------------------- #
# Pagine e API (incluse da server.py)
# --------------------------------------------------------------------------- #

def info_attivita(etichetta: str) -> dict:
    return {"tipo": "divulgazione", "etichetta": etichetta, "uid": None, "titolo": "", "motore": "Postilla"}


def _approfondimenti() -> dict[str, str]:
    import blog                      # qui dentro: blog importa questo modulo
    return blog.per_post()


def modificabile(sid: str) -> bool:
    """Una settimana o le bozze: i posti dove un post si può correggere (il cestino no)."""
    return _valido(sid) or sid == BOZZE


def arricchisci(p: dict, sid: str) -> dict:
    """Quello che la pagina mostra di un post oltre ai dati salvati: quando esce, rubrica, citazioni, didascalia."""
    if p.get("giorno") is not None and _valido(sid):
        d = data_slot(sid, p["giorno"])
        p["quando"] = f"{GIORNI[p['giorno']].capitalize()} {d.day}"
    p["citazione"] = citazione(p["articolo"])
    p["rubrica"] = rubrica_di(p)
    p["rubrica_nome"] = RUBRICHE[p["rubrica"]]["nome"]
    if p.get("serie"):
        se = serie_di(p["serie"])
        p["serie_nome"] = se["nome"] if se else p.get("serie_nome", "")
        if p["serie_nome"]:
            p["rubrica_nome"] = f"{p['rubrica_nome']} · {p['serie_nome']}"
    p.setdefault("layout", RUBRICHE[p["rubrica"]]["layout"])
    if p["layout"] not in LAYOUT:
        p["layout"] = layout_di(p)
    for a in p.get("articoli") or []:
        a["breve"] = citazione_breve(a)
    p["da_copiare"] = testo_da_copiare(p)
    return p


def crea_router(pagina, lavoro, solo_mac):
    """`pagina` e `lavoro` sono le funzioni di server.py; `solo_mac` la dipendenza per le azioni sul Mac."""
    r = APIRouter()
    in_corso: dict[str, str] = {}

    def errore(e: Exception):
        return JSONResponse({"errore": str(e)}, status_code=400)

    # La vecchia pagina della settimana (piano fisso, «Prepara la settimana»): dal 20/12 la Divulgazione parte dal
    # calendario (redazione.py). Resta raggiungibile solo per guardare le settimane passate.
    @r.get("/divulgazione/settimana", response_class=HTMLResponse)
    def pagina_divulgazione(request: Request, s: str = "", linea: str = ""):
        sid = s if _valido(s) else settimana_di()
        sett = leggi(sid)
        elenco = settimane()
        if not any(x["id"] == sid for x in elenco):
            elenco.insert(0, {"id": sid, "etichetta": etichetta_settimana(sid), "n": 0, "approvati": 0})
        post = (sett or {}).get("post") or []
        for p in post:
            arricchisci(p, sid)
        bozze = [{"id": x["id"], "testo": (x.get("gancio") or x.get("appunto") or "Idea senza titolo")[:90],
                  "rubrica": RUBRICHE[rubrica_di(x)]["nome"], "idea": x.get("stato") == "idea"}
                 for x in (leggi(BOZZE) or {}).get("post") or []]
        return pagina(request, "divulgazione.html", attivo="divulgazione", sid=sid, settimana=sett, post=post,
                      etichetta=etichetta_settimana(sid), corrente=sid == settimana_di(), settimane=elenco,
                      pref=preferenze(), colori=COLORI, master=master.stato(), lavoro_in_corso=in_corso.get(sid), gruppi=gruppi_disponibili(),
                      giorni=GIORNI, tipi=TIPI_SLOT, rubriche=RUBRICHE, layout=LAYOUT,
                      fonti_rubriche={k: v["fonte"] for k, v in RUBRICHE.items()},
                      candidati=(sett or {}).get("candidati") or [], approfondimenti=_approfondimenti(),
                      serie=stato_serie(), calendario=calendario(), formati_serie=FORMATI_SERIE,
                      rubriche_nomi={k: v["nome"] for k, v in RUBRICHE.items()}, linea_aperta=linea == "1", bozze=bozze)

    @r.post("/api/divulgazione/prepara")
    async def avvia(request: Request):
        d = await request.json() if (await request.body()) else {}
        sid = str(d.get("settimana") or settimana_di())
        if not _valido(sid):
            return errore(NonSiPuo("Settimana non valida"))
        if sid in in_corso:
            return {"lavoro": in_corso[sid]}

        solo = bool(d.get("solo_da_scrivere"))

        def esegui(avanzamento=None):
            try:
                return prepara(sid, avanzamento, solo_da_scrivere=solo)
            finally:
                in_corso.pop(sid, None)
        in_corso[sid] = jid = lavoro(esegui, ia_info=info_attivita(f"Post Instagram della settimana {etichetta_settimana(sid)}"))
        return {"lavoro": jid}

    @r.post("/api/divulgazione/serie")
    async def serie_salva(request: Request):
        try:
            return salva_serie(await request.json())
        except NonSiPuo as e:
            return errore(e)

    @r.post("/api/divulgazione/serie/{sid_serie}/elimina")
    def serie_elimina(sid_serie: str):
        elimina_serie(sid_serie)
        return {"ok": True}

    @r.post("/api/divulgazione/serie-proponi")
    async def serie_proponi(request: Request):
        d = await request.json()
        return {"lavoro": lavoro(proponi_episodi, d, ia_info=info_attivita("Episodi di una serie Instagram"))}

    @r.post("/api/divulgazione/calendario")
    async def calendario_salva(request: Request):
        d = await request.json()
        try:
            salva_calendario(str(d.get("settimana") or ""), d.get("piano"))
        except NonSiPuo as e:
            return errore(e)
        return {"ok": True}

    @r.post("/api/divulgazione/imposta")
    async def imposta_settimana(request: Request):
        d = await request.json() if (await request.body()) else {}
        sid = str(d.get("settimana") or settimana_di())
        if not _valido(sid):
            return errore(NonSiPuo("Settimana non valida"))
        try:
            return imposta(sid)
        except NonSiPuo as e:
            return errore(e)

    @r.post("/api/divulgazione/gruppo")
    async def gruppo_nuovo(request: Request):
        d = await request.json()
        sid = str(d.get("settimana") or settimana_di())
        g = spec_argomento(f"{d.get('tipo') or ''}|{d.get('valore') or ''}")
        if not _valido(sid) or not g:
            return errore(NonSiPuo("Scegli prima un argomento."))
        return {"lavoro": lavoro(aggiungi_gruppo, sid, g, sostituisci=str(d.get("sostituisci") or "") or None,
                                 ia_info=info_attivita("Post Instagram di sintesi su un argomento"))}

    @r.post("/api/divulgazione/rubrica")
    async def rubrica_nuova(request: Request):
        d = await request.json()
        sid = str(d.get("settimana") or settimana_di())
        rub = str(d.get("rubrica") or "")
        if not _valido(sid) or rub not in RUBRICHE or RUBRICHE[rub]["fonte"] in ("articolo", "scelti", "gruppo"):
            return errore(NonSiPuo("Scegli prima una rubrica."))
        return {"lavoro": lavoro(aggiungi_rubrica, sid, rub, re.sub(r"\s+", " ", str(d.get("argomento") or "")).strip()[:120],
                                 ia_info=info_attivita(f"Post Instagram · {RUBRICHE[rub]['nome']}"))}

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
                                 indicazioni=str(d.get("indicazioni") or "")[:600], ia_info=info_attivita(etichetta))}

    @r.post("/api/divulgazione/master/apri", dependencies=[Depends(solo_mac)])
    def apri_master():
        master.cartella().mkdir(parents=True, exist_ok=True)
        try:
            subprocess.run(["open", str(master.cartella())], check=False)
        except OSError:
            pass
        return master.stato()

    @r.post("/api/divulgazione/preferenze")
    async def preferenze_salva(request: Request):
        try:
            return salva_preferenze(await request.json())
        except NonSiPuo as e:
            return errore(e)

    def _post_esiste(sid: str, pid: str) -> bool:
        s = leggi(sid) if modificabile(sid) else None
        return bool(s and any(p["id"] == pid for p in s.get("post") or []))

    @r.post("/api/divulgazione/{sid}/{pid}")
    async def salva(sid: str, pid: str, request: Request):
        if not modificabile(sid):
            return errore(NonSiPuo("Questo post è nel cestino: rimettilo nelle bozze per cambiarlo."))
        try:
            p = modifica(sid, pid, await request.json())
        except NonSiPuo as e:
            return errore(e)
        return {"ok": True, "da_copiare": testo_da_copiare(p), "stato": p["stato"]}

    @r.post("/api/divulgazione/{sid}/{pid}/togli")
    def togli_post(sid: str, pid: str):
        if not modificabile(sid):
            return errore(NonSiPuo("Post non trovato"))
        try:
            togli(sid, pid)
        except NonSiPuo as e:
            return errore(e)
        return {"ok": True}

    @r.post("/api/divulgazione/{sid}/{pid}/rifai")
    async def rifai_post(sid: str, pid: str, request: Request):
        d = await request.json() if (await request.body()) else {}
        if not _post_esiste(sid, pid):
            return errore(NonSiPuo("Post non trovato"))
        cand = d.get("candidato")
        cand = int(cand) if str(cand).isdigit() else None
        etichetta = "Riscrittura di un post Instagram" if cand is None else "Nuovo articolo per un post Instagram"
        return {"lavoro": lavoro(rifai, sid, pid, cand, indicazioni=str(d.get("indicazioni") or "")[:600],
                                 ia_info=info_attivita(etichetta))}


    @r.post("/api/divulgazione/{sid}/{pid}/scrivi")
    async def scrivi_post(sid: str, pid: str, request: Request):
        d = await request.json() if (await request.body()) else {}
        if not _post_esiste(sid, pid):
            return errore(NonSiPuo("Post non trovato"))
        scelta = {k: d[k] for k in ("candidato", "argomento", "tema", "indicazioni", "uids") if k in d}
        return {"lavoro": lavoro(scrivi_slot, sid, pid, scelta, ia_info=info_attivita("Un post Instagram del piano"))}

    @r.post("/api/divulgazione/{sid}/{pid}/modifica")
    async def modifica_con_claude(sid: str, pid: str, request: Request):
        d = await request.json() if (await request.body()) else {}
        if not _post_esiste(sid, pid):
            return errore(NonSiPuo("Post non trovato"))
        richiesta = str(d.get("richiesta") or "").strip()
        if not richiesta:
            return errore(NonSiPuo("Scrivi cosa cambiare."))
        return {"lavoro": lavoro(revisiona, sid, pid, richiesta, ia_info=info_attivita("Modifica di un post Instagram"))}

    @r.post("/api/divulgazione/{sid}/{pid}/immagini", dependencies=[Depends(solo_mac)])
    async def immagini(sid: str, pid: str, request: Request):
        form = await request.form()
        files = [f for k, f in form.multi_items() if k == "slide" and hasattr(f, "read")]
        try:
            dest = salva_immagini(sid, pid, [await f.read() for f in files])
        except NonSiPuo as e:
            return errore(e)
        try:
            sistema.apri(dest)   # la cartella nel Finder / in Esplora file
        except OSError:
            pass
        return {"ok": True, "cartella": str(dest)}

    return r
