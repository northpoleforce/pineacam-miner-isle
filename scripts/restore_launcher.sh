#!/usr/bin/env bash
# Cleanly stop PineaShow on PineaCAM and restore stock MaixCAM2 launcher.service.
set -euo pipefail

HOST="${PINEA_HOST:-pineacam}"
echo "[1/2] Stopping PineaShow on ${HOST} ..."
ssh "$HOST" '
if [ -f /root/pineashow/pineashow.pid ]; then
  kill $(cat /root/pineashow/pineashow.pid) 2>/dev/null || true
  rm -f /root/pineashow/pineashow.pid
fi
rm -f /maixapp/modelbest/run/busy
'
echo "[2/2] Restoring stock launcher.service ..."
ssh "$HOST" "systemctl start launcher.service && systemctl is-active launcher.service"
