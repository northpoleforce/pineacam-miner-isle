#!/usr/bin/env python3
"""
PineaShow — Miner Isle × PineaCAM On-board Expressive Companion Server.
Integrates:
  - FR-01: Pure meme SFX ("大开门真棒" / "奶龙雷霆大笑") + 2.4" screen stage + B25 LED mood light
  - FR-02: 5 FPS VNPU facial emotion watcher + game frustration fusion + VoxCPM2-cloned "灭建国" encouragement
  - FR-03: 100% onboard offline Chinese KWS ("奶龙奶龙") + onboard ASR + MiniCPM5-15B-A2.5B + VoxCPM2 Nailong QA
  - FR-04: LSM6DSOW IMU double-tap wake & face-down mute + touchscreen controls
  - FR-05: Local WebSocket/HTTP API (:8787) + optional outbound WSS room bridge for 5G mobile judge control
"""
import asyncio
import json
import os
import signal
import sys
import threading
import time
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from audio_mgr import AudioManager, PRIO_ENCOURAGE, PRIO_GAME_SFX, PRIO_QA
from display_ui import PetStageDisplay
from hardware_io import ImuGestureMonitor, MoodLight, read_board_telemetry
from knowledge import build_qa_messages, pick_encourage_clip
from map_client import MapClient
from vision_emotion import VisionEmotionWatcher
from voice_ear import OnboardVoiceEar

AUDIO_ROOT = Path(os.environ.get("PINEASHOW_AUDIO_DIR", "/root/pineashow/audio"))
BUSY_FILE = Path("/maixapp/modelbest/run/busy")
RELAY_WS_URL = os.environ.get("PINEASHOW_RELAY_WS", "").strip()  # e.g. wss://northpoleforce.top/miner-isle/ws/pinea01?role=device
HEADLESS = os.environ.get("PINEASHOW_HEADLESS", "0") == "1"
ENABLE_CAMERA = os.environ.get("PINEASHOW_CAMERA", "1") == "1"
ENABLE_EAR = os.environ.get("PINEASHOW_EAR", "1") == "1"

NAILONG_REF_WAV = str(AUDIO_ROOT / "nailong_qa" / "nailong_wakeup.wav")
NAILONG_CHIME_WAV = str(AUDIO_ROOT / "nailong_qa" / "nailong_chime.wav")
NAILONG_REF_TEXT = "来啦来啦！我是奶龙小助教，哪一关难住你啦？快问我吧！"


class PineaShowController:
    def __init__(self):
        self.loop: Optional[asyncio.AbstractEventLoop] = None
        self.clients: set = set()
        self.relay_ws = None
        self.context: dict = {"view": "home", "stage": 0, "stageErrors": 0, "streakErrors": 0}
        self._encourage_idx = 0
        self._qa_lock = threading.Lock()
        self._qa_busy = False

        self.map_client = MapClient()
        self.audio = AudioManager()
        self.light = MoodLight()
        self.display = PetStageDisplay(
            on_touch_wake=self.trigger_wake_async,
            on_touch_mute=self.toggle_mute,
            on_touch_exit=self.request_shutdown,
            headless=HEADLESS,
        )
        self.imu = ImuGestureMonitor(
            on_double_tap=self.trigger_wake_async,
            on_flip_mute=self.on_flip_mute,
        )
        self.vision = VisionEmotionWatcher(
            on_encourage_needed=self.on_emotion_encourage,
            on_emotion_update=self.on_emotion_update,
            cooldown_sec=55.0,
            enable_camera=ENABLE_CAMERA,
        )
        self.ear = (
            OnboardVoiceEar(
                input_volume=75,
                is_speaking_fn=lambda: self.audio.is_playing or self._qa_busy,
                is_muted_fn=lambda: self.audio.is_muted,
                on_wake=self.on_voice_wake,
                on_listen_ready=self.on_voice_listen_ready,
                on_partial_text=self.on_voice_partial,
                on_question_text=self.on_voice_question,
            )
            if ENABLE_EAR
            else None
        )

        # Telemetry refresh thread
        self._stop = threading.Event()
        threading.Thread(target=self._telemetry_loop, daemon=True).start()

    def _telemetry_loop(self):
        while not self._stop.is_set():
            t = read_board_telemetry()
            self.display.update_meta(
                battery=t["batteryPct"],
                connected=bool(self.clients or self.relay_ws is not None),
                muted=self.audio.is_muted,
            )
            time.sleep(3.0)

    def broadcast_threadsafe(self, msg: dict):
        if self.loop is None:
            return
        asyncio.run_coroutine_threadsafe(self._broadcast(msg), self.loop)

    async def _broadcast(self, msg: dict):
        raw = json.dumps(msg, ensure_ascii=False)
        dead = []
        for ws in list(self.clients):
            try:
                await ws.send_text(raw)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.clients.discard(ws)
        if self.relay_ws is not None:
            try:
                await self.relay_ws.send(raw)
            except Exception:
                pass

    # ---------- Hardware Callbacks ----------
    def on_emotion_update(self, emotion: str, frustration: float):
        self.display.update_meta(emotion=emotion, frustration=frustration)

    def on_flip_mute(self, muted: bool):
        self.audio.set_muted(muted)
        self.display.update_meta(muted=muted)
        if muted:
            self.light.trigger("off")
            self.display.set_state("muted", "已倒扣静音", "翻回正面即可恢复桌宠互动")
        else:
            self.display.set_state("idle", "已恢复声音", "喊「奶龙奶龙」或继续闯关吧！", hold_sec=2.0)
        self.broadcast_threadsafe({"type": "hardware.status", "payload": self.get_status()})

    def toggle_mute(self):
        self.on_flip_mute(not self.audio.is_muted)

    def request_shutdown(self):
        os.kill(os.getpid(), signal.SIGTERM)

    def trigger_wake_async(self):
        if self.audio.is_muted or self._qa_busy:
            return
        if self.ear is not None:
            self.ear.trigger_manual_listen()
        else:
            self.on_voice_wake()

    # ---------- FR-01: Game SFX ----------
    def handle_game_event(self, event: str, payload: dict) -> dict:
        if isinstance(payload, dict):
            self.context.update({k: v for k, v in payload.items() if v is not None})

        if event in ("game.praise", "game.praise_epic"):
            self.vision.update_game_signal(praised=True)
            wav = str(AUDIO_ROOT / "praise" / "praise_kaimen.wav")
            played = self.audio.play_file(wav, priority=PRIO_GAME_SFX, debounce_sec=0.8)
            self.light.trigger("praise", 1.8)
            self.display.set_state("praise", "真棒！！", payload.get("summary") or "猫猫大开门为你点赞！", hold_sec=2.8)
            return {"ok": True, "action": "praise", "played": played}

        if event == "game.laugh":
            streak = int(payload.get("streakErrors") or payload.get("stageErrors") or 1)
            self.vision.update_game_signal(streak_errors=streak)
            wav = str(AUDIO_ROOT / "laugh" / "laugh_nailong.wav")
            played = self.audio.play_file(wav, priority=PRIO_GAME_SFX, debounce_sec=0.8)
            self.light.trigger("laugh", 2.2)
            self.display.set_state("laugh", "齁齁齁哈哈哈哈！", payload.get("summary") or "答错啦！换个方案再试试~", hold_sec=3.0)
            return {"ok": True, "action": "laugh", "played": played}

        if event == "context.sync":
            self.vision.update_game_signal(
                streak_errors=payload.get("streakErrors"),
                stage_changed=bool(payload.get("stageChanged")),
            )
            return {"ok": True, "action": "synced"}

        if event == "encourage.trigger":
            threading.Thread(target=self.on_emotion_encourage, args=("manual", 1.0), daemon=True).start()
            return {"ok": True, "action": "encourage_started"}

        if event == "qa.trigger":
            self.trigger_wake_async()
            return {"ok": True, "action": "qa_listening"}

        return {"ok": True, "action": "ignored"}

    # ---------- FR-02: Mie-Jianguo Encouragement ----------
    def on_emotion_encourage(self, emotion: str, score: float):
        if self.audio.is_muted or self._qa_busy:
            return
        stage = self.context.get("stage")
        clip_name, line_text = pick_encourage_clip(stage=stage, index=self._encourage_idx)
        self._encourage_idx += 1
        wav = str(AUDIO_ROOT / "encourage" / clip_name)
        print(f"[PineaShow] Trigger Mie-Jianguo ({emotion}, score={score:.2f}) -> {clip_name}", flush=True)
        self.light.trigger("encourage", 8.0)
        self.display.set_state("encourage", "灭建国来给你打气！", line_text, hold_sec=9.5)
        self.audio.play_file(wav, priority=PRIO_ENCOURAGE)
        self.broadcast_threadsafe({
            "type": "encourage.fired",
            "payload": {"emotion": emotion, "score": score, "clip": clip_name, "text": line_text},
        })

    # ---------- FR-03: Nailong Voice Wake + Onboard Streaming ASR + QA ----------
    def on_voice_wake(self):
        if self.audio.is_muted or self._qa_busy:
            return
        self.light.trigger("listen", 14.0)
        self.display.set_state("listening", "奶龙应答中...", "等提示音说完再开口提问哦~", hold_sec=14.0)
        chime = NAILONG_CHIME_WAV if os.path.exists(NAILONG_CHIME_WAV) else NAILONG_REF_WAV
        self.audio.play_file(chime, priority=PRIO_QA)
        self.broadcast_threadsafe({"type": "qa.state", "payload": {"state": "waking"}})

    def on_voice_listen_ready(self):
        if self.audio.is_muted or self._qa_busy:
            return
        self.light.trigger("listen", 12.0)
        self.display.set_state("listening", "请说话！奶龙在听...", "说完停顿 1 秒，奶龙马上回答你", hold_sec=12.0)
        self.broadcast_threadsafe({"type": "qa.state", "payload": {"state": "listening"}})

    def on_voice_partial(self, partial: str):
        if self.audio.is_muted or self._qa_busy:
            return
        self.display.set_state("listening", "正在听你提问...", f"听到了：{partial[-34:]}", hold_sec=10.0)

    def on_voice_question(self, text: str):
        q = (text or "").strip()
        if not q:
            self.display.set_state("idle", "没听清呀~", "等提示音后靠近一点说话，再喊「奶龙奶龙」", hold_sec=3.0)
            self.light.trigger("off")
            self.broadcast_threadsafe({"type": "qa.state", "payload": {"state": "idle", "note": "empty_asr"}})
            return
        # Set _qa_busy synchronously BEFORE spawning thread so VoiceEar immediately enters pipe-drain mode
        self._qa_busy = True
        threading.Thread(target=self.answer_question, args=(q, None, True), daemon=True).start()

    def answer_question(self, question: str, ctx: Optional[dict] = None, speak_on_board: bool = True) -> dict:
        if ctx:
            self.context.update({k: v for k, v in ctx.items() if v is not None})

        with self._qa_lock:
            self._qa_busy = True
            try:
                self.display.set_state("thinking", "奶龙思考中...", f"问题：{question[:36]}", hold_sec=15.0)
                self.broadcast_threadsafe({"type": "qa.state", "payload": {"state": "thinking", "question": question}})

                # Check if user asked to look at camera
                use_vision = any(k in question for k in ("看屏幕", "看看我", "看这个", "你看", "拍一下", "脸上"))
                answer = ""
                if use_vision:
                    jb = self.vision.get_latest_jpeg()
                    if jb:
                        answer = self.map_client.vision_ask(
                            jb,
                            f"你是《矿工岛》的奶龙小助教，结合画面用60字以内口语中文活泼回答用户问题：{question}",
                        )
                if not answer:
                    msgs = build_qa_messages(question, self.context)
                    answer = self.map_client.chat(msgs)

                print(f"[PineaShow] QA Q={question!r} -> A={answer!r}", flush=True)
                self.broadcast_threadsafe({
                    "type": "qa.answer",
                    "payload": {"question": question, "answer": answer, "source": "pineacam_board"},
                })

                if speak_on_board and not self.audio.is_muted:
                    self.display.set_state("speaking", "奶龙解答", answer, hold_sec=16.0)
                    wav_bytes = self.map_client.tts_wav(
                        answer,
                        ref_wav_path=NAILONG_REF_WAV,
                        ref_text=NAILONG_REF_TEXT,
                        style_prefix="(清晰活泼、奶萌元气的卡通小恐龙童声)",
                    )
                    self.audio.play_wav_bytes(wav_bytes, priority=PRIO_QA, blocking=True)
                    self.light.trigger("off")
                    self.display.set_state("idle", "矿工岛伴学桌宠", "喊「奶龙奶龙」随时问我~", hold_sec=0.0)
                return {"ok": True, "question": question, "answer": answer}
            except Exception as e:
                print(f"[PineaShow] QA error: {e}", flush=True)
                err_msg = "网络开小差啦，你可以先点页面里的向导提示哦！"
                self.display.set_state("idle", "奶龙连线失败", str(e)[:40], hold_sec=3.0)
                return {"ok": False, "question": question, "answer": err_msg, "error": str(e)}
            finally:
                self._qa_busy = False

    def get_status(self) -> dict:
        tel = read_board_telemetry()
        return {
            "online": True,
            "device": "PineaCAM (maixcam2)",
            "muted": self.audio.is_muted,
            "flippedMuted": self.imu.flipped_muted,
            "emotion": self.vision.current_emotion,
            "frustration": self.vision.frustration_score,
            "facePresent": self.vision.face_present,
            "visionReady": self.vision.ready,
            "micReady": bool(self.ear and self.ear.mic_ready),
            "kwsReady": bool(self.ear and self.ear.kws_ready),
            "asrReady": bool(self.ear and self.ear.asr_ready),
            "mapReady": self.map_client.ready,
            "clients": len(self.clients),
            **tel,
        }

    def close(self):
        self._stop.set()
        self.audio.stop()
        self.light.close()
        self.imu.close()
        if self.ear:
            self.ear.close()
        self.vision.close()
        self.display.close()


ctrl: Optional[PineaShowController] = None
app = FastAPI(title="PineaShow Companion")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


async def _outbound_relay_loop():
    """Optional outbound WSS link to northpoleforce.top so 5G mobile judges can drive desktop PineaCAM."""
    if not RELAY_WS_URL:
        return
    import websockets
    while True:
        try:
            async with websockets.connect(RELAY_WS_URL, ping_interval=20, ping_timeout=10) as ws:
                ctrl.relay_ws = ws
                print(f"[PineaShow] Connected to cloud WSS relay: {RELAY_WS_URL}", flush=True)
                await ws.send(json.dumps({"type": "hardware.status", "payload": ctrl.get_status()}, ensure_ascii=False))
                async for raw in ws:
                    msg = json.loads(raw)
                    await _dispatch_ws_message(msg, reply_fn=lambda d: ws.send(json.dumps(d, ensure_ascii=False)))
        except Exception as e:
            print(f"[PineaShow] Relay reconnect in 4s: {e}", flush=True)
            if ctrl:
                ctrl.relay_ws = None
            await asyncio.sleep(4.0)


async def _dispatch_ws_message(msg: dict, reply_fn):
    mtype = msg.get("type", "")
    if mtype == "game.event":
        res = ctrl.handle_game_event(msg.get("event", ""), msg.get("payload") or {})
        await reply_fn({"type": "ack", "payload": res})
    elif mtype == "qa.ask":
        q = (msg.get("question") or "").strip()
        ctx = msg.get("context") or {}
        if q:
            threading.Thread(target=ctrl.answer_question, args=(q, ctx, True), daemon=True).start()
    elif mtype == "hardware.mute":
        ctrl.on_flip_mute(bool(msg.get("muted")))
    elif mtype == "ping":
        await reply_fn({"type": "pong", "payload": ctrl.get_status()})


@app.on_event("startup")
async def on_startup():
    global ctrl
    BUSY_FILE.parent.mkdir(parents=True, exist_ok=True)
    BUSY_FILE.write_text(str(os.getpid()))
    ctrl = PineaShowController()
    ctrl.loop = asyncio.get_running_loop()
    if RELAY_WS_URL:
        asyncio.create_task(_outbound_relay_loop())


@app.on_event("shutdown")
async def on_shutdown():
    if ctrl:
        ctrl.close()
    try:
        if BUSY_FILE.exists() and BUSY_FILE.read_text().strip() == str(os.getpid()):
            BUSY_FILE.unlink()
    except OSError:
        pass


@app.get("/api/status")
def api_status():
    return ctrl.get_status()


@app.post("/api/event")
def api_event(body: dict):
    return ctrl.handle_game_event(body.get("event", ""), body.get("payload") or {})


@app.post("/api/qa")
def api_qa(body: dict):
    q = (body.get("question") or "").strip()
    if not q:
        return {"ok": False, "error": "question required"}
    speak = body.get("speak", True)
    return ctrl.answer_question(q, ctx=body.get("context") or {}, speak_on_board=bool(speak))


@app.post("/api/mute")
def api_mute(body: dict):
    ctrl.on_flip_mute(bool(body.get("muted")))
    return {"ok": True, "muted": ctrl.audio.is_muted}


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await ws.accept()
    ctrl.clients.add(ws)
    await ws.send_text(json.dumps({"type": "hardware.status", "payload": ctrl.get_status()}, ensure_ascii=False))
    try:
        while True:
            raw = await ws.receive_text()
            msg = json.loads(raw)
            await _dispatch_ws_message(msg, reply_fn=lambda d: ws.send_text(json.dumps(d, ensure_ascii=False)))
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        ctrl.clients.discard(ws)


if __name__ == "__main__":
    port = int(os.environ.get("PINEASHOW_PORT", "8787"))
    uvicorn.run(app, host="0.0.0.0", port=port, log_level="info")
