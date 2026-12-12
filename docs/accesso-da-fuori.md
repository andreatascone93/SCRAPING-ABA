# Accesso da fuori casa (Cloudflare)

Serve per aprire ABA Libreria dall'iPad, dal telefono o da un altro computer. **L'app e gli articoli restano sul Mac**:
Cloudflare fa da portineria (chiede il login) e fa passare le pagine. Quindi il Mac deve essere acceso, sveglio
e collegato a internet; Claude continua a lavorare sul Mac con l'abbonamento di Andrea e il report delle 20 non cambia.

Non è un sito "vero" ospitato su Cloudflare, e non può esserlo: un sito non può usare l'abbonamento Claude
(Anthropic vieta il login Claude dentro app di terzi; va bene solo Claude Code installato sul computer di chi lo usa)
e la lettura delle cartelle locali da una pagina web funziona solo in Chrome/Edge su computer.

## Come è fatto

```
iPad, telefono ── https://libreria.tuodominio.it ──► Cloudflare Access (login) ──► Cloudflare Tunnel
                                                                                   │  collegamento in uscita dal Mac
                                                    cloudflared sul Mac ◄──────────┘
                                                          │
                                                          ▼
                                       ABA Libreria, porta 8511 (ricontrolla il login)
```

- `cloudflared` (LaunchAgent `com.abalibreria.tunnel`) apre un collegamento **in uscita**: sul router non si apre niente.
- L'app resta in funzione in sottofondo dal login del Mac (LaunchAgent `com.abalibreria.server`), anche a finestra chiusa.
- L'app ascolta su due porte, tutte e due solo su `127.0.0.1`: **8510** per la finestra dell'app (nessun login) e
  **8511** per il tunnel. Sulla 8511, e per qualunque richiesta che porti le intestazioni di Cloudflare o che chiami
  il Mac con un nome diverso da `127.0.0.1`/`localhost`, `app/accesso.py` pretende il gettone di Cloudflare Access
  (`Cf-Access-Jwt-Assertion`) e ne ricontrolla firma, codice AUD, squadra, scadenza ed email. Se su Cloudflare la
  protezione venisse tolta per sbaglio, da fuori non entra comunque nessuno.
- Da fuori non si possono usare le azioni che aprono programmi sul Mac (Anteprima, Finder, Word, Terminale per
  "Collega Claude", scelta della cartella) né cambiare chi può entrare: al loro posto ci sono "Apri il PDF",
  "Scarica per Word" e il caricamento del PDF dalla pagina dell'articolo.
- Le pagine viste da fuori hanno `Cache-Control: private, no-store`: Cloudflare non tiene copie degli articoli.
- Il token del tunnel sta in `dati/tunnel-token` (leggibile solo dall'utente del Mac, fuori da git).

## Cosa serve

1. Un account Cloudflare (gratuito) con dentro **un dominio** (circa 10 € l'anno; senza dominio Cloudflare dà solo
   indirizzi provvisori che cambiano a ogni avvio).
2. Zero Trust con il piano gratuito (fino a 50 persone).
3. Il programma `cloudflared` sul Mac, versione 2025.4.0 o successiva: `brew install cloudflared`, oppure il file
   scaricato dalla pagina ufficiale di Cloudflare messo in `~/ABA Libreria/strumenti/cloudflared`.

## Preparazione (una volta sola)

I nomi dei menu sono quelli del pannello di Cloudflare al 9 dicembre 2026.

1. **Tunnel**: *Networking → Tunnels → Create a tunnel*, dare un nome (es. `aba-libreria`). Alla schermata con il
   comando di installazione **non serve eseguirlo**: basta copiarlo, contiene il token.
2. **Indirizzo**: nel tunnel, scheda *Routes → Add route → Published application*: sottodominio (es. `libreria`),
   dominio, e come *Service URL* `http://127.0.0.1:8511`.
3. **Login**: *Zero Trust → Access controls → Applications → Create new application → Self-hosted and private →
   Add public hostname*, stesso indirizzo del punto 2. Regola *Allow* con l'email di Andrea; metodo di accesso
   "One-time PIN" (codice via email) o Google. Dalla scheda dell'applicazione copiare l'**Application Audience (AUD) Tag**.
   Il nome della squadra è quello scelto alla prima apertura di Zero Trust (`nome.cloudflareaccess.com`).
4. **Nell'app, sul Mac**: *Impostazioni → Accesso da fuori casa → Dati di Cloudflare*: indirizzo, nome della squadra,
   codice AUD, email, e nel campo del token incollare il comando copiato al punto 1. Accendere l'interruttore.
5. **Prova da fuori**: il pulsante bussa all'indirizzo senza login e controlla che risponda la portineria di Cloudflare.
   Poi provare dal telefono con la rete cellulare.
6. **Claude dall'app in sottofondo**: chiudere la finestra dell'app e, dal telefono, chiedere un riassunto breve.
   Se risponde "Claude non è collegato" mentre dalla finestra funziona, all'app avviata da launchd manca qualche
   variabile dell'utente (`USER`, `LOGNAME`, `SHELL`, `TMPDIR`): si vede con `launchctl print gui/$(id -u)/com.abalibreria.server`.

## Dopo un aggiornamento del codice

L'app in sottofondo va fatta ripartire, altrimenti continua a girare la versione vecchia:

```
launchctl kickstart -k gui/$(id -u)/com.abalibreria.server
```

## Spegnere

Interruttore in *Impostazioni → Accesso da fuori casa*: il tunnel si ferma subito e l'app rifiuta chiunque arrivi da
fuori. Per togliere tutto anche da Cloudflare: cancellare l'applicazione Access, la rotta e il tunnel.

## Registri

`logs/tunnel.log` (cloudflared), `logs/server.log` (app in sottofondo; le richieste rifiutate sono le righe "Rifiutata…").
