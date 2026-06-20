#!/usr/bin/env python3
"""
MTU Aero Engines Hackathon — Waveshare UGV patrol loop
Person 1 (Navigator)

This drives the rover in a continuous patrol pattern using the Waveshare
ugv_rpi base controller. Uses timing-based dead-reckoning — no SLAM, no
encoders. Calibrate the timing constants below for your specific surface.

Run this on the Pi NATIVELY (not in Docker — Waveshare needs GPIO UART access).
The Waveshare service must NOT be running on autorun while this runs, or both
will fight over the UART. Stop it first: sudo systemctl stop ugv_rpi.service

Usage:
    cd ~/ugv_rpi
    sudo ./ugv-env/bin/python patrol.py
"""

import sys
import time

# Add the Waveshare codebase to import path
sys.path.insert(0, "/home/pi/ugv_rpi")

from base_ctrl import BaseController


# =============================================================================
# CONFIGURATION
# =============================================================================

# Chassis type. Set to match your specific Waveshare model:
#   main: 1 = RaspRover, 2 = UGV Rover, 3 = UGV Beast
#   module: 0 = nothing, 1 = RoArm-M2, 2 = Camera PT (pan-tilt)
CHASSIS_MAIN = 1
CHASSIS_MODULE = 0

# Drive speeds — values from -1.0 to 1.0. Start conservative.
# Bigger number = faster. Negative = backwards.
FORWARD_SPEED = 0.2
TURN_SPEED = 0.15

# Timing for each movement. Calibrate by running and observing.
# Start values that work indoors on smooth floor:
FORWARD_DURATION_SEC = 3.0   # how long to drive forward between turns
TURN_DURATION_SEC = 1.2      # how long to spin to make ~90° turn
PAUSE_BETWEEN_MOVES_SEC = 0.5  # brief stop between each movement

# Number of sides in the patrol pattern. 4 = square, 3 = triangle, etc.
PATROL_SIDES = 4


# =============================================================================
# WAVESHARE INTERFACE
# =============================================================================

def init_chassis() -> BaseController:
    """Initialize the chassis and set its type."""
    base = BaseController("/dev/ttyAMA0", 115200)
    time.sleep(0.5)

    # Tell the ESP32 which chassis we're using
    base.send_command({"T": 900, "main": CHASSIS_MAIN, "module": CHASSIS_MODULE})
    time.sleep(0.3)

    print(f"[chassis] initialized as type {CHASSIS_MAIN}, module {CHASSIS_MODULE}")
    return base


def drive(base: BaseController, left: float, right: float) -> None:
    """Send a drive command to the chassis."""
    base.send_command({"T": 1, "L": left, "R": right})


def stop(base: BaseController) -> None:
    """Stop both wheels."""
    drive(base, 0, 0)


def go_forward(base: BaseController, duration: float) -> None:
    """Drive straight forward for a duration."""
    print(f"[patrol] forward {duration}s")
    drive(base, FORWARD_SPEED, FORWARD_SPEED)
    time.sleep(duration)
    stop(base)


def turn_right(base: BaseController, duration: float) -> None:
    """Spin in place to the right."""
    print(f"[patrol] turn right {duration}s")
    drive(base, TURN_SPEED, -TURN_SPEED)
    time.sleep(duration)
    stop(base)


def turn_left(base: BaseController, duration: float) -> None:
    """Spin in place to the left."""
    print(f"[patrol] turn left {duration}s")
    drive(base, -TURN_SPEED, TURN_SPEED)
    time.sleep(duration)
    stop(base)


# =============================================================================
# PATROL LOOP
# =============================================================================

def patrol_once(base: BaseController) -> None:
    """One full lap of the patrol pattern."""
    for side in range(PATROL_SIDES):
        print(f"[patrol] side {side + 1}/{PATROL_SIDES}")
        go_forward(base, FORWARD_DURATION_SEC)
        time.sleep(PAUSE_BETWEEN_MOVES_SEC)
        turn_right(base, TURN_DURATION_SEC)
        time.sleep(PAUSE_BETWEEN_MOVES_SEC)


def main() -> None:
    base = init_chassis()

    print("[patrol] starting in 3 seconds — make sure rover has clear space")
    time.sleep(3)

    lap = 0
    try:
        while True:
            lap += 1
            print(f"\n[patrol] === LAP {lap} ===")
            patrol_once(base)
    except KeyboardInterrupt:
        print("\n[patrol] stopping rover")
    finally:
        stop(base)
        # Give the ESP32 a moment to process the stop command
        time.sleep(0.3)
        stop(base)
        print("[patrol] stopped")


if __name__ == "__main__":
    main()