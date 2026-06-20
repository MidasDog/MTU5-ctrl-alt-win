#!/usr/bin/env python3
"""
Laptop webcam test — runs YOLO26n directly via ultralytics (no OAK-1, no conversion).
Uses the convert venv: convert\Scripts\python.exe vision\test_webcam.py

Green boxes = model working. 'person' is class 0 in COCO.
Press 'q' to quit.
"""
import sys
import cv2
from pathlib import Path

try:
    from ultralytics import YOLO
except ImportError:
    sys.exit("ultralytics not found. Activate convert venv:\n  convert\\Scripts\\Activate.ps1")

MODEL_PATH = Path(__file__).parent.parent / "yolo26n.pt"
if not MODEL_PATH.exists():
    sys.exit(f"Model not found at {MODEL_PATH}\nRun: convert\\Scripts\\python.exe -c \"from ultralytics import YOLO; YOLO('yolo26n.pt')\"")

print(f"Loading {MODEL_PATH} ...")
model = YOLO(str(MODEL_PATH))
print("Model loaded. Opening webcam (index 0)...")

cap = cv2.VideoCapture(0)
if not cap.isOpened():
    sys.exit("Could not open webcam. Try index 1: cv2.VideoCapture(1)")

print("Webcam open. Press 'q' to quit.")

while True:
    ok, frame = cap.read()
    if not ok:
        print("Frame read failed.")
        break

    results = model(frame, verbose=False, conf=0.4)[0]

    for box in results.boxes:
        cls = int(box.cls)
        conf = float(box.conf)
        label = model.names[cls]
        x1, y1, x2, y2 = map(int, box.xyxy[0])
        cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
        cv2.putText(frame, f"{label} {conf:.2f}", (x1, max(0, y1 - 6)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 1)

    count = len(results.boxes)
    cv2.putText(frame, f"YOLO26n  detections: {count}", (10, 30),
                cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 200, 255), 2)
    cv2.imshow("YOLO26n on Webcam  (q to quit)", frame)

    if cv2.waitKey(1) == ord("q"):
        break

cap.release()
cv2.destroyAllWindows()
print("Done.")
