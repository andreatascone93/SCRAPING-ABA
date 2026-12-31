# La linea argomentativa dei post

Regola approvata da Andrea il 30/12/2026. Documento completo, con diagnosi ed esempi:
https://claude.ai/artifact/CrEmH5wCC8k1WDWPZxhg3d

I caroselli erano costruiti per tema: cose vere messe in fila, senza una direzione («dove vuoi arrivare?»).
Ora ogni post parte da una domanda con la sua risposta.

## Scheda dell'argomento (prima di scrivere)

- **Domanda**: una sola, che un analista del comportamento si farebbe davvero.
- **Risposta**: la tesi in una frase.
- **Che cosa sa già chi legge**, e la cosa nuova che riceve.
- **Passi**: da 3 a 5, legati da «quindi», «ma» o «perché».
- **Esempio**: uno solo, quello del gancio.

Il numero di slide viene dai passi. Entra solo ciò che serve per andare dalla domanda alla risposta. La slide
critica, l'esempio dalla pratica e il «Perché» ci sono quando sono un passo, non per abitudine.

## Percorso

Copertina (gancio; il sottotitolo dice la domanda o il termine, non l'elenco dei contenuti) → domanda e
risposta nella prima slide → i passi → «In sintesi». Eccezione: il post che analizza una scena, dove la risposta
si costruisce slide dopo slide.

## Studi su procedure

Variabile dipendente (prima), variabile indipendente con le sue componenti e il principio che la fa funzionare,
disegno, risultato, limite. Le due etichette si scrivono per esteso sulle slide. Nei confronti: una variabile
dipendente, le variabili indipendenti affiancate. Nei post su un concetto le etichette non si usano.

## Citazioni

Sempre in stile APA (Andrea, 31/12/2026).

## Dove sta nel codice

- `app/divulgazione.py`: `STRUTTURA` (linea argomentativa, percorso, studi su procedure, citazioni, prova del
  filo), la riga sulla slide in `REGOLE`, `ESEMPIO`, il compito della rubrica «singolo».
- `app/redazione.py`: `prepara_scaletta` chiede la scheda dell'argomento nel campo `idea` (salvata in
  `scaletta_idea`, che nel Banco si corregge prima di far scrivere il carosello).
- `app/voce.py`: profilo ed esempi predefiniti rifatti sulla guida al linguaggio di Andrea.
