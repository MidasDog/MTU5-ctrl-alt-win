#!/usr/bin/env python3
"""
WAVE ROVER — Normalized SOS Visual Servoing
Reads self-describing spatial JSON from RAM disk and actuates differential drive.
"""

import sys
import time
import json
import os

# Ensure the Waveshare base controller is accessible
sys.path.insert(0, "/home/pi/ugv_rpi")
try:
    from base_ctrl import BaseController
except ImportError:
    sys.exit("[FATAL] Waveshare base_ctrl module not found.")

# =============================================================================
# KINEMATIC & CONTROL CONFIGURATION
# =============================================================================
STATE_FILE = "/dev/shm/vision_state.json"

# Stand-off Parameter (Normalized)
# If the bounding box width occupies 55% of the camera frame, halt.
# Requires empirical tuning on the factory floor for exact 1.0m distance.
STANDOFF_RATIO = 0.55  

BASE_APPROACH_SPEED = 0.25 
MAX_PWM = 0.40

# Normalized PD Constants
# Since error is now calculated as a fraction of the frame (-0.5 to 0.5), 
# the Kp multiplier must be significantly larger than the old pixel-based Kp.
# CAN BE FINE-TUNED
Kp = 0.60  
Kd = 0.15  

# =============================================================================
# HARDWARE INTERFACE
# =============================================================================

def init_chassis() -> BaseController:
    base = BaseController("/dev/ttyAMA0", 115200)
    time.sleep(0.5)
    base.send_command({"T": 900, "main": 1, "module": 0})
    time.sleep(0.3)
    return base

def drive(base: BaseController, left: float, right: float) -> None:
    l_clamp = max(-MAX_PWM, min(MAX_PWM, left))
    r_clamp = max(-MAX_PWM, min(MAX_PWM, right))
    base.send_command({"T": 1, "L": l_clamp, "R": r_clamp})

def active_brake(base: BaseController) -> None:
    """Arrest momentum safely."""
    base.send_command({"T": 1, "L": -0.2, "R": -0.2})
    time.sleep(0.1)
    base.send_command({"T": 1, "L": 0.0, "R": 0.0})

def read_vision_state() -> dict:
    if not os.path.exists(STATE_FILE):
        return {}
    try:
        with open(STATE_FILE, 'r') as f:
            return json.load(f).get("vision_analytics", {})
    except (json.JSONDecodeError, Exception):
        return {}

# =============================================================================
# CONTROL LOOP
# =============================================================================

def main():
    base = init_chassis()
    prev_error = 0.0
    
    print("[SYSTEM] Autonomous SOS Navigator initialized.")
    print(f"[SYSTEM] Polling normalized telemetry via {STATE_FILE}...")

    try:
        while True:
            analytics = read_vision_state()
            
            is_sos = analytics.get("fallen_worker_sos", False)
            location = analytics.get("fallen_location")

            if not is_sos or not location:
                drive(base, 0.0, 0.0)
                prev_error = 0.0
                time.sleep(0.05)
                continue

            # Extract Spatial Coordinates
            cx = location.get("cx", 0)
            width = location.get("width", 0)
            frame_w = location.get("frame_w", 640) # Fallback to 640 if missing

            # 1. Zonal Perimeter Check
            current_ratio = width / frame_w
            if current_ratio >= STANDOFF_RATIO:
                print(f"[STAND-OFF] Target occupies {current_ratio:.2f} of frame. Halting.")
                active_brake(base)
                time.sleep(0.5) 
                continue

            # 2. Normalized Visual Servoing (PD Loop)
            # Normalized error: 0.0 is center, -0.5 is far left, +0.5 is far right
            error = (cx / frame_w) - 0.5
            derivative = error - prev_error
            
            steering_adjustment = (Kp * error) + (Kd * derivative)
            
            left_speed = BASE_APPROACH_SPEED + steering_adjustment
            right_speed = BASE_APPROACH_SPEED - steering_adjustment
            
            drive(base, left_speed, right_speed)
            prev_error = error
            
            # Operate at 30Hz to match the un-throttled OAK vision loop
            time.sleep(0.033)

    except KeyboardInterrupt:
        print("\n[SYSTEM] Terminating SOS sequence.")
    finally:
        active_brake(base)
        time.sleep(0.2)
        print("[SYSTEM] Hardware secured.")

if __name__ == "__main__":
    main()