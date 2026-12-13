"""Priority-arbitrated non-blocking audio playback manager for PineaCAM 1W speaker (ALSA plughw:0,1)."""
import os
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Optional, Callable

# Lower number = higher priority
PRIO_MUTE = 0
PRIO_QA = 1
PRIO_GAME_SFX = 2
PRIO_ENCOURAGE = 3


class AudioManager:
    def __init__(self, device: str = "plughw:0,1"):
        self.device = device
        self._lock = threading.Lock()
        self._proc: Optional[subprocess.Popen] = None
        self._cur_prio: int = 99
        self._muted: bool = False
        self._last_sfx_ts: float = 0.0
        self._playing_event = threading.Event()
        self._temp_files = []

    @property
    def is_muted(self) -> bool:
        return self._muted

    @property
    def is_playing(self) -> bool:
        with self._lock:
            return self._proc is not None and self._proc.poll() is None

    def set_muted(self, muted: bool):
        with self._lock:
            self._muted = muted
            if muted:
                self._kill_locked()

    def stop(self):
        with self._lock:
            self._kill_locked()

    def _kill_locked(self):
        if self._proc is not None:
            try:
                if self._proc.poll() is None:
                    self._proc.terminate()
                    try:
                        self._proc.wait(timeout=0.3)
                    except subprocess.TimeoutExpired:
                        self._proc.kill()
            except Exception:
                pass
            self._proc = None
        self._cur_prio = 99
        self._playing_event.clear()

    def play_file(
        self,
        wav_path: str,
        priority: int = PRIO_GAME_SFX,
        debounce_sec: float = 0.0,
        blocking: bool = False,
        on_done: Optional[Callable[[], None]] = None,
    ) -> bool:
        if not os.path.exists(wav_path):
            print(f"[AudioManager] missing file: {wav_path}", flush=True)
            return False

        now = time.time()
        with self._lock:
            if self._muted:
                return False
            running = self._proc is not None and self._proc.poll() is None
            if running:
                # Reject lower priority while higher priority is active
                if priority > self._cur_prio:
                    return False
                # Debounce rapid same-priority game SFX
                if priority == PRIO_GAME_SFX and debounce_sec > 0 and (now - self._last_sfx_ts) < debounce_sec:
                    # Interrupt and restart only if > 0.35s passed, else ignore ultra-fast double click
                    if (now - self._last_sfx_ts) < 0.35:
                        return False
                self._kill_locked()

            if priority == PRIO_GAME_SFX:
                self._last_sfx_ts = now

            cmd = ["aplay", "-q", "-D", self.device, wav_path]
            try:
                self._proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self._cur_prio = priority
                self._playing_event.set()
            except Exception as e:
                print(f"[AudioManager] aplay error: {e}", flush=True)
                self._proc = None
                self._cur_prio = 99
                return False
            proc = self._proc

        def _watch():
            try:
                proc.wait()
            finally:
                with self._lock:
                    if self._proc is proc:
                        self._proc = None
                        self._cur_prio = 99
                        self._playing_event.clear()
                if on_done:
                    try:
                        on_done()
                    except Exception:
                        pass

        if blocking:
            _watch()
        else:
            threading.Thread(target=_watch, daemon=True).start()
        return True

    def play_wav_bytes(
        self,
        wav_bytes: bytes,
        priority: int = PRIO_QA,
        blocking: bool = False,
        on_done: Optional[Callable[[], None]] = None,
    ) -> bool:
        fd, path = tempfile.mkstemp(prefix="pinea_play_", suffix=".wav", dir="/tmp")
        with os.fdopen(fd, "wb") as f:
            f.write(wav_bytes)

        def _cleanup_and_cb():
            try:
                os.remove(path)
            except OSError:
                pass
            if on_done:
                on_done()

        ok = self.play_file(path, priority=priority, blocking=blocking, on_done=_cleanup_and_cb)
        if not ok:
            try:
                os.remove(path)
            except OSError:
                pass
        return ok
