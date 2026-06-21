#!/usr/bin/env python3
"""
Gate 1 for the OAK-1: confirm the laptop sees the device and can grab a frame,
BEFORE we invest in model conversion. Run with the oak venv (depthai v3):

    oak\\Scripts\\python.exe vision\\test_oak.py            # detect + 1 frame
    oak\\Scripts\\python.exe vision\\test_oak.py --preview  # live RGB window (q to quit)

No neural network here — just the camera, so a green light means the hardware,
cable, and driver are all good and we can move on to conversion.
"""
import argparse
import sys


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview", action="store_true", help="show a live RGB window")
    args = ap.parse_args()

    try:
        import depthai as dai
    except ImportError:
        sys.exit("depthai not found — activate the oak venv:\n"
                 "  oak\\Scripts\\Activate.ps1")

    print(f"depthai {dai.__version__}")

    # --- enumerate devices ---
    try:
        devices = dai.Device.getAllAvailableDevices()
    except Exception as e:
        sys.exit(f"Device enumeration failed: {e}")

    if not devices:
        sys.exit("No OAK device found. Check: USB3 port, cable seated, try a different "
                 "port. (On Windows the first connect can take a few seconds.)")
    for d in devices:
        print(f"  found: {getattr(d, 'deviceId', getattr(d, 'mxid', '?'))}  "
              f"state={getattr(d, 'state', '?')}  name={getattr(d, 'name', '?')}")

    # --- open the device + a camera, grab frames ---
    try:
        import cv2
        pipeline = dai.Pipeline()
        cam = pipeline.create(dai.node.Camera).build(dai.CameraBoardSocket.CAM_A)
        out = cam.requestOutput((640, 400), dai.ImgFrame.Type.BGR888i)
        queue = out.createOutputQueue()

        pipeline.start()
        print("Pipeline started. Grabbing frames...")
        grabbed = 0
        while pipeline.isRunning():
            frame = queue.get().getCvFrame()
            grabbed += 1
            if grabbed == 1:
                print(f"OK — first frame {frame.shape}. Camera works.")
                if not args.preview:
                    break
            if args.preview:
                cv2.imshow("OAK-1 RGB  [q to quit]", frame)
                if cv2.waitKey(1) == ord("q"):
                    break
        cv2.destroyAllWindows()
        print("GATE 1 PASS — OAK-1 detected and streaming. Ready for model conversion.")
    except Exception as e:
        print(f"Device opened but camera capture failed: {e}")
        print("Note: device WAS detected (good). If this is an API mismatch we'll "
              "adjust the capture call for your depthai build.")


if __name__ == "__main__":
    main()
