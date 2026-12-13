"""5 FPS VNPU facial emotion watcher + dual-signal frustration fusion engine for PineaCAM."""
from collections import deque
import threading
import time
from typing import Callable, Optional

NEGATIVE_LABELS = {"angry", "disgust", "fear", "sad"}


class VisionEmotionWatcher:
    """Runs yolov8n_face + face_emotion on AX630C VNPU (measured 12.96ms/frame) with frustration fusion."""

    def __init__(
        self,
        on_encourage_needed: Optional[Callable[[str, float], None]] = None,
        on_emotion_update: Optional[Callable[[str, float], None]] = None,
        cooldown_sec: float = 60.0,
        enable_camera: bool = True,
    ):
        self.on_encourage_needed = on_encourage_needed
        self.on_emotion_update = on_emotion_update
        self.cooldown_sec = cooldown_sec
        self.enable_camera = enable_camera

        self._stop = threading.Event()
        self._pause = threading.Event()
        self._frame_lock = threading.Lock()
        self._latest_jpeg: Optional[bytes] = None

        self._window = deque(maxlen=25)  # ~5s at 5 FPS: stores (ts, is_negative, top_label)
        self._last_encourage_ts = 0.0
        self._streak_errors = 0
        self._stage_enter_ts = time.time()
        self._last_praise_ts = 0.0

        self.current_emotion = "neutral"
        self.frustration_score = 0.0
        self.face_present = False
        self.ready = False

        if enable_camera:
            self._thread = threading.Thread(target=self._loop, daemon=True)
            self._thread.start()
        else:
            self._thread = None

    def update_game_signal(self, streak_errors: int = None, praised: bool = False, stage_changed: bool = False):
        now = time.time()
        if praised:
            self._last_praise_ts = now
            self._streak_errors = 0
            self._window.clear()
        if stage_changed:
            self._stage_enter_ts = now
            self._streak_errors = 0
        if streak_errors is not None:
            self._streak_errors = max(0, int(streak_errors))

    def set_paused(self, paused: bool):
        if paused:
            self._pause.set()
        else:
            self._pause.clear()

    def get_latest_jpeg(self) -> Optional[bytes]:
        with self._frame_lock:
            return self._latest_jpeg

    def mark_encouraged(self):
        self._last_encourage_ts = time.time()
        self._window.clear()

    def _compute_frustration(self, now: float) -> tuple:
        # Clean old samples > 6s
        while self._window and (now - self._window[0][0]) > 6.0:
            self._window.popleft()
        vis_ratio = 0.0
        if len(self._window) >= 8:
            neg = sum(1 for _, is_neg, _ in self._window if is_neg)
            vis_ratio = neg / len(self._window)

        idle_sec = now - self._stage_enter_ts
        game_score = 0.0
        if self._streak_errors >= 2:
            game_score = min(1.0, 0.55 + 0.2 * (self._streak_errors - 2))
        elif self._streak_errors == 1 and idle_sec > 30:
            game_score = 0.45
        elif idle_sec > 50:
            game_score = 0.4

        fused = round(0.62 * vis_ratio + 0.38 * game_score, 3)
        return fused, vis_ratio, game_score

    def _loop(self):
        cam = None
        try:
            from maix import camera, image, nn
            det = nn.YOLOv8(model="/root/models/yolov8n_face.mud", dual_buff=False)
            landmarks = nn.FaceLandmarks(model="")
            cls = nn.Classifier(model="/root/models/face_emotion.mud", dual_buff=False)
            cam = camera.Camera(det.input_width(), det.input_height(), det.input_format())
            self.ready = True
            print("[VisionEmotion] VNPU face_emotion watcher active (5 FPS)", flush=True)

            snap_counter = 0
            while not self._stop.is_set():
                if self._pause.is_set():
                    time.sleep(0.2)
                    continue
                img = cam.read()
                snap_counter += 1
                if snap_counter % 5 == 0:
                    try:
                        jb = img.to_jpeg(75).to_bytes()
                        with self._frame_lock:
                            self._latest_jpeg = jb
                    except Exception:
                        pass

                now = time.time()
                objs = det.detect(img, conf_th=0.5, iou_th=0.45, sort=1)
                if objs:
                    self.face_present = True
                    o = objs[0]
                    crop = landmarks.crop_image(
                        img, o.x, o.y, o.w, o.h, o.points,
                        cls.input_width(), cls.input_height(), 0.9
                    )
                    if crop:
                        gray = crop.to_format(image.Format.FMT_GRAYSCALE)
                        res = cls.classify(gray, softmax=True)
                        if res:
                            label_idx, prob = res[0]
                            label = cls.labels[label_idx]
                            self.current_emotion = label
                            is_neg = (label in NEGATIVE_LABELS) and (prob >= 0.42)
                            self._window.append((now, is_neg, label))
                else:
                    self.face_present = False

                fused, vis_ratio, game_score = self._compute_frustration(now)
                self.frustration_score = fused
                if self.on_emotion_update:
                    self.on_emotion_update(self.current_emotion, fused)

                # Dual-signal anti-false-positive gate
                since_enc = now - self._last_encourage_ts
                since_praise = now - self._last_praise_ts
                should_trigger = (
                    since_enc >= self.cooldown_sec
                    and since_praise >= 12.0
                    and (
                        (vis_ratio >= 0.72 and len(self._window) >= 16)
                        or (self._streak_errors >= 2 and vis_ratio >= 0.40 and len(self._window) >= 8)
                        or (fused >= 0.72 and len(self._window) >= 10)
                    )
                )
                if should_trigger:
                    self.mark_encouraged()
                    if self.on_encourage_needed:
                        threading.Thread(
                            target=self.on_encourage_needed,
                            args=(self.current_emotion, fused),
                            daemon=True,
                        ).start()

                time.sleep(0.18)  # ~5 FPS
        except Exception as e:
            print(f"[VisionEmotion] loop error: {e}", flush=True)
        finally:
            if cam is not None:
                try:
                    cam.close()
                except Exception:
                    pass
            print("[VisionEmotion] camera cleanly closed", flush=True)

    def close(self):
        self._stop.set()
        if self._thread is not None:
            try:
                self._thread.join(timeout=2.0)
            except Exception:
                pass
