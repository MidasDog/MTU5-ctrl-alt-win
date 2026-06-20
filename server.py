from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import firebase_admin
from firebase_admin import credentials, firestore
import uvicorn
import logging

# Suppress excessive logging
logging.getLogger("uvicorn.access").setLevel(logging.WARNING)

if not firebase_admin._apps:
    try:
        cred = credentials.Certificate("config/serviceAccountKey.json")
        firebase_admin.initialize_app(cred)
    except Exception as e:
        print(f"CRITICAL: Cannot load Firebase credentials. {e}")
        exit()
db = firestore.client()

app = FastAPI(title="MTU Rover API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/api/telemetry")
async def get_telemetry():
    """Extracts state from Firestore and formats it for React."""
    rover_doc = db.collection("telemetry_latest").document("active_rover").get()
    rover_data = rover_doc.to_dict() if rover_doc.exists else {}
    
    active_ref = db.collection("violations_active").stream()
    workers = []
    for doc in active_ref:
        v = doc.to_dict()
        workers.append({
            "id": v.get("tracking_meta", {}).get("camera_temp_id", "UNK"),
            "x": v.get("spatial_fusion", {}).get("current_coordinates", {}).get("x", 0),
            "y": v.get("spatial_fusion", {}).get("current_coordinates", {}).get("y", 0),
            "compliant": v.get("compliance", {}).get("severity_level") != "CRITICAL",
            "missing": v.get("compliance", {}).get("missing_gear", []),
            "duration": v.get("temporal", {}).get("duration_seconds", 0)
        })

    # Fetch history for the event log
    history_ref = db.collection("violations_history").order_by("end_time", direction=firestore.Query.DESCENDING).limit(5).stream()
    event_log = []
    for h in history_ref:
        h_data = h.to_dict()
        event_log.append({
            "type": "RESOLVED",
            "msg": f"{h_data.get('worker_id')} compliance restored after {h_data.get('total_duration_seconds')}s."
        })

    return {
        "rover": {
            "x": rover_data.get("navigation", {}).get("current_position", {}).get("x", 50),
            "y": rover_data.get("navigation", {}).get("current_position", {}).get("y", 50),
            "battery": rover_data.get("rover_system", {}).get("battery_pct", 100),
            "status": rover_data.get("rover_system", {}).get("state", "Patrolling")
        },
        "environment": {
            "temp": rover_data.get("environment_sensors", {}).get("ambient_temp_c", 25.0),
            "humidity": rover_data.get("environment_sensors", {}).get("humidity_pct", 50),
            "flame": rover_data.get("environment_sensors", {}).get("flame_detected", False),
            "magnetic_anomaly": rover_data.get("environment_sensors", {}).get("magnetic_drop_alert", False),
            "sos_triggered": rover_data.get("environment_sensors", {}).get("acoustic_sos_triggered", False)
        },
        "workers": workers,
        "eventLog": event_log
    }

if __name__ == "__main__":
    uvicorn.run("server:app", host="0.0.0.0", port=8000, reload=True)