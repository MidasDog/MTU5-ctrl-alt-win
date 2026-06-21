#!/usr/bin/env python3
"""
sim_vision.py — write a SCRIPTED vision_analytics sequence to VISION_STATE so the
WHOLE rover responds without the OAK camera. mission_control still drives for real,
sensor_reader still lights the real LED/buzzer, telemetry still pushes to the real
dashboard — only the "eyes" are scripted.

Why: the camera (live PPE / fall detection) is the most fragile part of a stage demo.
This lets you (1) rehearse the full physical show on the bench, and (2) fall back live
if the OAK won't detect the fall on stage — everything downstream stays REAL.

Run it INSTEAD of the camera:
    SIM_VISION=1 ./run_rover.sh --no-obstacle
or standalone (e.g. to drive just the LED/buzzer test):
    ROVER_STATE_DIR=/dev/shm python3 raspberry_pi/sim_vision.py

It loops a 4-beat story (~38s), then repeats:
    CLEAR  -> patrol, nobody flagged                 (green LED)
    PEOPLE -> a couple of compliant workers in frame (green LED)
    BREACH -> a worker missing PPE                   (red LED, dashboard table)
    DOWN   -> fallen worker; the box grows as if the rover is closing in, so the
              state machine goes APPROACH -> HOLD and fall_duration crosses 10s
              (rover drives, red blink + buzzer beacon, amber dashboard banner)

NOTE: there is no camera frame in this mode, so the dashboard's live camera card
will show "offline" — the map, banners, LED, buzzer and real driving all still work.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import rover_paths as rp  # noqa: E402

CYCLE_S = 38.0            # one full story loop
STANDOFF_W = 0.55 * 640  # ~352px — matches mission_control STANDOFF_RATIO on a 640 frame


def _block(**kw) -> dict:
    b = {
        "total_unique_people": 0,
        "current_people_in_frame": 0,
        "fallen_worker_sos": False,
        "fall_duration_s": 0.0,
        "fallen_location": None,
        "fod_hazard_detected": False,
        "ppe_breaches": [],
    }
    b.update(kw)
    return b


def payload_for(t: float) -> dict:
    """Return the scripted vision block for time t in [0, CYCLE_S)."""
    if t < 6:                                   # 1) all clear
        return _block(total_unique_people=3)
    if t < 14:                                  # 2) people present, compliant
        return _block(total_unique_people=5, current_people_in_frame=2)
    if t < 22:                                  # 3) PPE breach
        return _block(total_unique_people=5, current_people_in_frame=2,
                      ppe_breaches=[{"temp_id": "P3",
                                     "missing_gear": ["face_protection"]}])
    # 4) worker down — ramp the box width to simulate the rover closing the gap,
    #    so the FSM transitions APPROACH -> HOLD (width crosses the standoff).
    td = t - 22                                 # 0 .. 16s
    width = min(120 + td * 30, 400)             # passes standoff (~352) around td~8s
    return _block(total_unique_people=5, current_people_in_frame=1,
                  fallen_worker_sos=True, fall_duration_s=round(td, 1),
                  fallen_location={"cx": 360, "cy": 420, "width": int(width),
                                   "height": 90, "frame_w": 640, "frame_h": 640})


def _scene(p: dict) -> str:
    if p["fallen_worker_sos"]:
        return "DOWN"
    if p["ppe_breaches"]:
        return "BREACH"
    return "PEOPLE" if p["current_people_in_frame"] else "CLEAR"


def main() -> None:
    print(f"[sim_vision] scripted vision -> {rp.VISION_STATE}  (Ctrl-C to stop)")
    t0 = time.time()
    last = None
    while True:
        t = (time.time() - t0) % CYCLE_S
        p = payload_for(t)
        rp.write_block(rp.VISION_STATE, {"vision_analytics": p})
        scene = _scene(p)
        if scene != last:
            print(f"[sim_vision] t={t:4.1f}s  scene={scene}")
            last = scene
        time.sleep(0.2)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n[sim_vision] stopped")
