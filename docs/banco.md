# Il banco del post: schede, operazioni e proposte di Claude (22/12/2026)

Chiesto da Andrea il 22/12/2026: le modifiche chieste al modello non andavano a segno, e la revisione profonda
dopo la generazione (riordinare le schede, dividerne una, rivederne una sola, aggiungere una slide in un punto
preciso) non si riusciva a fare. Il banco è stato rifatto intorno a un'idea sola: **il post è una fila di schede
con un nome stabile, e ogni cambiamento è un'operazione piccola su quelle schede**, fatta a mano o proposta da
Claude.

## Che cosa non funzionava (dai registri del 21/12)

- la richiesta a Claude veniva tagliata a 800 caratteri;
- ogni modifica faceva riscrivere tutto il carosello (da 34 a 124 secondi), con un formato «da 4 a 8 slide»
  che accorciava i post lunghi;
- «aggiungi una slide» finiva sempre in fondo;
- «Riscrivi questa» falliva se la risposta non era un JSON perfetto, senza secondo tentativo;
- il testo di una scheda veniva tagliato a 480 caratteri in silenzio, anche se scritto a mano;
- a mano: massimo 8 schede, niente dividi o unisci, schede nuove solo in fondo, nessun post da scrivere da zero.

## Le schede (`app/schede.py`)

Ogni slide di contenuto ha un `id` (6 caratteri, assegnato una volta da `assicura_id`) e può avere una `nota`:
la riga della scaletta, cioè cosa deve dire. Una scheda con la nota e senza testo è «da scrivere», e un post con
schede da scrivere è «in costruzione». Limiti: 17 schede (`MAX_SLIDE`, con copertina, chiusura e fonti sono le
20 immagini di Instagram), testo 1500 caratteri, titolo 140, nota 500.

Le operazioni (`schede.applica`): `riscrivi`, `aggiungi` (dopo una scheda, all'inizio o in fondo), `dividi`,
`unisci`, `sposta`, `elimina`, `ordine`, `copertina`, `chiusura`, `didascalia`. Una scheda bloccata non si tocca.

## Claude propone, Andrea decide

`POST /api/banco/{sid}/{pid}/chiedi` con `{richiesta, ambito, passo}`. `ambito` è l'id della scheda su cui Andrea
sta lavorando (vuoto: tutto il post). `passo`: `rapido` (ragionamento medio, per ritocchi), `approfondito`
(ragionamento alto), vuoto = rapido su una scheda e approfondito sul post intero.

Claude riceve il post con gli id, il materiale (appunto, percorso, dossier, fonti) e la conversazione fatta
finora su quel post, e risponde con due righe per Andrea e una lista di operazioni a etichette:

```
<risposta>La scheda dice due cose: la divido.</risposta>
<op tipo="dividi" scheda="ab12cd"><parte titolo="…">…</parte><parte titolo="…">…</parte></op>
```

Il formato a etichette regge anche le virgolette e gli a capo nei testi; `leggi_risposta` accetta comunque un
JSON, e una risposta in sola prosa vale come parere senza modifiche. `prepara` scarta le operazioni su schede
bloccate o che non esistono. **Niente viene applicato**: le operazioni restano sul post come `proposta`, e
`POST …/proposte` con `{quali, accetta}` le accetta o le scarta, una alla volta o tutte. Ogni accettazione
salva prima una versione. La conversazione sta in `conversazione` (si azzera con `…/conversazione/dimentica`).

Il testo della risposta arriva nel banco mentre viene scritto (`motori.Claude._flusso`, con
`--include-partial-messages`; se la versione di Claude Code non lo conosce si torna alla risposta intera).

## La pagina (`divulgazione_banco.html`, `static/banco.js`)

- **Nastro** in alto: tutte le slide in fila; col mouse si trascinano per riordinarle.
- **Schede**: anteprima, nota, titolo, testo, simbolo e disegno scelti a vista. Attrezzi: Chiedi a Claude,
  Dividi (nel punto del cursore, o alla fine della frase più vicina alla metà), Unisci alla successiva, Duplica,
  su e giù, Blocca, Ai ritagli, Elimina. Tra una scheda e l'altra: «Aggiungi una scheda qui».
- **Scaletta**: il post in righe (titolo e nota), da riordinare trascinando la maniglia; da qui si fa
  controllare la scaletta, scrivere le schede vuote, aggiungere lo scheletro del percorso.
- **Annulla** (anche ⌘Z fuori dai campi): rimette il post com'era prima dell'ultima operazione, anche di una
  proposta accettata.
- Avvisi: scheda ancora da scrivere, testo che non entra nella slide (`Carosello.disegna` ora restituisce
  `{tagliato}`), slide fitta oltre le 75 parole.
- **Pannello a fianco** (un cassetto sugli schermi stretti): Claude, Aspetto (colore, impaginazione, chiusura
  scura), Didascalia, Materiale (percorso, fonti, argomenti seguiti, note, ritagli), Versioni.

## Percorsi e scheletri (`app/strutture.py`)

Cinque obiettivi (Capire, Correggere, Applicare, Confrontare le prove, Riflettere) e quindici strutture; ogni
struttura ha la sua copertina, le schede dello scheletro (una nota per scheda), la chiusura e un'avvertenza.
Il percorso si sceglie in «Nuovo contenuto» o nel Materiale del post; Claude lo riceve in ogni richiesta.

## Scrivo io, spunti e bibliografia

- **Scrivo io** (`redazione.scrivo_io`): dallo spunto si va al banco con le schede della scaletta, se c'è,
  altrimenti con lo scheletro della struttura, altrimenti con una scheda vuota. Nessuna chiamata a Claude.
- **Argomenti seguiti** (`segue`, tag della libreria): `bozze.bibliografia_nuova` trova gli articoli con quei
  tag che non sono ancora tra le fonti; il post li segnala (anche nella pagina delle Bozze) e Andrea li aggiunge
  alle fonti (`…/fonte`) o dice che non servono (`visti`). In un post già scritto la fonte nuova diventa
  citabile con il numero successivo.

## Il modello

In Divulgazione → Impostazioni si sceglie il modello di scrittura (`divulgazione_modello`: opus, fable, sonnet).
Se Claude Code non conosce il modello scelto, `chiedi_testo` ripiega su Opus e lo scrive nel registro.

## Prove

`tests/test_schede.py`: operazioni, lettura delle risposte, proposte accettate e scartate, richieste lunghe,
risposta a pezzi con un finto `claude`, «Scrivo io», argomenti seguiti, modello.

    ABA_MOTORE_SIMULATO=1 uv run --with httpx python -m unittest tests.test_schede
