# ABA Libreria

**Per aprirla:** doppio clic su **ABA Libreria.app** (qui o sulla Scrivania). Si apre una finestra
come una normale app del Mac; chiudendola si chiude tutto.
Avvio di riserva: `Avvia ABA Libreria.command` apre la stessa interfaccia nel browser.

## Cosa c'è dentro

- `Libreria/` – gli articoli: `Libreria/<Raccolta>/<Anno>_<Autori>_<Titolo>_<Rivista>/` con il PDF e `metadati.json`.
  È la cartella predefinita: da Impostazioni → "Dove salvo gli articoli" se ne può scegliere un'altra (anche in
  iCloud Drive o su un disco esterno); l'app propone di spostarci gli articoli e salva il percorso in
  `impostazioni.json` → `cartella_libreria`. Tutti i PDF scaricati o importati finiscono sempre lì.
  Le cartelle sono la fonte di verità; `dati/catalogo.db` è solo un indice (Impostazioni → Ricostruisci catalogo),
  tenuto sul Mac e non nella libreria, così iCloud non lo rovina. Se la cartella cambia, il catalogo si ricostruisce da solo.
  Ogni articolo ha un `id` stabile in `metadati.json`, che non cambia quando la cartella viene spostata.
  - `Libreria/Da classificare/_Da verificare/` – PDF non riconosciuti automaticamente, da confermare nell'app.
  - Gli articoli senza PDF ("da procurare") hanno solo `metadati.json`: l'app riprova a scaricarli (pulsante
    "Cerca i PDF" e ogni giorno col report); se il PDF è gratis solo nel browser (PubMed Central) la scheda ha
    "Apri la copia gratuita" e l'app prende il file dalla cartella Download. Si può sempre trascinare il PDF nella scheda.
  - `metadati.json` → `ricerca_pdf`: esito dell'ultima ricerca del PDF (data, stato, fonte, fonti provate).
  - `Materiale supplementare/`: supplementi scaricati per errore dalla versione precedente, messi da parte (non cancellati).
- Nella cartella di ogni articolo possono comparire anche: `testo.json` (testo per pagina), `riassunto.md`,
  `traduzione.md`, `traduzione_parziale.json` (traduzione completa interrotta, per riprenderla),
  `scheda-procedura.md` (e `-2`, `-3`… se l'articolo ha più procedure: la scheda per le Misurazioni) e un `.docx`
  quando si usa "Apri in Word". Le note dell'agente stanno in `metadati.json` → `note`.
- `Report/` – i report giornalieri delle riviste seguite (`AAAA-MM-GG.md` leggibile + `.json` per l'app).
- `dati/` – riviste seguite (`riviste.json`), storico dei report (`report.db`, per non segnalare due volte lo stesso
  articolo) e ultima lettura dei consumi del piano Claude (`consumi.json`).
- `impostazioni.json` – cartella della libreria, email Unpaywall, chiave OpenAlex, orario del report, nuovi tentativi sui PDF,
  dati dell'accesso da fuori casa (`fuori_*`; il token del tunnel sta a parte, in `dati/tunnel-token`).
- `logs/` – registri dell'app e del report. `ia.log`: registro tecnico di ogni richiesta a Claude (inizio, modello,
  durata, errori con il testo del programma). `attivita_ia.jsonl`: le operazioni dell'agente mostrate nell'app
  (Riassunti e traduzioni → "Registro dell'agente", e "Ultime richieste" nella pagina di ogni articolo).

## Il codice (`app/`, Python gestito con `uv`)

| File | Cosa fa |
|---|---|
| `libreria.py` | cartelle, metadati, catalogo SQLite, spostamenti tra raccolte |
| `importa.py` | riconoscimento dei PDF (DOI nel testo → Crossref, altrimenti titolo dal nome del file) |
| `ricerca.py` | ricerca su PubMed, OpenAlex, ERIC, Crossref |
| `scaricatore.py` | download dei PDF gratuiti e legali: PMC Open Access, OpenAlex, Unpaywall, Semantic Scholar, ERIC, Springer, Europe PMC/PMC; controlla che il file sia l'articolo giusto; nuovi tentativi sui "da procurare" |
| `raccoglitore.py` | prende dalla cartella Download il PDF scaricato a mano dal browser ("Apri la copia gratuita") |
| `riviste.py` | elenco delle riviste seguite |
| `report.py` | report giornaliero (funziona anche ad app chiusa: `uv run python app/report.py`) |
| `pianifica.py` | launchd: avvio automatico del report; con l'accesso da fuori acceso, anche app in sottofondo e tunnel |
| `server.py` | server web locale (FastAPI) e API dell'interfaccia |
| `templates/`, `static/` | interfaccia (HTML, CSS, JavaScript, nessuna risorsa esterna) |
| `motori.py` | motori IA tramite abbonamento: Claude Code CLI (predefinito); Gemini CLI non disponibile (vedi sotto); solo testo dentro/fuori; registro tecnico `logs/ia.log` |
| `consumi.py` | consumi del piano Claude (sessione di 5 ore e settimana) per la barra in basso: li legge da ciò che Claude Code dichiara a ogni risposta |
| `attivita.py` | registro delle operazioni dell'agente (in corso, fatte, non riuscite, interrotte) per l'indicatore "Claude sta lavorando", gli avvisi e i registri nelle pagine |
| `testo.py` | estrae il testo dei PDF pagina per pagina in `testo.json` (riconosce i PDF scansionati) |
| `ia.py` | riassunti, traduzioni (riprendibili), domande, note, coda "riassumi raccolta", sintesi del report |
| `scheda.py` | «Scheda procedura»: trascrive la procedura di un articolo in un file per le Misurazioni del gestionale (forma in `docs/scheda-procedura.md`) |
| `finestra.py` | finestra nativa del Mac (pywebview) usata da `ABA Libreria.app` |
| `aggiornamenti.py` | versione installata e aggiornamenti dal sito (solo nelle copie installate dal sito; vedi `docs/distribuzione.md`) |
| `sicurezza.py` | controlli comuni: nome con cui è chiamato il server e provenienza delle richieste (usati da `accesso.py`) |
| `accesso.py` | accesso da fuori casa: riconosce chi arriva da Tailscale o dal tunnel di Cloudflare e ricontrolla chi è (vedi `docs/accesso-da-fuori.md`) |
| `importa_cartella.py` | import di un'intera cartella da riga di comando |

## Regole

- Solo fonti ufficiali e gratuite e PDF open access legali: niente Sci-Hub, LibGen o scraping di Google Scholar.
  Se un sito mostra una verifica anti-programmi o una pagina di accesso, l'app non la aggira: propone di aprire la copia nel browser.
- I file originali di Andrea non vengono mai modificati né cancellati: l'import fa sempre una copia.
- Nessun dato personale nello User-Agent delle richieste (`ABA-Libreria/1.0`).
- Motore IA: Claude (Claude Code CLI con l'abbonamento Claude di Andrea; si collega da Impostazioni → "Collega Claude").
  Gemini CLI non è utilizzabile: da giugno 2026 Google non consente più l'accesso con account personali
  (anche Google AI Pro/Ultra); servirebbe una chiave API a pagamento, non ancora implementata.
  La CLI di Antigravity (`agy`) non va integrata: i suoi termini vietano l'accesso tramite software di terzi.
- Intelligenza artificiale solo tramite gli abbonamenti personali (nessuna chiave API). Il testo degli articoli
  è passato ai modelli come dato da elaborare, mai come istruzioni; i CLI girano senza strumenti, in una cartella
  temporanea vuota. Test automatici: variabile `ABA_MOTORE_SIMULATO=1` (motore finto, mai nell'app).
  Le prove: `ABA_MOTORE_SIMULATO=1 uv run --with httpx python -m unittest discover -s tests` (senza httpx le prove
  delle pagine vengono saltate). Il motore simulato accetta `ABA_SIMULATO_ATTESA` (secondi) e `ABA_SIMULATO_ERRORE`
  (`non_collegato`, `limite`, `tempo`, `altro`) per provare attese ed errori.
- Il report del giorno aggiunge "Cosa è uscito" e una riga in italiano per articolo quando un motore è collegato.
- Velocità di Claude (Impostazioni → Intelligenza artificiale, `claude_modo` in `impostazioni.json`): "veloce" =
  Sonnet con ragionamento medio (predefinito), "accurato" = Opus con ragionamento alto, "claude_code" = le impostazioni
  generali di Claude Code del Mac. Senza questa scelta l'app ereditava Opus con ragionamento alto: un riassunto
  dettagliato richiedeva circa 5 minuti. `claude_modello` (a mano) sostituisce il modello.
- Al programma `claude` non arrivano le variabili `ANTHROPIC_*` né `CLAUDE_CODE_*` (tranne `CLAUDE_CODE_OAUTH_TOKEN`):
  così usa sempre l'abbonamento e mai una chiave API a consumo.
- Ogni richiesta all'agente lascia traccia: barra con il tempo trascorso, indicatore "Claude sta lavorando" in ogni
  pagina, avviso quando finisce (anche se si è cambiata pagina), errori vicino ai pulsanti con i dettagli tecnici,
  registro. Le risposte alle domande restano nel registro anche senza "Salva come nota". Chiudendo la finestra mentre
  l'app lavora, chiede conferma.
- Barra dei consumi del piano, sempre in basso: percentuale usata della sessione di 5 ore e della settimana e orario
  in cui si azzerano, come in claude.ai → Impostazioni → Utilizzo (Claude comunica percentuali, non token). I numeri
  arrivano dalla riga `rate_limit_event` che Claude Code scrive con `--output-format stream-json`: l'app non legge
  le credenziali e non chiama i server di Anthropic. Si aggiorna a ogni richiesta dell'app o del report; se
  l'ultima lettura ha più di 15 minuti (`consumi_minuti`) e l'app è aperta, chiede a Claude una sola parola con il
  modello più piccolo. Interruttore in Impostazioni → Intelligenza artificiale (`consumi_auto`). A limite raggiunto
  o con il consumo extra a pagamento in uso non fa richieste da sola. Prove: `tests/test_consumi.py`;
  consumi finti con `ABA_SIMULATO_CONSUMI="24,13"`.
- Elenco articoli: filtro Tutti / Con PDF / Senza PDF (parametro `pdf=si|no`), con i conteggi.
- Spazio previsto a destra nell'interfaccia per la futura chat sulla libreria (passo 4).
- Distribuzione ad altre persone: sito su Cloudflare (cartella `sito/`) con la pagina di download e un installatore da
  incollare nel Terminale; le copie installate da lì si aggiornano da sole (Impostazioni → "Versione e aggiornamenti").
  Questa copia (con `.git`) è quella di sviluppo e si aggiorna da GitHub. Come si pubblica: `docs/distribuzione.md`.
- Il server risponde liberamente solo se chiamato come `127.0.0.1`/`localhost` (altrimenti serve il login dell'accesso
  da fuori casa) e accetta modifiche solo dalle pagine dell'app (`sicurezza.py`, `accesso.py`): un sito aperto nel
  browser non può comandarla.
- Gli agenti di launchd (report delle 20) passano a Claude Code anche `USER`, `LOGNAME`, `SHELL`, `TMPDIR`: con le sole
  `HOME` e `PATH` Claude Code risponde "Not logged in".
- Il saluto della pagina "Oggi" usa `nome` di `impostazioni.json` o, se manca, il nome dell'account del Mac.
- Accesso da fuori casa (Impostazioni → "Accesso da fuori casa", spento finché non lo si configura): l'app resta sul Mac
  e si raggiunge da iPad, telefono o altri computer con Tailscale (`tailscale serve`, gratis, solo dai propri
  dispositivi; consigliato) oppure con Cloudflare Tunnel e il login di Cloudflare Access. L'app
  ascolta solo su `127.0.0.1` (8510 per la finestra, 8511 per il tunnel) e ricontrolla ogni login; da fuori le azioni
  che aprono programmi sul Mac sono sostituite o nascoste. Con l'accesso acceso l'app gira in sottofondo dal login:
  dopo un aggiornamento del codice va fatta ripartire con `launchctl kickstart -k gui/$(id -u)/com.abalibreria.server`.
  Dettagli e preparazione: `docs/accesso-da-fuori.md`. Prove: `tests/test_accesso.py`.
- Studio (`/studio`, `app/studio.py`, `static/studio.js`): il PDF a schermo intero (pdf.js 6.5 in `static/pdfjs/`,
  Apache-2.0), segni con la Apple Pencil (il dito sfoglia, due dita ingrandiscono; "Scrivi anche col dito" nel menu)
  e un foglio di appunti a destra per ogni pagina. I segni li disegna il dispositivo: al Mac arrivano solo i
  salvataggi, in sottofondo. Per ogni articolo: `Studio/appunti.json` (segni per pagina e versione, fogli, ultima
  pagina; per ogni superficie vince la modifica più recente) e `Studio/italiano.pdf` (la traduzione con lo stesso
  impaginato, quando c'è; il pulsante "Italiano" appare solo allora). Sull'iPad, da Safari o dalla schermata Home,
  l'operaio `/sw.js` (`static/studio-sw.js`) tiene i PDF aperti nello Studio e le pagine dello Studio, e il lettore
  tiene gli appunti in IndexedDB: si studia anche col Mac spento e gli appunti passano al Mac appena torna.
  Miniature dello scaffale con Quick Look (`dati/miniature/`). Prove: `tests/test_studio.py`.
- Schermi piccoli (telefono): la colonna di sinistra diventa un menu a scomparsa e la barra dei consumi resta
  attaccata in basso, in forma ridotta (`static/fuori.css`).
- Aggiornamenti dal sito con l'accesso da fuori casa acceso: si installano solo dal Mac; l'app in sottofondo si chiude
  e launchd la fa ripartire (la finestra aperta si ricarica da sola).
