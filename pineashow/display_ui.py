"""2.4-inch (640x480) IPS expressive pet stage UI + touchscreen controls for PineaCAM."""
import math
import threading
import time
from typing import Callable, Optional


def _wrap_cn(text: str, max_chars: int = 16, max_lines: int = 4) -> list:
    if not text:
        return []
    lines = []
    cur = ""
    for ch in text.replace("\r", ""):
        if ch == "\n":
            if cur:
                lines.append(cur)
                cur = ""
            continue
        cur += ch
        if len(cur) >= max_chars:
            lines.append(cur)
            cur = ""
            if len(lines) >= max_lines:
                break
    if cur and len(lines) < max_lines:
        lines.append(cur)
    return lines[:max_lines]


class PetStageDisplay:
    """Renders expressive companion face, subtitles, emotion bar, and touch buttons on 640x480 screen."""

    def __init__(
        self,
        on_touch_wake: Optional[Callable[[], None]] = None,
        on_touch_mute: Optional[Callable[[], None]] = None,
        on_touch_exit: Optional[Callable[[], None]] = None,
        headless: bool = False,
    ):
        self.on_touch_wake = on_touch_wake
        self.on_touch_mute = on_touch_mute
        self.on_touch_exit = on_touch_exit
        self.headless = headless

        self._lock = threading.Lock()
        self._state = "idle"  # idle | praise | laugh | encourage | listening | thinking | speaking | muted
        self._headline = "矿工岛伴学桌宠"
        self._subtitle = "喊「奶龙奶龙」或轻拍机身2下问我"
        self._state_until = 0.0
        self._emotion = "neutral"
        self._frustration = 0.0
        self._connected = False
        self._battery = -1
        self._muted = False
        self._stop = threading.Event()

        self._disp = None
        self._ts = None
        if not headless:
            self._init_hw()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _init_hw(self):
        try:
            from maix import display, image, touchscreen
            image.load_font("shs", "/maixapp/share/font/SourceHanSansCN-Regular.otf", size=24)
            image.set_default_font("shs")
            self._disp = display.Display()
            self._ts = touchscreen.TouchScreen()
        except Exception as e:
            print(f"[PetStageDisplay] display init skipped (headless fallback): {e}", flush=True)
            self._disp = None
            self._ts = None

    def set_state(self, state: str, headline: str = "", subtitle: str = "", hold_sec: float = 0.0):
        with self._lock:
            self._state = state
            if headline:
                self._headline = headline
            if subtitle is not None:
                self._subtitle = subtitle
            self._state_until = (time.time() + hold_sec) if hold_sec > 0 else 0.0

    def update_meta(self, emotion: str = None, frustration: float = None, connected: bool = None, battery: int = None, muted: bool = None):
        with self._lock:
            if emotion is not None:
                self._emotion = emotion
            if frustration is not None:
                self._frustration = frustration
            if connected is not None:
                self._connected = connected
            if battery is not None:
                self._battery = battery
            if muted is not None:
                self._muted = muted

    def _handle_touch(self, now: float, last_touch: list):
        if self._ts is None:
            return
        try:
            x, y, pressed = self._ts.read()
        except Exception:
            return
        if pressed and (now - last_touch[0]) > 0.45:
            last_touch[0] = now
            # Bottom bar buttons: [20..290, 412..468] = Wake Nailong; [310..520, 412..468] = Mute; [540..625, 412..468] = Exit
            if y >= 400:
                if x < 305:
                    if self.on_touch_wake:
                        threading.Thread(target=self.on_touch_wake, daemon=True).start()
                elif x < 530:
                    if self.on_touch_mute:
                        threading.Thread(target=self.on_touch_mute, daemon=True).start()
                else:
                    if self.on_touch_exit:
                        threading.Thread(target=self.on_touch_exit, daemon=True).start()
            elif 120 <= y <= 360:
                # Tap face to summon Nailong directly
                if self.on_touch_wake:
                    threading.Thread(target=self.on_touch_wake, daemon=True).start()

    def _loop(self):
        if self._disp is None:
            return
        from maix import image

        C_BG_IDLE = image.Color.from_rgb(20, 46, 72)
        C_BG_PRAISE = image.Color.from_rgb(248, 178, 42)
        C_BG_LAUGH = image.Color.from_rgb(232, 78, 52)
        C_BG_ENC = image.Color.from_rgb(44, 62, 108)
        C_BG_QA = image.Color.from_rgb(245, 198, 56)
        C_BG_MUTE = image.Color.from_rgb(35, 40, 48)
        C_NAVY = image.Color.from_rgb(22, 50, 78)
        C_WHITE = image.Color.from_rgb(255, 255, 255)
        C_CYAN = image.Color.from_rgb(108, 240, 245)
        C_GOLD = image.Color.from_rgb(255, 210, 80)
        C_CORAL = image.Color.from_rgb(255, 118, 86)
        C_CARD = image.Color.from_rgb(250, 252, 255)
        C_MUTED_TXT = image.Color.from_rgb(180, 204, 224)

        frame = 0
        last_touch = [0.0]

        while not self._stop.is_set():
            now = time.time()
            self._handle_touch(now, last_touch)

            with self._lock:
                if self._state != "idle" and self._state != "muted" and self._state_until > 0 and now >= self._state_until:
                    self._state = "idle"
                    self._headline = "矿工岛伴学桌宠"
                    self._subtitle = "喊「奶龙奶龙」或轻拍机身2下问我"
                    self._state_until = 0.0
                st = "muted" if self._muted else self._state
                head = self._headline
                sub = self._subtitle
                emo = self._emotion
                frust = self._frustration
                conn = self._connected
                bat = self._battery

            bg = {
                "idle": C_BG_IDLE,
                "praise": C_BG_PRAISE,
                "laugh": C_BG_LAUGH,
                "encourage": C_BG_ENC,
                "listening": C_BG_QA,
                "thinking": C_BG_QA,
                "speaking": C_BG_QA,
                "muted": C_BG_MUTE,
            }.get(st, C_BG_IDLE)

            img = image.Image(640, 480, image.Format.FMT_RGB888, bg=bg)

            # Top status bar
            img.draw_rect(0, 0, 640, 46, C_NAVY, thickness=-1)
            dot_c = image.Color.from_rgb(66, 228, 128) if conn else C_GOLD
            img.draw_circle(24, 23, 7, dot_c, thickness=-1)
            status_txt = "矿工岛已联动" if conn else "桌宠独立待机"
            img.draw_string(40, 10, status_txt, C_WHITE, scale=0.82)
            emo_map = {
                "happy": "开心", "neutral": "专注", "sad": "低落",
                "angry": "皱眉", "fear": "紧张", "disgust": "纠结", "surprise": "惊讶"
            }
            right_txt = f"情绪:{emo_map.get(emo, emo)}  电量:{bat if bat >= 0 else '--'}%"
            img.draw_string(350, 10, right_txt, C_CYAN, scale=0.78)

            # Expressive center stage
            bob = int(math.sin(frame * 0.35) * 6)
            shake = int(math.sin(frame * 1.4) * 10) if st == "laugh" else 0
            cx, cy = 320 + shake, 178 + bob

            if st == "praise":
                # Cat "Da Kai Men" super happy eyes ^ ^ + raised paws
                img.draw_circle(cx, cy, 82, C_CARD, thickness=-1)
                img.draw_circle(cx, cy, 82, C_NAVY, thickness=5)
                # Cat ears
                img.draw_line(cx - 65, cy - 55, cx - 80, cy - 108, C_NAVY, thickness=6)
                img.draw_line(cx - 80, cy - 108, cx - 25, cy - 78, C_NAVY, thickness=6)
                img.draw_line(cx + 65, cy - 55, cx + 80, cy - 108, C_NAVY, thickness=6)
                img.draw_line(cx + 80, cy - 108, cx + 25, cy - 78, C_NAVY, thickness=6)
                # ^ ^ happy eyes
                img.draw_line(cx - 42, cy - 8, cx - 26, cy - 26, C_NAVY, thickness=6)
                img.draw_line(cx - 26, cy - 26, cx - 10, cy - 8, C_NAVY, thickness=6)
                img.draw_line(cx + 10, cy - 8, cx + 26, cy - 26, C_NAVY, thickness=6)
                img.draw_line(cx + 26, cy - 26, cx + 42, cy - 8, C_NAVY, thickness=6)
                img.draw_circle(cx, cy + 26, 18, C_CORAL, thickness=-1)
                # Sparkles
                img.draw_circle(125, 130 + bob, 14, C_WHITE, thickness=-1)
                img.draw_circle(515, 135 - bob, 14, C_WHITE, thickness=-1)
            elif st == "laugh":
                # Nailong thunder laugh face (> < eyes + huge open laughing mouth)
                img.draw_circle(cx, cy, 86, C_GOLD, thickness=-1)
                img.draw_circle(cx, cy, 86, C_NAVY, thickness=6)
                # > < squinting laugh eyes
                img.draw_line(cx - 48, cy - 28, cx - 18, cy - 14, C_NAVY, thickness=7)
                img.draw_line(cx - 48, cy - 2, cx - 18, cy - 14, C_NAVY, thickness=7)
                img.draw_line(cx + 48, cy - 28, cx + 18, cy - 14, C_NAVY, thickness=7)
                img.draw_line(cx + 48, cy - 2, cx + 18, cy - 14, C_NAVY, thickness=7)
                # Huge roaring mouth
                mouth_h = 34 + (frame % 2) * 10
                img.draw_rect(cx - 46, cy + 12, 92, mouth_h, C_NAVY, thickness=-1)
                img.draw_rect(cx - 34, cy + 24, 68, mouth_h - 14, C_CORAL, thickness=-1)
            elif st == "encourage":
                # Mie-Jianguo steady fatherly purple/gold emblem
                img.draw_circle(cx, cy - 12, 74, image.Color.from_rgb(138, 92, 206), thickness=-1)
                img.draw_circle(cx, cy - 12, 74, C_GOLD, thickness=6)
                # Determined brows & warm smile
                img.draw_line(cx - 42, cy - 30, cx - 14, cy - 24, C_WHITE, thickness=6)
                img.draw_line(cx + 14, cy - 24, cx + 42, cy - 30, C_WHITE, thickness=6)
                img.draw_circle(cx - 26, cy - 12, 8, C_WHITE, thickness=-1)
                img.draw_circle(cx + 26, cy - 12, 8, C_WHITE, thickness=-1)
                img.draw_line(cx - 26, cy + 20, cx + 26, cy + 20, C_GOLD, thickness=6)
            elif st in ("listening", "thinking", "speaking"):
                # Cute Nailong QA face + dynamic sound wave bars
                img.draw_circle(cx, cy - 14, 72, C_GOLD, thickness=-1)
                img.draw_circle(cx, cy - 14, 72, C_NAVY, thickness=5)
                img.draw_circle(cx - 25, cy - 22, 11, C_NAVY, thickness=-1)
                img.draw_circle(cx + 25, cy - 22, 11, C_NAVY, thickness=-1)
                img.draw_circle(cx - 22, cy - 26, 4, C_WHITE, thickness=-1)
                img.draw_circle(cx + 28, cy - 26, 4, C_WHITE, thickness=-1)
                mouth_r = 10 + (frame % 3) * 4 if st == "speaking" else 10
                img.draw_circle(cx, cy + 16, mouth_r, C_CORAL, thickness=-1)
                # Sound wave bars on left & right
                for k in range(4):
                    bh = 16 + int(abs(math.sin(frame * 0.6 + k)) * 42)
                    img.draw_rect(120 + k * 20, cy - bh // 2, 10, bh, C_NAVY, thickness=-1)
                    img.draw_rect(455 + k * 20, cy - bh // 2, 10, bh, C_NAVY, thickness=-1)
            elif st == "muted":
                img.draw_circle(cx, cy, 74, C_NAVY, thickness=5)
                img.draw_line(cx - 38, cy - 14, cx - 12, cy - 14, C_MUTED_TXT, thickness=5)
                img.draw_line(cx + 12, cy - 14, cx + 38, cy - 14, C_MUTED_TXT, thickness=5)
                img.draw_string(cx - 48, cy + 12, "Zzz 静音", C_MUTED_TXT, scale=1.0)
            else:
                # Idle friendly Miner Isle companion bot face
                img.draw_rect(cx - 108, cy - 72, 216, 138, C_NAVY, thickness=-1)
                img.draw_rect(cx - 100, cy - 64, 200, 122, image.Color.from_rgb(32, 74, 114), thickness=-1)
                blink = (frame % 36) == 0
                eh = 4 if blink else 28
                img.draw_rect(cx - 56, cy - 22, 26, eh, C_CYAN, thickness=-1)
                img.draw_rect(cx + 30, cy - 22, 26, eh, C_CYAN, thickness=-1)
                img.draw_line(cx - 22, cy + 28, cx + 22, cy + 28, C_GOLD, thickness=5)

            # Subtitle card
            img.draw_rect(22, 276, 596, 122, C_CARD, thickness=-1)
            img.draw_rect(22, 276, 596, 122, C_NAVY, thickness=3)
            img.draw_string(38, 286, head[:22], C_NAVY, scale=0.95)
            lines = _wrap_cn(sub, max_chars=24, max_lines=3)
            for idx, ln in enumerate(lines):
                img.draw_string(38, 320 + idx * 25, ln, image.Color.from_rgb(48, 72, 98), scale=0.78)

            # Bottom touch action bar
            img.draw_rect(20, 412, 280, 56, C_GOLD, thickness=-1)
            img.draw_rect(20, 412, 280, 56, C_NAVY, thickness=3)
            img.draw_string(74, 426, "点我 / 问奶龙", C_NAVY, scale=0.92)

            mute_bg = C_CORAL if self._muted else C_CARD
            img.draw_rect(316, 412, 198, 56, mute_bg, thickness=-1)
            img.draw_rect(316, 412, 198, 56, C_NAVY, thickness=3)
            img.draw_string(352, 426, "解除静音" if self._muted else "一键静音", C_NAVY, scale=0.88)

            img.draw_rect(528, 412, 92, 56, C_NAVY, thickness=-1)
            img.draw_string(548, 426, "退出", C_WHITE, scale=0.88)

            try:
                self._disp.show(img)
            except Exception:
                pass

            frame = (frame + 1) % 3600
            time.sleep(0.12)

    def close(self):
        self._stop.set()
        try:
            self._thread.join(timeout=1.0)
        except Exception:
            pass
        if self._disp is not None:
            try:
                self._disp.close()
            except Exception:
                pass
