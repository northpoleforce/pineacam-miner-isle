"""Onboard hardware IO controller for PineaCAM: B25 LED mood light, LSM6DSOW 6-axis IMU gestures, battery/thermal telemetry."""
import math
import os
import threading
import time
from typing import Callable, Optional


class MoodLight:
    """Drives PineaCAM onboard camera fill light (B25) for expressive stage cues."""

    def __init__(self):
        self._gpio = None
        self._mode = "off"
        self._mode_until = 0.0
        self._stop = threading.Event()
        self._init_led()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _init_led(self):
        try:
            from maix import gpio, pinmap
            pinmap.set_pin_function("B25", "GPIOB25")
            self._gpio = gpio.GPIO("GPIOB25", gpio.Mode.OUT)
            self._gpio.value(0)
        except Exception as e:
            print(f"[MoodLight] B25 init skipped: {e}", flush=True)
            self._gpio = None

    def _set(self, on: bool):
        if self._gpio is not None:
            try:
                self._gpio.value(1 if on else 0)
            except Exception:
                pass

    def trigger(self, mode: str, duration: float = 2.0):
        self._mode = mode
        self._mode_until = time.time() + duration if duration > 0 else 0.0

    def _loop(self):
        step = 0
        while not self._stop.is_set():
            now = time.time()
            if self._mode != "off" and self._mode_until > 0 and now >= self._mode_until:
                self._mode = "off"
                self._set(False)

            m = self._mode
            if m == "praise":
                # Cheerful warm double-flash
                self._set((step % 4) in (0, 2))
                time.sleep(0.14)
            elif m == "laugh":
                # Rapid mocking strobe
                self._set((step % 2) == 0)
                time.sleep(0.08)
            elif m == "encourage":
                # Gentle slow pulse
                self._set((step % 6) in (0, 1))
                time.sleep(0.22)
            elif m == "listen":
                self._set(True)
                time.sleep(0.15)
            else:
                self._set(False)
                time.sleep(0.15)
            step = (step + 1) % 120

    def close(self):
        self._stop.set()
        self._set(False)


class ImuGestureMonitor:
    """Reads onboard ST LSM6DSOW 6-axis IMU for physical double-tap wake and face-down flip mute."""

    def __init__(
        self,
        on_double_tap: Optional[Callable[[], None]] = None,
        on_flip_mute: Optional[Callable[[bool], None]] = None,
    ):
        self.on_double_tap = on_double_tap
        self.on_flip_mute = on_flip_mute
        self._stop = threading.Event()
        self._imu = None
        self.flipped_muted = False
        self.last_acc = (0.0, 0.0, -9.8)
        self._init_imu()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _init_imu(self):
        try:
            from maix.ext_dev import imu
            self._imu = imu.IMU("default")
            time.sleep(0.15)
        except Exception as e:
            print(f"[ImuGesture] IMU init skipped: {e}", flush=True)
            self._imu = None

    def _loop(self):
        if self._imu is None:
            return
        last_mag = 9.81
        last_tap_ts = 0.0
        last_trigger_ts = 0.0
        flip_counter = 0
        unflip_counter = 0

        while not self._stop.is_set():
            try:
                d = self._imu.read_all(calib_gryo=False, radian=False)
                ax, ay, az = float(d.acc.x), float(d.acc.y), float(d.acc.z)
                self.last_acc = (round(ax, 2), round(ay, 2), round(az, 2))
                mag = math.sqrt(ax * ax + ay * ay + az * az)
                delta = abs(mag - last_mag)
                last_mag = 0.7 * last_mag + 0.3 * mag

                now = time.time()
                # 1. Double-tap detection on desk/chassis (jerk > 4.2 m/s^2 twice within 0.12~0.55s)
                if delta > 4.2 and not self.flipped_muted:
                    dt = now - last_tap_ts
                    if 0.12 <= dt <= 0.55 and (now - last_trigger_ts) > 2.5:
                        last_trigger_ts = now
                        last_tap_ts = 0.0
                        if self.on_double_tap:
                            threading.Thread(target=self.on_double_tap, daemon=True).start()
                    elif dt > 0.10:
                        last_tap_ts = now

                # 2. Face-down flip mute (normal flat is az ~ -9.8, flipped face-down is az > +7.5)
                if az > 7.5:
                    flip_counter += 1
                    unflip_counter = 0
                    if flip_counter >= 12 and not self.flipped_muted:
                        self.flipped_muted = True
                        if self.on_flip_mute:
                            self.on_flip_mute(True)
                elif az < 4.0:
                    unflip_counter += 1
                    flip_counter = 0
                    if unflip_counter >= 10 and self.flipped_muted:
                        self.flipped_muted = False
                        if self.on_flip_mute:
                            self.on_flip_mute(False)
            except Exception:
                pass
            time.sleep(0.04)  # 25 Hz

    def close(self):
        self._stop.set()


def read_board_telemetry() -> dict:
    cap = -1
    vol = -1.0
    temp_c = -1.0
    try:
        cap_p = "/sys/class/power_supply/cw2015-battery/capacity"
        if os.path.exists(cap_p):
            cap = int(open(cap_p).read().strip())
        vol_p = "/sys/class/power_supply/cw2015-battery/voltage_now"
        if os.path.exists(vol_p):
            vol = round(int(open(vol_p).read().strip()) / 1e6, 2)
    except Exception:
        pass
    try:
        t_p = "/sys/class/thermal/thermal_zone0/temp"
        if os.path.exists(t_p):
            temp_c = round(int(open(t_p).read().strip()) / 1000.0, 1)
    except Exception:
        pass
    return {"batteryPct": cap, "batteryV": vol, "cpuTempC": temp_c}
