#!/usr/bin/env bash
# Deploy PineaShow code, install sherpa-onnx + sherpa-onnx-core 2.0.4, and fetch offline KWS + ASR models onto PineaCAM.
set -euo pipefail

HOST="${PINEA_HOST:-pineacam}"
REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PYPI_INDEX="${PYPI_INDEX:-https://pypi.tuna.tsinghua.edu.cn/simple}"

KWS_DIR="sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01"
ASR_DIR="sherpa-onnx-streaming-zipformer-zh-14M-2023-02-23"
KWS_URL="https://github.com/k2-fsa/sherpa-onnx/releases/download/kws-models/${KWS_DIR}.tar.bz2"
ASR_URL="https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/${ASR_DIR}.tar.bz2"

echo "[1/4] Syncing pineashow/*.py to ${HOST}:/root/pineashow/ ..."
ssh "$HOST" "mkdir -p /root/pineashow/models /root/pineashow/audio/{praise,laugh,encourage,nailong_qa,refs}"
scp -q "$REPO_ROOT"/pineashow/*.py "${HOST}:/root/pineashow/"
ssh "$HOST" "python3 -m py_compile /root/pineashow/*.py"

echo "[2/4] Ensuring sherpa-onnx==2.0.4 and sherpa-onnx-core==2.0.4 on ${HOST} ..."
ssh "$HOST" bash -s "$PYPI_INDEX" <<'REMOTE_PIP'
set -euo pipefail
IDX="$1"
if ! python3 -c "import sherpa_onnx" 2>/dev/null; then
  pip3 install --no-cache-dir -i "$IDX" sherpa-onnx==2.0.4 sherpa-onnx-core==2.0.4
fi
python3 -c "import sherpa_onnx; print('SHERPA_ONNX_OK:', sherpa_onnx.__version__)"
REMOTE_PIP

echo "[3/4] Ensuring offline KWS (3.3M) & streaming ZH ASR (14M) models on ${HOST} ..."
NEED_KWS=$(ssh "$HOST" "[ -d /root/pineashow/models/${KWS_DIR} ] && echo no || echo yes")
NEED_ASR=$(ssh "$HOST" "[ -d /root/pineashow/models/${ASR_DIR} ] && echo no || echo yes")

if [ "$NEED_KWS" = "yes" ] || [ "$NEED_ASR" = "yes" ]; then
  TMP_DIR="$(mktemp -d)"
  trap 'rm -rf "$TMP_DIR"' EXIT
  if [ "$NEED_KWS" = "yes" ]; then
    echo "      Downloading ${KWS_DIR} on host computer ..."
    curl -fL --retry 3 -o "$TMP_DIR/kws.tar.bz2" "$KWS_URL"
    scp -q "$TMP_DIR/kws.tar.bz2" "${HOST}:/root/pineashow/models/"
    ssh "$HOST" "cd /root/pineashow/models && tar xjf kws.tar.bz2 && rm -f kws.tar.bz2"
  fi
  if [ "$NEED_ASR" = "yes" ]; then
    echo "      Downloading ${ASR_DIR} on host computer ..."
    curl -fL --retry 3 -o "$TMP_DIR/asr.tar.bz2" "$ASR_URL"
    scp -q "$TMP_DIR/asr.tar.bz2" "${HOST}:/root/pineashow/models/"
    ssh "$HOST" "cd /root/pineashow/models && tar xjf asr.tar.bz2 && rm -f asr.tar.bz2"
  fi
else
  echo "      Both KWS and ASR models already exist on ${HOST}."
fi

echo "[4/4] Deployment complete! Next run: ./scripts/start_pineashow.sh"
