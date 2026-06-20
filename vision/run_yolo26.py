#!/usr/bin/env python3
"""
Phase A4: Run YOLO26n on the OAK-1 using DepthAI v3.
Requires: oak-v3 virtual environment (depthai >= 3.x, opencv-python)
Usage:    python run_yolo26.py [--archive path/to/yolo26n.tar.xz] [--conf 0.4] [--size 416]
"""
import argparse
import sys
import cv2

def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--archive", default="yolo26n.tar.xz",
                   help="Path to the NN Archive (.tar.xz) produced by the Luxonis tools CLI")
    p.add_argument("--conf", type=float, default=0.4,
                   help="Confidence threshold (default: 0.4)")
    p.add_argument("--size", type=int, default=416,
                   help="Input resolution the model was converted with (default: 416)")
    return p.parse_args()

def main():
    args = parse_args()

    try:
        import depthai as dai
    except ImportError:
        sys.exit("depthai not found — activate the oak-v3 venv first.")

    version = dai.__version__
    major = int(version.split(".")[0])
    if major < 3:
        sys.exit(
            f"depthai {version} detected — this script requires v3.x.\n"
            "Run:  pip install --pre depthai   (inside the oak-v3 venv)"
        )
    print(f"depthai {version}  |  archive: {args.archive}  |  conf: {args.conf}")

    with dai.Pipeline() as pipeline:
        cam = pipeline.create(dai.node.Camera).build()
        cam_out = cam.requestOutput(
            (args.size, args.size), dai.ImgFrame.Type.BGR888p
        )

        archive = dai.NNArchive(args.archive)
        nn = pipeline.create(dai.node.DetectionNetwork).build(cam_out, archive)
        nn.setConfidenceThreshold(args.conf)

        # Class names baked into the archive (COCO: 80 classes incl. 'person' at idx 0)
        try:
            labels = nn.getClasses()
        except Exception:
            labels = None
            print("Note: getClasses() unavailable — labels will show as integers.")

        q_det = nn.out.createOutputQueue()
        q_rgb = nn.passthrough.createOutputQueue()

        pipeline.start()
        print("Pipeline running — press 'q' in the preview window to quit.")

        while pipeline.isRunning():
            in_det = q_det.get()
            in_rgb = q_rgb.get()

            frame = in_rgb.getCvFrame()
            h, w = frame.shape[:2]

            for d in in_det.detections:
                label = labels[d.label] if labels else str(d.label)
                x1 = int(d.xmin * w)
                y1 = int(d.ymin * h)
                x2 = int(d.xmax * w)
                y2 = int(d.ymax * h)
                cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
                cv2.putText(
                    frame,
                    f"{label} {d.confidence:.2f}",
                    (x1, max(0, y1 - 6)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.5,
                    (0, 255, 0),
                    1,
                )

            cv2.imshow("YOLO26 on OAK-1  (q to quit)", frame)
            if cv2.waitKey(1) == ord("q"):
                break

if __name__ == "__main__":
    main()
