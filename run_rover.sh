#!/usr/bin/env bash
# =============================================================================
# run_rover.sh — start the WHOLE on-rover stack, in order, from one command.
#
# This is the answer to "do we just run a script?" — yes. It launches the four
# producer/consumer processes that make up the rover and wires them together via
# the RAM-disk state files (see raspberry_pi/rover_paths.py). The dashboard
# (server.py + React) runs OFF the rover, on a laptop/cloud, reading Firebase.
#
#   sensor_reader.py (env)   --> /dev/shm/sensor_state.json
#   sensor_reader.py (obst.) --> /dev/shm/obstacle_state.json
#   run_oak_vision.py        --> /dev/shm/vision_state.json + /dev/shm/gaze_cmd.json
#   mission_control.py       --> owns /dev/ttyAMA0; reads vision+gaze+obstacle;
#                                 writes /dev/shm/rover_state.json
#   telemetry.py (real)      --> reads all three; sole writer to Firebase
#
# IMPORTANT (single serial owner): stop the Waveshare autorun first so it doesn't
# fight mission_control for the chassis UART:
#     sudo systemctl stop ugv_rpi.service
#
# Usage:
#     ./run_rover.sh                 # full stack
#     ./run_rover.sh --no-obstacle   # skip the obstacle MCU if not wired
#     DRY_RUN=1 ./run_rover.sh       # mission_control --dry-run (no chassis serial)
#
# Env overrides (defaults shown):
#     OAK_PY=oak/bin/python          # interpreter with depthai (the OAK venv)
#     ROVER_PY=python3               # interpreter for the raspberry_pi/ scripts
#     SENSOR_PORT=/dev/ttyACM0  OBSTACLE_PORT=/dev/ttyACM1  CHASSIS_PORT=/dev/ttyAMA0
#     GOOGLE_APPLICATION_CREDENTIALS=config/serviceAccountKey.json
# =============================================================================
set -u
cd "$(dirname "$0")"

OAK_PY="${OAK_PY:-oak/bin/python}"
ROVER_PY="${ROVER_PY:-python3}"
RP=raspberry_pi
WITH_OBSTACLE=1
[ "${1:-}" = "--no-obstacle" ] && WITH_OBSTACLE=0
MC_FLAGS=""
[ "${DRY_RUN:-0}" = "1" ] && MC_FLAGS="--dry-run"

export ROVER_STATE_DIR="${ROVER_STATE_DIR:-/dev/shm}"

# Announce the active mode so you're never guessing what's live vs simulated.
if [ "${SIM_VISION:-0}" = "1" ]; then
    MODE_BANNER="SCRIPTED VISION (SIM_VISION) — scripted camera, real sensors/LED/buzzer"
elif [ "${DRY_RUN:-0}" = "1" ]; then
    MODE_BANNER="HYBRID — LIVE camera + LIVE sensors, SIMULATED chassis (no rover needed)"
else
    MODE_BANNER="FULL LIVE — physical chassis (rover must be connected)"
fi
echo "==================================================================="
echo "[run_rover] MODE: $MODE_BANNER"
echo "==================================================================="

pids=()
launch() { echo "[run_rover] starting: $*"; "$@" & pids+=("$!"); }
cleanup() { echo; echo "[run_rover] stopping…"; kill "${pids[@]}" 2>/dev/null; wait 2>/dev/null; }
trap cleanup INT TERM EXIT

# 1) environmental sensors (Nano 33 BLE Sense over USB serial)
launch "$ROVER_PY" "$RP/sensor_reader.py" --role env

# 2) obstacle detector (upesy_wroom ESP32) — optional
[ "$WITH_OBSTACLE" = "1" ] && launch "$ROVER_PY" "$RP/sensor_reader.py" --role obstacle

# 3) vision. Normally the OAK-1 camera (writes vision_state + gaze_cmd; never touches
#    serial; serves the MJPEG feed). --no-window: the Pi is headless. --stream-port:
#    live annotated feed for the dashboard camera block (direct Pi->browser LAN).
#    SIM_VISION=1 runs a SCRIPTED vision sequence instead (no camera) — everything
#    downstream stays real (driving, LED/buzzer, dashboard). Rehearsal / live fallback.
STREAM_PORT="${STREAM_PORT:-8090}"
if [ "${SIM_VISION:-0}" = "1" ]; then
    echo "[run_rover] SIM_VISION=1 — scripted vision (no OAK camera, no :$STREAM_PORT feed)"
    launch "$ROVER_PY" "$RP/sim_vision.py"
else
    launch "$OAK_PY" vision/run_oak_vision.py \
        --json-out "$ROVER_STATE_DIR/vision_state.json" \
        --gaze --gaze-transport router --gaze-out "$ROVER_STATE_DIR/gaze_cmd.json" \
        --no-window --stream-port "$STREAM_PORT"
fi

# 4) supervisor — sole owner of the chassis serial port
launch "$ROVER_PY" "$RP/mission_control.py" $MC_FLAGS

# 5) telemetry — sole Firebase writer (real mode reads the files above)
TELEMETRY_MODE=real launch "$ROVER_PY" "$RP/telemetry.py"

echo "[run_rover] all processes up. Ctrl-C to stop everything."
wait
