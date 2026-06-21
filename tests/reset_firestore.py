#!/usr/bin/env python3
"""
reset_firestore.py — wipe stale demo data from Firestore before a run.

The dashboard's SYSTEM LOG reads the APPEND-ONLY /incidents collection, so events from
old mock runs (magnetic_drop / acoustic SOS / glove+suit PPE) linger forever and look
like "live mock data" even when nothing is running. This deletes every /incidents doc
and overwrites /rover/live with a neutral patrol payload, so the dashboard starts clean
and only shows the CURRENT run's events.

Run on whichever machine has the Firebase key (laptop or Pi):
    python tests/reset_firestore.py
"""
import os
import sys
import time

try:
    import firebase_admin
    from firebase_admin import credentials, firestore
except ImportError:
    sys.exit("firebase-admin not installed: pip install firebase-admin")

KEY = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", "config/serviceAccountKey.json")
if not firebase_admin._apps:
    try:
        firebase_admin.initialize_app(credentials.Certificate(KEY))
    except Exception as e:
        sys.exit(f"Cannot load Firebase key at {KEY}: {e}")
db = firestore.client()

# 1) delete every incident (append-only collection -> must be cleared explicitly)
deleted = 0
for doc in db.collection("incidents").stream():
    doc.reference.delete()
    deleted += 1
print(f"[reset] deleted {deleted} incident(s) from /incidents")

# 2) overwrite /rover/live with a neutral patrol payload (clears any frozen mock values)
db.collection("rover").document("live").set({
    "timestamp": int(time.time()),
    "rover_system": {"state": "patrol", "battery_pct": 100},
    "navigation": {"x_coord": 2.0, "y_coord": 3.0, "in_splash_zone": False},
    "vision_analytics": {
        "total_unique_people": 0, "current_people_in_frame": 0,
        "fallen_worker_sos": False, "fall_duration_s": 0.0,
        "fallen_location": None, "fod_hazard_detected": False, "ppe_breaches": [],
    },
    "environment_sensors": {
        "ambient_temp_c": 25.0, "humidity_pct": 45, "flame_detected": False,
        "magnetic_drop_alert": False, "acoustic_sos_triggered": False, "ambient_light": 0,
    },
})
print("[reset] /rover/live reset to neutral patrol — dashboard is clean.")
