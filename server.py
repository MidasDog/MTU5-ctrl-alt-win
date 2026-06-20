from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
import uvicorn
import json

app = FastAPI(title="MTU Safety Rover Central API")

# CRITICAL: Broad CORS configuration to prevent frontend blocking during local development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# IN-MEMORY STATE: The 48-hour "Database"
# This strictly enforces the Master JSON schema we agreed upon.
current_rover_state = {
    "timestamp": 0,
    "rover_system": {
        "state": "idle", 
        "battery_pct": 100
    },
    "navigation": {
        "x_coord": 0.0, 
        "y_coord": 0.0, 
        "in_splash_zone": False
    },
    "vision_analytics": {
        "total_unique_people": 0, 
        "current_people_in_frame": 0, 
        "ppe_breaches": []
    },
    "environment_sensors": {
        "ambient_temp_c": 22.0, 
        "humidity_pct": 40, 
        "flame_detected": False, 
        "magnetic_drop_alert": False, 
        "acoustic_sos_triggered": False
    }
}

active_dashboard_clients = []

@app.get("/")
def health_check():
    """Basic health check to verify the server is running."""
    return {"status": "MTU Rover API is online", "latest_state": current_rover_state}

@app.post("/api/telemetry")
async def update_telemetry(payload: dict):
    """
    ENDPOINT FOR PERSON 1: The Navigator's Python script will POST the merged data here.
    """
    global current_rover_state
    
    # Update the in-memory state with the new data from the rover
    current_rover_state.update(payload)
    
    # Immediately broadcast this new state to all connected UI dashboards
    disconnected_clients = []
    for client in active_dashboard_clients:
        try:
            await client.send_text(json.dumps(current_rover_state))
        except WebSocketDisconnect:
            disconnected_clients.append(client)
            
    # Clean up dead connections
    for client in disconnected_clients:
        active_dashboard_clients.remove(client)
        
    return {"status": "telemetry_updated_and_broadcasted"}

@app.websocket("/ws/dashboard")
async def dashboard_websocket(websocket: WebSocket):
    """
    ENDPOINT FOR PERSON 4 (You): Your frontend UI connects here to receive live updates.
    """
    await websocket.accept()
    active_dashboard_clients.append(websocket)
    try:
        # Push the current state the second the UI connects
        await websocket.send_text(json.dumps(current_rover_state))
        
        # Keep connection open indefinitely
        while True:
            await websocket.receive_text() 
            
    except WebSocketDisconnect:
        active_dashboard_clients.remove(websocket)

if __name__ == "__main__":
    # Host on 0.0.0.0 so it is accessible to other devices on the local network (or Ngrok)
    print("Initializing MTU Rover Server...")
    uvicorn.run(app, host="0.0.0.0", port=8000)