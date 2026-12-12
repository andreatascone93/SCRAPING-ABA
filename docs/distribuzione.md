# Distribuzione: ABA Libreria per altre persone

Scelta di Andrea (12 dicembre 2026): ognuno installa l'app **sul proprio Mac**, con i propri articoli e il proprio
abbonamento Claude. Su Cloudflare c'è solo il sito da cui si scarica l'app e da cui l'app prende gli aggiornamenti.

Perché non un sito "vero": Anthropic non permette il login con l'abbonamento Claude dentro app o siti di terzi
([regole](https://code.claude.com/docs/en/legal-and-compliance)); va bene che ognuno usi Claude Code, il programma
ufficiale, con il proprio abbonamento. E una pagina web può leggere le cartelle del computer solo in Chrome/Edge.

## Il sito

Cartella `sito/`:

| File | Cosa fa |
|---|---|
| `index.html` | pagina con le istruzioni e il comando da incollare nel Terminale |
| `installa.sh` | installatore: scarica l'archivio e ne controlla lo sha256, installa uv (astral.sh) se manca, mette l'app in `~/ABA Libreria` (sostituisce solo i file del programma), `uv sync --frozen`, installa Claude Code con l'installatore ufficiale (claude.ai/install.sh) se manca, collegamento sulla Scrivania, apre l'app. Non chiede la password. Si rifiuta di toccare una copia con `.git` e chiede di chiudere l'app se è aperta. |
| `costruisci.py` | costruisce `sito/dist/` dall'ultimo commit: archivio `aba-libreria-<versione>.tar.gz` con i soli file del programma salvati in git (niente articoli, impostazioni, registri), `versione.json` (per l'app), `versione.txt` (per l'installatore), pagina e installatore con l'indirizzo del sito |
| `pubblica.sh` | costruisce e pubblica con `npx wrangler@4 deploy` (Workers, solo file statici, piano gratuito). Alla prima volta scopre l'indirizzo `…workers.dev` e lo salva in `indirizzo.txt` |
| `wrangler.jsonc` | configurazione di Cloudflare (nome `aba-libreria`, cartella `dist`) |
| `_headers` | intestazioni di sicurezza; gli archivi (con la versione nel nome) si possono tenere in cache per sempre |
| `indirizzo.txt` | l'indirizzo pubblico del sito (vuoto finché non si pubblica la prima volta) |

Versione: `AAAA.MM.GG.N` = data dell'ultimo commit + numero di commit del ramo, quindi cresce da sola a ogni
modifica unita. "Cosa cambia" nell'app = i titoli delle ultime richieste di modifica unite su GitHub.

## Pubblicare (dal Mac di Andrea)

```
cd ~/ABA\ Libreria && git pull           # main aggiornato e senza modifiche in sospeso
npx --yes wrangler@4 login               # solo la prima volta: si apre il browser su Cloudflare
sito/pubblica.sh
```

Dopo la prima pubblicazione fare il commit di `sito/indirizzo.txt`. Per cambiare indirizzo (per esempio un dominio
proprio) basta scriverlo lì e ripubblicare: le copie già installate continuano a chiedere gli aggiornamenti al vecchio
indirizzo finché non si reinstallano, quindi conviene tenere attivo anche quello.

## Nell'app

- `app/aggiornamenti.py`: legge `distribuzione.json` (creato da `costruisci.py`, presente solo nelle copie installate
  dal sito), controlla `versione.json` all'avvio (al massimo ogni 12 ore) e da Impostazioni → "Versione e aggiornamenti".
  Installa: scarica, controlla sha256 e contenuto, sposta i file del programma attuali in `.aggiornamento-precedente/`,
  mette i nuovi, `uv sync --frozen`; se qualcosa va storto rimette quelli di prima. Poi l'app si riavvia.
  La copia di sviluppo (con `.git`, senza `distribuzione.json`) non si aggiorna mai da sola.
- `app/sicurezza.py` + `app/accesso.py`: il server risponde liberamente solo se chiamato come `127.0.0.1`/`localhost`
  (altrimenti serve il login dell'accesso da fuori casa), e le richieste che modificano qualcosa devono partire dalle
  pagine dell'app (`Origin`, `Sec-Fetch-Site`): un sito aperto nel browser non può comandarla.
- Accesso dall'iPad: ogni copia installata ha anche "Accesso da fuori casa" (Cloudflare Tunnel + Access, spento
  finché non lo si configura; vedi `docs/accesso-da-fuori.md`). Con l'accesso acceso gli aggiornamenti si installano
  solo dal Mac; l'app in sottofondo si chiude e launchd la fa ripartire.
- Saluto nella pagina "Oggi": `nome` in `impostazioni.json`, altrimenti il nome dell'account del Mac.
- Su un Mac senza Claude Code, Impostazioni → Intelligenza artificiale ha "Installa e collega Claude"
  (installatore ufficiale e poi accesso, in una finestra del Terminale).

## Prove

- Automatiche: `tests/test_distribuzione.py` (sito costruito, aggiornamento completo, impronta sbagliata, ripristino,
  annunci strani, protezioni del server).
- Prova completa fatta il 12 dicembre 2026 su Linux con `ABA_PROVA=1`: sito servito in locale, installazione con
  `ABA_DESTINAZIONE` e `ABA_SENZA_CLAUDE=1`, poi versione nuova pubblicata e aggiornamento dall'app (dati intatti),
  reinstallazione sopra una copia esistente. Variabili dell'installatore solo per le prove: `ABA_SITO`,
  `ABA_DESTINAZIONE`, `ABA_SENZA_CLAUDE`, `ABA_PROVA`.
- Da fare su un Mac vero: installazione da zero (uv, Python, Claude Code, Scrivania), apertura dell'app e riavvio
  dopo un aggiornamento.
