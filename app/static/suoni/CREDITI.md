# Da dove vengono i suoni dei reel

Le registrazioni di questa cartella sono ritagli di suoni di **BigSoundBank** (https://bigsoundbank.com),
registrati da **Joseph Sardin** e messi da lui nel pubblico dominio con la licenza **CC0 1.0**: si possono usare
anche a scopo commerciale, modificare e ridistribuire. Citare l'autore non è obbligatorio, ma è gradito: per
questo sta scritto qui. Le condizioni del sito: https://bigsoundbank.com/droit.html (lette il 22/12/2026).

I file di partenza sono stati scaricati il 22/12/2026 dagli indirizzi qui sotto.

| File | Che cosa si sente | Registrazione di partenza |
| --- | --- | --- |
| `tasto-01` … `tasto-13` | i colpi di una battitura lenta su una macchina da scrivere (una Hermes Precisa 305, dice la scheda del sito) | n. 2837 · https://bigsoundbank.com/UPLOAD/flac/2837.flac |
| `tasto-14` | un tasto solo della stessa macchina | n. 2842 · https://bigsoundbank.com/UPLOAD/flac/2842.flac |
| `spazio-01` | la barra dello spazio | n. 2843 · https://bigsoundbank.com/UPLOAD/flac/2843.flac |
| `campanello-01`, `campanello-02` | il campanello di fine riga | n. 2844 e 2845 · https://bigsoundbank.com/UPLOAD/flac/2844.flac · https://bigsoundbank.com/UPLOAD/flac/2845.flac |
| `penna-01`, `penna-02` | una matita che scrive sul foglio | n. 3233 e 3235 · https://bigsoundbank.com/UPLOAD/flac/3233.flac · https://bigsoundbank.com/UPLOAD/flac/3235.flac |
| `tratto-01`, `tratto-02` | un tratto deciso di matita (una firma) | n. 3236 e 3237 · https://bigsoundbank.com/UPLOAD/flac/3236.flac · https://bigsoundbank.com/UPLOAD/flac/3237.flac |
| `evidenziatore-01` | un pennarello che colora | n. 1426 · https://bigsoundbank.com/UPLOAD/flac/1426.flac |
| `pagina-01` … `pagina-04` | una pagina di carta che viene girata | n. 2213, 2215, 2210 e 2212 · https://bigsoundbank.com/UPLOAD/flac/2213.flac (e gli altri numeri allo stesso modo) |
| `tic-01` … `tic-03`, `tac-01` … `tac-03` | il battito forte e quello debole di una sveglia meccanica | n. 2816 · https://bigsoundbank.com/UPLOAD/flac/2816.flac |

## Che cosa è stato fatto alle registrazioni

Niente effetti. Ogni suono è stato ritagliato dalla registrazione, portato a una traccia sola (mono) a 48 kHz e
16 bit, con una dissolvenza brevissima all'inizio e alla fine. Alla matita, al tratto, al pennarello e alle pagine
è stato tolto il rimbombo del tavolo (i suoni sotto i 90-150 Hz). I suoni di una stessa famiglia sono stati portati
allo stesso volume; le punte più alte dei colpi (pochi decimi di millisecondo) sono state arrotondate. La matita,
il tratto e il pennarello sono strisce che si ripetono senza che si senta la giuntura: il reel ne suona un pezzo
lungo quanto il gesto.

Come si usano: `static/suoni.js` (li carica, li suona nell'anteprima e monta la traccia audio del video) e
`static/verticale.js` (decide quale suono cade in quale istante). I nomi dei file contano: `<famiglia>-NN.wav`.
