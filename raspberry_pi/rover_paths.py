#!/usr/bin/env python3
"""
Shared paths + tiny JSON-state helpers for the whole on-rover stack.

Every producer/consumer imports these constants instead of re-hardcoding literals,
so the contract files line up by construction. The four state files live on the Pi's
RAM disk (/dev/shm) — fast, and they never wear the SD card. Each is a SMALL,
self-describing JSON doc wrapped under its §6 key so readers all use the same
`.get(key)` call:

    VISION_STATE  -> {"vision_analytics":   {...}}   (written by run_oak_vision.py)
    SENSOR_STATE  -> {"environment_sensors": {...}}   (written by sensor_reader.py)
    ROVER_STATE   -> {"rover_system": {...}, "navigation": {...}}  (mission_control.py)
    GAZE_CMD      -> {"gaze": {...}}                  (written by run_oak_vision --gaze)
    OBSTACLE_STATE-> {"obstacle": {"blocked": bool}}  (written by sensor_reader.py)

All paths are env-overridable so the same code runs on the Pi (/dev/shm), on a
laptop for --dry-run testing (a local folder), and in CI.
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path


def _state_dir() -> Path:
    """RAM disk on the Pi; an overridable local folder elsewhere (laptop/CI)."""
    env = os.environ.get("ROVER_STATE_DIR")
    if env:
        d = Path(env)
    elif Path("/dev/shm").is_dir():
        d = Path("/dev/shm")
    else:
        d = Path(tempfile.gettempdir()) / "rover_state"
    d.mkdir(parents=True, exist_ok=True)
    return d


STATE_DIR = _state_dir()

# --- contract files (RAM disk) ----------------------------------------------
VISION_STATE = str(STATE_DIR / "vision_state.json")
SENSOR_STATE = str(STATE_DIR / "sensor_state.json")
ROVER_STATE = str(STATE_DIR / "rover_state.json")
GAZE_CMD = str(STATE_DIR / "gaze_cmd.json")
OBSTACLE_STATE = str(STATE_DIR / "obstacle_state.json")

# --- serial ports (each MCU on its own port) --------------------------------
# WAVE ROVER chassis ESP32 (base_ctrl differential drive). ONLY mission_control
# may open this — the single-serial-owner rule.
CHASSIS_PORT = os.environ.get("CHASSIS_PORT", "/dev/ttyAMA0")
CHASSIS_BAUD = int(os.environ.get("CHASSIS_BAUD", "115200"))
# Nano 33 BLE Sense over USB — prints "[r:..,g:..,b:..,a:..,temp:..,hum:..]".
SENSOR_PORT = os.environ.get("SENSOR_PORT", "/dev/ttyACM0")
SENSOR_BAUD = int(os.environ.get("SENSOR_BAUD", "115200"))
# upesy_wroom ESP32 obstacle detector — prints "Obstacle detected!" / "No obstacle..".
OBSTACLE_PORT = os.environ.get("OBSTACLE_PORT", "/dev/ttyACM1")
OBSTACLE_BAUD = int(os.environ.get("OBSTACLE_BAUD", "115200"))

# --- firebase key (one path for the whole repo) -----------------------------
FIREBASE_KEY_PATH = os.environ.get(
    "GOOGLE_APPLICATION_CREDENTIALS", "config/serviceAccountKey.json")

# --- derived-signal thresholds ----------------------------------------------
# The Nano has temp/humidity/light only — no flame sensor. Derive a flame alert
# from temperature so the §6 field stays meaningful and honest.
FLAME_TEMP_C = float(os.environ.get("FLAME_TEMP_C", "45.0"))


def read_block(path: str, key: str, default):
    """Defensive read of a wrapped state file. Never raises — a missing/partial
    file just yields `default`, so a dead producer can never crash a consumer."""
    try:
        with open(path, "r") as f:
            data = json.load(f)
        val = data.get(key, default)
        return val if val is not None else default
    except (FileNotFoundError, json.JSONDecodeError, OSError, ValueError):
        return default


def write_block(path: str, obj: dict) -> bool:
    """Atomically write a state dict (write temp + replace) so a reader never sees
    a half-written file. Returns False on failure instead of raising."""
    try:
        d = os.path.dirname(path) or "."
        fd, tmp = tempfile.mkstemp(dir=d, suffix=".tmp")
        with os.fdopen(fd, "w") as f:
            json.dump(obj, f)
        os.replace(tmp, path)
        return True
    except OSError:
        return False
