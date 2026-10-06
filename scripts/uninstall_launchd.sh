#!/bin/bash
# launchd görevini durdurur ve plist dosyasını siler. Veriye (data/, logs/, out/) dokunmaz.
set -euo pipefail

LABEL="com.haberajansi.bot"
TARGET="$HOME/Library/LaunchAgents/$LABEL.plist"
DOMAIN="gui/$(id -u)"

launchctl bootout "$DOMAIN/$LABEL" 2> /dev/null || echo "Görev yüklü değildi."
if [[ -f "$TARGET" ]]; then
  rm "$TARGET"
  echo "Silindi: $TARGET"
fi
echo "haberajansi artık kendiliğinden başlamayacak. Veriler yerinde duruyor."
