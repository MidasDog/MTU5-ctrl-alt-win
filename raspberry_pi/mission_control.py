#!/usr/bin/env python3
"""
MISSION CONTROL — the rover supervisor and the SOLE owner of the chassis serial port.

Why this file exists: patrol.py and sos_navigator.py were two separate infinite loops
that BOTH opened /dev/ttyAMA0, so they could never run together — there was no way to
patrol *and then* respond to a fall. This single supervisor owns the port and arbitrates:

    PATROL  ──fallen_worker_sos latches──►  APPROACH  ──box fills frame──►  HOLD
       ▲                                                                     │
       └──────────────────────  SOS clears (worker recovered)  ◄────────────┘

It is purely a CONSUMER of vision: it reads the §6 `vision_analytics` block that
run_oak_vision.py writes to the RAM disk (fallen_worker_sos / fallen_location /
fall_duration_s) and the obstacle flag from sensor_reader.py. It NEVER runs a neural
net. It also forwards gaze servo commands (so vision still steers the camera without
touching the serial port), and publishes the rover pose/state for telemetry.py.

Run on the Pi (sole serial owner — stop the Waveshare autorun first):
    sudo systemctl stop ugv_rpi.service
    sudo ~/ugv_rpi/ugv-env/bin/python raspberry_pi/mission_control.py

Develop/test the logic on a laptop (no hardware):
    ROVER_STATE_DIR=./_state python raspberry_pi/mission_control.py --dry-run --hz 50
"""
from __future__ import annotations

import argparse
import math
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from chassis import Chassis  # noqa: E402
import rover_paths as rp  # noqa: E402

# =============================================================================
# CONTROL TUNING  (calibrate on the factory floor)
# =============================================================================
# --- patrol (timing-based dead reckoning; no SLAM/encoders) ---
FORWARD_SPEED = 0.20
TURN_SPEED = 0.15
FORWARD_DURATION_S = 3.0
TURN_DURATION_S = 1.2
PAUSE_DURATION_S = 0.5

# --- approach (normalized visual servoing toward the fallen worker) ---
STANDOFF_RATIO = 0.55          # halt when the body box width fills this fraction of frame
BASE_APPROACH_SPEED = 0.25
Kp = 0.60                      # error is a frame-fraction (-0.5..0.5) -> larger gains
Kd = 0.15

# --- escalation ---
UNRESPONSIVE_AFTER_S = 10.0    # still down this long after arrival -> flag unresponsive

# --- geofence (the hazardous "splash zone" near the baths), in mock meters ---
SPLASH_X = (2.0, 8.0)
SPLASH_Y = (5.0, 9.0)

# rover_system.state strings (consumed by telemetry/dashboard)
S_PATROL = "patrol"
S_APPROACH = "sos_approach"
S_HOLD = "sos_hold"
S_UNRESPONSIVE = "sos_unresponsive"
S_OBSTACLE = "obstacle_hold"


def _clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


class Pose:
    """Crude dead-reckoned pose so the dashboard dot moves. Honest about being an
    estimate (no encoders/SLAM) — integrates commanded velocity, not ground truth."""

    def __init__(self, x=2.0, y=3.0, heading=0.0):
        self.x, self.y, self.heading = x, y, heading

    def integrate(self, left: float, right: float, dt: float) -> None:
        # differential drive: forward ~ mean wheel cmd, turn ~ wheel difference
        v = (left + right) / 2.0
        w = (right - left)                      # rad/s-ish (uncalibrated)
        self.heading += w * dt
        self.x += v * math.cos(self.heading) * dt * 3.0   # 3.0 ~ cmd->m/s fudge
        self.y += v * math.sin(self.heading) * dt * 3.0

    def in_splash(self) -> bool:
        return (SPLASH_X[0] <= self.x <= SPLASH_X[1]
                and SPLASH_Y[0] <= self.y <= SPLASH_Y[1])


class MissionControl:
    def __init__(self, chassis: Chassis, no_patrol: bool = False):
        self.ch = chassis
        self.no_patrol = no_patrol
        self.state = S_PATROL
        self.pose = Pose()
        self.battery = 100.0
        self._prev_error = 0.0
        # patrol phase machine
        self._phase = "forward"          # forward | turn | pause
        self._phase_until = 0.0
        self._last_left = 0.0
        self._last_right = 0.0

    # ----------------------------------------------------------------- inputs
    def _vision(self) -> dict:
        return rp.read_block(rp.VISION_STATE, "vision_analytics", {}) or {}

    def _obstacle_blocked(self) -> bool:
        obs = rp.read_block(rp.OBSTACLE_STATE, "obstacle", {}) or {}
        return bool(obs.get("blocked", False))

    def _gaze(self) -> dict:
        return rp.read_block(rp.GAZE_CMD, "gaze", {}) or {}

    # ------------------------------------------------------------- gaze relay
    def _forward_gaze(self) -> None:
        """Patrol: relay vision's gaze to the pan/tilt rig. Approach/Hold: freeze the
        camera FORWARD (pan=0) so the box cx is chassis-relative and steering is valid."""
        if self.state in (S_APPROACH, S_HOLD, S_UNRESPONSIVE, S_OBSTACLE):
            self.ch.servo_deg(0.0, 0.0)
            return
        g = self._gaze()
        if g:
            self.ch.servo_deg(float(g.get("pan_deg", 0.0)), float(g.get("tilt_deg", 0.0)))

    # --------------------------------------------------------------- patrol
    def _step_patrol(self, now: float, dt: float) -> None:
        if self.no_patrol:
            self._drive(0.0, 0.0, dt)
            return
        if now >= self._phase_until:
            # advance the square-walk phase machine
            self._phase = {"forward": "pause", "pause": "turn", "turn": "forward"}[self._phase]
            dur = {"forward": FORWARD_DURATION_S, "turn": TURN_DURATION_S,
                   "pause": PAUSE_DURATION_S}[self._phase]
            self._phase_until = now + dur
        if self._phase == "forward":
            self._drive(FORWARD_SPEED, FORWARD_SPEED, dt)
        elif self._phase == "turn":
            self._drive(TURN_SPEED, -TURN_SPEED, dt)
        else:
            self._drive(0.0, 0.0, dt)

    # --------------------------------------------------------------- approach
    def _step_approach(self, vision: dict, dt: float) -> None:
        loc = vision.get("fallen_location")
        if not loc:                                  # SOS true but no box yet: creep-pause
            self._drive(0.0, 0.0, dt)
            return
        if self._obstacle_blocked():                 # don't ram an obstacle on the way in
            self.state = S_OBSTACLE
            self.ch.active_brake()
            self._drive(0.0, 0.0, dt)
            return
        cx = float(loc.get("cx", 0))
        width = float(loc.get("width", 0))
        frame_w = float(loc.get("frame_w", 640)) or 640.0

        if (width / frame_w) >= STANDOFF_RATIO:      # close enough -> stop and hold
            self.ch.active_brake()
            self.state = S_HOLD
            self._prev_error = 0.0
            self._drive(0.0, 0.0, dt)
            return

        error = (cx / frame_w) - 0.5                 # 0=center, +right, -left
        steer = Kp * error + Kd * (error - self._prev_error)
        self._prev_error = error
        self._drive(BASE_APPROACH_SPEED + steer, BASE_APPROACH_SPEED - steer, dt)

    # --------------------------------------------------------------- drive+pose
    def _drive(self, left: float, right: float, dt: float) -> None:
        self.ch.drive(left, right)
        self.pose.integrate(left, right, dt)
        self._last_left, self._last_right = left, right
        self.battery = max(15.0, self.battery - 0.0015)   # slow honest-estimate drain

    # --------------------------------------------------------------- one tick
    def tick(self, now: float, dt: float) -> None:
        vision = self._vision()
        sos = bool(vision.get("fallen_worker_sos", False))
        fall_dur = float(vision.get("fall_duration_s", 0.0) or 0.0)

        if not sos:
            if self.state != S_PATROL:
                print("[mission] SOS cleared -> resume PATROL")
            self.state = S_PATROL
            self._step_patrol(now, dt)
        else:
            if self.state in (S_PATROL,):
                print("[mission] fallen_worker_sos LATCHED -> APPROACH")
                self.state = S_APPROACH
            if self.state in (S_APPROACH, S_OBSTACLE):
                self.state = S_APPROACH if not self._obstacle_blocked() else S_OBSTACLE
                self._step_approach(vision, dt)
            elif self.state in (S_HOLD, S_UNRESPONSIVE):
                # arrived: brake-hold and watch responsiveness
                self.state = S_UNRESPONSIVE if fall_dur >= UNRESPONSIVE_AFTER_S else S_HOLD
                self._drive(0.0, 0.0, dt)

        self._forward_gaze()
        self._publish()

    # --------------------------------------------------------------- telemetry
    def _publish(self) -> None:
        rp.write_block(rp.ROVER_STATE, {
            "rover_system": {"state": self.state, "battery_pct": round(self.battery)},
            "navigation": {
                "x_coord": round(self.pose.x, 2),
                "y_coord": round(self.pose.y, 2),
                "in_splash_zone": self.pose.in_splash(),
            },
        })


def main() -> None:
    ap = argparse.ArgumentParser(description="Rover supervisor / sole serial owner.")
    ap.add_argument("--dry-run", action="store_true", help="no serial; log commands (laptop)")
    ap.add_argument("--no-patrol", action="store_true",
                    help="stay idle until an SOS (clean fall-response demo)")
    ap.add_argument("--hz", type=float, default=30.0, help="control loop rate (default 30)")
    ap.add_argument("--main", type=int, default=1, help="chassis type (1=RaspRover,2=UGV,3=Beast)")
    ap.add_argument("--module", type=int, default=0, help="0=none,1=arm,2=pan-tilt")
    args = ap.parse_args()

    chassis = Chassis(chassis_main=args.main, chassis_module=args.module, dry_run=args.dry_run)
    mc = MissionControl(chassis, no_patrol=args.no_patrol)
    period = 1.0 / max(1.0, args.hz)

    print(f"[mission] online — reading {rp.VISION_STATE}")
    print(f"[mission] state={mc.state}  dry_run={chassis.dry_run}  no_patrol={args.no_patrol}")
    last = time.time()
    try:
        while True:
            now = time.time()
            dt = now - last
            last = now
            mc.tick(now, dt)
            time.sleep(period)
    except KeyboardInterrupt:
        print("\n[mission] shutting down")
    finally:
        chassis.close()
        time.sleep(0.2)
        chassis.close()
        print("[mission] hardware secured")


if __name__ == "__main__":
    main()
