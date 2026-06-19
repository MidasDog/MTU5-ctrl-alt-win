import requests
import time
import random

# Pointing to your local server (Person 1 will replace this with your Ngrok URL later)
API_URL = "http://localhost:8000/api/telemetry"

print("🚀 Starting Mock Rover Data Engine. Transmitting at 2Hz...")

while True:
    # 1. Generate normal fluctuating data
    temp = round(random.uniform(22.0, 26.0), 1)
    
    # 2. Inject an artificial hazard (10% chance the temperature spikes over 45C)
    if random.random() < 0.10:
        temp = round(random.uniform(46.0, 55.0), 1)
        print("🔥 HAZARD SIMULATED: Temp Spike!")

    # 3. Construct the payload following the strict Master Schema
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
        }
    }

    # 4. Transmit to your FastAPI server
    try:
        requests.post(API_URL, json=mock_payload)
        print(f"Transmitted -> Temp: {temp}°C | X: {mock_payload['navigation']['x_coord']}")
    except Exception as e:
        print(f"Connection failed: Is server.py running? Error: {e}")
        
    time.sleep(0.5) # 2Hz refresh rate