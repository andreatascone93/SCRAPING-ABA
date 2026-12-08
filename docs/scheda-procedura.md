# La scheda procedura (`misurazioni-procedura/1`)

Un file markdown per procedura, scritto da `app/scheda.py` nella cartella dell'articolo
(`scheda-procedura.md`, `scheda-procedura-2.md`, …). È il ponte fra ABA Libreria e le Misurazioni del
gestionale e di Behavioral Records: il gestionale legge solo questo file, quindi se ABA Libreria cambia, la
scheda resta la stessa. Si può aprire, leggere e correggere a mano.

## Le due parti

1. **I dati**, fra due righe `---`, in YAML. Le stringhe sono sempre fra virgolette doppie (forma JSON), i
   valori sono gli stessi codici delle Misurazioni.
2. **Le prove**: `## Prove dall'articolo` (campo, frase esatta in lingua originale, pagina e sezione, se il
   programma l'ha trovata nel testo), `## Da verificare` (ciò che manca, non entra nei valori ammessi, o ha una
   frase non trovata), `## Non importato` (ciò che l'articolo descrive ma la scheda non porta).

## I dati, campo per campo

| Campo | Contenuto |
| --- | --- |
| `scheda` | sempre `misurazioni-procedura/1` |
| `titolo`, `area` | nome in italiano; area dei programmi |
| `obiettivo_lungo`, `obiettivo_breve`, `definizione` | in parole |
| `materiali` | elenco di cose da preparare |
| `tipo` | `procedura`, `trial`, `probe`, `catena`, `shaping`, `frequenza`, `durata`, `latenza`, `irt`, `parziale`, `intero`, `momentaneo` |
| `avanza` | solo procedura: `criterio` o `seduta` |
| `target` | `esempio` (true se sono gli esempi dell'articolo) ed `elenco` (al massimo 20) |
| `fasi` | solo procedura, al massimo 8: `nome`, `condizione` (baseline, intervento, mantenimento), `minuti`, `strumenti` (tipo, nome, definizione, minuti, intervallo, pausa, prove), `prompt` (al massimo 6: livello pp/pt, tipo, descrizione), `sfuma`, `ritardo` (secondi, solo coi due ritardi), `rinforzo` (tipo, quale, base, variabile, numero, secondi, condizione, rinforzatore), `criterio`, `nota` |
| `criterio` di fase | `{strumento, soglia, unita, verso, sedute, prompt}` (lo strumento per nome; prompt vuoto = solo da solo, `tutti`, o il numero del prompt) oppure `{tipo: sedute, sedute}` |
| `misura` | tipi semplici e catena: `minuti`, `intervallo`, `pausa`, `prove` |
| `criterio_padronanza` | `soglia`, `unita`, `verso`, `sedute`, `testo` |
| `correzione`, `mantenimento`, `generalizzazione` | in parole |
| `disegno` | `ab`, `reversal`, `multipla`, `alternati`, `criterio` |
| `catena` | solo catena: `modo` (avanti, indietro, totale), `risposte`, `passi` |
| `shaping` | solo shaping: `modo`, `dimensione`, `verso`, `passi` (nome, valore) |
| `fonte` | autori, anno, titolo, rivista, doi, url: dai metadati dell'articolo, non dal modello |
| `estrazione` | agente, motore, modello, il (giorno), `rivista_da` (vuoto: la scheda è una bozza finché qualcuno non la rilegge) |

Valori ammessi e limiti stanno in cima a `app/scheda.py` e copiano quelli del gestionale
(`src/raccolta.js`, `src/procedure.js`, `src/programmi.js`, `src/catene.js`, `src/shaping.js`): se lì
cambiano, vanno cambiati anche qui.

## Come si compila

Una richiesta al motore (lo stesso dei riassunti: Claude Code CLI, senza strumenti) col testo dell'articolo
pagina per pagina, senza bibliografia; risponde con un oggetto JSON. Il programma controlla forma, valori e
limiti; se qualcosa non va rifà la richiesta una volta elencando i problemi. Quello che resta fuori posto si
svuota e finisce in «Da verificare». Poi cerca ogni frase nel testo (senza badare a maiuscole, virgolette,
trattini, legature, a capo; `...` salta una parte): una frase che non c'è lascia il dato ma lo segnala.
Servono il PDF e il suo testo: niente scheda dal solo abstract né da un PDF scansionato.
