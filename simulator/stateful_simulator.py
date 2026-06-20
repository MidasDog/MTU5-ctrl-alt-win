import time
import random
import uuid
import firebase_admin
from firebase_admin import credentials, firestore

# 1. Initialize Firebase
try:
    # Ensure this path matches your secure config structure
    cred = credentials.Certificate("config/serviceAccountKey.json")
    if not firebase_admin._apps:
        firebase_admin.initialize_app(cred)
    db = firestore.client()
    print("✅ Firebase Initialized.")
except Exception as e:
    print(f"CRITICAL: Initialization failed. {e}")
    exit()

# 2. Stateful Tracking Variables
active_violation_session = None
session_start_time = 0
current_worker_id = None

print("🚀 Starting Stateful Mock Rover Engine...")

while True:
    current_time = int(time.time())
    
    # Simulate Rover Movement & Telemetry
    mock_x = round(random.uniform(10.0, 30.0), 1)
    mock_y = round(random.uniform(5.0, 20.0), 1)
    temp = round(random.uniform(22.0, 26.0), 1)
    
    if random.random() < 0.05:
        temp = round(random.uniform(46.0, 55.0), 1)
        print("🔥 HAZARD SIMULATED: Temp Spike!")

    # --- EXECUTE TELEMETRY WRITE (Schema 2.0) ---
    telemetry_data = {
        "timestamp": current_time,
        "rover_system": {"state": "patrol", "battery_pct": random.randint(80, 100)},
        "navigation": {
            "current_position": {"x": mock_x, "y": mock_y},
            "target_waypoint": {"x": 25.0, "y": 15.0},
            "lidar_status": "healthy"
        },
        "environment_sensors": {
            "ambient_temp_c": temp,
            "humidity_pct": 45,
            "flame_detected": temp > 45.0,
            "magnetic_drop_alert": False,
            "acoustic_sos_triggered": False
        },
        "vision_analytics": {
            "total_unique_people_detected_shift": 14,
            "current_people_count": random.randint(1, 3),
            "active_breaches_count": 1 if active_violation_session else 0
        }
    }
    
    try:
        db.collection("telemetry_latest").document("active_rover").set(telemetry_data)
    except Exception as e:
        print(f"❌ Telemetry write failed: {e}")

    # --- EXECUTE STATEFUL VIOLATION LOGIC ---
    
    if active_violation_session is None:
        # 10% chance to trigger a NEW violation
        if random.random() < 0.10:
            active_violation_session = f"worker_session_{uuid.uuid4().hex[:6]}"
            current_worker_id = f"Worker_{random.randint(1, 14)}"
            session_start_time = current_time
            print(f"🚨 NEW VIOLATION: {current_worker_id} entered Line of Fire.")
            
    else:
        # A violation is currently happening. Calculate duration.
        duration = current_time - session_start_time
        
        # 5% chance to RESOLVE the violation (worker puts on gear or leaves zone)
        if random.random() < 0.05 and duration > 3:
            print(f"✅ RESOLVED: {current_worker_id} compliance restored. Archiving to history.")
            
            # 1. Write the final state to History Collection
            history_data = {
                "session_id": active_violation_session,
                "worker_id": current_worker_id,
                "start_time": session_start_time,
                "end_time": current_time,
                "total_duration_seconds": duration,
                "zone": "Nickel_Bath_Zone_2",
                "missing_gear": ["face_protection"],
                "resolution_trigger": "compliance_restored"
            }
            db.collection("violations_history").add(history_data)
            
            # 2. Delete the active document so it drops off the Streamlit dashboard
            db.collection("violations_active").document(active_violation_session).delete()
            
            # 3. Reset state
            active_violation_session = None
            current_worker_id = None
            
        else:
            # Violation continues. UPDATE the existing active document.
            active_data = {
                "session_id": active_violation_session,
                "tracking_meta": {
                    "camera_temp_id": current_worker_id,
                    "confidence_score": 0.92
                },
                "temporal": {
                    "start_time": session_start_time,
                    "last_seen_time": current_time,
                    "duration_seconds": duration
                },
                "spatial_fusion": {
                    "initial_coordinates": {"x": mock_x - 1, "y": mock_y - 1},
                    "current_coordinates": {"x": mock_x, "y": mock_y}, 
                    "assigned_zone": "Nickel_Bath_Zone_2",
                    "distance_to_nearest_hazard_meters": round(random.uniform(0.2, 1.5), 1)
                },
                "compliance": {
                    "missing_gear": ["face_protection"],
                    "severity_level": "CRITICAL" if duration > 10 else "WARNING"
                }
            }
            
            # Use .set() with the specific session ID to overwrite, not duplicate
            db.collection("violations_active").document(active_violation_session).set(active_data)

    # 2Hz Refresh Rate
    time.sleep(0.5)