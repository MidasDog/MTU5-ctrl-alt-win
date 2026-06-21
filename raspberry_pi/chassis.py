#!/usr/bin/env python3
"""
Thin, single-owner wrapper around the Waveshare WAVE ROVER base controller.

This dedupes the `init_chassis` / `drive` helpers that used to be copy-pasted in
both patrol.py and sos_navigator.py. Only ONE process (mission_control.py) should
ever construct a Chassis — it is the sole owner of the chassis serial port.

Two construction modes:
  * real:    opens base_ctrl on the chassis UART (on the Pi).
  * dry-run: no serial at all; every command is logged. Lets the supervisor's
             state machine be developed/tested on a laptop with no hardware.

Drive command : {"T": 1,   "L": <-1..1>, "R": <-1..1>}    (differential PWM)
Chassis init  : {"T": 900, "main": <type>, "module": <mod>}
Bus-servo pos : {"T": 501, "id": <id>, "pos": <0..4095>, "spd":.., "acc":..}  (pan/tilt)
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

# rover_paths lives next to this file
sys.path.insert(0, str(Path(__file__).parent))
from rover_paths import CHASSIS_PORT, CHASSIS_BAUD  # noqa: E402

# Waveshare ships base_ctrl inside ~/ugv_rpi on the Pi.
sys.path.insert(0, "/home/pi/ugv_rpi")

MAX_PWM = 0.40                       # hard clamp so a runaway gain can't floor it
SERVO_CMD_T = 501                    # WAVE ROVER "set bus-servo position" (verify firmware)
_STEPS_PER_DEG = 4096.0 / 360.0
_PAN_CENTER = 2048
_TILT_CENTER = 2048


def _clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


class Chassis:
    """Owns the chassis serial link. `dry_run=True` => log instead of actuate."""

    def __init__(self, chassis_main: int = 1, chassis_module: int = 0,
                 dry_run: bool = False, port: str = CHASSIS_PORT, baud: int = CHASSIS_BAUD):
        self.dry_run = dry_run
        self._base = None
        if dry_run:
            print(f"[chassis] DRY-RUN — no serial. (would open {port}@{baud})")
            return
        try:
            from base_ctrl import BaseController
        except ImportError:
            print("[chassis] base_ctrl not found (expected on Pi at /home/pi/ugv_rpi). "
                  "Falling back to DRY-RUN so the loop still runs.")
            self.dry_run = True
            return
        self._base = BaseController(port, baud)
        time.sleep(0.5)
        self._base.send_command({"T": 900, "main": chassis_main, "module": chassis_module})
        time.sleep(0.3)
        print(f"[chassis] initialized type={chassis_main} module={chassis_module} on {port}")

    # ------------------------------------------------------------------ drive
    def _send(self, cmd: dict) -> None:
        if self.dry_run or self._base is None:
            print(f"[chassis:dry] {cmd}")
            return
        try:
            self._base.send_command(cmd)
        except Exception as e:                       # a hiccup must not kill the loop
            print(f"[chassis] send failed ({e}); continuing.")

    def drive(self, left: float, right: float) -> None:
        self._send({"T": 1,
                    "L": _clamp(left, -MAX_PWM, MAX_PWM),
                    "R": _clamp(right, -MAX_PWM, MAX_PWM)})

    def stop(self) -> None:
        self._send({"T": 1, "L": 0.0, "R": 0.0})

    def active_brake(self) -> None:
        """Arrest momentum, then hold."""
        self._send({"T": 1, "L": -0.2, "R": -0.2})
        time.sleep(0.1)
        self.stop()

    # ------------------------------------------------------------------ servo
    def servo_deg(self, pan_deg: float, tilt_deg: float,
                  spd: int = 1000, acc: int = 50) -> None:
        """Aim the pan/tilt camera rig (degrees -> ST3215 steps). Used to forward
        gaze commands through the single serial owner, so vision never touches it."""
        pan_pos = int(_clamp(_PAN_CENTER + pan_deg * _STEPS_PER_DEG, 0, 4095))
        tilt_pos = int(_clamp(_TILT_CENTER + tilt_deg * _STEPS_PER_DEG, 0, 4095))
        self._send({"T": SERVO_CMD_T, "id": 1, "pos": pan_pos, "spd": spd, "acc": acc})
        self._send({"T": SERVO_CMD_T, "id": 2, "pos": tilt_pos, "spd": spd, "acc": acc})

    def close(self) -> None:
        try:
            self.stop()
        except Exception:
            pass
