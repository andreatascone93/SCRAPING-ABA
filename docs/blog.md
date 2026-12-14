# Blog «Variabile indipendente»

Scelta di Andrea (14 dicembre 2026): un sito semplice, senza dominio proprio per ora e senza piattaforme "social"
(niente Substack). Ogni articolo approfondisce un carosello di Instagram. Postilla lo scrive, Andrea lo rivede e lo
approva, poi «Pubblica il sito» lo mette online su Cloudflare Pages (gratuito, indirizzo `…pages.dev`).

## Come si usa

1. **Divulgazione** → su un carosello, menù **Claude** → «Scrivi l'approfondimento per il blog». Claude rilegge le
   stesse fonti del carosello (il PDF completo se c'è, altrimenti riassunto o abstract) e scrive 1.200-1.800 parole
   con le citazioni [1] numerate come nelle slide. La bibliografia la compone Postilla dai metadati.
2. **Blog** (nel menù, sotto Divulgazione) → si apre l'articolo, si corregge (si salva da solo), «Anteprima» mostra la
   pagina come sarà online, «Approva per il sito».
3. **Impostazioni del sito**: nome e cognome, ruolo, iscrizione all'Albo, partita IVA (obbligatoria per legge sul sito
   di chi ce l'ha), email facoltativa, testo «Chi sono».
4. **Pubblica il sito**. La prima volta serve «Collega Cloudflare»: si apre il Terminale, installa Node.js se manca
   (in `~/.local/postilla-node`, senza password) e fa `wrangler login` nel browser (account Cloudflare gratuito).
   Alla prima pubblicazione Postilla crea il progetto Pages `variabile-indipendente` e salva l'indirizzo.

## Il sito

Statico, senza cookie né tracciamenti (quindi niente banner), senza JavaScript: prima pagina con gli articoli,
pagina di ogni articolo con le fonti e i DOI, «Chi sono», «Note legali e privacy», feed RSS, sitemap, pagina 404.
Grafica di Postilla «a matita»: carta, inchiostro, tratteggio pastello, Bricolage per i titoli.
Solo gli articoli approvati vanno online; l'indirizzo di un articolo già online non cambia più.

## Dove sta

| Cosa | Dove |
|---|---|
| codice | `app/blog.py`, `app/templates/blog*.html`, `app/static/blog.js`, `blog.css`, `blog-sito.css` (lo stile del sito) |
| articoli | `dati/blog/articoli/<id>.json` |
| sito costruito | `dati/blog/sito/` (pubblicato) e `dati/blog/anteprima/` (anteprima nell'app, con le bozze) |
| impostazioni | `impostazioni.json`, chiavi `blog_*` (`blog_indirizzo` dopo la prima pubblicazione) |
| prove | `tests/test_blog.py` |

Per un dominio proprio, più avanti: si collega al progetto Pages dal pannello di Cloudflare e si scrive il nuovo
indirizzo in `blog_indirizzo`.
