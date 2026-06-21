#!/usr/bin/env python3
"""
Webcam backend for the vision brain — runs the FULL vision_analytics pipeline
on the laptop, no OAK-1 and no blob conversion required.

This is the Person-2 Day-1 milestone (master doc §13) done on a webcam instead
of the camera: detect 'person', assign stable track IDs, count unique people,
flag a (debounced) fallen worker, and emit the §6 vision_analytics JSON block.

Run with the convert venv (has ultralytics):
    convert\\Scripts\\python.exe vision\\run_webcam_vision.py

Options:
    --cam 0            webcam index (try 1 if 0 fails)
    --conf 0.4         confidence threshold
    --json-out PATH    also write the latest block to a JSON file (for P1's router)

Press 'q' in the window to quit.
"""
import argparse
import json
import sys
import time
from collections import deque
from pathlib import Path

try:
    import cv2
except ImportError:
    sys.exit("opencv not found. Activate convert venv:  convert\\Scripts\\Activate.ps1")

try:
    from ultralytics import YOLO
except ImportError:
    sys.exit("ultralytics not found. Activate convert venv:  convert\\Scripts\\Activate.ps1")

# Import the substrate-agnostic brain + shared overlay (same modules the OAK uses)
sys.path.insert(0, str(Path(__file__).parent))
from vision_core import Detection, VisionAnalytics, is_person_label  # noqa: E402
import overlay  # noqa: E402

# Stabilised ByteTrack config (curbs unique-ID churn from low-conf Person flicker).
TRACKER_CFG = str(Path(__file__).parent / "bytetrack_stable.yaml")


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--cam", type=int, default=0, help="webcam index (default 0)")
    p.add_argument("--conf", type=float, default=0.3,
                   help="detection confidence floor (default 0.3 — low so the flickery "
                        "Person class stays tracked; the stable tracker gates new IDs)")
    p.add_argument("--model", default=None,
                   help="weights to load (default: yolo26n.pt in project root)")
    p.add_argument("--ppe", action="store_true",
                   help="single-model PPE: main --model must contain person + gear classes")
    p.add_argument("--ppe-model", default=None,
                   help="fusion PPE: a separate gear-only model (e.g. helmet/vest/gloves). "
                        "Persons still come from --model; this just adds gear boxes.")
    p.add_argument("--ppe-classes", default=None,
                   help="comma list of REQUIRED gear class names to enforce; "
                        "default = every gear class the PPE model knows")
    p.add_argument("--json-out", default=None,
                   help="path to write the latest vision_analytics block as JSON")
    p.add_argument("--show-all", action="store_true",
                   help="also draw muted negation/other boxes (NO-*, cones, etc.)")
    p.add_argument("--debug", action="store_true",
                   help="print every frame's raw detections (label+conf) to the console")
    p.add_argument("--stream-port", type=int, default=None,
                   help="serve the ANNOTATED feed as MJPEG on this port (dashboard <img>)")
    p.add_argument("--no-window", action="store_true",
                   help="headless: don't open the OpenCV window")
    return p.parse_args()


def main():
    args = parse_args()

    model_path = Path(args.model) if args.model else Path(__file__).parent.parent / "yolo26n.pt"
    if not model_path.exists():
        sys.exit(f"Model not found: {model_path}")

    print(f"Loading {model_path.name} ...")
    model = YOLO(str(model_path))
    class_names = list(model.names.values())
    print(f"Model classes: {class_names}")
    person_idx = next((i for i, n in model.names.items() if is_person_label(n)), None)

    ppe_model = None
    if args.ppe_model:
        # --- FUSION mode: persons from main model, gear from a 2nd gear-only model ---
        if person_idx is None:
            sys.exit("--ppe-model needs the MAIN --model to detect 'person' "
                     "(keep the default yolo26n.pt).")
        print(f"Loading PPE model {Path(args.ppe_model).name} ...")
        ppe_model = YOLO(args.ppe_model)
        gear_names = list(ppe_model.names.values())
        print(f"PPE model classes: {gear_names}")
        required = (tuple(c.strip() for c in args.ppe_classes.split(",") if c.strip())
                    if args.ppe_classes else tuple(gear_names))
        analytics = VisionAnalytics(enable_ppe=True, required_ppe=required)
        track_classes = [person_idx]            # main model tracks persons only
        print(f"PPE FUSION on — required gear: {required}")
    elif args.ppe:
        # --- SINGLE-model mode: one model has person + gear classes ---
        if person_idx is None:
            sys.exit("--ppe needs a model that includes a 'person' class. This model "
                     "has none — use fusion instead: --ppe-model <gear.pt>.")
        required = (tuple(c.strip() for c in args.ppe_classes.split(",") if c.strip())
                    if args.ppe_classes else tuple(n for n in class_names if not is_person_label(n)))
        analytics = VisionAnalytics(enable_ppe=True, required_ppe=required)
        track_classes = None                    # detect persons AND gear together
        print(f"PPE SINGLE-model on — required gear: {required}")
    else:
        analytics = VisionAnalytics()
        track_classes = [person_idx] if person_idx is not None else None

    cap = cv2.VideoCapture(args.cam)
    if not cap.isOpened():
        sys.exit(f"Could not open webcam index {args.cam}. Try --cam 1.")

    streamer = None
    if args.stream_port:
        from mjpeg_stream import FrameStreamer
        streamer = FrameStreamer(args.stream_port).start()
        print(f"Camera feed: MJPEG on http://0.0.0.0:{args.stream_port}/stream")

    frame_times = deque(maxlen=30)   # rolling window for a smooth FPS read
    last_emit = 0.0
    print("Running. Press 'q' to quit.")

    while True:
        ok, frame = cap.read()
        if not ok:
            print("Frame read failed.")
            break
        now = time.time()
        frame_times.append(now)

        # persist=True keeps track IDs stable across frames (ByteTrack) — the
        # laptop equivalent of the OAK's on-device ObjectTracker. The stabilised
        # config holds lost tracks longer and gates new IDs to curb churn.
        results = model.track(
            frame, persist=True, classes=track_classes,
            conf=args.conf, tracker=TRACKER_CFG, verbose=False,
        )[0]

        detections: list[Detection] = []
        if results.boxes is not None:
            for box in results.boxes:
                x1, y1, x2, y2 = map(int, box.xyxy[0])
                tid = int(box.id[0]) if box.id is not None else None
                detections.append(Detection(
                    label=model.names[int(box.cls)],
                    confidence=float(box.conf),
                    x1=x1, y1=y1, x2=x2, y2=y2,
                    track_id=tid,
                ))

        # Fusion: add gear boxes from the second model (no tracking needed for gear).
        if ppe_model is not None:
            gear = ppe_model(frame, conf=args.conf, verbose=False)[0]
            if gear.boxes is not None:
                for box in gear.boxes:
                    x1, y1, x2, y2 = map(int, box.xyxy[0])
                    detections.append(Detection(
                        label=ppe_model.names[int(box.cls)],
                        confidence=float(box.conf),
                        x1=x1, y1=y1, x2=x2, y2=y2,
                    ))

        if args.debug and detections:
            print("RAW:", ", ".join(f"{d.label}:{d.confidence:.2f}" for d in detections))

        fh, fw = frame.shape[:2]
        analytics.update(detections, now=now, frame_size=(fw, fh))
        block = analytics.to_block()

        fps = 0.0
        if len(frame_times) >= 2:
            span = frame_times[-1] - frame_times[0]
            if span > 0:
                fps = (len(frame_times) - 1) / span

        overlay.render(frame, analytics.views(), block, fps, show_all=args.show_all)
        if streamer is not None:
            streamer.update(frame)               # push the annotated frame to the dashboard
        if not args.no_window:
            cv2.imshow("MTU Sentinel - Vision Brain (webcam)  [q to quit]", frame)

        # emit JSON at ~1 Hz (console + optional file for P1's router)
        if now - last_emit >= 1.0:
            print(json.dumps({"vision_analytics": block}))
            if args.json_out:
                # Write the SAME wrapped shape as stdout so every consumer
                # (mission_control, telemetry) reads .get("vision_analytics").
                Path(args.json_out).write_text(
                    json.dumps({"vision_analytics": block}, indent=2))
            last_emit = now

        if not args.no_window and cv2.waitKey(1) == ord("q"):
            break

    cap.release()
    cv2.destroyAllWindows()
    if streamer is not None:
        streamer.close()
    print("Done. Final block:", json.dumps(analytics.to_block()))


if __name__ == "__main__":
    main()
