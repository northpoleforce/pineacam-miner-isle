#!/usr/bin/env python3
"""
Miner Isle Cloud / Local Lightweight QA + WSS Room Relay Gateway.
Serves two purposes:
  1. Mobile / No-hardware judges: POST /api/qa (and /miner-isle/api/qa)
     Calls OpenBMB MiniCPM5-15B-A2.5B + VoxCPM2 (Nailong cute voice clone) -> returns text + compact 32kbps MP3 base64.
     Includes hot-question cache & per-IP rate limiting; keeps MAP_API_KEY strictly server-side.
  2. 5G Mobile -> Desktop PineaCAM remote show: WS /ws/{room}?role=device|client (and /miner-isle/ws/{room})
     Zero Mixed-Content, zero LAN restriction when hosted under northpoleforce.top HTTPS/WSS.
"""
import base64
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import wave
from collections import defaultdict, deque
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pineashow"))

from knowledge import build_qa_messages
from map_client import MapClient

NAILONG_REF_WAV = os.environ.get("NAILONG_REF_WAV", str(ROOT / "server" / "nailong_wakeup.wav"))
NAILONG_REF_TEXT = "来啦来啦！我是奶龙小助教，哪一关难住你啦？快问我吧！"
RATE_LIMIT_PER_MIN = int(os.environ.get("QA_RATE_LIMIT", "18"))
CACHE_DIR = Path(os.environ.get("QA_CACHE_DIR", "/tmp/miner_isle_qa_cache"))
CACHE_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="Miner Isle QA & PineaCAM WSS Relay")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

map_client = MapClient()
rate_buckets = defaultdict(deque)
rooms = defaultdict(lambda: {"devices": set(), "clients": set()})


def check_rate_limit(ip: str):
    now = time.time()
    q = rate_buckets[ip]
    while q and (now - q[0]) > 60.0:
        q.popleft()
    if len(q) >= RATE_LIMIT_PER_MIN:
        raise HTTPException(status_code=429, detail="奶龙歇口气，请几秒后再问我哦~")
    q.append(now)


def wav_to_mobile_audio(wav_bytes: bytes) -> tuple:
    """Compress 48kHz VoxCPM2 WAV to 32kbps MP3 if ffmpeg+libmp3lame exists; else downsample to compact 16kHz mono WAV."""
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as fin:
        fin.write(wav_bytes)
        in_path = fin.name
    out_path = in_path + ".mp3"
    try:
        res = subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", in_path, "-ac", "1", "-ar", "24000", "-b:a", "32k", out_path],
            timeout=15,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if res.returncode == 0 and os.path.exists(out_path) and os.path.getsize(out_path) > 512:
            return Path(out_path).read_bytes(), "audio/mpeg"
    except Exception:
        pass
    finally:
        for p in (in_path, out_path):
            try:
                os.remove(p)
            except OSError:
                pass

    # Pure-Python fallback: decimate 48kHz -> 16kHz mono 16-bit WAV (3x smaller, works in all browsers without ffmpeg)
    try:
        with wave.open(io.BytesIO(wav_bytes), "rb") as w:
            rate, ch, sw = w.getframerate(), w.getnchannels(), w.getsampwidth()
            frames = w.readframes(w.getnframes())
        if rate == 48000 and ch == 1 and sw == 2:
            mv = memoryview(frames).cast("h")
            down = mv[::3].tobytes()
            out = io.BytesIO()
            with wave.open(out, "wb") as wo:
                wo.setnchannels(1)
                wo.setsampwidth(2)
                wo.setframerate(16000)
                wo.writeframes(down)
            return out.getvalue(), "audio/wav"
    except Exception:
        pass
    return wav_bytes, "audio/wav"


def handle_qa_request(body: dict, client_ip: str) -> dict:
    check_rate_limit(client_ip)
    question = (body.get("question") or "").strip()[:200]
    if not question:
        raise HTTPException(status_code=400, detail="请输入你想问奶龙的问题")
    ctx = body.get("context") or {}
    need_audio = bool(body.get("needAudio", True))

    cache_key = hashlib.sha256(
        json.dumps(
            {"q": question, "stage": ctx.get("stage"), "view": ctx.get("view"), "audio": need_audio},
            sort_keys=True,
            ensure_ascii=False,
        ).encode("utf-8")
    ).hexdigest()[:16]
    cache_file = CACHE_DIR / f"{cache_key}.json"
    if cache_file.exists():
        cached = json.loads(cache_file.read_text(encoding="utf-8"))
        cached["cached"] = True
        return cached

    if not map_client.ready:
        raise HTTPException(status_code=503, detail="服务未配置 MAP_API_KEY")

    t0 = time.time()
    msgs = build_qa_messages(question, ctx)
    answer = map_client.chat(msgs)

    audio_b64 = ""
    audio_mime = "audio/mpeg"
    if need_audio:
        try:
            ref_wav = NAILONG_REF_WAV if os.path.exists(NAILONG_REF_WAV) else None
            wav = map_client.tts_wav(
                answer,
                ref_wav_path=ref_wav,
                ref_text=NAILONG_REF_TEXT if ref_wav else None,
                style_prefix="(清晰活泼、奶萌元气的卡通小恐龙童声)",
            )
            audio_bytes, audio_mime = wav_to_mobile_audio(wav)
            audio_b64 = base64.b64encode(audio_bytes).decode("ascii")
        except Exception as e:
            print(f"[QA Gateway] TTS fallback to text-only: {e}", flush=True)

    result = {
        "ok": True,
        "question": question,
        "answer": answer,
        "audioB64": audio_b64,
        "audioMime": audio_mime,
        "latencyMs": int((time.time() - t0) * 1000),
        "source": "cloud_api",
        "cached": False,
    }
    try:
        cache_file.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
    return result


@app.get("/api/health")
@app.get("/miner-isle/api/health")
def health():
    return {
        "ok": True,
        "mapReady": map_client.ready,
        "rooms": {k: {"devices": len(v["devices"]), "clients": len(v["clients"])} for k, v in rooms.items()},
    }


@app.post("/api/qa")
@app.post("/miner-isle/api/qa")
def api_qa(body: dict, request: Request):
    ip = request.headers.get("CF-Connecting-IP") or (request.client.host if request.client else "unknown")
    return handle_qa_request(body, ip)


async def _handle_room_ws(ws: WebSocket, room: str, role: str):
    await ws.accept()
    bucket = rooms[room]
    key = "devices" if role == "device" else "clients"
    other = "clients" if role == "device" else "devices"
    bucket[key].add(ws)
    # Notify presence
    presence = json.dumps({
        "type": "room.presence",
        "payload": {"room": room, "devices": len(bucket["devices"]), "clients": len(bucket["clients"])},
    })
    for peer in list(bucket["devices"] | bucket["clients"]):
        try:
            await peer.send_text(presence)
        except Exception:
            pass
    try:
        while True:
            raw = await ws.receive_text()
            dead = []
            for peer in list(bucket[other]):
                try:
                    await peer.send_text(raw)
                except Exception:
                    dead.append(peer)
            for d in dead:
                bucket[other].discard(d)
    except WebSocketDisconnect:
        pass
    finally:
        bucket[key].discard(ws)
        if not bucket["devices"] and not bucket["clients"]:
            rooms.pop(room, None)


@app.websocket("/ws/{room}")
@app.websocket("/miner-isle/ws/{room}")
async def ws_room(ws: WebSocket, room: str, role: str = "client"):
    await _handle_room_ws(ws, room, role)


if __name__ == "__main__":
    port = int(os.environ.get("QA_GATEWAY_PORT", "8790"))
    uvicorn.run(app, host="0.0.0.0", port=port, log_level="info")
