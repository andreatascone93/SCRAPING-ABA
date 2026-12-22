# Bozze e banco del post (Divulgazione)

Chiesto da Andrea il 17/12/2026 dentro il piano «gestione editoriale personalizzabile» (Lavoro A).
Il codice è in `app/bozze.py` (funzioni e pagine), più alcune modifiche in `app/divulgazione.py`.

## Dove stanno i dati

| File | Cosa contiene |
| --- | --- |
| `dati/divulgazione/bozze.json` | i post senza data; stessa forma di una settimana, con id `bozze` |
| `dati/divulgazione/cestino.json` | i post tolti, con `cestinato_il` e `cestinato_da`; spariscono dopo 30 giorni |
| `dati/divulgazione/ritagli.json` | `{"ritagli": [...]}`: slide (`tipo: slide`) o pezzi di testo (`tipo: testo`) da riusare |
| `dati/divulgazione/backup/AAAA-Wnn-prima-delle-bozze.json` | copia della settimana prima dello spostamento dei post importati |

Bozze e cestino hanno la stessa forma delle settimane, così le funzioni esistenti (`modifica`, `revisiona`,
`rifai`, `scrivi_slot`, `salva_immagini`, `togli`) funzionano anche con `sid="bozze"`.
`divulgazione.modificabile(sid)` dice dove un post si può cambiare (settimane e bozze, non il cestino).

## Ciclo di un post

- `idea` (solo nelle bozze): nessun testo ancora; campi `appunto` (cosa vuole dire Andrea), `rubrica`,
  `argomento`, `uids` (articoli della libreria), `indicazioni`. «Scrivi con Claude» usa `scrivi_slot`.
- `bozza` → `approvato` (nelle bozze si chiama «Pronto») → programmato in una settimana → `pubblicato`.
- «Sposta nelle bozze»: toglie giorno, posto nel piano e N° (salvo serie e post importati); il N° vecchio resta
  in `numero_era` e torna se è ancora libero. Al suo posto nella settimana torna il riquadro vuoto del piano.
- «Programma»: al posto di un riquadro vuoto, al posto di un post scritto (che va nelle bozze), in un posto del
  piano di una settimana non ancora preparata (si prepara da sola con `imposta`, senza Claude) o in più.
- «Crea una variante»: copia nelle bozze con `variante_di`.
- Un episodio di serie nelle bozze conta come preso (`episodi_usati` legge anche le bozze).
- Gli articoli nelle bozze non tornano tra i candidati delle settimane (`_gia_usati` legge anche le bozze).

## Banco del post

> Dal 22/12/2026 il banco è stato rifatto: schede con id, operazioni, proposte di Claude da accettare. Vedi `docs/banco.md`.
> Dal banco di un post che ha già un testo si ricavano anche un reel e le storie: vedi `docs/reel-e-storie.md`.
> Quello che segue descrive la prima versione.

`/divulgazione/post/{settimana o bozze}/{id}`: slide grandi con i loro campi e, per ogni slide di testo,
«Riscrivi questa» (`riscrivi_slide`, prompt `FORMATO_JSON_DIVULGA_SLIDE`, Opus alto), «Blocca» (campo
`bloccata` della slide: `revisiona` e `rifai` la rimettono identica al suo posto), sposta, duplica, ai ritagli,
elimina. A destra aspetto, «Chiedi a Claude», didascalia; poi fonti, note, modifiche chieste e versioni.

Versioni: `_versione(p, motivo, tipo)` mette in `p["versioni"]` (al massimo 15) il testo di prima di ogni
intervento di Claude, prima delle correzioni a mano (al massimo una ogni 30 minuti) e prima di tornare a una
versione. `torna_a_versione` le rimette.

## Una volta sola

`migra_importati()` (alla prima apertura di `/divulgazione/bozze`) sposta nelle bozze i post con il campo
`importato` messi «fuori piano» in una settimana (le serie preparate fuori dall'app), dopo averne fatto il
backup; poi segna `divulgazione_bozze_migrate` nelle impostazioni.

## Prove

    ABA_MOTORE_SIMULATO=1 uv run --with httpx python -m unittest tests.test_bozze
