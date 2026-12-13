#!/bin/bash
# Installa (o reinstalla) ABA Libreria su questo Mac. Si usa così, nel Terminale:
#
#     curl -fsSL __SITO__/installa.sh | bash
#
# Cosa fa:
#   1. scarica l'ultima versione di ABA Libreria da __SITO__ e controlla che il file sia integro;
#   2. installa uv (il programma gratuito che prepara Python per l'app), se manca;
#   3. mette l'app nella cartella "ABA Libreria" della tua cartella Inizio e prepara le sue librerie;
#   4. installa Claude Code (il programma ufficiale di Anthropic, da claude.ai), se manca;
#   5. mette ABA Libreria sulla Scrivania e la apre.
# Non chiede la password del Mac e non tocca nient'altro. Se l'app c'era già, i tuoi articoli, le impostazioni
# e i report restano dove sono: vengono sostituiti solo i file del programma.

set -euo pipefail

# Tutto dentro una funzione: bash legge lo script intero prima di eseguirlo (importante con "curl | bash")
principale() {
  local SITO="${ABA_SITO:-__SITO__}"
  local DEST="${ABA_DESTINAZIONE:-$HOME/ABA Libreria}"
  local BIN="$HOME/.local/bin"
  local PROGRAMMA=(app "ABA Libreria.app" "Avvia ABA Libreria.command" pyproject.toml uv.lock .python-version
                   LEGGIMI.md distribuzione.json)
  local MAC=0
  [ "$(uname -s)" = "Darwin" ] && MAC=1

  passo() { printf '\n\033[1m%s\033[0m\n' "$1"; }
  esci() { printf '\n\033[31m%s\033[0m\n\n' "$1" >&2; exit 1; }

  printf '\n\033[1m== Installazione di ABA Libreria ==\033[0m\n'
  if [ "$MAC" = 0 ] && [ "${ABA_PROVA:-}" != "1" ]; then
    esci "ABA Libreria funziona solo su Mac."
  fi
  if [ -d "$DEST/.git" ]; then
    esci "In \"$DEST\" c'è la copia di sviluppo di ABA Libreria: non la tocco."
  fi
  if curl -s -m 2 -o /dev/null "http://127.0.0.1:8510/api/stato"; then
    esci "ABA Libreria è aperta: chiudila e incolla di nuovo il comando."
  fi

  TMP="$(mktemp -d "${TMPDIR:-/tmp}/aba-installa.XXXXXX")"      # globale: serve anche alla pulizia finale
  trap 'rm -rf "$TMP"' EXIT

  passo "1/5  Scarico ABA Libreria…"
  curl -fsSL "$SITO/versione.txt" -o "$TMP/versione.txt" \
    || esci "Non riesco a raggiungere $SITO: controlla la connessione a internet e riprova."
  local FILE SHA VERSIONE
  read -r FILE SHA VERSIONE < "$TMP/versione.txt"
  if ! [[ "$FILE" =~ ^aba-libreria-[0-9.]+\.tar\.gz$ && "$SHA" =~ ^[0-9a-f]{64}$ ]]; then
    esci "Il sito ha risposto in modo inatteso: riprova più tardi."
  fi
  curl -fSL --progress-bar "$SITO/$FILE" -o "$TMP/$FILE" || esci "Download interrotto: riprova."
  local CALCOLATO
  if command -v shasum >/dev/null 2>&1; then
    CALCOLATO="$(shasum -a 256 "$TMP/$FILE" | cut -d' ' -f1)"
  else
    CALCOLATO="$(sha256sum "$TMP/$FILE" | cut -d' ' -f1)"
  fi
  [ "$CALCOLATO" = "$SHA" ] || esci "Il file scaricato non corrisponde a quello annunciato dal sito: mi fermo."
  mkdir "$TMP/estratto"
  tar -xzf "$TMP/$FILE" -C "$TMP/estratto"
  local NUOVO="$TMP/estratto/aba-libreria"
  [ -f "$NUOVO/app/server.py" ] && [ -f "$NUOVO/distribuzione.json" ] \
    || esci "L'archivio scaricato non contiene ABA Libreria: mi fermo."
  echo "Versione $VERSIONE, file integro."

  passo "2/5  Preparo uv (serve per Python)…"
  if [ -x "$BIN/uv" ]; then
    echo "uv c'è già."
  else
    curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR="$BIN" UV_NO_MODIFY_PATH=1 sh \
      || esci "Non sono riuscito a installare uv: riprova tra poco."
  fi

  passo "3/5  Metto l'app in \"$DEST\"…"
  mkdir -p "$DEST"
  local f
  for f in "${PROGRAMMA[@]}"; do
    rm -rf "${DEST:?}/$f"
    if [ -e "$NUOVO/$f" ]; then mv "$NUOVO/$f" "$DEST/$f"; fi
  done
  echo "Preparo Python e le librerie (la prima volta ci vuole qualche minuto)…"
  (cd "$DEST" && "$BIN/uv" sync --frozen --quiet < /dev/null) \
    || esci "Non sono riuscito a preparare le librerie di Python: riprova, e se si ripete scrivi a chi ti ha dato il link."

  passo "4/5  Claude Code…"
  local CLAUDE=""
  for f in "$BIN/claude" "$HOME/.claude/local/claude" /opt/homebrew/bin/claude /usr/local/bin/claude \
           "$HOME/.npm-global/bin/claude"; do
    if [ -x "$f" ]; then CLAUDE="$f"; break; fi
  done
  if [ -n "$CLAUDE" ]; then
    echo "Claude Code c'è già."
  elif [ "${ABA_SENZA_CLAUDE:-}" = "1" ]; then
    echo "Salto Claude Code: potrai installarlo dall'app, in Impostazioni."
  else
    echo "Installo Claude Code, il programma ufficiale di Anthropic che l'app usa per riassunti e traduzioni…"
    curl -fsSL https://claude.ai/install.sh | bash \
      || echo "Non sono riuscito a installare Claude Code: potrai farlo dall'app, in Impostazioni → Intelligenza artificiale."
  fi

  passo "5/5  Ultimi ritocchi…"
  if [ "$MAC" = 1 ]; then
    if [ -d "$HOME/Desktop" ] && [ ! -e "$HOME/Desktop/ABA Libreria.app" ] && [ ! -e "$HOME/Desktop/Postilla.app" ]; then
      ln -s "$DEST/ABA Libreria.app" "$HOME/Desktop/Postilla.app"
      echo "Ho messo Postilla sulla Scrivania."
    fi
    open "$DEST/ABA Libreria.app"
  fi

  printf '\n\033[32m\033[1mFatto: ABA Libreria è installata.\033[0m\n'
  echo "La trovi sulla Scrivania e nella cartella \"ABA Libreria\" della tua cartella Inizio."
  echo "Per riassunti e traduzioni: nell'app apri Impostazioni → Intelligenza artificiale → Collega Claude."
  echo "Puoi chiudere questa finestra del Terminale."
  echo
}

principale "$@"
