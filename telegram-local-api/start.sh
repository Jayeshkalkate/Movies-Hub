#!/usr/bin/env bash
set -Eeuo pipefail

: "${TELEGRAM_API_ID:?Set TELEGRAM_API_ID from https://my.telegram.org/apps}"
: "${TELEGRAM_API_HASH:?Set TELEGRAM_API_HASH from https://my.telegram.org/apps}"
: "${TELEGRAM_BOT_TOKEN:?Set TELEGRAM_BOT_TOKEN to the MoviesHub bot token}"
: "${GATEWAY_SHARED_SECRET:?Generate a private gateway secret in Render}"

DATA_DIR="${BOT_API_DATA_DIR:-/var/lib/telegram-bot-api}"
API_PORT="${BOT_API_HTTP_PORT:-8081}"
mkdir -p "$DATA_DIR"

telegram-bot-api \
  --api-id="$TELEGRAM_API_ID" \
  --api-hash="$TELEGRAM_API_HASH" \
  --local \
  --http-ip-address=0.0.0.0 \
  --http-port="$API_PORT" \
  --dir="$DATA_DIR" \
  > >( sed -u 's/^/[telegram-bot-api] /' ) \
  2> >( sed -u 's/^/[telegram-bot-api] /' >&2 ) &
API_PID=$!

python /app/gateway.py &
GATEWAY_PID=$!

shutdown() {
  echo "Stopping Telegram Bot API and download gateway..."
  kill -TERM "$GATEWAY_PID" "$API_PID" 2>/dev/null || true
  wait "$GATEWAY_PID" 2>/dev/null || true
  wait "$API_PID" 2>/dev/null || true
}
trap shutdown TERM INT

set +e
wait -n "$API_PID" "$GATEWAY_PID"
STATUS=$?
set -e
shutdown
exit "$STATUS"
