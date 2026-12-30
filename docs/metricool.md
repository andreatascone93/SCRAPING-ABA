# Metricool: programmare i post su Instagram

Dal 22/12/2026 un post **approvato** e con **giorno e ora** nel calendario della Divulgazione si può mandare a
Metricool, che lo pubblica su Instagram all'ora scelta (anche a Mac spento).

## Come si usa

1. **Una volta sola:** Divulgazione → Stile e impostazioni → Metricool → «Collega Metricool». Si apre il browser
   sulla pagina di Metricool: si entra con il proprio account e si dà il permesso. Va fatto dal Mac.
2. Nel banco di un post approvato e in calendario compare la riga **Metricool** con il tasto «Manda a Metricool»
   (lo stesso nel menu ⋯ del calendario). Un riquadro riepiloga cosa esce e quando, e chiede l'ora.
3. Da lì in poi il post porta un segno: «Su Metricool», «Cambiato dopo l'invio» (c'è «Aggiorna su Metricool»),
   «Data diversa», «Fermo», «Pubblicato».

Niente parte da solo: ogni invio passa dal tasto e dal riquadro di conferma.

## Cosa fa Postilla da sola, dopo l'invio

- **Sposti il post nel calendario:** lo sposta anche su Metricool (con le immagini che Metricool ha già).
- **Lo togli dal calendario o lo cestini:** prima lo ferma. Su Metricool diventa una bozza e non esce (il
  connettore non sa cancellare). Se non riesce a fermarlo, il post resta in calendario e Postilla lo dice.
- **Lo rimetti «da rivedere»:** su Metricool resta in programma; la riga lo segnala in evidenza con «Ferma».
- **Metricool lo pubblica:** in Postilla diventa «Pubblicato» (il controllo parte quando si apre il calendario,
  al più ogni dieci minuti).

## Come è fatto (`app/metricool.py`)

- Postilla parla con il **connettore MCP** di Metricool (`https://ai.metricool.com/mcp`), che funziona anche con
  il piano gratuito. L'API classica col gettone richiede il piano Advanced, quindi non la usiamo.
- Permesso: OAuth 2.1 con PKCE, cliente pubblico registrato al volo, ritorno su
  `http://127.0.0.1:<porta>/metricool/ritorno`. Il permesso sta in `dati/metricool.json` (solo su questo computer,
  permessi 600) e si rinnova da solo.
- Strumenti usati: `getBrandSettings`, `createScheduledPost`, `updateScheduledPost`, `getScheduledPosts`.
- **Immagini.** Le slide le disegna il browser (`carosello.js`, JPEG 1080×1350) e le passa al server. Metricool
  accetta solo indirizzi pubblici: Postilla le carica su Litterbox con scadenza di un'ora (di riserva
  Catbox, dove non scadono; tmpfiles.org è stato tolto perché i suoi indirizzi rimandano a una pagina); Metricool le copia subito nel suo archivio. `metricool.APPOGGI` è l'elenco dei siti di passaggio.
- Sul post resta `metricool`: `uuid`, `quando`, `impronta` (di testo e grafica), `media`, `link`. Lo stato che la
  pagina mostra si calcola da lì, senza rete (`stato_post`).
- Limiti del piano di Metricool (per esempio il tetto ai post in programma): Postilla riporta il rifiuto di
  Metricool con le sue parole.

Prove: `tests/test_metricool.py` (Metricool finto, niente rete).

## Reel e storie

Nella pagina «Reel e storie» di un post (Banco del post → «Ricava reel» / «Ricava storie») c'è una riga «Metricool», visibile quando Metricool è collegato.

- **Reel**: dopo «Esporta il video», «Manda il reel a Metricool» chiede giorno e ora e programma il video come reel di Instagram, con la copertina e la didascalia del post. Lo pubblica Metricool da solo. Se il video viene esportato di nuovo dopo l'invio, la riga lo dice e «Aggiorna su Metricool» sostituisce quello di prima.
- **Storie**: «Manda le storie a Metricool…» fa scegliere quali storie (al massimo 6 per volta), giorno e ora. Ogni immagine diventa una storia a sé, a un minuto l'una dall'altra. Con la spunta «Le pubblica Metricool da solo» escono senza altro; senza, Metricool manda la notifica sul telefono e si pubblicano a mano (serve per sondaggi, link e adesivi, che Metricool non mette).
- Reel e storie hanno una data loro, scelta al momento dell'invio: spostare il carosello nel calendario non li sposta. Si mandano solo da un post approvato.
- «Ferma» li trasforma in bozze su Metricool. Togliere il post dal calendario o cestinarlo ferma anche il suo reel e le sue storie.
- Ogni reel e ogni storia conta come un post nel tetto dei 20 in programma del piano Free (da verificare sul conto: Metricool non lo dice in modo chiaro per le storie).
- Mai provato dal vivo: se un profilo Creator pubblica le storie da solo. Se non esce, usare la notifica.

## Da dove partono i file

Metricool prende immagini e video solo da un indirizzo pubblico. Dal 30/12/2026 la prima strada è il Mac stesso:

- Postilla apre un piccolo server solo locale che dà soltanto i file in partenza, a un indirizzo con un gettone casuale;
- chiede a Tailscale di renderlo pubblico con Funnel sulla porta 8443 (`https://<mac>.<rete>.ts.net:8443/<gettone>/<file>`);
- aspetta che il nome pubblico del Mac compaia su internet (30-60 secondi, misurati il 30/12: lo chiede a Google e a Cloudflare);
- programma il post, poi toglie i file e richiude Funnel.

Se Tailscale non c'è, se Funnel non è acceso, o se Metricool non riesce a prendere i file da lì, si passa dai siti di passaggio (`metricool.APPOGGI`), con il controllo che ogni file sia arrivato intero. La prima volta Tailscale può chiedere di accendere Funnel dal proprio account: il collegamento finisce nel registro e in `/api/metricool/stato` (`funnel_da_accendere`).

