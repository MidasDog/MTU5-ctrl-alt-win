import time
import random
import firebase_admin
from firebase_admin import credentials, firestore

# 1. Initialize Firestore Admin SDK directly to bypass missing API server
try:
    cred = credentials.Certificate("config/serviceAccountKey.json")
    if not firebase_admin._apps:
        firebase_admin.initialize_app(cred)
    db = firestore.client()
    print("✅ Successfully connected to Firestore.")
except Exception as e:
    print(f"CRITICAL HALT: Firestore initialization failed. {e}")
    exit()

print("🚀 Starting Mock Rover Direct-Injection Engine. Transmitting at 2Hz...")

while True:
    temp = round(random.uniform(22.0, 26.0), 1)
    
    if random.random() < 0.10:
        temp = round(random.uniform(46.0, 55.0), 1)
        print("🔥 HAZARD SIMULATED: Temp Spike!")

    # 2. Strict Schema Alignment (Added vision_analytics)
    mock_payload = {
        "timestamp": int(time.time()),
        "rover_system": {
            "state": "patrol", 
            "battery_pct": random.randint(80, 100)
        },
        "navigation": {
            "x_coord": round(random.uniform(0.0, 100.0), 1),
            "y_coord": round(random.uniform(0.0, 100.0), 1),
            "in_splash_zone": random.choice([True, False, False])
        },
        "environment_sensors": {
            "ambient_temp_c": temp,
            "humidity_pct": random.randint(40, 60),
            "flame_detected": False,
            "magnetic_drop_alert": False,
            "acoustic_sos_triggered": False
        },
        "vision_analytics": {
            "total_unique_people": random.randint(10, 50),
            "current_people_in_frame": random.randint(0, 5)
        }
    }

    # 3. Direct write to Firestore
    try:
        # Using set() overwrites the document cleanly at 2Hz
        db.collection("telemetry_latest").document("active_rover").set(mock_payload)
        print(f"Transmitted to DB -> Temp: {temp}°C | People: {mock_payload['vision_analytics']['current_people_in_frame']}")
    except Exception as e:
        print(f"Database write failed: {e}")
        
    time.sleep(0.5)