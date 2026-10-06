#!/bin/bash
# haberajansi'yi oturum açılınca kendiliğinden başlayan bir launchd görevi olarak kurar.
# Yalnızca kullanıcı açıkça isteyince çalıştırılır (adım 15.5).
#
#   scripts/install_launchd.sh                 kurar ve başlatır
#   scripts/install_launchd.sh --uret <dosya>  yalnızca plist dosyasını üretir, hiçbir şey kurmaz
set -euo pipefail

LABEL="com.haberajansi.bot"
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TEMPLATE="$PROJECT_DIR/scripts/$LABEL.plist.template"
PYTHON="$PROJECT_DIR/.venv/bin/python"
TARGET="$HOME/Library/LaunchAgents/$LABEL.plist"

ONLY_RENDER=0
if [[ "${1:-}" == "--uret" ]]; then
  ONLY_RENDER=1
  TARGET="${2:?--uret bir hedef dosya ister}"
fi

if [[ ! -x "$PYTHON" ]]; then
  echo "Sanal ortam bulunamadı: $PYTHON. Önce proje klasöründe 'uv sync' çalıştır." >&2
  exit 1
fi
case "$PROJECT_DIR" in
  *[\&\|\<\>]*) echo "Proje yolu & | < > içeremez: $PROJECT_DIR" >&2; exit 1 ;;
esac

mkdir -p "$(dirname "$TARGET")" "$PROJECT_DIR/logs"
sed -e "s|__PROJECT_DIR__|$PROJECT_DIR|g" -e "s|__PYTHON__|$PYTHON|g" "$TEMPLATE" > "$TARGET"
plutil -lint "$TARGET" > /dev/null

if [[ "$ONLY_RENDER" == 1 ]]; then
  echo "Üretildi: $TARGET"
  exit 0
fi

DOMAIN="gui/$(id -u)"
# Eski görev yüklüyse önce kaldırılır.
launchctl bootout "$DOMAIN/$LABEL" 2> /dev/null || true
launchctl bootstrap "$DOMAIN" "$TARGET"
echo "Kuruldu: $TARGET"
echo "Durum:    launchctl print $DOMAIN/$LABEL | head -20"
echo "Günlük:   $PROJECT_DIR/logs/launchd.log"
echo "Ayar dosyası değişince yeniden başlat: launchctl kickstart -k $DOMAIN/$LABEL"
echo "Kaldırmak için: scripts/uninstall_launchd.sh"
