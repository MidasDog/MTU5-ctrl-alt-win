#!/usr/bin/env python3
"""
SENSOR READER — bridges the Arduino MCUs (USB serial) into the rover state files.

This connects the previously-orphaned Arduino: the Nano 33 BLE Sense no longer uses
BLE — it prints one line per second over USB:

    [r:0,g:0,b:0,a:7,temp:24.53,hum:45.10]

`--role env` (default) parses that into the §6 `environment_sensors` block and writes
SENSOR_STATE. The Nano has only temp/humidity/light, so `flame_detected` is DERIVED
from temperature (FLAME_TEMP_C) and `magnetic_drop_alert`/`acoustic_sos_triggered`
stay False — honest: those sensors aren't on this hardware.

The env role is also the Nano's single serial OWNER, so it drives the actuators wired
to the Nano (LED traffic light + KY-006 buzzer): each loop it reads the vision brain's
state and writes one mode line back to the Nano — "M:OK" (green) / "M:BREACH" (red) /
"M:SOS" (red blink + buzzer). Disable with --no-actuators. See arduiino/src/main.cpp.

`--role obstacle` reads the upesy_wroom ESP32 (prints "Obstacle detected!" /
"No obstacle detected.") and writes OBSTACLE_STATE for mission_control to honor on
the approach.

Run (Pi):  python raspberry_pi/sensor_reader.py --role env --port /dev/ttyACM0
Test (no hardware): ROVER_STATE_DIR=./_state python raspberry_pi/sensor_reader.py --mock
"""
from __future__ import annotations

import argparse
import random
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import rover_paths as rp  # noqa: E402

_PAIR = re.compile(r"([a-zA-Z]+)\s*:\s*(-?\d+(?:\.\d+)?)")


def parse_env_line(line: str) -> dict | None:
    """'[r:0,g:0,b:0,a:7,temp:24.5,hum:45.1]' -> {'temp':24.5,'hum':45.1,...} or None."""
    line = line.strip()
    if "temp" not in line or "hum" not in line:
        return None
    vals = {k.lower(): float(v) for k, v in _PAIR.findall(line)}
    if "temp" not in vals or "hum" not in vals:
        return None
    return vals


def actuator_mode() -> str:
    """Decide the Nano's LED/buzzer mode from the vision brain's latest state.
    The Pi decides (it sees PPE/falls); the Nano just renders. Reads are defensive
    so a missing vision file simply means 'OK' (all clear)."""
    v = rp.read_block(rp.VISION_STATE, "vision_analytics", {}) or {}
    if v.get("fallen_worker_sos"):
        return "SOS"           # red blinking + buzzer beacon (fallen worker)
    if v.get("ppe_breaches"):
        return "BREACH"        # solid red (PPE violation)
    return "OK"                # green (compliant)


def env_block(vals: dict) -> dict:
    """Map parsed Nano values onto the §6 environment_sensors schema."""
    temp = round(vals.get("temp", 25.0), 1)
    return {
        "ambient_temp_c": temp,
        "humidity_pct": round(vals.get("hum", 45.0)),
        "ambient_light": int(vals.get("a", 0)),
        "flame_detected": temp > rp.FLAME_TEMP_C,     # derived — Nano has no flame sensor
        "magnetic_drop_alert": False,                  # no hall sensor on this hardware
        "acoustic_sos_triggered": False,               # no mic on this hardware
    }


def _open_serial(port: str, baud: int):
    try:
        import serial
    except ImportError:
        print("[sensor] pyserial not installed: pip install pyserial")
        return None
    try:
        s = serial.Serial(port, baud, timeout=1.0)
        print(f"[sensor] open {port}@{baud}")
        return s
    except Exception as e:
        print(f"[sensor] could not open {port} ({e})")
        return None


def run_env(args) -> None:
    # safe defaults so a consumer never sees an empty/garbage file
    last = env_block({"temp": 25.0, "hum": 45.0, "a": 0})
    rp.write_block(rp.SENSOR_STATE, {"environment_sensors": last})
    if args.mock:
        while True:
            t = 25.0 + random.uniform(-2, 4)
            if random.random() < 0.05:
                t = random.uniform(46, 55)             # occasional thermal spike to demo flame
            rp.write_block(rp.SENSOR_STATE,
                           {"environment_sensors": env_block({"temp": t, "hum": 45, "a": 20})})
            time.sleep(1.0)
    ser = _open_serial(args.port, args.baud)
    last_mode = None
    last_cmd_t = 0.0
    while True:
        if ser is None:
            rp.write_block(rp.SENSOR_STATE, {"environment_sensors": last})   # hold last-known
            time.sleep(2.0)
            ser = _open_serial(args.port, args.baud)                          # try reconnect
            continue
        try:
            raw = ser.readline().decode(errors="ignore")
        except Exception as e:
            print(f"[sensor] read error ({e}); reconnecting")
            ser = None
            continue
        vals = parse_env_line(raw)
        if vals:
            last = env_block(vals)
            rp.write_block(rp.SENSOR_STATE, {"environment_sensors": last})

        # Drive the Nano's LED traffic-light + buzzer from the vision brain.
        # We already own this serial port, so writing the mode here keeps the
        # single-owner rule (no second process opens /dev/ttyACM0). Send on change,
        # plus a ~2s heartbeat so the Nano recovers if a line is missed.
        if not args.no_actuators:
            now = time.time()
            mode = actuator_mode()
            if mode != last_mode or (now - last_cmd_t) > 2.0:
                try:
                    ser.write(f"M:{mode}\n".encode())
                    last_mode, last_cmd_t = mode, now
                except Exception as e:
                    # NON-FATAL: keep the read link. Tearing it down here would reopen
                    # the port and reset the Nano (DTR) into its init header, stalling
                    # sensor values at the safe defaults.
                    print(f"[sensor] actuator write skipped ({e})")


def run_obstacle(args) -> None:
    rp.write_block(rp.OBSTACLE_STATE, {"obstacle": {"blocked": False}})
    if args.mock:
        while True:
            rp.write_block(rp.OBSTACLE_STATE,
                           {"obstacle": {"blocked": random.random() < 0.1}})
            time.sleep(0.5)
    ser = _open_serial(args.port, args.baud)
    while True:
        if ser is None:
            time.sleep(2.0)
            ser = _open_serial(args.port, args.baud)
            continue
        try:
            raw = ser.readline().decode(errors="ignore").lower()
        except Exception:
            ser = None
            continue
        if "obstacle" in raw:
            blocked = "no obstacle" not in raw          # "Obstacle detected!" => blocked
            rp.write_block(rp.OBSTACLE_STATE, {"obstacle": {"blocked": blocked}})


def main() -> None:
    ap = argparse.ArgumentParser(description="Arduino serial -> rover state files.")
    ap.add_argument("--role", choices=["env", "obstacle"], default="env")
    ap.add_argument("--port", default=None, help="serial port (defaults by role)")
    ap.add_argument("--baud", type=int, default=None)
    ap.add_argument("--mock", action="store_true", help="emit fake values (no hardware)")
    ap.add_argument("--no-actuators", action="store_true",
                    help="env role: don't send LED/buzzer mode commands to the Nano")
    args = ap.parse_args()

    if args.role == "env":
        args.port = args.port or rp.SENSOR_PORT
        args.baud = args.baud or rp.SENSOR_BAUD
        run_env(args)
    else:
        args.port = args.port or rp.OBSTACLE_PORT
        args.baud = args.baud or rp.OBSTACLE_BAUD
        run_obstacle(args)


if __name__ == "__main__":
    main()
