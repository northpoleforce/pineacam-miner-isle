"""Unified OpenBMB MAP API client supporting both PineaCAM ECDSA P-256 device binding and Bearer API key."""
import base64
import json
import os
import struct
import sys
import time
from pathlib import Path
from typing import Optional

MAP_BASE = os.environ.get("MAP_BASE_URL", "https://api.modelbest.cn").rstrip("/")
LLM_MODEL = os.environ.get("MAP_LLM_MODEL", "MiniCPM5-15B-A2.5B")
VLM_MODEL = os.environ.get("MAP_VLM_MODEL", "MiniCPM-V-4.7-35B-A3B")
TTS_MODEL = os.environ.get("MAP_TTS_MODEL", "VoxCPM2")


def fix_streaming_wav(raw: bytes) -> bytes:
    """Repair 0xFFFFFFFF RIFF/data chunk sizes in VoxCPM2 SSE streaming WAV output."""
    buf = bytearray(raw)
    if len(buf) >= 12 and buf[:4] == b"RIFF" and buf[8:12] == b"WAVE":
        struct.pack_into("<I", buf, 4, len(buf) - 8)
        di = buf.find(b"data")
        if di != -1 and di + 8 <= len(buf):
            struct.pack_into("<I", buf, di + 4, len(buf) - (di + 8))
    return bytes(buf)


class MapClient:
    def __init__(self, api_key: Optional[str] = None, timeout: float = 45.0):
        import httpx

        self._explicit_key = (api_key or os.environ.get("MAP_API_KEY") or os.environ.get("MODELBEST_API_KEY") or "").strip()
        self._dev_creds = None
        self._devsig = None
        self._client = httpx.Client(timeout=timeout, follow_redirects=False)
        self._ref_cache = {}
        if not self._explicit_key:
            self._init_device_binding()

    def _init_device_binding(self):
        app_dir = "/maixapp/modelbest/current/apps/map_vision_cam2"
        if os.path.isdir(app_dir):
            if app_dir not in sys.path:
                sys.path.insert(0, app_dir)
            try:
                from map_demos import config, devsig
                if config.has_credentials():
                    self._dev_creds = config.credentials()
                    self._devsig = devsig
            except Exception as e:
                print(f"[MapClient] device binding load warning: {e}", flush=True)

    @property
    def ready(self) -> bool:
        return bool(self._explicit_key or self._dev_creds)

    def _prepare_post(self, path: str, payload: dict):
        url = f"{MAP_BASE}{path}"
        if self._explicit_key:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers = {
                "Authorization": f"Bearer {self._explicit_key}",
                "Content-Type": "application/json",
            }
            return url, body, headers
        if self._dev_creds is None:
            self._init_device_binding()
        if self._dev_creds is None:
            raise RuntimeError("No MAP credentials (bind device or set MAP_API_KEY)")
        signed = self._devsig.build(
            self._dev_creds.signer,
            "POST",
            url,
            payload=payload,
            api_key=self._dev_creds.api_key,
        )
        return signed.url, signed.body, dict(signed.headers)

    def chat(self, messages: list, model: str = LLM_MODEL, max_tokens: int = 150, temperature: float = 0.65) -> str:
        payload = {
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "chat_template_kwargs": {"enable_thinking": False},
        }
        url, body, headers = self._prepare_post("/v1/chat/completions", payload)
        r = self._client.post(url, content=body, headers=headers)
        if r.status_code != 200:
            raise RuntimeError(f"MAP chat HTTP {r.status_code}: {r.text[:240]}")
        data = r.json()
        msg = data["choices"][0]["message"]
        text = (msg.get("content") or "").strip()
        if not text:
            text = "这个问题很有意思，我们先看清当前关卡的红线约束再试一次吧！"
        return text

    def vision_ask(self, jpeg_bytes: bytes, prompt: str, system_prompt: str = "", model: str = VLM_MODEL) -> str:
        b64 = base64.b64encode(jpeg_bytes).decode("ascii")
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
            ],
        })
        payload = {
            "model": model,
            "messages": messages,
            "max_tokens": 180,
            "temperature": 0.6,
        }
        url, body, headers = self._prepare_post("/v1/chat/completions", payload)
        r = self._client.post(url, content=body, headers=headers)
        if r.status_code != 200:
            raise RuntimeError(f"MAP vision HTTP {r.status_code}: {r.text[:240]}")
        return (r.json()["choices"][0]["message"].get("content") or "").strip()

    def _get_ref_b64(self, wav_path: str) -> str:
        if wav_path not in self._ref_cache:
            raw = Path(wav_path).read_bytes()
            self._ref_cache[wav_path] = "data:audio/wav;base64," + base64.b64encode(raw).decode("ascii")
        return self._ref_cache[wav_path]

    def tts_wav(
        self,
        text: str,
        ref_wav_path: Optional[str] = None,
        ref_text: Optional[str] = None,
        style_prefix: str = "",
    ) -> bytes:
        inp = f"{style_prefix}{text}" if (style_prefix and not ref_wav_path) else text
        payload = {
            "model": TTS_MODEL,
            "input": inp,
            "response_format": "wav",
        }
        if ref_wav_path and os.path.exists(ref_wav_path):
            payload["ref_audio"] = self._get_ref_b64(ref_wav_path)
            if ref_text:
                payload["ref_text"] = ref_text

        url, body, headers = self._prepare_post("/v1/audio/speech", payload)
        buf = bytearray()
        with self._client.stream("POST", url, content=body, headers=headers) as resp:
            if resp.status_code != 200:
                err = resp.read().decode("utf-8", "ignore")[:240]
                raise RuntimeError(f"MAP TTS HTTP {resp.status_code}: {err}")
            for line in resp.iter_lines():
                if not line.startswith("data: "):
                    continue
                ev = json.loads(line[6:])
                et = ev.get("type")
                if et == "speech.audio.delta":
                    buf.extend(base64.b64decode(ev.get("audio") or ev.get("delta") or ""))
                elif et == "speech.audio.done":
                    break
        if len(buf) < 44:
            raise RuntimeError("MAP TTS returned empty audio")
        return fix_streaming_wav(bytes(buf))
