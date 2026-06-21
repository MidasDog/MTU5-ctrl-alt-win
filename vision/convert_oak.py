#!/usr/bin/env python3
"""
Gate 2: convert ppe_trained.pt -> RVC2 NN archive for the OAK-1, via HubAI cloud.

The Myriad X can't run a .pt. HubAI compiles it to a .tar.xz NN archive that
depthai v3's DetectionNetwork can load (it bakes in the YOLO decode + our 14
class names so the device outputs parsed detections directly).

PREFERRED PATH IS THE WEB UI (more robust — it auto-detects the YOLO version and
lets you visually confirm input size + class names): https://hub.luxonis.com
Upload ppe_trained.pt, target RVC2, input 640x640, FP16, superblob (NOT plain
blob — superblob is the depthai-v3 default), download the .tar.xz.

This SDK script is the scriptable backup. Its convert.RVC2() signature matches the
hubai-sdk README (path/name/compress_to_fp16/number_of_shaves/superblob); the 14
class names are read by HubAI from the ultralytics .pt itself (model.names), and
the YOLO version + 640 input are auto-detected, so we do not pass guessed kwargs.

Prereqs (one time):
  1. Free Luxonis Hub account -> https://hub.luxonis.com -> Settings -> API key.
  2. convert\\Scripts\\python.exe -m pip install hubai-sdk
  3. $env:HUBAI_API_KEY = "<your key>"

Run:  convert\\Scripts\\python.exe vision\\convert_oak.py

yolo26 NOTE: yolo26's NMS-free / DFL-free head is newer than what the legacy tool
handled; recent depthai v3 added yolo26 to its DetectionParser. If HubAI rejects
the architecture, that's the signal to retrain the SAME dataset on yolov8n (or
yolo11n) and re-run — see the failure message.
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODEL = ROOT / "ppe_trained.pt"          # ultralytics .pt; embeds the 14 class names
OUT_NAME = "ppe-sentinel-rvc2"


def main():
    if not MODEL.exists():
        sys.exit(f"Model not found: {MODEL}")
    api_key = os.getenv("HUBAI_API_KEY")
    if not api_key:
        sys.exit("HUBAI_API_KEY not set. In PowerShell:\n"
                 '  $env:HUBAI_API_KEY = "<your key from hub.luxonis.com>"')

    try:
        from hubai_sdk import HubAIClient
    except ImportError:
        sys.exit("hubai-sdk not installed. Run:\n"
                 "  convert\\Scripts\\python.exe -m pip install hubai-sdk")

    client = HubAIClient(api_key=api_key)
    print(f"Converting {MODEL.name} -> RVC2 (FP16, superblob). "
          "Class names + input size auto-read from the .pt.")

    try:
        resp = client.convert.RVC2(
            path=str(MODEL),
            name=OUT_NAME,
            compress_to_fp16=True,
            number_of_shaves=8,
            superblob=True,
        )
    except Exception as e:
        print(f"\nCONVERSION FAILED: {e}\n")
        print("If the error names yolo26 / an unsupported architecture or op, that is "
              "the expected risk. Fallback: retrain the SAME dataset on yolov8n (edit\n"
              "train_ppe.py BASE_MODEL=yolov8n.pt, retrain, re-run this). yolov8n is\n"
              "supported by every Luxonis converter. If it's an unexpected kwarg, the\n"
              "installed SDK differs from the docs — paste the error and we adjust.")
        sys.exit(1)

    out = getattr(resp, "downloaded_path", None) or getattr(resp, "path", None) or resp
    print(f"\nDONE. NN archive: {out}")
    print("Next: validate it ->")
    print(f"  oak\\Scripts\\python.exe vision\\check_archive.py \"{out}\"")


if __name__ == "__main__":
    main()
