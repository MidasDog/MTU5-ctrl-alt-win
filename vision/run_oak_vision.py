#!/usr/bin/env python3
"""
OAK-1 backend for the vision brain — runs ppe_oak.tar.xz ON the Myriad X and feeds
the detections into the SAME substrate-agnostic brain + overlay as the webcam.

This is the whole point of the brain/eyes split: vision_core.VisionAnalytics and
overlay.render are imported UNCHANGED from run_webcam_vision.py. Only the eyes
differ — here the neural net runs on-device (DetectionNetwork) instead of on the
laptop GPU.

Run with the oak venv (depthai v3):
    oak\\Scripts\\python.exe vision\\run_oak_vision.py
    oak\\Scripts\\python.exe vision\\run_oak_vision.py --debug   # print raw detections

Notes
  - v1 is detection-only: detections arrive without track IDs, so the brain reports
    current-in-frame counts (unique falls back to live count) — PPE breaches and the
    fall SOS work fully. On-device ObjectTracker (stable IDs) is the next increment.
  - Colour order is handled by the archive metadata (HubAI exports YOLO as RGB and
    depthai feeds the net accordingly); the displayed frame is BGR for OpenCV.
"""
import argparse
import json
import sys
import time
from collections import deque
from pathlib import Path

try:
    import cv2
    import depthai as dai
except ImportError as e:
    sys.exit(f"Missing dep ({e}). Activate the oak venv:  oak\\Scripts\\Activate.ps1")

sys.path.insert(0, str(Path(__file__).parent))
from vision_core import Detection, VisionAnalytics  # noqa: E402
import overlay  # noqa: E402
from gaze import GazeController  # noqa: E402
from rover_link import RoverLink  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
# RGB-corrected archive (reverse_channels=True) — see fix_archive_rgb.py.
DEFAULT_ARCHIVE = ROOT / "ppe_oak_rgb.tar.xz"


def tracklet_to_detection(t, class_names, w, h) -> Detection:
    """Convert a depthai Tracklet -> our Detection (with a stable track_id).
    Prefers srcImgDetection (same struct as a raw ImgDetection); falls back to the
    tracked roi if a coasting tracklet has no fresh detection."""
    sd = getattr(t, "srcImgDetection", None)
    if sd is not None and (sd.xmax - sd.xmin) > 0:
        x1, y1, x2, y2 = (int(sd.xmin * w), int(sd.ymin * h),
                          int(sd.xmax * w), int(sd.ymax * h))
        conf = float(sd.confidence)
    else:
        r = t.roi.denormalize(w, h)
        x1, y1, x2, y2 = int(r.x), int(r.y), int(r.x + r.width), int(r.y + r.height)
        conf = 0.0
    return Detection(label=class_names[int(t.label)], confidence=conf,
                     x1=x1, y1=y1, x2=x2, y2=y2, track_id=int(t.id))


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--archive", default=str(DEFAULT_ARCHIVE),
                   help="NN archive to run on the OAK (default: ppe_oak.tar.xz)")
    p.add_argument("--conf", type=float, default=0.3,
                   help="on-device detection confidence floor (default 0.3)")
    p.add_argument("--ppe-classes", default="Hardhat,Safety Vest",
                   help="comma list of REQUIRED gear class names to enforce")
    p.add_argument("--json-out", default=None,
                   help="path to write the latest vision_analytics block as JSON")
    p.add_argument("--show-all", action="store_true",
                   help="also draw muted negation/other boxes")
    p.add_argument("--debug", action="store_true",
                   help="print every frame's raw detections (label+conf)")
    # --- live camera feed (dashboard camera block) ---
    p.add_argument("--stream-port", type=int, default=None,
                   help="serve the ANNOTATED feed as MJPEG on this port (dashboard <img>)")
    p.add_argument("--no-window", action="store_true",
                   help="headless: don't open the OpenCV window (the Pi has no display)")
    # --- gaze / pan-tilt ---
    p.add_argument("--gaze", action="store_true",
                   help="enable pan/tilt gaze control (off by default)")
    p.add_argument("--gaze-transport", choices=["router", "direct"], default="router",
                   help="router=write JSON file P1 polls; direct=serial to WAVE ROVER board")
    p.add_argument("--gaze-port", default="COM7",
                   help="serial port for --gaze-transport direct (default COM7)")
    p.add_argument("--gaze-out", default=None,
                   help="file path for router-mode gaze messages (None=stdout)")
    return p.parse_args()


def main():
    args = parse_args()
    if not Path(args.archive).exists():
        sys.exit(f"Archive not found: {args.archive}")

    required = tuple(c.strip() for c in args.ppe_classes.split(",") if c.strip())
    analytics = VisionAnalytics(enable_ppe=True, required_ppe=required)

    gaze_ctrl = None
    rover_link = None
    if args.gaze:
        gaze_ctrl = GazeController()
        rover_link = RoverLink(
            transport=args.gaze_transport,
            gaze_out=args.gaze_out,
            port=args.gaze_port,
        )
        print(f"Gaze enabled — transport={args.gaze_transport}"
              + (f" port={args.gaze_port}" if args.gaze_transport == "direct" else ""))

    streamer = None
    if args.stream_port:
        from mjpeg_stream import FrameStreamer
        streamer = FrameStreamer(args.stream_port).start()
        print(f"Camera feed: MJPEG on http://0.0.0.0:{args.stream_port}/stream")

    archive = dai.NNArchive(args.archive)

    with dai.Pipeline() as pipeline:
        cam = pipeline.create(dai.node.Camera).build(dai.CameraBoardSocket.CAM_A)
        nn = pipeline.create(dai.node.DetectionNetwork).build(cam, archive)
        nn.setConfidenceThreshold(args.conf)

        class_names = nn.getClasses()
        print(f"Loaded {Path(args.archive).name}")
        print(f"Model classes: {class_names}")
        print(f"PPE SINGLE-model on — required gear: {required}")

        # On-device ObjectTracker -> stable IDs (privacy-compliant unique counting,
        # zero host CPU — master doc §3). Track all classes; the brain only counts
        # person/fall IDs, so gear getting harmless IDs is fine.
        tracker = pipeline.create(dai.node.ObjectTracker)
        tracker.setDetectionLabelsToTrack(list(range(len(class_names))))
        tracker.setTrackerType(dai.TrackerType.ZERO_TERM_COLOR_HISTOGRAM)
        tracker.setTrackerIdAssignmentPolicy(dai.TrackerIdAssignmentPolicy.UNIQUE_ID)
        nn.passthrough.link(tracker.inputTrackerFrame)
        nn.passthrough.link(tracker.inputDetectionFrame)
        nn.out.link(tracker.inputDetections)

        # non-blocking, shallow queues -> always the freshest data (low latency)
        q_track = tracker.out.createOutputQueue(maxSize=4, blocking=False)
        q_frame = nn.passthrough.createOutputQueue(maxSize=4, blocking=False)

        frame_times = deque(maxlen=30)
        last_emit = 0.0
        pipeline.start()
        print("Running. Press 'q' to quit.")

        while pipeline.isRunning():
            tracklets = q_track.get().tracklets
            frame = q_frame.get().getCvFrame()
            now = time.time()
            frame_times.append(now)
            h, w = frame.shape[:2]

            detections = []
            for t in tracklets:
                # keep only live tracks (skip LOST / REMOVED coasting tracklets)
                if "TRACKED" not in str(t.status) and "NEW" not in str(t.status):
                    continue
                detections.append(tracklet_to_detection(t, class_names, w, h))

            if args.debug and detections:
                print("RAW:", ", ".join(f"{d.label}:{d.confidence:.2f}" for d in detections))

            # gaze: compute command BEFORE analytics.update so we can gate counting
            gaze_cmd = None
            if gaze_ctrl is not None:
                try:
                    gaze_cmd = gaze_ctrl.update(analytics.views(), (w, h), now=now)
                    # Approach mode: once a fall SOS is latched, P1 drives the chassis to
                    # the fallen worker by steering on the pixel cx. That only works if the
                    # camera faces FORWARD — a panned camera makes cx camera-relative and the
                    # rover would steer wrong. So freeze the gaze pan to 0 while SOS is live
                    # (keep tilt so the person on the floor stays framed).
                    if analytics.fallen_worker_sos:
                        gaze_ctrl.pan_deg = 0.0
                        gaze_cmd.pan_deg = 0.0
                    rover_link.send(gaze_cmd)
                except Exception as _ge:
                    print(f"[gaze] error (vision continues): {_ge}")

            count_ok = (gaze_cmd is None) or (not gaze_cmd.moving)
            analytics.update(detections, now=now, count_enabled=count_ok, frame_size=(w, h))
            block = analytics.to_block()

            fps = 0.0
            if len(frame_times) >= 2:
                span = frame_times[-1] - frame_times[0]
                if span > 0:
                    fps = (len(frame_times) - 1) / span

            overlay.render(frame, analytics.views(), block, fps, show_all=args.show_all)
            if streamer is not None:
                streamer.update(frame)            # push the annotated frame to the dashboard
            if not args.no_window:
                cv2.imshow("MTU Sentinel - Vision Brain (OAK-1)  [q to quit]", frame)

            if now - last_emit >= 1.0:
                print(json.dumps({"vision_analytics": block}))
                if args.json_out:
                    # Write the SAME wrapped shape as stdout so every consumer
                    # (mission_control, telemetry) reads .get("vision_analytics").
                    Path(args.json_out).write_text(
                        json.dumps({"vision_analytics": block}, indent=2))
                last_emit = now

            # headless (Pi): no window/keyboard — quit via Ctrl-C / SIGTERM
            if not args.no_window and cv2.waitKey(1) == ord("q"):
                break

        cv2.destroyAllWindows()
        if rover_link is not None:
            rover_link.close()
        if streamer is not None:
            streamer.close()
        print("Done. Final block:", json.dumps(analytics.to_block()))


if __name__ == "__main__":
    main()
