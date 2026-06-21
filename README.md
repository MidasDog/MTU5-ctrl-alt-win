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
 run_oak --stream-port 8090 ═══ MJPEG annotated camera feed ═══►  React <img> (direct LAN)
```

**Two links, on purpose:** *telemetry* (the §6 numbers) always flows through **Firebase**, so
the remote teammate sees it too. The *live camera feed* is a direct Pi→browser MJPEG stream over
the demo LAN — video has no place in a document DB. **The real demo uses both hardware AND
Firebase**: the rover runs the full stack and pushes to Firebase; the dashboard reads Firebase
(plus the camera feed). The "no-hardware" mock below is only a fallback for building the dashboard
when the rover isn't powered — it still goes through Firebase, exactly like the real thing.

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
├── requirements-pi.txt             # Pi venv (telemetry/sensors/mission): firebase + pyserial
├── requirements-oak.txt            # Pi OAK venv: depthai + opencv-headless
├── requirements-server.txt         # laptop dashboard backend: fastapi + uvicorn + firebase
└── requirements-dev.txt            # laptop TRAINING only (torch+CUDA) — never on the Pi
```

## 🚀 Running it

### A) The real demo — rover hardware + Firebase + dashboard
This is what you present: the rover runs its full stack and pushes live data to Firebase; the
dashboard (on a laptop) reads that same Firebase project and embeds the rover's live camera.

**On the Pi** — first-time setup uses **two small venvs** (NOT the big `requirements.txt`,
which is a dev-laptop freeze full of torch/CUDA/streamlit that fills the SD card and doesn't
apply to an ARM Pi):
```bash
python3 -m venv rpi_venv && rpi_venv/bin/pip install -r requirements-pi.txt   # telemetry/sensors/mission
python3 -m venv oak      && oak/bin/pip install -r requirements-oak.txt        # OAK-1 vision
export ROVER_PY=rpi_venv/bin/python3       # run_rover.sh uses this for the non-vision scripts
```
Then each run — drop the key at `config/serviceAccountKey.json`, stop the Waveshare autorun so it
doesn't fight `mission_control` for the chassis UART, and launch everything:
```bash
sudo systemctl stop ugv_rpi.service
./run_rover.sh                 # add --no-obstacle if that MCU isn't wired
```
That starts vision (OAK), the sensors, the supervisor, **telemetry in REAL mode → Firebase**, and
the camera MJPEG stream on port 8090.

**On a laptop** (same Firebase project; on the demo hotspot so it can also reach the Pi's camera):
```bash
pip install -r requirements-server.txt # fastapi + uvicorn + firebase-admin (backend only)
python server.py                       # API bridge on :8000  (reads Firebase /rover/live)
cd frontend && npm install && npm start # dashboard on :3000
```
Open http://localhost:3000, click **Initialize Tracking**, and paste the rover's camera URL
`http://<rover-pi-ip>:8090/stream` into the field on the **Rover Camera** card (or set
`REACT_APP_CAMERA_URL` before `npm start`).

### B) Dashboard-only fallback (no rover powered)
Same Firebase path, just a fake data source — for building the dashboard when the rover is off.
Replace Terminal-A's Pi with mock telemetry on the laptop:
```bash
python raspberry_pi/telemetry.py       # MOCK §6 -> the SAME Firebase /rover/live + /incidents
python server.py
cd frontend && npm start
```
The mock periodically raises PPE breaches, thermal spikes, and **fall events** so every dashboard
state is visible. To also test the camera card here, run the laptop webcam backend as the feed:
`python vision/run_webcam_vision.py --stream-port 8090` (camera URL stays `http://localhost:8090/stream`).
Test the supervisor logic with no chassis: `DRY_RUN=1 ./run_rover.sh`.

## ⚠️ Demo gotchas (read before the live run)
- **One telemetry writer at a time.** Only ONE process may write `/rover/live`: either the Pi's
  `run_rover.sh` (REAL) **or** the laptop's `telemetry.py` (MOCK) — *never both*. Running both makes
  them fight over the doc every second and the dashboard flickers between real and fake data.
- **The dashboard dot is a dead-reckoned estimate, not proof the wheels turned.** `mission_control`
  integrates the *commanded* velocity (no encoders/SLAM), so the map dot moves whenever we *command*
  drive — even if the motors don't. To confirm real motion, watch the wheels or run
  `python3 raspberry_pi/drive_test.py` (streams known commands straight to the chassis).
- **`/incidents` is append-only.** Old mock runs leave events (magnetic/acoustic/PPE) that linger in
  the SYSTEM LOG forever. `server.py` now hides incidents older than `INCIDENT_WINDOW_S` (15 min);
  to wipe them outright before a demo, run `python tests/reset_firestore.py`.
- **Camera-free fallback:** `SIM_VISION=1 ./run_rover.sh --no-obstacle` drives the real rover +
  real LED/buzzer + real dashboard from a scripted vision story — use it to rehearse or if the OAK
  won't detect on stage.
- **Health check anytime:** `./check_rover.sh` reports what's up/down in plain English.

## 🔐 Security
The Firebase service-account key must **never** be committed. It belongs only at
`config/serviceAccountKey.json` (git-ignored), or via the `GOOGLE_APPLICATION_CREDENTIALS`
env var. A key was previously committed and has been removed from the tree — it must also be
**revoked and rotated** in the Firebase console (removing the file does not revoke the key).
