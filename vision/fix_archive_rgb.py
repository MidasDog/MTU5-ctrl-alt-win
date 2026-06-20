#!/usr/bin/env python3
"""
Repack an OAK NN archive with reverse_channels=True.

HubAI exported ppe_oak.tar.xz expecting BGR input (reverse_channels=false), but
ultralytics YOLO is trained on RGB. Feeding BGR swaps the R/B channels and quietly
degrades detection (lower confidence, phantom low-conf classes, missed far people).
This flips the flag so the OAK converts BGR->RGB before inference — no re-convert.

(The proper long-term fix is to set RGB/reverse-channels at HubAI conversion time;
this is the quick, reproducible patch.)

Run with the oak venv:
    oak\\Scripts\\python.exe vision\\fix_archive_rgb.py            # ppe_oak.tar.xz -> ppe_oak_rgb.tar.xz
"""
import io
import json
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "ppe_oak.tar.xz"
DST = ROOT / "ppe_oak_rgb.tar.xz"


def main():
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else SRC
    dst = Path(sys.argv[2]) if len(sys.argv) > 2 else DST
    if not src.exists():
        sys.exit(f"Source archive not found: {src}")

    with tarfile.open(src) as t:
        members = {m.name: t.extractfile(m.name).read() for m in t.getmembers()}

    cfg = json.loads(members["config.json"])
    pre = cfg["model"]["inputs"][0]["preprocessing"]
    before = pre.get("reverse_channels")
    pre["reverse_channels"] = True
    members["config.json"] = json.dumps(cfg, indent=2).encode()

    with tarfile.open(dst, "w:xz") as t:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            t.addfile(info, io.BytesIO(data))

    print(f"reverse_channels: {before} -> True")
    print(f"Wrote {dst}")
    print("Validate + run:")
    print(f"  oak\\Scripts\\python.exe vision\\check_archive.py {dst.name}")
    print(f"  oak\\Scripts\\python.exe vision\\run_oak_vision.py --archive {dst.name} --debug")


if __name__ == "__main__":
    main()
