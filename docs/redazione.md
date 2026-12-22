# Divulgazione: calendario, bozze e Nuovo contenuto (20/12/2026)

Da questa versione la Divulgazione non prepara più nessuna settimana da sola: ogni contenuto nasce da
«Nuovo contenuto», passa dalle Bozze e arriva nel calendario solo quando è approvato.

## Le quattro schede
- **Calendario** (`/divulgazione`): il mese, con i post programmati. Si trascina un post su un altro giorno per
  spostarlo; dal menu ⋯ si cambia giorno/ora, si segna pubblicato, si toglie (torna nelle bozze). A destra i post
  approvati «Pronti da programmare» (trascinabili o «Scegli la data») e i prossimi in uscita.
- **Bozze** (`/divulgazione/bozze`): idee, bozze scritte e approvate. «Metti in calendario» solo dopo «Approva».
- **Nuovo contenuto** (`/divulgazione/nuovo`): un post o una serie. Formato e tema, cosa dire, specifiche,
  annotazioni, articoli da citare, note del taccuino, grafica (stile, colore, slide finale scura, quante slide).
  Tre tasti: salva come idea, prepara dossier e scaletta, oppure scrivi subito.
- **Stile e impostazioni** (`/divulgazione/impostazioni`): la voce di Andrea, le correzioni da cui impara, il
  catalogo dei disegni ammessi, profilo e pubblico, slide del master.

## Il motore (app/redazione.py)
1. `prepara_scaletta`: Opus legge le fonti intere, le annotazioni e le note, e tiene solo il necessario
   (dossier, ogni punto con la sua fonte), poi propone una scaletta (una riga per slide). Si corregge nel banco.
2. `scrivi_da_scaletta`: Opus scrive il carosello usando solo dossier e scaletta, nella voce di Andrea.

## Voce (app/voce.py)
Profilo di scrittura ricavato dai messaggi di Andrea (connettivi, parole frequenti, costruzione delle frasi),
modificabile. Quando Andrea riscrive a mano un testo di Claude nel banco, la coppia prima/dopo finisce in
`dati/divulgazione/voce.json` e le più recenti vanno nel prompt come esempi.

## Grafica
- Stili (11): Riquadro, Quaderno a righe, Poster, Carta e matita, Quadretti, Nota a margine, Asse del
  grafico, Taccuino a spirale, Scheda d'archivio, Foglio appuntato, Rivista. Il vecchio «postit» diventa «matita».
- «Slide finale su fondo scuro» (`chiusura_scura`): prima era fissa nello stile Poster, ora è un'opzione di ogni
  carosello.
- 71 disegni a matita: 15 grafici, 14 schemi, 42 simboli (impostazione `divulgazione_visivi`). I simboli vanno
  accanto al titolo (`simbolo` della slide), in copertina (`simbolo`), nella slide «In pratica» (`simbolo_pratica`)
  e come voci di elenco nel testo: un paragrafo che comincia con ✓ ✗ → ? ! oppure `:nome:`.

## Calendario (app/bozze.py)
`calendario_mese`, `prossimi`, `metti_in_calendario` (solo approvati), `sposta_data` (anche tra settimane),
`togli_dal_calendario`. I dati restano nei file delle settimane (`AAAA-Wnn.json`); la vecchia pagina della
settimana resta su `/divulgazione/settimana`.

## Dal 22/12/2026

«Nuovo contenuto» ha anche il percorso (obiettivo e struttura), gli argomenti da seguire e «Scrivo io»; le idee si
chiamano «spunti». Il banco del post è descritto in `docs/banco.md`.
