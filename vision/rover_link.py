#!/usr/bin/env python3
"""
Transport for GazeCommands — the thin "eyes -> actuator" layer (gaze.py decides
WHERE to look; this just delivers it). Two modes:

  router (default, integration): P1 owns the rover board's serial port, so we do NOT
    touch it. We emit a small control message `{"gaze": {...}}` (separate from the §6
    vision_analytics block — keep that schema clean) to a file P1 polls (or stdout).
    Swap this for P1's agreed socket/endpoint once defined.

  direct (solo bring-up/testing): open the WAVE ROVER board's USB serial port and send
    the bus-servo position JSON ourselves, so P2 can physically rotate the rig without
    P1. Degrees -> ST3215 steps (≈4096/360) here.

Everything is wrapped so a missing serial port / pyserial never crashes the caller
(master-doc fail-safe rule). `send()` returns True on delivery, False otherwise.

NOTE: confirm the servo JSON command code against your board — the WAVE ROVER wiki
"JSON Instruction" table / "ST3215 Control Demo". The default below ({"T":501,...})
matches Waveshare's General-Driver set-servo-position command; adjust SERVO_CMD_T if
your firmware differs.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from gaze import GazeCommand

SERVO_CMD_T = 501          # WAVE ROVER / General Driver "set bus-servo position" (verify)


@dataclass
class RoverLink:
    transport: str = "router"           # "router" | "direct"

    # --- router mode ---
    gaze_out: Optional[str] = None      # file to write {"gaze": {...}} (P1 polls it)
    echo: bool = False                  # also print the gaze message to stdout

    # --- direct mode (serial to the WAVE ROVER board) ---
    port: str = "COM7"
    baud: int = 115200
    pan_servo_id: int = 1
    tilt_servo_id: int = 2
    steps_per_deg: float = 4096.0 / 360.0
    pan_center_steps: int = 2048
    tilt_center_steps: int = 2048
    speed: int = 1000
    accel: int = 50
    send_threshold_deg: float = 0.5     # skip sends smaller than this (spare the bus)

    # --- state ---
    _serial: object = field(default=None, repr=False)
    _last_pan: Optional[float] = None
    _last_tilt: Optional[float] = None

    def __post_init__(self):
        if self.transport == "direct":
            self._open_serial()

    # ------------------------------------------------------------------ public
    def send(self, cmd: GazeCommand) -> bool:
        """Deliver a gaze command. Never raises."""
        # de-dupe tiny changes so we don't flood the bus / file every frame
        if (self._last_pan is not None
                and abs(cmd.pan_deg - self._last_pan) < self.send_threshold_deg
                and abs(cmd.tilt_deg - self._last_tilt) < self.send_threshold_deg):
            return True
        self._last_pan, self._last_tilt = cmd.pan_deg, cmd.tilt_deg
        try:
            if self.transport == "direct":
                return self._send_direct(cmd)
            return self._send_router(cmd)
        except Exception as e:      # fail-safe: a transport hiccup must not kill vision
            print(f"[rover_link] send failed ({e}); continuing.")
            return False

    def close(self):
        if self._serial is not None:
            try:
                self._serial.close()
            except Exception:
                pass

    # ------------------------------------------------------------------ router
    def _send_router(self, cmd: GazeCommand) -> bool:
        msg = {"gaze": {"pan_deg": round(cmd.pan_deg, 1),
                        "tilt_deg": round(cmd.tilt_deg, 1),
                        "mode": cmd.mode}}
        line = json.dumps(msg)
        if self.gaze_out:
            Path(self.gaze_out).write_text(line)
        if self.echo or not self.gaze_out:
            print(line)
        return True

    # ------------------------------------------------------------------ direct
    def _open_serial(self):
        try:
            import serial            # pyserial — only needed for direct mode
        except ImportError:
            print("[rover_link] pyserial not installed (needed for --gaze-transport "
                  "direct):  oak\\Scripts\\python.exe -m pip install pyserial")
            return
        try:
            self._serial = serial.Serial(self.port, self.baud, timeout=0.1)
            print(f"[rover_link] direct serial open on {self.port}@{self.baud}")
        except Exception as e:
            print(f"[rover_link] could not open {self.port} ({e}); servo disabled.")

    def _deg_to_steps(self, deg: float, center: int) -> int:
        return int(_clamp(center + deg * self.steps_per_deg, 0, 4095))

    def _servo_json(self, servo_id: int, pos: int) -> str:
        return json.dumps({"T": SERVO_CMD_T, "id": servo_id, "pos": pos,
                           "spd": self.speed, "acc": self.accel})

    def _send_direct(self, cmd: GazeCommand) -> bool:
        if self._serial is None:
            return False
        pan = self._servo_json(self.pan_servo_id,
                               self._deg_to_steps(cmd.pan_deg, self.pan_center_steps))
        tilt = self._servo_json(self.tilt_servo_id,
                                self._deg_to_steps(cmd.tilt_deg, self.tilt_center_steps))
        self._serial.write((pan + "\n").encode())
        self._serial.write((tilt + "\n").encode())
        return True


def _clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v
