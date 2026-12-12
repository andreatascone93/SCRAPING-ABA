#!/bin/bash
# Pubblica il sito di ABA Libreria su Cloudflare (Workers con soli file statici: piano gratuito).
#
#   sito/pubblica.sh
#
# Serve Node (per npx) e l'accesso a Cloudflare: la prima volta `npx wrangler@4 login` apre il browser.
# Costruisce sito/dist/ dall'ultimo commit (vedi costruisci.py) e lo carica. Alla prima pubblicazione scopre
# l'indirizzo del sito (…workers.dev), lo salva in sito/indirizzo.txt e ricostruisce con quello.
set -euo pipefail
cd "$(dirname "$0")"

UV="$HOME/.local/bin/uv"
[ -x "$UV" ] || UV="$(command -v uv)"
WRANGLER=(npx --yes wrangler@4)

costruisci() { "$UV" run --quiet --no-project --python 3.12 python costruisci.py "$@"; }

SITO="$(tr -d '[:space:]' < indirizzo.txt 2>/dev/null || true)"
if [ -z "$SITO" ]; then
  echo "Prima pubblicazione: carico il sito per scoprire il suo indirizzo…"
  costruisci --sito "https://indirizzo-da-scoprire.invalid"
  USCITA="$("${WRANGLER[@]}" deploy 2>&1 | tee /dev/stderr)"
  SITO="$(grep -Eo 'https://[a-z0-9-]+(\.[a-z0-9-]+)*\.workers\.dev' <<<"$USCITA" | head -1 || true)"
  if [ -z "$SITO" ]; then
    echo "Non trovo l'indirizzo nella risposta di Cloudflare: scrivilo in sito/indirizzo.txt e rilancia." >&2
    exit 1
  fi
  echo "$SITO" > indirizzo.txt
  echo "Indirizzo del sito: $SITO (salvato in sito/indirizzo.txt: fanne il commit)"
fi

costruisci --sito "$SITO"
"${WRANGLER[@]}" deploy
echo
echo "Pubblicato: $SITO"
echo "Comando di installazione: curl -fsSL $SITO/installa.sh | bash"
