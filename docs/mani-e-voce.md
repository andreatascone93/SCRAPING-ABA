# Mani e voce: il reel senza volto

Dal 28/12/2026 in «Con te presente» c'è un quarto formato, **«Mani e voce»**: si vede un foglio ripreso dall'alto, le
mani che ci scrivono e disegnano uno schema, e si sente la voce che lo spiega. La voce si registra **a parte**, con
il microfono; il video delle mani si gira a parte, con calma; Postilla mette insieme le due cose.

Il resto è quello del reel parlato (vedi `con-te-presente.md`): script, girato, montaggio, revisione, esportazione.
Qui c'è solo quello che cambia.

## La mano animata (28/12/2026)

Se nel Girato c'è **solo la registrazione della voce**, il foglio e la mano che scrive li disegna Postilla
(`app/mano.py`): niente video da girare. Appena si aggiunge un video delle mani, Postilla usa quello.

- **Che cosa scrive**: in apertura il titolo, in «Scrivi e parla» la parola chiave, in chiusura la frase da portarsi
  via; elenco, catena, confronto, tabella due per due e grafico sono disegnati con le loro voci. Per cambiare
  quello che la mano scrive si cambiano questi campi dello script e si rimonta. «Che cosa fanno le mani» qui non
  conta (serve solo a chi riprende le proprie mani).
- **Quando**: una parola scritta comincia quando viene detta, se nelle battute della scena c'è; una scena finisce
  di disegnarsi prima della successiva (se è corta la mano va più svelta).
- **Dove**: tra l'alto del foglio e i sottotitoli. Quando una scena non entra sotto quella di prima arriva un foglio
  nuovo; la chiusura ha sempre un foglio suo.
- **Cartellini**: titolo, parola chiave e frase finale non compaiono anche sul cartellino (li scrive la mano);
  restano i sottotitoli e, in chiusura, fonti e firma.
- Le lettere sono fatte di tratti dentro `mano.py` (maiuscole, cifre, punteggiatura, accenti): quello che non si
  sa scrivere, come le emoji, si salta.
- Prove: `tests/test_mani.py` (classe `ManoAnimata` e il montaggio con la sola voce);
  `tests/dal_vivo_mani_pagina.py --animata [--voce]`.

## Come si usa

1. **Che cosa.** In «Con te presente» si sceglie «Mani e voce» e da dove partire (un post, una bozza, da zero).
   «Fai scrivere script e disegno a Claude».
2. **Lo script.** Tutto il video è *un foglio solo che si riempie*. Ogni scena ha le sue battute (quello che si
   sente) e in più **«Che cosa fanno le mani»**: una frase che dice che cosa scrivere o disegnare e dove. Le scene
   con uno schema (elenco, catena, confronto, tabella, grafico) hanno le voci, che qui sono *le parole da scrivere
   a mano*: corte, al massimo tre parole.
3. **«Guida al disegno».** Mette in fila, scena per scena: l'indicazione per le mani, le parole da scrivere
   nell'ordine giusto, il **modello dello schema** da copiare, le battute che si sentono intanto e quanto durano.
   In cima ci sono i consigli per voce, foglio, pennarello e ripresa. Si stampa («Stampa»), così sta accanto al
   foglio mentre si disegna.
4. **La voce.** Si registra leggendo dal Gobbo, con il proprio microfono e il proprio programma: Postilla vuole solo
   il file (wav, m4a, mp3, aac, flac, aiff). Una battuta venuta male si ripete subito; vale l'ultima intera.
5. **Le mani.** Uno o più video del foglio ripreso dall'alto. Meglio **un video per scena**, nell'ordine dello
   script, senza spostare foglio e telefono tra uno e l'altro. Non serve andare a tempo con la voce.
6. **«Voce e video registrati».** In «2 · Girato» si indicano insieme la registrazione e i video. «Monta il video»:
   - ascolta la voce, ritrova le battute, scarta errori e ripetizioni, accorcia le pause (come nel reel parlato);
   - stende sotto ogni scena il suo video, **accelerato quanto serve perché il disegno finisca insieme alle
     parole**. Se il video è più corto della voce scorre al naturale e poi resta fermo sul disegno finito;
   - porta tutto in verticale, colora, pareggia il volume della voce.
7. **La revisione.** In «Tagli» si corregge la voce, battuta per battuta. Quale video va con quali scene si sceglie
   in «2 · Girato», video per video: «Per le scene … fino a …» (di serie se le prendono in ordine, una a testa, e
   l'ultimo video quelle che restano) e «Parte da / finisce a», per togliere la mano che entra e che esce.
   In «Grafiche»: i testi dei cartellini e il segno «» ×3» che compare quando il video scorre accelerato (si può
   spegnere). In «Colore»: la resa e **«Tieni l'inquadratura intera»**, per la registrazione dello schermo dell'iPad
   o un foglio ripreso in orizzontale: si vede tutto, con la carta sopra e sotto.

Sopra il foglio Postilla mette solo: il cartellino del titolo nell'apertura, la parola chiave se c'è, la frase di
chiusura con le fonti, i sottotitoli. Gli schemi non li ridisegna: sono quelli fatti a mano.

### Se si parla mentre si scrive

Senza una registrazione a parte Postilla prende la voce dal video. In quel caso i tratti in cui si scrive senza
parlare non vengono tagliati (il disegno salterebbe): **scorrono veloci**, di serie tre volte, e mai per più di due
secondi e mezzo; sotto si sente piano una matita sul foglio. In «Tagli» si sceglie la velocità, oppure «Si taglia».

## Consigli per il disegno

- **Un foglio A4 bianco in verticale**, fermato con il nastro. Pennarello nero a punta media (1-2 mm); un
  evidenziatore pastello per cerchiare e riempire.
- **Stampatello, grande**: lettere di almeno un centimetro e mezzo, non più di tre parole per riga, una ventina di
  parole in tutto il foglio.
- **Il quarto in alto e il terzo in basso restano vuoti**: lì vanno il cartellino del titolo, i sottotitoli e i
  tasti di Instagram. Si scrive nella fascia centrale (nel reel i sottotitoli stanno a due terzi dell'altezza: la
  prova con un foglio disegnato fino in fondo li ha visti coprire l'ultima riga dello schema).
- Telefono in verticale sopra il foglio, a piombo; fuoco ed esposizione bloccati; luce dal lato opposto alla mano
  che scrive.
- Per ogni scena: avvia, due secondi fermo, disegna, togli le mani, due secondi fermo, ferma.
- Con l'iPad: registrazione dello schermo mentre si scrive con la Pencil, poi «Tieni l'inquadratura intera».

## Limiti di adesso

- Dentro una scena il video scorre a velocità costante: una parola scritta non compare *esattamente* quando viene
  detta, ma l'ordine è quello. Per avvicinarle: un video per scena, e nello script le voci nello stesso ordine in
  cui si dicono.
- Postilla non sa che cosa c'è nel video: se un disegno è sbagliato lo si vede solo riguardandolo.
- Non è stato ancora provato con un girato vero (telefono sopra il foglio, mano vera, voce da microfono): le prove
  usano un foglio disegnato da ffmpeg e toni al posto della voce.
- La resa «Carta» parte a metà forza: su un foglio bianco è già chiara. Se il foglio viene grigio, «Luce» in
  «Colore».

## Com'è fatto

- `app/presenza.py`: `formato: "mani"` sulla produzione; `TIPI_MANI` (gli stessi tipi di scena, con altri nomi e in
  più il campo `mano`); `ISTRUZIONI_MANI` e `FORMATO_MANI` per Claude; le clip hanno un `ruolo` (`voce` per la
  registrazione audio, `mani` per i video, con `da`, `a` e `scene`); `voce_a_parte()` dice quale dei due montaggi
  vale; `_monta_mani` taglia la voce e stende i video; `scelte_mani` (pause, passo, intera, segno).
- `app/montaggio.py`: `mani_sulla_voce` (pura: quale pezzo di quale video sta sotto ogni tratto, e a che velocità),
  `rendi_voce`, `rendi_mani`, `unisci(..., voce=...)`; in `piano` l'opzione `veloci` per chi parla mentre scrive;
  in `ritaglio` l'inquadratura `intera`.
- `app/static/parlato.js`: con `formato: "mani"` la pagina non diventa mai di carta; `veloce` disegna il segno;
  `modello` disegna lo schema finito per la guida.
- `app/static/presenza.js`: la scelta, il Girato con voce e video, la Guida al disegno, le scelte del montaggio.

## Prove

- `tests/test_mani.py`: il motore (chi sta sotto quale scena, le pause veloci, l'inquadratura intera), lo script con
  Claude simulato, le pagine, e i due montaggi fino al file MP4 con ffmpeg vero.
- `tests/mani_di_prova.py <cartella> [--voce] [--piccolo]`: la registrazione e i video finti.
- `tests/dal_vivo_mani_pagina.py`: la prova dal vivo in un browser vero, dalla scelta al reel esportato.

```
ABA_MOTORE_SIMULATO=1 uv run --with httpx python -m unittest tests.test_mani
uv run --with playwright python tests/dal_vivo_mani_pagina.py --scatti ~/Desktop/prova-mani-e-voce
```
