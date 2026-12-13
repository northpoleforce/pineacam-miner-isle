#!/usr/bin/env bash
# One-click launcher: starts PineaShow on PineaCAM and forwards localhost:8787 so even HTTPS pages work with zero Mixed Content.
set -e

HOST="${PINEA_HOST:-pineacam}"
PORT="${PINEASHOW_PORT:-8787}"
RELAY="${PINEASHOW_RELAY_WS:-}"

echo "[1/3] Stopping launcher on $HOST and starting PineaShow companion..."
ssh "$HOST" "systemctl stop launcher.service 2>/dev/null || true; if [ -f /root/pineashow/pineashow.pid ]; then kill \$(cat /root/pineashow/pineashow.pid) 2>/dev/null || true; rm -f /root/pineashow/pineashow.pid; fi; sleep 0.6; nohup env PINEASHOW_PORT=$PORT PINEASHOW_RELAY_WS='$RELAY' python3 /root/pineashow/app_main.py </dev/null >/root/pineashow/pineashow.log 2>&1 & echo \$! > /root/pineashow/pineashow.pid"

echo "[2/3] Waiting for PineaShow health check..."
for i in $(seq 1 25); do
  if ssh "$HOST" "curl -sf http://127.0.0.1:$PORT/api/status >/dev/null 2>&1"; then
    echo "      PineaShow is LIVE on $HOST:$PORT!"
    break
  fi
  sleep 0.5
done

echo "[3/3] Opening localhost:$PORT tunnel (works with both local Miner-Isle.html and https://northpoleforce.top/miner-isle/)..."
echo "      Press Ctrl+C to stop tunnel."
exec ssh -N -L "127.0.0.1:${PORT}:127.0.0.1:${PORT}" "$HOST"
