#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ $EUID == 0 ]]; then
  echo 'デスクトップにログインする一般ユーザーで実行してください。' >&2
  exit 1
fi
sudo apt-get update
sudo apt-get install -y python3-venv chromium fonts-noto-cjk curl
python3 -m venv .venv
.venv/bin/python -m pip install --only-binary=:all: -r requirements.txt
mkdir -p "$HOME/.config/labwc" "$HOME/.local/bin" "$HOME/Pictures/Frame"
launcher="$HOME/.local/bin/pi-photo-frame"
printf '#!/bin/bash\nexec bash %q\n' "$PWD/start.sh" > "$launcher"
chmod +x "$launcher"
autostart="$HOME/.config/labwc/autostart"
line='"$HOME/.local/bin/pi-photo-frame" >> "$HOME/.cache/pi-photo-frame.log" 2>&1 &'
mkdir -p "$HOME/.cache"
grep -Fxq "$line" "$autostart" 2>/dev/null || printf '\n%s\n' "$line" >> "$autostart"
echo '設定完了。デスクトップ自動ログインと画面消灯の設定を確認して再起動してください。'
