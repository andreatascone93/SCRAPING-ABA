# ABA Libreria

Doppio clic su **Avvia ABA Libreria.command** (qui o sulla Scrivania): si apre il browser con la libreria.
Per chiudere l'app chiudi la finestra del Terminale che si apre insieme.

- `Libreria/` – gli articoli: `Libreria/<Topic>/<Anno>_<Autori>_<Titolo>_<Rivista>/` con il PDF e `metadati.json`.
  Le cartelle sono la fonte di verità; `catalogo.db` è solo un indice (pulsante "Ricostruisci catalogo").
- `Libreria/Da classificare/_Da verificare/` – PDF non riconosciuti automaticamente, da confermare nell'app.
- `app/` – il codice (Python + Streamlit, gestito con `uv`).
  - `libreria.py` cartelle, metadati e catalogo SQLite
  - `importa.py` riconoscimento PDF (DOI nel testo → Crossref, altrimenti titolo dal nome del file)
  - `ui.py` interfaccia
  - `importa_cartella.py` import di una cartella intera da riga di comando
