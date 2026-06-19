import firebase_admin
from firebase_admin import credentials, firestore

# 1. Initialize Firebase
try:
    cred = credentials.Certificate("serviceAccountKey.json")
    if not firebase_admin._apps:
        firebase_admin.initialize_app(cred)
    db = firestore.client()
except Exception as e:
    print(f"CRITICAL: Initialization failed. {e}")
    exit()

# 2. Define the Telemetry Payload
telemetry_data = {
    "timestamp": 1718913600,
    "rover_system": {
        "state": "patrol",
        "battery_pct": 85
    },
    "navigation": {
        "x_coord": 12.4,
        "y_coord": 8.1,
        "in_splash_zone": False
    },
    "environment_sensors": {
        "ambient_temp_c": 26.5,
        "humidity_pct": 45,
        "flame_detected": False,
        "magnetic_drop_alert": False,
        "acoustic_sos_triggered": False
    },
    "vision_analytics": {
        "total_unique_people": 14,
        "current_people_in_frame": 2
    }
}

# 3. Define the Violation Payload
violation_data = {
    "timestamp": 1718913600,
    "temp_id": "A4",
    "missing_gear": ["face_protection", "acid_resistant_gloves"],
    "coordinates": {
        "x": 12.4,
        "y": 8.1
    },
    "resolved": False
}

# 4. Execute Writes
try:
    # Use .set() for telemetry to enforce the specific 'active_rover' document ID
    db.collection("telemetry_latest").document("active_rover").set(telemetry_data)
    print("✅ Seeded: telemetry_latest/active_rover")

    # Use .add() for violations to let Firestore generate the [AUTO_ID]
    update_time, doc_ref = db.collection("violations_log").add(violation_data)
    print(f"✅ Seeded: violations_log/{doc_ref.id}")

except Exception as e:
    print(f"❌ Write operation failed: {e}")