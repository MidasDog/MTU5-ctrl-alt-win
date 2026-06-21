# 🛡️ MTU Facility Guardian — Autonomous Safety Rover

An autonomous rover for a hazardous electroplating shop floor (MTU Aero, Zone 2). It
patrols, enforces PPE compliance, counts people (privacy-compliant, on-camera), watches
for thermal/field hazards, and — the headline pivot — **drives to a fallen worker** and
holds as a locator beacon while responders are dispatched. A live dashboard visualizes the
whole sensor-fusion stream.

## One schema, one writer, one dashboard
The system follows the master contract in [`MTU_Sentinel_Master_Context.md`](MTU_Sentinel_Master_Context.md)
§6 (the canonical JSON) and §10 (the data flow). Everything converges on a single Firestore
document `/rover/live`, written by a single process, read by a single dashboard.

```
 ON THE ROVER (Raspberry Pi)                                 OFF THE ROVER (laptop/cloud)
 ─────────────────────────────                              ──────────────────────────────
 OAK-1   run_oak_vision.py ─► /dev/shm/vision_state.json ┐    server.py ──► React (App.js)
 Nano    sensor_reader.py  ─► /dev/shm/sensor_state.json  │      ▲  GET /api/telemetry
 ESP32   sensor_reader.py  ─► /dev/shm/obstacle_state.json│      │
 chassis mission_control.py─► /dev/shm/rover_state.json   ├─► telemetry.py ─► Firestore
         (sole owner of the chassis serial port)          │   (sole Firebase   /rover/live
 run_oak --gaze ──────────► /dev/shm/gaze_cmd.json ───────┘    writer)          /incidents
```

Each producer writes a small self-describing JSON file to the Pi's RAM disk; `telemetry.py`
merges them into the §6 payload and is the **only** Firebase writer. `mission_control.py` is
the **only** process that touches the chassis serial port — it arbitrates
`PATROL → APPROACH (fallen worker) → HOLD` and forwards the camera-gaze servo commands.

## 📂 Repository structure
```text
ctrl-alt-win/
├── config/serviceAccountKey.json     # Firebase Admin key (GIT-IGNORED — never commit)
├── frontend/                         # React dashboard (App.js)
├── server.py                         # FastAPI bridge: Firestore /rover/live -> React JSON
├── raspberry_pi/                     # everything that runs ON the rover
│   ├── rover_paths.py                #   shared paths + defensive JSON read/write
│   ├── chassis.py                    #   Waveshare base wrapper (drive/brake/servo)
│   ├── mission_control.py            #   supervisor + PATROL/APPROACH/HOLD state machine
│   ├── sensor_reader.py              #   Arduino USB serial -> sensor/obstacle state files
│   └── telemetry.py                  #   assembles §6 payload -> Firestore (mock | real)
├── vision/                           # OAK-1 + webcam vision brain (vision_core, gaze, …)
├── arduiino/                         # Nano 33 BLE Sense firmware (env sensors + LED/buzzer)
├── arduiino_esp32/                   # ESP32 obstacle detector firmware
├── run_rover.sh                      # one-command launcher for the on-rover stack
├── tests/test_firestore.py          # Firestore connectivity smoke test (reads /rover/live)
└── requirements.txt
```

## 🚀 Running it

### A) Dashboard demo (no hardware — for the dashboard/pitch)
Three terminals from the repo root. The mock telemetry produces the full §6 stream,
including occasional PPE breaches, thermal spikes, and **fall events**, so the dashboard
exercises every state.

```bash
# Terminal 1 — telemetry (mock §6 -> Firestore /rover/live + /incidents)
python raspberry_pi/telemetry.py

# Terminal 2 — API bridge on localhost:8000
python server.py

# Terminal 3 — React dashboard on localhost:3000
cd frontend && npm install && npm start
```
Open http://localhost:3000 and click **Initialize Tracking**.

### B) On the rover (real hardware)
On the Pi, drop the key at `config/serviceAccountKey.json`, stop the Waveshare autorun so it
doesn't fight for the chassis UART, then launch the whole stack:
```bash
sudo systemctl stop ugv_rpi.service
./run_rover.sh                 # add --no-obstacle if that MCU isn't wired
```
The dashboard (A, Terminals 2–3) runs on a laptop and reads the same Firestore project.
Develop the supervisor logic on a laptop with no chassis: `DRY_RUN=1 ./run_rover.sh`.

## 🔐 Security
The Firebase service-account key must **never** be committed. It belongs only at
`config/serviceAccountKey.json` (git-ignored), or via the `GOOGLE_APPLICATION_CREDENTIALS`
env var. A key was previously committed and has been removed from the tree — it must also be
**revoked and rotated** in the Firebase console (removing the file does not revoke the key).
