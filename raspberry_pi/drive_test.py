#!/usr/bin/env python3
"""
drive_test.py — prove which command actually TURNS THE WHEELS on the WAVE ROVER.

Why this exists: mission_control's dashboard dot is DEAD RECKONING — it moves on the
*commanded* velocity, not real motion (see Pose.integrate). So the dot can move while
the wheels sit still. This script bypasses the whole state machine and sends known
commands straight to base_ctrl, pausing between each so you can WATCH the wheels and
report which one moved them. We then bake that exact command/speed into chassis.py.

Run on the Pi (own the chassis port — stop the Waveshare autorun first):
    sudo systemctl stop ugv_rpi.service
    python3 raspberry_pi/drive_test.py                 # full sweep
    python3 raspberry_pi/drive_test.py --no-init       # skip the {"T":900} init
    python3 raspberry_pi/drive_test.py --main 2        # try UGV Rover chassis type
    python3 raspberry_pi/drive_test.py --only 0.5      # just one forward PWM, then quit

SAFETY: give the rover floor space or put it on a stand — it WILL try to drive. Each
step streams the command (the board stops the motors if commands stop), then brakes.
Ctrl-C halts everything.
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from rover_paths import CHASSIS_PORT, CHASSIS_BAUD  # noqa: E402

# Waveshare ships base_ctrl inside ~/ugv_rpi on the Pi.
sys.path.insert(0, "/home/pi/ugv_rpi")


def hold(base, cmd: dict, secs: float, hz: int = 10) -> None:
    """Stream one command for `secs` seconds. The WAVE ROVER needs a heartbeat — if
    commands stop arriving it cuts the motors — so a single send often looks like
    'nothing happened'. We resend at `hz` until the step ends."""
    print(f"   -> {cmd}   for {secs}s")
    t_end = time.time() + secs
    while time.time() < t_end:
        base.send_command(cmd)
        time.sleep(1.0 / hz)


def brake(base) -> None:
    base.send_command({"T": 1, "L": 0.0, "R": 0.0})
    time.sleep(0.4)


def main() -> None:
    ap = argparse.ArgumentParser(description="Find the command that drives the wheels.")
    ap.add_argument("--port", default=CHASSIS_PORT)
    ap.add_argument("--baud", type=int, default=CHASSIS_BAUD)
    ap.add_argument("--main", type=int, default=1,
                    help="chassis type for the {'T':900} init (1=RaspRover,2=UGV,3=Beast)")
    ap.add_argument("--no-init", action="store_true", help="skip the {'T':900} init entirely")
    ap.add_argument("--secs", type=float, default=2.5, help="seconds per step (default 2.5)")
    ap.add_argument("--only", type=float, default=None,
                    help="run ONE forward PWM at this value and quit (e.g. --only 0.5)")
    args = ap.parse_args()

    try:
        from base_ctrl import BaseController
    except ImportError:
        sys.exit("base_ctrl not found — expected on the Pi at /home/pi/ugv_rpi. "
                 "Run this ON the Pi with the Waveshare software present.")

    print(f"[drive_test] opening {args.port}@{args.baud}")
    base = BaseController(args.port, args.baud)
    time.sleep(0.5)

    if not args.no_init:
        init = {"T": 900, "main": args.main, "module": 0}
        print(f"[drive_test] init {init}")
        base.send_command(init)
        time.sleep(0.3)
    else:
        print("[drive_test] SKIPPING the {'T':900} init (--no-init)")

    try:
        if args.only is not None:
            print(f"\n=== forward  T:1  L=R={args.only} ===")
            hold(base, {"T": 1, "L": args.only, "R": args.only}, args.secs)
            brake(base)
            print("\n[drive_test] done.")
            return

        for v in (0.2, 0.3, 0.5):
            print(f"\n=== forward  T:1  L=R={v}   (does it roll FORWARD?) ===")
            hold(base, {"T": 1, "L": v, "R": v}, args.secs)
            brake(base)
            time.sleep(0.8)

        print("\n=== turn  T:1  L=0.3 R=-0.3   (does it SPIN in place?) ===")
        hold(base, {"T": 1, "L": 0.3, "R": -0.3}, args.secs)
        brake(base)
        time.sleep(0.8)

        print("\n=== ROS-style  T:13  X=0.2 Z=0.0   (alternative firmware command) ===")
        hold(base, {"T": 13, "X": 0.2, "Z": 0.0}, args.secs)
        brake(base)

        print("\n[drive_test] DONE. Which step moved the wheels, and at what value?")
        print("             Tell me and I'll bake that exact command into chassis.py.")
    except KeyboardInterrupt:
        print("\n[drive_test] interrupted")
    finally:
        brake(base)


if __name__ == "__main__":
    main()
