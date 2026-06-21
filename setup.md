## ⚙️ Prerequisites & Setup

### 1. Firebase credentials
You need a Google Cloud service-account key for the Firestore project.
1. Get the `serviceAccountKey.json` from the project admin.
2. Place it at **`config/serviceAccountKey.json`** (this exact path; it is git-ignored).
   Alternatively, point `GOOGLE_APPLICATION_CREDENTIALS` at it.
3. **Never commit it.** If a key is ever exposed, revoke + rotate it in the Firebase console.

### 2. Python environment — pick the file for YOUR machine
There are four requirements files, one per role. **Do NOT use `requirements-dev.txt` on the
Pi** — it's a heavy dev/training freeze (torch + CUDA) that fills the SD card and doesn't apply
to an ARM Pi with no NVIDIA GPU.

| Machine / role | File | What it has |
|---|---|---|
| Laptop — dashboard backend (`server.py`, telemetry mock) | `requirements-server.txt` | fastapi, uvicorn, firebase-admin |
| Pi — telemetry/sensors/mission (`run_rover.sh`) | `requirements-pi.txt` | firebase-admin, pyserial |
| Pi — OAK-1 vision venv | `requirements-oak.txt` | depthai, opencv-headless |
| Laptop — model training only (`vision/train_ppe.py`) | `requirements-dev.txt` | torch, ultralytics, … |

Dashboard side (laptop):
```bash
python -m venv .venv
. .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements-server.txt
```

### 3. Frontend
```bash
cd frontend
npm install
```

---

## 🚀 Run

### Dashboard demo (no hardware) — three terminals from the repo root
```bash
# 1) telemetry (mock §6 -> Firestore /rover/live + /incidents)
python raspberry_pi/telemetry.py

# 2) API bridge (localhost:8000)
python server.py

# 3) React dashboard (localhost:3000)
cd frontend && npm start
```
Open http://localhost:3000 and click **Initialize Tracking**. The mock stream periodically
raises PPE breaches, thermal spikes, and worker-down (fall) events so every dashboard state
is visible.

### On the rover (real hardware)
On the Pi:
```bash
# stop the Waveshare autorun so it doesn't fight for the chassis UART
sudo systemctl stop ugv_rpi.service

# launch the whole on-rover stack (sensors + vision + supervisor + telemetry)
./run_rover.sh                  # --no-obstacle if the obstacle MCU isn't wired
```
Run the dashboard (server.py + React) on a laptop against the same Firebase project.

Useful env overrides (see `raspberry_pi/rover_paths.py`): `OAK_PY`, `ROVER_PY`,
`SENSOR_PORT`, `OBSTACLE_PORT`, `CHASSIS_PORT`, `TELEMETRY_MODE`, `ROVER_STATE_DIR`,
`GOOGLE_APPLICATION_CREDENTIALS`, `FLAME_TEMP_C`.

### Test the supervisor logic without a chassis
```bash
DRY_RUN=1 ./run_rover.sh
# or just the state machine, on a laptop:
ROVER_STATE_DIR=./_state python raspberry_pi/mission_control.py --dry-run
```
