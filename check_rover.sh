#!/usr/bin/env bash
# =============================================================================
# check_rover.sh — plain-English health check for the whole rover stack.
#
# Run it ANYTIME on the Pi — before ./run_rover.sh (checks prerequisites) or in a
# second SSH window WHILE it runs (checks live data). No arguments.
#
#     ./check_rover.sh
# =============================================================================
set -u
cd "$(dirname "$0")"
STATE="${ROVER_STATE_DIR:-/dev/shm}"
NOW=$(date +%s)

ok()   { echo "  [ OK ] $1"; }
bad()  { echo "  [FAIL] $1"; }
warn() { echo "  [warn] $1"; }

echo
echo "=== Prerequisites ============================================"

# OAK vision venv
if [ -x oak/bin/python ]; then ok "OAK vision venv present (oak/bin/python)"
else bad "OAK venv MISSING -> python3 -m venv oak && oak/bin/pip install -r requirements-oak.txt"; fi

# Firebase key (the dashboard goes dark without it)
KEY="${GOOGLE_APPLICATION_CREDENTIALS:-config/serviceAccountKey.json}"
if [ -f "$KEY" ]; then ok "Firebase key present ($KEY)"
else bad "Firebase key MISSING ($KEY) -> telemetry can't push to the dashboard"; fi

# Serial devices
[ -e /dev/ttyACM0 ] && ok "Nano serial    /dev/ttyACM0" || warn "no /dev/ttyACM0 (Nano unplugged?)"
[ -e /dev/ttyAMA0 ] && ok "Chassis serial /dev/ttyAMA0" || warn "no /dev/ttyAMA0 (chassis UART off?)"

# Waveshare autorun must be stopped (it fights mission_control for the chassis)
if systemctl is-active --quiet ugv_rpi.service 2>/dev/null; then
  warn "ugv_rpi.service is RUNNING -> sudo systemctl stop ugv_rpi.service (frees the chassis port)"
else ok "ugv_rpi.service stopped (chassis port free)"; fi

echo
echo "=== Live data (meaningful while run_rover.sh is running) ====="

check_fresh() {  # label  path
  local label="$1" path="$2"
  if [ ! -f "$path" ]; then bad "$label: no file yet ($path)"; return; fi
  local age=$(( NOW - $(stat -c %Y "$path") ))
  if [ "$age" -gt 5 ]; then warn "$label: STALE (${age}s old) — its producer stopped?"
  else ok "$label: live (updated ${age}s ago)"; fi
}
check_fresh "Vision  state" "$STATE/vision_state.json"
check_fresh "Sensor  state" "$STATE/sensor_state.json"
check_fresh "Rover   state" "$STATE/rover_state.json"

# Human-readable values from the live files
python3 - "$STATE" <<'PY' 2>/dev/null
import json, os, sys
d = sys.argv[1]
def blk(f, k):
    try: return json.load(open(os.path.join(d, f))).get(k, {}) or {}
    except Exception: return {}
s = blk("sensor_state.json", "environment_sensors")
v = blk("vision_state.json", "vision_analytics")
r = blk("rover_state.json", "rover_system")
n = blk("rover_state.json", "navigation")
if s: print(f"         sensors -> {s.get('ambient_temp_c','?')}C, {s.get('humidity_pct','?')}% hum, flame={s.get('flame_detected')}")
if v: print(f"         vision  -> {v.get('current_people_in_frame',0)} in frame, breaches={len(v.get('ppe_breaches',[]))}, SOS={v.get('fallen_worker_sos')}")
if r: print(f"         rover   -> state={r.get('state','?')}, battery={r.get('battery_pct','?')}%, pos=({n.get('x_coord','?')},{n.get('y_coord','?')})")
PY

# Camera MJPEG stream
if command -v ss >/dev/null 2>&1 && ss -ltn 2>/dev/null | grep -q ':8090'; then
  ok "Camera MJPEG stream listening on :8090"
else warn "Camera stream :8090 not listening (vision not started, or SIM_VISION mode)"; fi

echo
echo "Legend: [ OK ] good   [warn] maybe ok / check   [FAIL] must fix"
echo
