# 🎬 DEMO RUN-SHEET — MTU Facility Guardian

Keep this open on demo day. It is the single source of truth for **what to run, in what order,
and what to do if something breaks.**

---

## The 3 modes (this is the whole "live or mock?" decision)

Everything is the same code — the only thing that changes is whether the **chassis** is physical,
simulated, or whether the **camera** is real or scripted. The OAK camera, sensors, LED/buzzer,
telemetry and dashboard are identical across modes.

| Mode | Command (on the Pi) | Camera AI | Sensors + LED/buzzer | Driving / map | When to use |
|---|---|---|---|---|---|
| **HYBRID** | `DRY_RUN=1 ./run_rover.sh --no-obstacle` | ✅ LIVE | ✅ LIVE | simulated (responds to real falls) | **No rover** — develop & rehearse the real AI now |
| **FULL LIVE** | `./run_rover.sh --no-obstacle` | ✅ LIVE | ✅ LIVE | ✅ physical | **The demo** — rover connected |
| **SCRIPTED** | `SIM_VISION=1 ./run_rover.sh --no-obstacle` | scripted | ✅ LIVE | physical or sim | Fallback if the OAK won't detect on stage |
| **PURE MOCK** | (laptop) `python raspberry_pi/telemetry.py` | fake | none | fake | Last resort — only the dashboard, if the Pi dies |

`run_rover.sh` prints the active mode in a banner at startup, so you always know which one you're in.

---

## What is LIVE vs ESTIMATED (say this to the judges — it's honest and strong)

- **LIVE & real:** person / PPE / fall detection on the OAK camera, the annotated camera feed,
  temperature & humidity, the LED traffic-light + buzzer, and (with the rover) the physical
  drive-to-the-fallen-worker.
- **Estimated:** the position on the map is **dead-reckoning** of the drive commands — there are no
  wheel encoders or SLAM hardware, so it's an honest estimate, not a mock.
- **Not shown:** radar (there is no radar sensor).

> The map dot moving is the rover's **estimated** position. To prove the wheels physically turn,
> watch them or run `python3 raspberry_pi/drive_test.py`.

---

## Startup order

### On the PI (one SSH terminal)
```bash
cd ~/ctrl-alt-win
git pull --ff-only origin vision
sudo systemctl stop ugv_rpi.service        # frees the chassis port (do once per boot)

# pick ONE:
DRY_RUN=1 ./run_rover.sh --no-obstacle     # HYBRID (no rover) ← use this now
# ./run_rover.sh --no-obstacle             # FULL LIVE (rover connected)
```
Find the Pi's IP for the camera URL: `hostname -I`

### On the LAPTOP (two terminals)
```bash
python tests/reset_firestore.py            # ← run ONCE first: wipes stale/mock events
python server.py                           # terminal A — reads Firebase, serves :8000
cd frontend && npm start                   # terminal B — dashboard on :3000
```

### In the BROWSER (`localhost:3000`)
1. Click **Initialize Tracking**.
2. On the **Rover Camera** card, paste `http://<pi-ip>:8090/stream`.

⚠️ **Single-writer rule:** never run the laptop's `python raspberry_pi/telemetry.py` (mock) at the
same time as the Pi stack — they fight over Firebase and the dashboard flickers between real/fake.

---

## The demo script (the four beats)

| You do… | Live result on dashboard + hardware |
|---|---|
| 1. Start it | Rover patrols (map dot moves), 🟢 green LED, camera feed live, temp/humidity update |
| 2. Step in front of camera **without a helmet/vest** | PPE breach in the table + 🔴 red LED |
| 3. **Warm the Nano** (hairdryer) past 45 °C | 🔴 THERMAL banner + red LED + buzzer |
| 4. **Lie down** in front of the camera | **WORKER DOWN** banner + rover drives to you (real, or estimated in HYBRID) + 🔴 blinking LED + buzzer beacon + camera overlay "TRACKING FALLEN WORKER" |

---

## If X breaks, do Y (fallback ladder)

| Problem | Fix |
|---|---|
| Camera won't detect the fall on stage | Switch to **SCRIPTED**: `SIM_VISION=1 ./run_rover.sh --no-obstacle` |
| No rover / wheels won't drive | Use **HYBRID** (`DRY_RUN=1`) — driving is simulated, everything else real |
| Dashboard shows old magnetic/acoustic events | `python tests/reset_firestore.py`, then refresh |
| Sensors stuck at 25.0 °C / 45 % | Give the Nano ~5 s after start; check `./check_rover.sh` |
| "Is anything even working?" | `./check_rover.sh` — plain-English up/down report |
| Pi totally dead | **PURE MOCK** on the laptop: `python raspberry_pi/telemetry.py` + `server.py` + `npm start` |

---

## Pre-flight checklist (5 minutes before)
- [ ] Pi + laptop on the **same Wi-Fi/hotspot**
- [ ] `./check_rover.sh` → OAK venv ✅, Firebase key ✅, Nano ✅
- [ ] Nano flashed with the latest firmware (LED/buzzer react to vision)
- [ ] `python tests/reset_firestore.py` → dashboard starts clean
- [ ] Camera URL pasted; **Initialize Tracking** clicked
- [ ] Only **one** telemetry writer running
