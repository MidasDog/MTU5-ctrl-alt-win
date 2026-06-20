#!/usr/bin/env python3
"""
Basic OAK-1 camera test — no model, no conversion needed.
Verifies the camera connects and streams frames via depthai v3.
Run with the oak venv: oak\Scripts\python.exe vision\test_camera.py
Press 'q' to quit.
"""
import sys

try:
    import depthai as dai
except ImportError:
    sys.exit("depthai not found. Run: oak\\Scripts\\python.exe -m pip install --pre depthai")

try:
    import cv2
except ImportError:
    sys.exit("opencv not found. Run: oak\\Scripts\\python.exe -m pip install opencv-python")

print(f"depthai {dai.__version__}")
print("Looking for OAK-1 device...")

with dai.Pipeline() as pipeline:
    cam = pipeline.create(dai.node.Camera).build()
    cam_out = cam.requestOutput((640, 480), dai.ImgFrame.Type.BGR888p)
    q = cam_out.createOutputQueue()

    pipeline.start()
    print("Camera streaming — press 'q' in the window to quit.")

    frame_count = 0
    while pipeline.isRunning():
        frame = q.get().getCvFrame()
        frame_count += 1

        # Show FPS in corner
        cv2.putText(frame, f"Frame {frame_count}  OAK-1 OK", (10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
        cv2.imshow("OAK-1 Camera Test (q to quit)", frame)

        if cv2.waitKey(1) == ord("q"):
            break

print(f"Done. {frame_count} frames received.")
