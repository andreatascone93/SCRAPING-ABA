# Carosello-gioco (28/12/2026)

Chiesto da Andrea dopo lo studio dei top creator: chi sfoglia legge una scena, sceglie una risposta e trova la
soluzione nella slide dopo. Il primo, «Torno subito», era scritto a mano; ora è un tipo di «Nuovo contenuto».

## Per chi usa Postilla
- **Nuovo contenuto → Un carosello-gioco.** Al passo 2, al posto del percorso, c'è «Il gioco»: la domanda che
  torna a ogni scena, le risposte tra cui scegliere (da 2 a 6, una per riga), quante scene (da 2 a 5) e, se si vuole,
  il filo comune delle scene. Cinque giochi pronti riempiono i campi: «Quale funzione?», «Quale operante verbale?»,
  «Rinforzo o punizione?», «Quale programma di rinforzo?», «È un esempio, oppure no?».
- **Fai scrivere il gioco**: Claude legge le fonti scelte (e le slide del master) e scrive scene e soluzioni.
  **Scrivo io**: si va al banco con le schede già a coppie, scena e soluzione, da riempire. **Tieni come spunto**.
- Le slide: «Come si gioca», poi per ogni scena la scena con i riquadri delle risposte e, nella slide dopo, la
  soluzione con il riquadro giusto riempito e spuntato; in fondo la regola comune e lo sguardo critico.
- **Nel banco** ogni scheda con i riquadri ha «Risposte tra cui scegliere» e «Risposta giusta»; «+ risposte» li
  aggiunge a una scheda qualsiasi, «Togli i riquadri» li leva. Il resto del banco funziona come sempre.

## Com'è fatto
- `app/gioco.py`: `PREDEFINITI`, `impostazioni`, `scheletro` («Scrivo io»), `monta` (le slide da ciò che scrive
  Claude), `scrivi` (la richiesta a Claude, etichetta `FORMATO_JSON_DIVULGA_GIOCO`), `scrivo_io`.
- Sul post: `carosello_gioco: true`, `gioco: {domanda, scelte, scene, filo}`, struttura «Carosello-gioco»
  (`strutture.py`, obiettivo «Applicare»: scelta dal percorso di un post normale fa lo stesso gioco).
- Su una slide: `scelte` (l'elenco) e, solo sulla soluzione, `giusta` (la posizione, da 0). Li tiene
  `divulgazione.scelte_pulite`, chiamata da `_slide_pulita`: restano anche quando Claude riscrive la scheda dal banco.
- `redazione.py` passa al gioco quando l'idea è un gioco: `nuovo_post`, `prepara_scaletta`, `scrivi_da_scaletta`
  e `scrivo_io`. Il gioco non passa dalla scaletta.
- `carosello.js`: `altScelte` e `disegnaScelte`. I riquadri stanno in fondo alla slide, alla stessa altezza nella
  scena e nella soluzione, in tutte le impaginazioni; il testo si stringe per lasciare loro il posto.
- Regole date a Claude (`REGOLE_GIOCO`): scene di tutti i giorni con adulti e gli stessi personaggi; la scena dà gli
  indizi e non nomina le risposte; una sola risposta deve reggere; dalla più facile alla più difficile; copertina con
  una frase di tutti i giorni tra virgolette, mai «non è».

## Prove
- `ABA_MOTORE_SIMULATO=1 uv run --with httpx python -m unittest tests.test_gioco`
- `uv run --with playwright python tests/dal_vivo_gioco.py --scatti logs/gioco` (seconda Postilla su dati provvisori,
  Claude simulato: non tocca le bozze vere e non fa richieste a Claude).
