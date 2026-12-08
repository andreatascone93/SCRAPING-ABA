# ABA Libreria

**Per aprirla:** doppio clic su **ABA Libreria.app** (qui o sulla Scrivania). Si apre una finestra
come una normale app del Mac; chiudendola si chiude tutto.
Avvio di riserva: `Avvia ABA Libreria.command` apre la stessa interfaccia nel browser.

## Cosa c'è dentro

- `Libreria/` – gli articoli: `Libreria/<Raccolta>/<Anno>_<Autori>_<Titolo>_<Rivista>/` con il PDF e `metadati.json`.
  Le cartelle sono la fonte di verità; `catalogo.db` è solo un indice (Impostazioni → Ricostruisci catalogo).
  Ogni articolo ha un `id` stabile in `metadati.json`, che non cambia quando la cartella viene spostata.
  - `Libreria/Da classificare/_Da verificare/` – PDF non riconosciuti automaticamente, da confermare nell'app.
  - Gli articoli senza PDF ("da procurare") hanno solo `metadati.json`: si allega il PDF trascinandolo nella loro pagina.
- Nella cartella di ogni articolo possono comparire anche: `testo.json` (testo per pagina), `riassunto.md`,
  `traduzione.md`, `traduzione_parziale.json` (traduzione completa interrotta, per riprenderla),
  `scheda-procedura.md` (e `-2`, `-3`… se l'articolo ha più procedure: la scheda per le Misurazioni) e un `.docx`
  quando si usa "Apri in Word". Le note dell'agente stanno in `metadati.json` → `note`.
- `Report/` – i report giornalieri delle riviste seguite (`AAAA-MM-GG.md` leggibile + `.json` per l'app).
- `dati/` – riviste seguite (`riviste.json`) e storico dei report (`report.db`, per non segnalare due volte lo stesso articolo).
- `impostazioni.json` – email Unpaywall, chiave OpenAlex, orario del report.
- `logs/` – registri dell'app e del report.

## Il codice (`app/`, Python gestito con `uv`)

| File | Cosa fa |
|---|---|
| `libreria.py` | cartelle, metadati, catalogo SQLite, spostamenti tra raccolte |
| `importa.py` | riconoscimento dei PDF (DOI nel testo → Crossref, altrimenti titolo dal nome del file) |
| `ricerca.py` | ricerca su PubMed, OpenAlex, ERIC, Crossref; download dei soli PDF open access |
| `riviste.py` | elenco delle riviste seguite |
| `report.py` | report giornaliero (funziona anche ad app chiusa: `uv run python app/report.py`) |
| `pianifica.py` | installa/aggiorna l'avvio automatico del report con launchd |
| `server.py` | server web locale (FastAPI) e API dell'interfaccia |
| `templates/`, `static/` | interfaccia (HTML, CSS, JavaScript, nessuna risorsa esterna) |
| `motori.py` | motori IA tramite abbonamento: Claude Code CLI (predefinito); Gemini CLI non disponibile (vedi sotto); solo testo dentro/fuori |
| `testo.py` | estrae il testo dei PDF pagina per pagina in `testo.json` (riconosce i PDF scansionati) |
| `ia.py` | riassunti, traduzioni (riprendibili), domande, note, coda "riassumi raccolta", sintesi del report |
| `scheda.py` | «Scheda procedura»: trascrive la procedura di un articolo in un file per le Misurazioni del gestionale (forma in `docs/scheda-procedura.md`) |
| `finestra.py` | finestra nativa del Mac (pywebview) usata da `ABA Libreria.app` |
| `importa_cartella.py` | import di un'intera cartella da riga di comando |

## Regole

- Solo fonti ufficiali e gratuite e PDF open access legali: niente Sci-Hub, LibGen o scraping di Google Scholar.
- I file originali di Andrea non vengono mai modificati né cancellati: l'import fa sempre una copia.
- Nessun dato personale nello User-Agent delle richieste (`ABA-Libreria/1.0`).
- Motore IA: Claude (Claude Code CLI con l'abbonamento Claude di Andrea; si collega da Impostazioni → "Collega Claude").
  Gemini CLI non è utilizzabile: da giugno 2026 Google non consente più l'accesso con account personali
  (anche Google AI Pro/Ultra); servirebbe una chiave API a pagamento, non ancora implementata.
  La CLI di Antigravity (`agy`) non va integrata: i suoi termini vietano l'accesso tramite software di terzi.
- Intelligenza artificiale solo tramite gli abbonamenti personali (nessuna chiave API). Il testo degli articoli
  è passato ai modelli come dato da elaborare, mai come istruzioni; i CLI girano senza strumenti, in una cartella
  temporanea vuota. Test automatici: variabile `ABA_MOTORE_SIMULATO=1` (motore finto, mai nell'app).
  Le prove: `ABA_MOTORE_SIMULATO=1 uv run python -m unittest discover -s tests`.
- Il report del giorno aggiunge "Cosa è uscito" e una riga in italiano per articolo quando un motore è collegato.
- Spazio previsto a destra nell'interfaccia per la futura chat sulla libreria (passo 4).
