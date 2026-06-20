#!/usr/bin/env python3
"""
MTU Aero Engines Hackathon — Telemetry Sender
Person 1 (Navigator)

Pushes telemetry JSON to Firestore for the dashboard. Designed to be the single
source of truth for what reaches Person 4's dashboard.

Two modes:
  - MOCK: generates realistic fake telemetry so Person 4 can test the dashboard
    end-to-end without any hardware. Use this RIGHT NOW.
  - REAL: pulls live data from shared state dicts that get populated by the
    rest of your stack (patrol.py, sensor reader, vision listener). Use this
    LATER once the hardware is integrated.

Switch modes by changing one constant: MODE.

Firestore layout:
  /rover/live              ← single doc, overwritten every second
  /incidents/{auto-id}     ← append-only collection for notable events

Usage:
    pip install firebase-admin
    # Drop serviceAccountKey.json next to this script
    python3 telemetry.py
"""

import json
import math
import random
import time
from typing import Any

try:
    import firebase_admin
    from firebase_admin import credentials, firestore
    FIREBASE_AVAILABLE = True
except ImportError:
    FIREBASE_AVAILABLE = False
    print("[warn] firebase_admin not installed — running in print-only mode")
    print("[warn] install with: pip install firebase-admin")


# =============================================================================
# CONFIGURATION
# =============================================================================

# "mock" → generate fake data
# "real" → read from shared state dicts (telemetry_state below)
MODE = "mock"

# Path to your Firebase service account key
FIREBASE_KEY_PATH = "./serviceAccountKey.json"

# How often to push (seconds)
PUBLISH_INTERVAL_SEC = 1.0

# Print payload to console while running (useful for debugging)
VERBOSE = True


# =============================================================================
# SHARED STATE (used in REAL mode)
# =============================================================================
# In REAL mode, other parts of your stack update these dicts and this script
# reads them. For now they hold the defaults — when you integrate, replace
# these with values from your patrol/vision/sensor threads.

telemetry_state = {
    "x_coord": 0.0,
    "y_coord": 0.0,
    "battery_pct": 85,
    "rover_state": "patrol",
}

vision_state = {
    "total_unique_people": 0,
    "current_people_in_frame": 0,
    "ppe_breaches": [],
}

sensor_state = {
    "ambient_temp_c": 25.0,
    "humidity_pct": 45,
    "flame_detected": False,
    "magnetic_drop_alert": False,
    "acoustic_sos_triggered": False,
}


# =============================================================================
# MOCK DATA GENERATOR
# =============================================================================

class MockGenerator:
    """Generates believable fake telemetry that varies over time.

    The rover walks a square patrol pattern in mock space. Periodically
    triggers fake events (PPE breach, flame, SOS) so Person 4 can see the
    dashboard react to incidents.
    """

    def __init__(self):
        self.tick = 0
        self.unique_people_seen = 0
        # Patrol waypoints — rover loops through these
        self.waypoints = [(2.0, 3.0), (8.0, 3.0), (8.0, 9.0), (2.0, 9.0)]
        self.current_wp = 0
        self.x = 2.0
        self.y = 3.0
        self.battery = 100

    def _step_position(self) -> None:
        """Move toward the current waypoint, advance to next when reached."""
        target_x, target_y = self.waypoints[self.current_wp]
        dx = target_x - self.x
        dy = target_y - self.y
        dist = math.hypot(dx, dy)

        if dist < 0.3:
            self.current_wp = (self.current_wp + 1) % len(self.waypoints)
        else:
            step = 0.25  # meters per tick
            self.x += (dx / dist) * step
            self.y += (dy / dist) * step

    def _maybe_drain_battery(self) -> None:
        if self.tick % 30 == 0 and self.battery > 20:
            self.battery -= 1

    def _maybe_random_event(self) -> dict:
        """Roll the dice for random hazard events."""
        # PPE breach every ~25 ticks when in splash zone
        in_splash = 2.0 <= self.x <= 8.0 and 5.0 <= self.y <= 9.0
        ppe_breaches = []
        if in_splash and random.random() < 0.04:
            ppe_breaches.append({
                "temp_id": f"P{random.randint(1, 9)}",
                "missing_gear": random.choice([
                    ["face_protection"],
                    ["acid_resistant_gloves"],
                    ["face_protection", "acid_resistant_gloves"],
                    ["chemical_suit"],
                ]),
            })

        flame = random.random() < 0.01
        sos = random.random() < 0.008
        mag = random.random() < 0.015

        if random.random() < 0.05:
            self.unique_people_seen = min(self.unique_people_seen + 1, 99)

        in_frame = random.choice([0, 0, 1, 1, 2]) if in_splash else random.choice([0, 0, 0, 1])

        return {
            "in_splash_zone": in_splash,
            "ppe_breaches": ppe_breaches,
            "current_people_in_frame": in_frame,
            "flame": flame,
            "sos": sos,
            "magnetic": mag,
        }

    def next_payload(self) -> dict:
        self.tick += 1
        self._step_position()
        self._maybe_drain_battery()
        evt = self._maybe_random_event()

        # Determine rover state from conditions
        if evt["sos"]:
            state = "sos_response"
        elif evt["flame"] or evt["ppe_breaches"] or evt["magnetic"]:
            state = "hazard_breach"
        else:
            state = "patrol"

        return {
            "timestamp": int(time.time()),
            "rover_system": {
                "state": state,
                "battery_pct": self.battery,
            },
            "navigation": {
                "x_coord": round(self.x, 2),
                "y_coord": round(self.y, 2),
                "in_splash_zone": evt["in_splash_zone"],
            },
            "vision_analytics": {
                "total_unique_people": self.unique_people_seen,
                "current_people_in_frame": evt["current_people_in_frame"],
                "ppe_breaches": evt["ppe_breaches"],
            },
            "environment_sensors": {
                "ambient_temp_c": round(25.0 + random.uniform(-2, 5), 1),
                "humidity_pct": random.randint(40, 60),
                "flame_detected": evt["flame"],
                "magnetic_drop_alert": evt["magnetic"],
                "acoustic_sos_triggered": evt["sos"],
            },
        }


# =============================================================================
# REAL DATA BUILDER
# =============================================================================

def build_real_payload() -> dict:
    """Build payload from the shared state dicts. Update those dicts from your
    patrol loop, sensor reader, and vision listener — this just reads them."""
    in_splash = (
        2.0 <= telemetry_state["x_coord"] <= 8.0
        and 5.0 <= telemetry_state["y_coord"] <= 9.0
    )

    return {
        "timestamp": int(time.time()),
        "rover_system": {
            "state": telemetry_state["rover_state"],
            "battery_pct": telemetry_state["battery_pct"],
        },
        "navigation": {
            "x_coord": round(telemetry_state["x_coord"], 2),
            "y_coord": round(telemetry_state["y_coord"], 2),
            "in_splash_zone": in_splash,
        },
        "vision_analytics": dict(vision_state),
        "environment_sensors": dict(sensor_state),
    }


# =============================================================================
# FIRESTORE CLIENT
# =============================================================================

class FirestoreClient:
    """Wraps Firestore. Silently no-ops if not configured."""

    def __init__(self):
        self.enabled = False
        self.db = None

        if not FIREBASE_AVAILABLE:
            return

        try:
            cred = credentials.Certificate(FIREBASE_KEY_PATH)
            firebase_admin.initialize_app(cred)
            self.db = firestore.client()
            self.enabled = True
            print(f"[firestore] connected")
        except FileNotFoundError:
            print(f"[firestore] no key at {FIREBASE_KEY_PATH} — pushes disabled")
        except Exception as e:
            print(f"[firestore] init failed: {e} — pushes disabled")

    def push_live(self, payload: dict) -> None:
        if not self.enabled:
            return
        try:
            self.db.collection("rover").document("live").set(payload)
        except Exception as e:
            print(f"[firestore] live push failed: {e}")

    def log_incident(self, incident_type: str, details: dict) -> None:
        if not self.enabled:
            return
        try:
            self.db.collection("incidents").add({
                "type": incident_type,
                "details": details,
                "timestamp": firestore.SERVER_TIMESTAMP,
            })
            print(f"[firestore] logged incident: {incident_type}")
        except Exception as e:
            print(f"[firestore] incident log failed: {e}")


# =============================================================================
# INCIDENT DETECTION
# =============================================================================

_last_incident_state = {
    "flame": False,
    "sos": False,
    "magnetic": False,
    "ppe_breach_ids": set(),
}


def detect_and_log_incidents(payload: dict, fs: FirestoreClient) -> None:
    """Log only on transitions (false → true), not while a condition persists."""
    sensors = payload["environment_sensors"]
    nav = payload["navigation"]

    if sensors["flame_detected"] and not _last_incident_state["flame"]:
        fs.log_incident("flame", {"location": nav})
    _last_incident_state["flame"] = sensors["flame_detected"]

    if sensors["acoustic_sos_triggered"] and not _last_incident_state["sos"]:
        fs.log_incident("sos", {"location": nav})
    _last_incident_state["sos"] = sensors["acoustic_sos_triggered"]

    if sensors["magnetic_drop_alert"] and not _last_incident_state["magnetic"]:
        fs.log_incident("magnetic_drop", {"location": nav})
    _last_incident_state["magnetic"] = sensors["magnetic_drop_alert"]

    current_breach_ids = {b["temp_id"] for b in payload["vision_analytics"]["ppe_breaches"]}
    new_breach_ids = current_breach_ids - _last_incident_state["ppe_breach_ids"]
    for breach in payload["vision_analytics"]["ppe_breaches"]:
        if breach["temp_id"] in new_breach_ids:
            fs.log_incident("ppe_breach", {"location": nav, "breach": breach})
    _last_incident_state["ppe_breach_ids"] = current_breach_ids


# =============================================================================
# MAIN LOOP
# =============================================================================

def main() -> None:
    print(f"[telemetry] mode = {MODE}")
    fs = FirestoreClient()

    mock = MockGenerator() if MODE == "mock" else None

    try:
        while True:
            if MODE == "mock":
                payload = mock.next_payload()
            else:
                payload = build_real_payload()

            if VERBOSE:
                print(json.dumps(payload, indent=2))

            fs.push_live(payload)
            detect_and_log_incidents(payload, fs)

            time.sleep(PUBLISH_INTERVAL_SEC)
    except KeyboardInterrupt:
        print("\n[telemetry] shutting down")


if __name__ == "__main__":
    main()