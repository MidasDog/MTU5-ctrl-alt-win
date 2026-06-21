#!/usr/bin/env python3
"""
Phase A3: Confirm what an NN Archive contains before running on the OAK-1.
Requires: oak-v3 virtual environment (depthai >= 3.x)
Usage:    python check_archive.py [path/to/model.tar.xz]

Expected outputs
  SUPERBLOB / BLOB  → ready to run on the Myriad X, go to Phase A4
  ONNX              → needs RVC2 blob compilation; use HubAI cloud conversion
"""
import sys

def main():
    archive_path = sys.argv[1] if len(sys.argv) > 1 else "yolo26n.tar.xz"

    try:
        import depthai as dai
    except ImportError:
        sys.exit("depthai not found — activate the oak-v3 venv first.")

    version = dai.__version__
    major = int(version.split(".")[0])
    if major < 3:
        sys.exit(f"depthai {version} detected — need v3.x. Run: pip install --pre depthai")

    print(f"depthai {version}")
    print(f"Opening archive: {archive_path}")

    try:
        archive = dai.NNArchive(archive_path)
    except Exception as e:
        sys.exit(f"Failed to open archive: {e}")

    model_type = archive.getModelType()
    print(f"Model type: {model_type}")

    if "BLOB" in str(model_type).upper():   # matches ModelType.SUPERBLOB / ModelType.BLOB
        print("GATE 1 PASS — archive contains a compiled blob, ready for Phase A4.")
    else:
        print(
            "GATE 1 NOTE — archive does not contain a compiled RVC2 blob.\n"
            "Action: re-convert via HubAI cloud (upload the .pt → download RVC2 archive).\n"
            "HubAI: https://tools.luxonis.com"
        )

if __name__ == "__main__":
    main()
