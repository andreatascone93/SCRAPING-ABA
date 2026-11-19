#!/bin/zsh
# Avvio di riserva: apre ABA Libreria nel browser invece che nella finestra dell'app.
# Per chiudere l'app basta chiudere questa finestra del Terminale.
APP_DIR="$HOME/ABA Libreria"
URL="http://127.0.0.1:8510"
cd "$APP_DIR" || exit 1
export PATH="$HOME/.local/bin:$PATH"

if curl -s -o /dev/null "$URL/api/stato"; then
  echo "ABA Libreria è già aperta: apro il browser."
  open "$URL"
  exit 0
fi

echo "Avvio di ABA Libreria… (non chiudere questa finestra finché usi l'app)"
uv run --quiet python app/server.py >> "$APP_DIR/logs/app.log" 2>&1 &
SERVER=$!
for i in {1..60}; do
  if curl -s -o /dev/null "$URL/api/stato"; then break; fi
  sleep 1
done
open "$URL"
echo "ABA Libreria è aperta su $URL"
wait $SERVER
