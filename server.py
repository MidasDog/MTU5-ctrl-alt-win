"""
FastAPI bridge: Firestore /rover/live (the §6 master payload) -> flat JSON for React.

ONE schema, ONE source. Everything the dashboard shows now comes from the canonical
§6 document `/rover/live` (written solely by raspberry_pi/telemetry.py) plus the
append-only `/incidents` event log. The old `/violations_active` + `/violations_history`
collections (a non-§6 shape only the deleted simulator wrote) are gone — so the REAL
pipeline's PPE breaches and the fall-response now actually reach the screen.
"""
import os
import time
import logging
from datetime import datetime, timezone, timedelta

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import firebase_admin
from firebase_admin import credentials, firestore
import uvicorn

logging.getLogger("uvicorn.access").setLevel(logging.WARNING)

KEY_PATH = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", "config/serviceAccountKey.json")

# Only surface incidents from the recent past, so stale events from an old mock run
# (the append-only /incidents collection is never auto-pruned) can't haunt the log.
INCIDENT_WINDOW_S = int(os.environ.get("INCIDENT_WINDOW_S", "900"))   # 15 minutes

if not firebase_admin._apps:
    try:
        firebase_admin.initialize_app(credentials.Certificate(KEY_PATH))
    except Exception as e:
        print(f"CRITICAL: Cannot load Firebase credentials at {KEY_PATH}. {e}")
        raise SystemExit(1)
db = firestore.client()

app = FastAPI(title="MTU Rover API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], allow_credentials=True,
    allow_methods=["*"], allow_headers=["*"],
)

# Server-side first-seen timers so each active PPE breach gets a real "duration",
# since §6 ppe_breaches carry no per-worker timer.
_breach_seen: dict[str, float] = {}


def _workers_from_breaches(vision: dict, nav: dict) -> list[dict]:
    """Turn §6 ppe_breaches into dashboard worker markers, placed NEAR the rover
    pose (honest — there is no per-person SLAM; the rover is the locator)."""
    now = time.time()
    breaches = vision.get("ppe_breaches", []) or []
    rx = float(nav.get("x_coord", 25))
    ry = float(nav.get("y_coord", 25))
    workers, live_ids = [], set()
    for i, b in enumerate(breaches):
        tid = str(b.get("temp_id", f"P{i}"))
        live_ids.add(tid)
        _breach_seen.setdefault(tid, now)
        # fan the markers out slightly around the rover so they don't overlap it
        workers.append({
            "id": tid,
            "x": round(rx + 1.5 * (i + 1) * (1 if i % 2 == 0 else -1), 1),
            "y": round(ry + 1.0 * (i + 1), 1),
            "compliant": False,
            "missing": b.get("missing_gear", []),
            "duration": int(now - _breach_seen[tid]),
        })
    for gone in [k for k in _breach_seen if k not in live_ids]:   # prune resolved
        _breach_seen.pop(gone, None)
    return workers


def _incident_msg(e: dict) -> str:
    t = e.get("type", "event")
    det = e.get("details", {})
    loc = det.get("location", {})
    where = f"@({loc.get('x_coord', '?')}, {loc.get('y_coord', '?')})"
    if t == "fall":
        return f"Worker down {where} — rover responding."
    if t == "ppe_breach":
        gear = ", ".join(det.get("breach", {}).get("missing_gear", []))
        return f"PPE breach {where}: missing {gear}."
    if t == "flame":
        return f"Thermal anomaly {where}."
    if t == "sos":
        return f"Acoustic SOS {where}."
    if t == "magnetic_drop":
        return f"Field/current anomaly {where}."
    return f"{t} {where}"


@app.get("/api/telemetry")
async def get_telemetry():
    """Flatten the §6 /rover/live doc + /incidents log for the React dashboard."""
    doc = db.collection("rover").document("live").get()
    data = doc.to_dict() if doc.exists else {}

    rover_sys = data.get("rover_system", {})
    nav = data.get("navigation", {})
    env = data.get("environment_sensors", {})
    vision = data.get("vision_analytics", {})

    # recent incidents (fall / flame / ppe_breach / sos / magnetic) as the event log.
    # Pull the newest few, then drop anything older than INCIDENT_WINDOW_S so a past
    # mock run's leftovers never reappear. A just-written doc may have an unresolved
    # server timestamp (None) — keep those, they're brand new.
    event_log = []
    try:
        cutoff = datetime.now(timezone.utc) - timedelta(seconds=INCIDENT_WINDOW_S)
        inc = (db.collection("incidents")
                 .order_by("timestamp", direction=firestore.Query.DESCENDING)
                 .limit(20).stream())
        for d in inc:
            e = d.to_dict()
            ts = e.get("timestamp")
            if ts is not None:
                try:
                    if ts < cutoff:
                        continue       # stale — skip
                except TypeError:
                    pass               # odd/naive ts — don't filter it out
            event_log.append({"type": str(e.get("type", "EVENT")).upper(),
                              "msg": _incident_msg(e)})
            if len(event_log) >= 8:
                break
    except Exception:
        pass  # index not built yet / empty collection — dashboard still renders

    return {
        "rover": {
            "x": nav.get("x_coord", 25),
            "y": nav.get("y_coord", 25),
            "battery": rover_sys.get("battery_pct", 100),
            "status": rover_sys.get("state", "patrol"),
        },
        "environment": {
            "temp": env.get("ambient_temp_c", 25.0),
            "humidity": env.get("humidity_pct", 45),
            "flame": env.get("flame_detected", False),
            "magnetic_anomaly": env.get("magnetic_drop_alert", False),
            "sos_triggered": env.get("acoustic_sos_triggered", False),
        },
        # the safety-response block — so the operator SEES the fall pivot
        "safety": {
            "fallen_worker_sos": vision.get("fallen_worker_sos", False),
            "fall_duration_s": vision.get("fall_duration_s", 0.0),
            "fallen_location": vision.get("fallen_location"),
            "state": rover_sys.get("state", "patrol"),
            "people_in_frame": vision.get("current_people_in_frame", 0),
            "total_unique_people": vision.get("total_unique_people", 0),
        },
        "workers": _workers_from_breaches(vision, nav),
        "eventLog": event_log,
    }


if __name__ == "__main__":
    uvicorn.run("server:app", host="0.0.0.0", port=8000, reload=True)
