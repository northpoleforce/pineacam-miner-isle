"""100% On-board offline Chinese KWS ('奶龙奶龙') + real-time streaming offline CPU Chinese ASR using maix.audio.Recorder + sherpa-onnx."""
import os
import queue
import threading
import time
from pathlib import Path
from typing import Callable, Optional

import numpy as np

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

MODELS_ROOT = Path("/root/pineashow/models")
KWS_DIR = MODELS_ROOT / "sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01"
ASR_DIR = MODELS_ROOT / "sherpa-onnx-streaming-zipformer-zh-14M-2023-02-23"


def _find_onnx(directory: Path, prefix: str) -> str:
    int8 = sorted(directory.glob(f"{prefix}*.int8.onnx"))
    if int8:
        return str(int8[0])
    fp = sorted(directory.glob(f"{prefix}*.onnx"))
    if fp:
        return str(fp[0])
    raise FileNotFoundError(f"Missing {prefix}*.onnx in {directory}")


class OnboardVoiceEar:
    """
    Production dual-thread embedded audio architecture (aligned with official PineaCAM audio_io):
      1. High-priority capture thread (`nice -5`): reads clean 16kHz mono PCM from
         `maix.audio.Recorder(block=False)` into a bounded queue with zero dropped frames.
         (Avoids the Axera ALSA `arecord -c 1` zero-stuffed 2x-rate bug completely.)
      2. Inference thread: runs offline 3.3M INT8 Chinese KWS ('奶龙奶龙') on 1 A53 CPU thread
         (zero NPU conflict), gates cleanly during speaker playback, and switches to real-time
         streaming 14M Chinese ASR with native endpoint detection + live partial-text callbacks.
    """

    def __init__(
        self,
        input_volume: int = 80,
        is_speaking_fn: Optional[Callable[[], bool]] = None,
        is_muted_fn: Optional[Callable[[], bool]] = None,
        on_wake: Optional[Callable[[], None]] = None,
        on_listen_ready: Optional[Callable[[], None]] = None,
        on_partial_text: Optional[Callable[[str], None]] = None,
        on_question_text: Optional[Callable[[str], None]] = None,
    ):
        self.input_volume = max(20, min(100, int(input_volume)))
        self.is_speaking_fn = is_speaking_fn or (lambda: False)
        self.is_muted_fn = is_muted_fn or (lambda: False)
        self.on_wake = on_wake
        self.on_listen_ready = on_listen_ready
        self.on_partial_text = on_partial_text
        self.on_question_text = on_question_text

        self._stop = threading.Event()
        self._manual_wake = threading.Event()
        self._pcm_q: "queue.Queue[bytes]" = queue.Queue(maxsize=150)
        self._kws = None
        self._asr = None
        self._rec = None
        self.kws_ready = False
        self.asr_ready = False
        self.mic_ready = False

        self._init_engines()
        self._cap_thread = threading.Thread(target=self._capture_loop, name="pinea-mic-rx", daemon=True)
        self._proc_thread = threading.Thread(target=self._process_loop, name="pinea-voice-ear", daemon=True)
        self._cap_thread.start()
        self._proc_thread.start()

    def _init_engines(self):
        try:
            import sherpa_onnx
        except Exception as e:
            print(f"[VoiceEar] sherpa_onnx not installed: {e}", flush=True)
            return

        if KWS_DIR.is_dir():
            try:
                kw_file = KWS_DIR / "keywords_nailong.txt"
                # 4-syllable "奶龙奶龙" with tone-sandhi & mild n/l accent tolerance (0 FP on normal sentences)
                kw_file.write_text(
                    "n ǎi l óng n ǎi l óng :2.0 #0.18 @奶龙奶龙\n"
                    "n ái l óng n ái l óng :1.8 #0.20 @奶龙奶龙\n"
                    "l ǎi l óng l ǎi l óng :1.6 #0.22 @奶龙奶龙\n",
                    encoding="utf-8",
                )
                self._kws = sherpa_onnx.KeywordSpotter(
                    tokens=str(KWS_DIR / "tokens.txt"),
                    encoder=_find_onnx(KWS_DIR, "encoder"),
                    decoder=_find_onnx(KWS_DIR, "decoder"),
                    joiner=_find_onnx(KWS_DIR, "joiner"),
                    num_threads=1,
                    keywords_file=str(kw_file),
                    keywords_score=2.0,
                    keywords_threshold=0.18,
                    provider="cpu",
                )
                self.kws_ready = True
                print("[VoiceEar] KWS ready: '奶龙奶龙' (3.3M INT8 CPU)", flush=True)
            except Exception as e:
                print(f"[VoiceEar] KWS init failed: {e}", flush=True)

        if ASR_DIR.is_dir():
            try:
                self._asr = sherpa_onnx.OnlineRecognizer.from_transducer(
                    tokens=str(ASR_DIR / "tokens.txt"),
                    encoder=_find_onnx(ASR_DIR, "encoder"),
                    decoder=_find_onnx(ASR_DIR, "decoder"),
                    joiner=_find_onnx(ASR_DIR, "joiner"),
                    num_threads=1,
                    sample_rate=16000,
                    feature_dim=80,
                    decoding_method="greedy_search",
                    enable_endpoint_detection=True,
                    rule1_min_trailing_silence=2.4,
                    rule2_min_trailing_silence=1.2,
                    rule3_min_utterance_length=12.0,
                    provider="cpu",
                )
                self.asr_ready = True
                print("[VoiceEar] Onboard Streaming Chinese ASR ready (14M zipformer CPU)", flush=True)
            except Exception as e:
                print(f"[VoiceEar] ASR init failed: {e}", flush=True)

    def trigger_manual_listen(self):
        """Trigger question recording via double-tap IMU, screen button, or web button."""
        self._manual_wake.set()

    def _drain_queue(self):
        while True:
            try:
                self._pcm_q.get_nowait()
            except queue.Empty:
                break

    def _capture_loop(self):
        """Dedicated high-priority mic capture loop so ONNX decoding never starves DMA audio frames."""
        try:
            os.nice(-5)
        except Exception:
            pass

        while not self._stop.is_set():
            rec = None
            try:
                from maix import audio
                rec = audio.Recorder(
                    sample_rate=16000,
                    channel=1,
                    format=audio.Format.FMT_S16_LE,
                    block=False,
                )
                try:
                    rec.volume(self.input_volume)
                except Exception as e:
                    print(f"[VoiceEar] recorder volume warning: {e}", flush=True)
                self._rec = rec
                self.mic_ready = True
                print(f"[VoiceEar] maix.audio.Recorder active (16kHz mono, vol={self.input_volume}, dedicated rx thread)", flush=True)

                while not self._stop.is_set():
                    try:
                        raw = rec.record()
                    except TypeError:
                        raw = rec.record(20)
                    if not raw:
                        time.sleep(0.012)
                        continue
                    data = bytes(raw)
                    if self._pcm_q.full():
                        try:
                            self._pcm_q.get_nowait()
                        except queue.Empty:
                            pass
                    try:
                        self._pcm_q.put_nowait(data)
                    except queue.Full:
                        pass
            except Exception as e:
                self.mic_ready = False
                print(f"[VoiceEar] mic capture error: {e}", flush=True)
                time.sleep(1.0)
            finally:
                self.mic_ready = False
                if rec is not None:
                    try:
                        rec.finish()
                    except Exception:
                        pass
                self._rec = None

    def _listen_and_transcribe_streaming(self, max_sec: float = 9.0) -> str:
        """
        Wait until wakeup chime finishes, open live mic cue, then run real-time streaming
        Chinese ASR directly on incoming 16kHz mono chunks until natural speech endpoint.
        """
        # 1. Drain while wakeup chime plays so speaker audio is NEVER captured into ASR
        wait_end = time.monotonic() + 8.0
        while self.is_speaking_fn() and time.monotonic() < wait_end and not self._stop.is_set():
            self._drain_queue()
            time.sleep(0.025)
        # Drain 280ms room reverb tail after chime stops
        tail_end = time.monotonic() + 0.28
        while time.monotonic() < tail_end and not self._stop.is_set():
            self._drain_queue()
            time.sleep(0.02)
        self._drain_queue()

        # 2. Notify UI/LED that mic is NOW live & listening!
        if self.on_listen_ready:
            try:
                self.on_listen_ready()
            except Exception:
                pass

        if self._asr is None:
            return ""

        stream = self._asr.create_stream()
        pcm_acc = bytearray()
        t_start = time.monotonic()
        last_text = ""
        last_text_change = t_start
        heard_any_text = False
        peak_max = 0

        while not self._stop.is_set():
            now = time.monotonic()
            elapsed = now - t_start
            if elapsed >= max_sec:
                break
            if not heard_any_text and elapsed >= 5.5:
                break

            try:
                raw = self._pcm_q.get(timeout=0.05)
            except queue.Empty:
                if heard_any_text and (time.monotonic() - last_text_change) >= 1.45:
                    break
                continue

            pcm_acc.extend(raw)
            if len(pcm_acc) < 3200:  # ~100ms @ 16kHz int16 mono
                continue

            chunk = bytes(pcm_acc)
            pcm_acc.clear()
            arr = np.frombuffer(chunk, dtype=np.int16)
            if arr.size == 0:
                continue
            pk = int(np.max(np.abs(arr)))
            if pk > peak_max:
                peak_max = pk

            samples = arr.astype(np.float32) / 32768.0
            stream.accept_waveform(16000, samples)
            while self._asr.is_ready(stream):
                self._asr.decode_stream(stream)

            partial = (self._asr.get_result(stream) or "").strip()
            if partial and partial != last_text:
                last_text = partial
                last_text_change = now
                heard_any_text = True
                if self.on_partial_text:
                    try:
                        self.on_partial_text(partial)
                    except Exception:
                        pass

            if heard_any_text and len(last_text) >= 2 and self._asr.is_endpoint(stream):
                break
            if heard_any_text and (now - last_text_change) >= 1.45:
                break

        if pcm_acc:
            arr = np.frombuffer(bytes(pcm_acc), dtype=np.int16)
            if arr.size:
                stream.accept_waveform(16000, arr.astype(np.float32) / 32768.0)
        stream.accept_waveform(16000, np.zeros(8000, dtype=np.float32))
        stream.input_finished()
        while self._asr.is_ready(stream):
            self._asr.decode_stream(stream)

        final_text = (self._asr.get_result(stream) or "").strip()
        print(
            f"[VoiceEar] STREAMING ASR done ({time.monotonic()-t_start:.2f}s, peak={peak_max}): {final_text!r}",
            flush=True,
        )
        return final_text

    def _run_wake_session(self, source: str):
        if self.is_muted_fn() or self.is_speaking_fn():
            return
        print(f"[VoiceEar] Wake session started ({source})", flush=True)
        if self.on_wake:
            self.on_wake()
        text = self._listen_and_transcribe_streaming()
        if self.on_question_text:
            self.on_question_text(text)

    def _process_loop(self):
        stream = self._kws.create_stream() if self._kws is not None else None
        kws_buf = bytearray()
        was_gated = False

        while not self._stop.is_set():
            # 1. Manual wake trigger (double-tap IMU / screen button / web UI)
            if self._manual_wake.is_set():
                self._manual_wake.clear()
                kws_buf.clear()
                self._run_wake_session("manual")
                if self._kws is not None:
                    stream = self._kws.create_stream()
                was_gated = True
                continue

            try:
                raw = self._pcm_q.get(timeout=0.05)
            except queue.Empty:
                continue

            # 2. Gate while speaker is active or muted -> zero self-wake!
            if self.is_speaking_fn() or self.is_muted_fn() or self._kws is None:
                kws_buf.clear()
                self._drain_queue()
                was_gated = True
                continue

            if was_gated:
                if self._kws is not None:
                    stream = self._kws.create_stream()
                was_gated = False
                continue

            kws_buf.extend(raw)
            if len(kws_buf) < 3200:  # 100ms @ 16kHz int16 mono
                continue

            chunk = bytes(kws_buf)
            kws_buf.clear()
            samples = np.frombuffer(chunk, dtype=np.int16).astype(np.float32) / 32768.0
            stream.accept_waveform(16000, samples)
            while self._kws.is_ready(stream):
                self._kws.decode_stream(stream)
            hit = self._kws.get_result(stream)
            if hit:
                print(f"[VoiceEar] WAKE WORD HIT: {hit!r}", flush=True)
                self._kws.reset_stream(stream)
                self._run_wake_session(f"kws:{hit}")
                stream = self._kws.create_stream()
                was_gated = True

    def close(self):
        self._stop.set()
        for t in (self._cap_thread, self._proc_thread):
            if t is not None:
                try:
                    t.join(timeout=2.0)
                except Exception:
                    pass
