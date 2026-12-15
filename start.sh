#!/bin/bash
set -eu
cd "$(dirname "$0")"
.venv/bin/python frame.py &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
url=http://127.0.0.1:8765/
for attempt in {1..60}; do
  kill -0 "$pid"
  if curl -fs --max-time 2 "$url" >/dev/null; then
    # Avoid the keyring creation prompt on unattended desktop login.
    chromium --kiosk --disable-features=Translate --password-store=basic --no-first-run --noerrdialogs --disable-session-crashed-bubble \
      --user-data-dir="$HOME/.config/pi-photo-frame/chromium" "$url"
    exit
  fi
  sleep 1
done
echo '表示サーバーが起動しませんでした。' >&2
exit 1
