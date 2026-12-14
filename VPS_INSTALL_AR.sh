#!/usr/bin/env bash
set -euo pipefail

APP_DIR="/opt/ZAYVOR_TOOL_BOT"
if [[ "${EUID}" -ne 0 ]]; then
  echo "شغّل السكربت بصلاحيات root: sudo bash VPS_INSTALL_AR.sh"
  exit 1
fi

apt-get update
apt-get install -y python3 python3-venv python3-pip ca-certificates
if ! id zayvor >/dev/null 2>&1; then
  useradd --system --home-dir "$APP_DIR" --create-home --shell /usr/sbin/nologin zayvor
fi
mkdir -p "$APP_DIR" "$APP_DIR/data"
cp -a . "$APP_DIR/"
chown -R zayvor:zayvor "$APP_DIR"

sudo -u zayvor python3 -m venv "$APP_DIR/.venv"
sudo -u zayvor "$APP_DIR/.venv/bin/pip" install --upgrade pip
sudo -u zayvor "$APP_DIR/.venv/bin/pip" install -r "$APP_DIR/requirements.txt"

if [[ ! -f "$APP_DIR/.env" ]]; then
  cp "$APP_DIR/.env.example" "$APP_DIR/.env"
  chmod 600 "$APP_DIR/.env"
  chown zayvor:zayvor "$APP_DIR/.env"
  echo "
عدّل $APP_DIR/.env وضع BOT_TOKEN و ADMIN_IDS ثم أعد تشغيل السكربت أو نفّذ أوامر systemctl من الدليل."
  exit 0
fi

install -m 0644 "$APP_DIR/zayvor-bot.service" /etc/systemd/system/zayvor-bot.service
systemctl daemon-reload
systemctl enable zayvor-bot
systemctl restart zayvor-bot
systemctl --no-pager --full status zayvor-bot || true
