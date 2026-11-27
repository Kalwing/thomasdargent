#!/bin/zsh
# Pull quotes added remotely (/api/quotes/add) into public/data/quotes.json.
# The server inbox is left untouched: push_prod.sh prunes it after the next deploy.
REMOTE_INBOX="/var/www/thomasdargent/quotes_inbox.json"
TMP=$(mktemp) || exit 1
trap 'rm -f "$TMP"' EXIT

scp -q "kalwing:$REMOTE_INBOX" "$TMP" 2>/dev/null || { echo "No inbox on the server, nothing to pull."; exit 0; }
python3 -m flask_app.quote_store merge "$TMP" public/data/quotes.json || exit 1
./scripts/prepare_quote.sh
