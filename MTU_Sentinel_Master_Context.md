# MTU SENTINEL — MASTER CONTEXT DOCUMENT
**Hackathon:** 2026 MTU Aero Engines @ TUM · **Build:** Autonomous safety rover for an electroplating facility · **Team:** 4 (3 on-site, 1 remote)

> **How to use this file:** This is the single source of truth for the whole team. Paste it into any AI assistant to align it instantly, or keep it open as the team's shared reference. It reflects the *resolved* technical decisions (see §12) — where older notes disagree, this file wins.

---

## 1. Project Overview & Business Value
- **Sponsor:** MTU Aero Engines.
- **Environment:** Wet-chemistry / electroplating shop floor (copper-nickel-zinc baths).
- **Hazard profile:** Corrosive chemicals, high-voltage electrical currents, fire risk from heating elements, toxic vapors, high noise, strict PPE mandates.
- **Objective:** An autonomous 4-wheeled rover that enforces PPE compliance, performs privacy-compliant person counting, navigates autonomously, and acts as a facility guardian — framed for MTU as protecting both *workers* and *multi-million-euro infrastructure*.

---

## 2. Hardware Topology (confirmed kit)
| Layer | Component | Role |
|---|---|---|
| **Compute (host)** | Raspberry Pi 4 Model B | ROS2 / SLAM / navigation / data routing. **Cannot run AI inference** — keep CPU < 60% for driving. |
| **Vision (AI)** | OAK-1 (Intel Myriad X VPU) | Runs **100% of neural inference on-camera**, so the Pi stays free. Single RGB sensor, **no depth**. |
| **Vision (FOD)** | OV9726 USB 2.0 webcam (70°) | Lightweight OpenCV color filtering only, capped ~2 FPS. |
| **Sensors MCU** | ESP32-S3-N16R8 | Reads environmental sensors (high RAM for buffering). |
| **Actuators MCU** | ESP32-WROOM-32D | Drives LED traffic light + buzzers (non-blocking loop). |
| **Navigation** | LiDAR (+ optional depth cam) | **Required for SLAM** — confirm one is physically present; the OAK-1 alone has no range sensing. |
| **Environmental** | KY-026 flame, KY-015/DHT11 temp+humidity, KY-037 mic, KY-024/KY-035 hall/magnetic | Wired to the ESP32-S3. |
| **Actuators** | LED traffic-light module, KY-012 buzzer | Wired to the ESP32-WROOM. |
| **Networking** | Dedicated mobile hotspot / travel router | Avoids TUM Wi-Fi firewall + client isolation. |

---

## 3. The Vision Stack Decision (read before writing any AI code)
This was worked out carefully — follow it.

- **Primary model: fine-tuned YOLOv8n on DepthAI v2.** This is the mature, fully-documented, proven path onto the Myriad X. It is the default and the demo backbone.
- **Optional spike: YOLO26n on DepthAI v3.** Now technically supported (the Luxonis tools CLI lists `yolo26`; DepthAI v3's parser decodes it), but it's weeks old and forces the *entire* vision pipeline onto the newer v3 stack. Test it in a timeboxed spike only; never bet the demo on it.
- **YOLOE is NOT deployed to the OAK.** Its open-vocabulary "sees anything" ability doesn't survive conversion (it must be re-parameterized into a plain detector) and is the wrong tool for compliance anyway. **Use it only on the laptop to auto-label the dataset.**
- **Dataset strategy:** never "train from scratch." Fine-tune a pretrained nano model. Bootstrap labels by running text-prompted YOLOE over recorded footage of teammates in gear (auto-labeling), padded with a public PPE dataset, then cleaned in Roboflow.
- **Counting:** DepthAI on-device `ObjectTracker` with `UNIQUE_ID` → count unique track IDs (privacy-compliant, zero host CPU).
- **Golden rule:** pick **one** DepthAI stack and never mix v2 and v3 code (different node names, queue methods, camera nodes).

### 3a. Vision build sequencing — brain first, eyes last (decided)
The vision system is two separable layers: the **brain** (unique counting, fallen-worker heuristic, PPE association, the `vision_analytics` JSON of §6 — pure Python) and the **eyes** (where frames + detections come from: laptop webcam via ultralytics *now*, or OAK-1 compiled blob *later*). A `person` box `[x1,y1,x2,y2]` + track ID is the **same data structure** from either source, so the brain is identical regardless of hardware.
- **Build the brain on the laptop webcam first; the OAK-1 is a one-file backend swap at the end.** This makes P2's progress independent of the (fragile) blob-conversion step and is no-regret under *both* the v8/v2 and v26/v3 model choices.
- Code layout: `vision/vision_core.py` (substrate-agnostic brain — never changes when eyes change) + `vision/overlay.py` (shared demo rendering), both consumed by `vision/run_webcam_vision.py` (today) and later `vision/run_oak_vision.py`.
- The webcam backend uses ultralytics `model.track(persist=True)` (ByteTrack) for unique IDs — the laptop mirror of the OAK's on-device `ObjectTracker`.
- **Spike status (v26/v3):** YOLO26n runs fine on the laptop via ultralytics, but the **local** Luxonis tools CLI conversion failed to build on this machine (cmake/numpy wheel issues on Py3.13). If the v26 path is pursued for the OAK, convert via **HubAI online** (tools.luxonis.com), not locally. None of this blocks brain development.

---

## 4. Team Roles & Strict Boundaries (the assignment division)

### 🧑‍💻 Person 1 — The Navigator (on-site lead)
- **Domain:** ROS2, SLAM mapping, motor control, central data routing, power management.
- **Tasks:** Build chassis; flash Pi 4; run LiDAR SLAM; set autonomous waypoints; define the hazardous "splash zone" geofence; write the central router that ingests Person 2 + Person 3 data, merges with SLAM coords, and pushes the master JSON to Firebase.
- **Owns JSON blocks:** `rover_system`, `navigation`. Merges everything; sole Firebase writer.
- **Boundary:** Does **not** train AI models or build the dashboard UI.

### 👁️ Person 2 — The Visionary (on-site AI)
- **Domain:** OAK-1 edge AI, object tracking, FOD webcam.
- **Tasks:** Deploy the PPE detector on the OAK-1; privacy-compliant unique counting via on-device tracker; PPE-to-person association; fallen-worker detection (bbox `width > height`); FOD color-filter on the webcam; output the `vision_analytics` block to Person 1.
- **Owns JSON block:** `vision_analytics`.
- **Boundary:** Does **not** touch the Pi OS/networking or wire physical sensors/actuators.

### ⚡ Person 3 — The Hardware Hacker (on-site electronics)
- **Domain:** Dual-ESP32 system, analog/digital sensors, physical feedback.
- **Tasks:** S3-N16R8 reads flame/temp/humidity/magnetic and prints a clean serial string; WROOM-32D drives the LED traffic light + buzzer on serial commands ('G'/'R'); non-blocking loops; emit safe dummy values if a wire snaps (never null).
- **Owns JSON block:** `environment_sensors`.
- **Boundary:** Does **not** write Python or touch the web backend.

### 🌐 Person 4 — The Architect (remote)
- **Domain:** Firebase, React/Vue dashboard, cloud, pitch deck.
- **Tasks:** Stand up Firebase + a mock-data generator (build UI immediately, no waiting); build the Safety Scoreboard, Facility-Guardian graphs, hazard-zone map; swap mock → live at ~Hour 24; write and rehearse the MTU pitch.
- **Boundary:** Does **not** write hardware code. Builds strictly to the §6 schema.

---

## 5. Feature Blueprint (all ideas, tiered by priority)

**Tier 1 — Must-haves (the sponsor's core requirements):**
- Autonomous driving, mapping, obstacle response (LiDAR + SLAM).
- Privacy-compliant person counting & deduplication.
- PPE verification (suit/face protection/gloves/boots) when a person enters the chemical-tank geofence.
- Proximity alerts near the copper-nickel-zinc baths.
- A live dashboard visualizing the sensor fusion.

**Tier 2 — "Wow" integrations (fast once Tier 1 works — mostly `analogRead()`):**
- Off-peak Fire Sentinel: KY-026 flame + temp monitoring during night shifts.
- Behavioral Nudge: LED traffic light (green = compliant, red = breach) — reward, don't punish.
- Electromagnetic Integrity Sweep: KY-035/024 hall sensor → non-contact current/field anomaly detection near plating baths. *(Pitch honestly as field/current anomaly sensing, not literal "voltage drops.")*
- Micro-climate tracking: temp + humidity for heat-exhaustion risk inside heavy gear.

**Tier 3 — Stretch / mocked (only if time remains):**
- Acoustic SOS: KY-037 mic amplitude threshold for crashes/shouts.
- Injury/pose detection beyond the bbox hack (YOLOv8n-pose).
- FOD vs. asset recovery: webcam neon-color proxy for debris / dropped titanium parts.

---

## 6. The Master JSON Data Contract (the law)
Agree this at Hour 0. Person 4 builds against it; Person 1 guarantees the final payload matches it.

```json
{
  "timestamp": 1718913600,
  "rover_system":  { "state": "patrol", "battery_pct": 85 },
  "navigation":    { "x_coord": 12.4, "y_coord": 8.1, "in_splash_zone": false },
  "vision_analytics": {
    "total_unique_people": 2,
    "current_people_in_frame": 1,
    "fallen_worker_sos": false,
    "fod_hazard_detected": false,
    "ppe_breaches": [
      { "temp_id": "12", "missing_gear": ["gloves", "face_shield"] }
    ]
  },
  "environment_sensors": {
    "ambient_temp_c": 26.5,
    "humidity_pct": 45,
    "flame_detected": false,
    "magnetic_drop_alert": false,
    "acoustic_sos_triggered": false
  }
}
```
**Ownership:** `rover_system` + `navigation` → P1 · `vision_analytics` → P2 · `environment_sensors` → P3 · P1 merges & writes to Firebase · P4 consumes.

**Consistency rule:** the schema, the feature list, and the physical wiring must agree. If a feature isn't implemented (e.g. acoustic SOS), delete its field from *both* the schema and the feature list — never leave a dangling field the dashboard waits on.

**PPE class note:** name your trained classes to match your dataset and keep that list identical across the model, the schema's `missing_gear`, the dashboard, and the converter's `--class-names`. Public datasets give construction gear (hardhat/vest/gloves/boots); map those to MTU's chemical PPE (face protection / chemical suit / acid-resistant gloves / boots) in the *pitch*, not the code.

---

## 7. Power & Networking Architecture
- **Power isolation (prevents brownout reboots that corrupt the SD card):**
  - Circuit A: 5V/5A PD powerbank → Pi 4 + OAK-1.
  - Circuit B: separate LiPo → motor driver → wheels. **Never power motors off the Pi.**
  - Circuit C: Pi USB → ESP32s → sensors/actuators.
  - Add a heatsink + fan to the Pi 4 (sustained SLAM throttles it).
- **Networking:** Person 1 brings a dedicated mobile hotspot / travel router. The rover talks to Firebase over it; Person 4 (remote) reads from Firebase. Do **not** rely on TUM Eduroam/guest Wi-Fi.

---

## 8. Fail-Safe Protocols (demo-day survival)
1. **SLAM/LiDAR fails →** Person 1 has a pre-written teleop script; quietly drive manually, let judges focus on Vision + Dashboard.
2. **PPE model lags/crashes →** Person 2 swaps to a lightweight people-only model (drops PPE, keeps counting + fallen detection), `ppe_breaches: []`.
3. **Sensor wire snaps →** Person 3's ESP32 emits "safe/normal" dummy values so the dashboard never crashes on nulls.
4. **Camera disconnects →** Person 2's loop emits a safe default `vision_analytics` block instead of crashing.

---

## 9. 48-Hour Timeline
| Phase | Focus | Per-role milestone |
|---|---|---|
| **0–12** | Foundation | P1: Pi flashed, wheels move via teleop · P2: OAK detecting `person` + unique IDs (stock model first) · P3: ESP32 prints all sensors to serial · P4: dashboard live on mock data matching §6 |
| **12–24** | Sub-systems | P1: SLAM map saved · P2: custom PPE model + breach logic · P3: LED/buzzer serial logic · P4: UI styled, scoreboard + graphs |
| **24–36** | Advanced | P1: autonomous waypoints · P2: fallen + FOD + JSON assembled · P3: ESP32→Pi integration · P4: swap mock → live data |
| **36** | **FEATURE FREEZE** | All subsystems merge into P1's router. Anything not merging cleanly is cut → "future roadmap" slide. |
| **36–48** | Polish | Cable management, bug-fix the JSON pipeline, rehearse pitch. |

---

## 10. The Hour-36 Integration Protocol (data flow)
1. **P2** sends `vision_analytics` (e.g. `{"temp_id":"12","missing_gear":["gloves"]}`) → P1 over local network/USB.
2. **P3** sends `environment_sensors` (e.g. `Temp:26, Flame:0`) → P1 over serial.
3. **P1** merges both with SLAM coords + `rover_system` → master JSON payload.
4. **P1** writes the payload to Firebase over the hotspot.
5. **P4's** dashboard updates live.

---

## 11. Pitch Strategy (Person 4)
- **Lead with privacy:** the OAK-1 processes everything at the edge — no raw video leaves the camera. This is the line MTU cares about most (workforce-surveillance / union concerns).
- **Value beyond compliance:** position the rover as a "Facility Guardian" — off-peak fire detection, fluid-level and field monitoring protect MTU's multi-million-euro infrastructure, not just check a compliance box.
- **Be honest under EE scrutiny:** the hall sensor detects magnetic field / current proxy, not literal voltage; the fallen-detection is a geometry heuristic (script the demo with someone lying flat).

---

## 12. Key Technical Decisions Log (the distilled "why")
1. **Compute = Pi 4 Model B**, not Pi 5. The Pi can't do inference; the OAK-1 exists to offload all vision so the Pi can drive.
2. **Vision model = fine-tuned YOLOv8n (DepthAI v2)** as primary. **YOLO26n (DepthAI v3)** is a timeboxed spike only. **YOLOE** is laptop-only, for dataset auto-labeling — never deployed.
3. **No training from scratch** — fine-tune a pretrained nano model; auto-label footage with text-prompted YOLOE + public PPE data.
4. **Counting** via on-device `ObjectTracker` + `UNIQUE_ID` (privacy-compliant, no host CPU).
5. **Networking = Firebase + dedicated hotspot** (reaches the remote teammate; the old "local LAN" plan couldn't).
6. **Power = motors on a separate battery** from the Pi; heatsink+fan on the Pi.
7. **Pick one DepthAI stack** (v2 *or* v3) and never mix tutorials/code.
8. **Schema is law** — keep schema = features = wiring consistent; cut unimplemented fields everywhere.
9. **Hour-36 feature freeze** is non-negotiable; unfinished features become roadmap slides.

---

## 13. Day-1 First Moves (per role, do these before anything fancy)
- **P1:** flash the Pi, get wheels moving via teleop — prove the base before SLAM.
- **P2:** deploy a *stock* model on the OAK and confirm `person` boxes + unique IDs — prove the toolchain before training PPE.
- **P3:** wire one sensor, print it to serial — prove the read loop before adding the rest.
- **P4:** stand up Firebase + a mock-data script — prove the dashboard before any real data exists.
- **Everyone, Hour 0:** lock the §6 schema, the PPE class list, and Person 1's IP/port for receiving data.
