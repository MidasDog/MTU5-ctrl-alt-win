#!/usr/bin/env python3
"""
Step 1 of the dataset pipeline: turn recorded footage into training frames.

Run with the convert venv:
    convert\\Scripts\\python.exe vision\\extract_frames.py --video clips --out dataset\\images\\train --every 15

--video accepts a single video file OR a folder of videos (mp4/mov/avi/mkv).
--every N saves 1 of every N frames so consecutive near-duplicates don't flood
the set (at 30 fps, --every 15 ≈ 2 frames/sec).
"""
import argparse
import sys
from pathlib import Path

import cv2

VIDEO_EXT = {".mp4", ".mov", ".avi", ".mkv", ".m4v"}


def iter_videos(p: Path):
    if p.is_dir():
        for f in sorted(p.iterdir()):
            if f.suffix.lower() in VIDEO_EXT:
                yield f
    elif p.suffix.lower() in VIDEO_EXT:
        yield p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True, help="video file or folder of videos")
    ap.add_argument("--out", default="dataset/images/train", help="frame output dir")
    ap.add_argument("--every", type=int, default=15, help="save 1 of every N frames")
    args = ap.parse_args()

    src = Path(args.video)
    if not src.exists():
        sys.exit(f"Not found: {src}")

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    videos = list(iter_videos(src))
    if not videos:
        sys.exit(f"No videos ({', '.join(sorted(VIDEO_EXT))}) found at {src}")

    total = 0
    for vid in videos:
        cap = cv2.VideoCapture(str(vid))
        if not cap.isOpened():
            print(f"skip (cannot open): {vid.name}")
            continue
        i = saved = 0
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if i % args.every == 0:
                cv2.imwrite(str(out / f"{vid.stem}_{i:05d}.jpg"), frame)
                saved += 1
            i += 1
        cap.release()
        print(f"{vid.name}: {saved} frames")
        total += saved

    print(f"Done. {total} frames -> {out}")


if __name__ == "__main__":
    main()
