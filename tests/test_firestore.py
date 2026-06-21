"""
Firestore connectivity smoke test — reads the canonical §6 doc /rover/live.

Run telemetry.py (mock or real) first so the doc exists, then:
    python tests/test_firestore.py
"""
import os
import sys

import firebase_admin
from firebase_admin import credentials, firestore

KEY_PATH = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", "config/serviceAccountKey.json")

try:
    print(f"Step 1: Loading credentials from {KEY_PATH} ...")
    cred = credentials.Certificate(KEY_PATH)

    print("Step 2: Initializing Firebase Admin SDK...")
    if not firebase_admin._apps:
        firebase_admin.initialize_app(cred)
    db = firestore.client()

    print("Step 3: Reading the canonical §6 document 'rover/live' ...")
    doc = db.collection("rover").document("live").get()

    if doc.exists:
        print("✅ SUCCESS: Connected and /rover/live exists.")
        print(f"Payload: {doc.to_dict()}")
    else:
        print("⚠️ Connected, but 'rover/live' does not exist yet — "
              "start raspberry_pi/telemetry.py first.")
except FileNotFoundError:
    print(f"❌ ERROR: key not found at {KEY_PATH}.", file=sys.stderr)
except Exception as e:
    print(f"❌ CRITICAL CONNECTION ERROR: {e}", file=sys.stderr)
