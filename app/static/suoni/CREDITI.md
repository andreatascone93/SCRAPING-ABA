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
| `scarta-01`, `scarta-02` | la carta di un pacco regalo che viene aperto: i primi crepitii (da 0,15 a 1,80 s della registrazione) e la carta che si apre, sempre più fitta, fino a fermarsi di colpo (da 11,03 a 13,56 s) | n. 3533, «Gift Package, Opening #1», di Joseph Sardin e Axeline T. · https://bigsoundbank.com/UPLOAD/flac/3533.flac (scaricata il 24/12/2026) |
| `urlo-01` | un urlo (l'«urlo di Wilhelm») | n. 477 · https://bigsoundbank.com/UPLOAD/mp3/0477.mp3 (scaricata il 24/12/2026): vedi la nota qui sotto |

## L'urlo

`urlo-01` è l'«urlo di Wilhelm», registrato nel 1951 per il film *Distant Drums* e poi riusato in centinaia di film.
La copia usata qui viene da BigSoundBank (n. 477), che nella sua scheda **non ne dichiara la licenza**: per questo
file non vale la frase sul CC0 scritta in cima. La registrazione originale di quella sessione è stata pubblicata nel
2023 con licenza CC0 da Craig Smith per conto dell'archivio della University of Southern California, su Freesound
(raccolta «Sunset Editorial») e su Internet Archive: https://blog.freesound.org/?p=1515 e
https://blog.archive.org/2023/05/20/crash-bark-boom-the-usc-sound-effects-library/ (lette il 24/12/2026 attraverso
la voce «Wilhelm scream» di Wikipedia). Se servisse una copia dalla licenza certa, va presa da lì e ritagliata allo
stesso modo.

## Che cosa è stato fatto alle registrazioni

Niente effetti. Ogni suono è stato ritagliato dalla registrazione, portato a una traccia sola (mono) a 48 kHz e
16 bit, con una dissolvenza brevissima all'inizio e alla fine. Alla matita, al tratto, al pennarello e alle pagine
è stato tolto il rimbombo del tavolo (i suoni sotto i 90-150 Hz). I suoni di una stessa famiglia sono stati portati
allo stesso volume; le punte più alte dei colpi (pochi decimi di millisecondo) sono state arrotondate. La matita,
il tratto e il pennarello sono strisce che si ripetono senza che si senta la giuntura: il reel ne suona un pezzo
lungo quanto il gesto.

La carta del pacco e l'urlo (24/12/2026) sono colpi singoli, suonati sempre per intero. Alla carta è stato tolto il
rimbombo sotto i 100 Hz; i due pezzi hanno lo stesso guadagno (restano nel rapporto in cui sono stati registrati) e
le punte più alte dei crepitii sono state arrotondate (15 campioni nel primo pezzo, 153 nel secondo). Dell'urlo è
stata tenuta la parte da 0,035 a 1,12 s. I due pezzi della carta sono registrazioni diverse, non varianti dello
stesso suono: la scenetta le chiama una dopo l'altra (`v: 4` la prima, `v: 13` la seconda).

Come si usano: `static/suoni.js` (li carica, li suona nell'anteprima e monta la traccia audio del video) e
`static/verticale.js` (decide quale suono cade in quale istante). I nomi dei file contano: `<famiglia>-NN.wav`.
