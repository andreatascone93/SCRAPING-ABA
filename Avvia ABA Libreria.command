#!/bin/zsh
# Doppio clic per aprire ABA Libreria nel browser.
# Per chiudere l'app basta chiudere questa finestra del Terminale.
APP_DIR="$HOME/ABA Libreria"
URL="http://localhost:8510"
cd "$APP_DIR" || exit 1
export PATH="$HOME/.local/bin:$PATH"

if curl -s -o /dev/null "$URL"; then
  echo "ABA Libreria è già aperta: apro il browser."
  open "$URL"
  exit 0
fi

echo "Avvio di ABA Libreria… (non chiudere questa finestra finché usi l'app)"
uv run --quiet streamlit run app/ui.py > "$APP_DIR/ultimo_avvio.log" 2>&1 &
SERVER=$!
for i in {1..60}; do
  if curl -s -o /dev/null "$URL"; then break; fi
  sleep 1
done
open "$URL"
echo "ABA Libreria è aperta su $URL"
wait $SERVER
