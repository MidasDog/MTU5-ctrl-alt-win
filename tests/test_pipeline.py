#!/usr/bin/env python3
"""
Headless regression test for the consolidated rover pipeline — no hardware, no Firebase.

Covers the seams that used to be broken/disconnected:
  1. vision_core emits the §6 fall contract (fallen_worker_sos / fallen_location / frame dims).
  2. sensor_reader parses the Nano serial line and DERIVES flame from temperature.
  3. telemetry.build_real_payload merges the three RAM-disk files into the §6 payload.
  4. mission_control's PATROL -> APPROACH -> HOLD state machine + steer sign (dry-run).

Run:  python tests/test_pipeline.py
"""
import os
import sys
import tempfile
from pathlib import Path

# Isolate state files in a temp dir BEFORE importing rover_paths (paths bind at import).
os.environ["ROVER_STATE_DIR"] = tempfile.mkdtemp(prefix="rover_test_")
os.environ["TELEMETRY_MODE"] = "mock"   # avoid touching Firebase on telemetry import

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "vision"))
sys.path.insert(0, str(ROOT / "raspberry_pi"))

import rover_paths as rp                      # noqa: E402
from vision_core import VisionAnalytics, Detection  # noqa: E402
import sensor_reader                          # noqa: E402
import telemetry                              # noqa: E402
from chassis import Chassis                   # noqa: E402
from mission_control import MissionControl, S_PATROL, S_APPROACH, S_HOLD  # noqa: E402

_failures = []


def check(name, cond):
    print(("  ok  " if cond else " FAIL ") + name)
    if not cond:
        _failures.append(name)


# --- 1. vision_core fall contract -------------------------------------------
print("[1] vision_core fall contract")
va = VisionAnalytics()
fall = Detection(label="Fall-Detected", confidence=0.9, x1=300, y1=380, x2=460, y2=460)
va.update([fall], now=100.0, frame_size=(640, 640))
va.update([fall], now=101.0, frame_size=(640, 640))      # persist past raise window
blk = va.to_block()
check("fallen_worker_sos latches True", blk["fallen_worker_sos"] is True)
loc = blk["fallen_location"] or {}
check("fallen_location.cx is box center", loc.get("cx") == 380)
check("fallen_location stamps frame dims", loc.get("frame_w") == 640 and loc.get("frame_h") == 640)
va.update([], now=110.0, frame_size=(640, 640))          # clear
check("sos clears after fall removed", va.to_block()["fallen_worker_sos"] is False)
check("fallen_location None when clear", va.to_block()["fallen_location"] is None)

# --- 2. sensor_reader parse + flame derivation ------------------------------
print("[2] sensor_reader env parsing")
vals = sensor_reader.parse_env_line("[r:0,g:0,b:0,a:7,temp:24.5,hum:45.1]")
check("parses temp/hum", vals and vals["temp"] == 24.5 and vals["hum"] == 45.1)
check("no flame at 24.5C", sensor_reader.env_block({"temp": 24.5, "hum": 45})["flame_detected"] is False)
check("flame derived above threshold", sensor_reader.env_block({"temp": 60, "hum": 45})["flame_detected"] is True)
check("garbage line rejected", sensor_reader.parse_env_line("hello world") is None)

# --- 3. telemetry merges the RAM-disk files into §6 -------------------------
print("[3] telemetry.build_real_payload")
rp.write_block(rp.VISION_STATE, {"vision_analytics": {"fallen_worker_sos": True,
              "fallen_location": {"cx": 320, "width": 200, "frame_w": 640}, "ppe_breaches": []}})
rp.write_block(rp.SENSOR_STATE, {"environment_sensors": {"ambient_temp_c": 50.0, "flame_detected": True}})
rp.write_block(rp.ROVER_STATE, {"rover_system": {"state": "sos_approach", "battery_pct": 77},
              "navigation": {"x_coord": 4.2, "y_coord": 6.1, "in_splash_zone": True}})
pay = telemetry.build_real_payload()
check("payload pulls rover state", pay["rover_system"]["state"] == "sos_approach")
check("payload pulls nav pose", pay["navigation"]["x_coord"] == 4.2)
check("payload pulls vision sos", pay["vision_analytics"]["fallen_worker_sos"] is True)
check("payload pulls sensor flame", pay["environment_sensors"]["flame_detected"] is True)
check("missing keys fall back to defaults",
      pay["environment_sensors"]["acoustic_sos_triggered"] is False)

# --- 4. mission_control state machine (dry-run) -----------------------------
print("[4] mission_control PATROL -> APPROACH -> HOLD")
mc = MissionControl(Chassis(dry_run=True), no_patrol=True)

rp.write_block(rp.VISION_STATE, {"vision_analytics": {"fallen_worker_sos": False}})
mc.tick(1000.0, 0.05)
check("no SOS -> PATROL", mc.state == S_PATROL)

# fallen worker to the RIGHT, still far (small box) -> APPROACH, steer right (left>right)
rp.write_block(rp.VISION_STATE, {"vision_analytics": {"fallen_worker_sos": True,
              "fallen_location": {"cx": 520, "width": 90, "frame_w": 640}}})
mc.tick(1000.1, 0.05)
check("SOS -> APPROACH", mc.state == S_APPROACH)
check("box on right -> turn right (L>R)", mc._last_left > mc._last_right)

# box now fills the frame -> HOLD
rp.write_block(rp.VISION_STATE, {"vision_analytics": {"fallen_worker_sos": True,
              "fallen_location": {"cx": 320, "width": 400, "frame_w": 640}}})
mc.tick(1000.2, 0.05)
check("close box -> HOLD", mc.state == S_HOLD)

# recovered -> back to PATROL
rp.write_block(rp.VISION_STATE, {"vision_analytics": {"fallen_worker_sos": False}})
mc.tick(1000.3, 0.05)
check("SOS cleared -> PATROL", mc.state == S_PATROL)

print()
if _failures:
    print(f"[FAIL] {len(_failures)} checks failed: {_failures}")
    sys.exit(1)
print("[PASS] all pipeline checks passed")
