#!/usr/bin/env python3
"""
Review auto-labeled frames and drop the bad ones — no Roboflow needed.

Auto-labels from autolabel.py are drafts; this lets you flip through them fast and
reject mistakes before training. Rejected frames + their labels are MOVED to a
rejected/ folder (not hard-deleted), so it's reversible.

Run with the convert venv:
    convert\\Scripts\\python.exe vision\\review_labels.py --dataset dataset\\mine

Keys:
    d / -> / space  next frame (keep)
    a / <-          previous frame
    x / Delete      reject this frame (move image + label to rejected\\)
    q / Esc         quit
"""
import argparse
import shutil
import sys
from pathlib import Path

import cv2

IMG_EXT = {".jpg", ".jpeg", ".png", ".bmp"}
COLORS = [(255, 170, 60), (90, 220, 120), (200, 120, 255),
          (120, 200, 255), (255, 120, 170), (120, 255, 220)]


def load_class_names(dataset: Path) -> dict:
    """Parse 'names:' from data.yaml without a yaml dependency."""
    yaml = dataset / "data.yaml"
    names: dict[int, str] = {}
    if not yaml.exists():
        return names
    in_names = False
    for line in yaml.read_text().splitlines():
        if line.strip().startswith("names:"):
            in_names = True
            continue
        if in_names:
            s = line.strip()
            if not s or not line.startswith(" "):
                break
            # expects "  0: person"
            if ":" in s:
                k, v = s.split(":", 1)
                try:
                    names[int(k.strip())] = v.strip()
                except ValueError:
                    break
    return names


def draw(img, label_path: Path, names: dict):
    h, w = img.shape[:2]
    n = 0
    if label_path.exists():
        for line in label_path.read_text().splitlines():
            p = line.split()
            if len(p) != 5:
                continue
            cid = int(float(p[0]))
            cx, cy, bw, bh = (float(x) for x in p[1:])
            x1, y1 = int((cx - bw / 2) * w), int((cy - bh / 2) * h)
            x2, y2 = int((cx + bw / 2) * w), int((cy + bh / 2) * h)
            color = COLORS[cid % len(COLORS)]
            cv2.rectangle(img, (x1, y1), (x2, y2), color, 2)
            tag = names.get(cid, str(cid))
            cv2.putText(img, tag, (x1 + 2, max(12, y1 - 4)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1, cv2.LINE_AA)
            n += 1
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default="dataset/mine",
                    help="dataset root containing images/train and labels/train")
    ap.add_argument("--split", default="train", help="split to review (default train)")
    args = ap.parse_args()

    root = Path(args.dataset)
    img_dir = root / "images" / args.split
    lbl_dir = root / "labels" / args.split
    if not img_dir.is_dir():
        sys.exit(f"No images at {img_dir}")

    imgs = [p for p in sorted(img_dir.iterdir()) if p.suffix.lower() in IMG_EXT]
    if not imgs:
        sys.exit(f"No images in {img_dir}")
    names = load_class_names(root)

    rej_img = root / "rejected" / "images"
    rej_lbl = root / "rejected" / "labels"
    rej_img.mkdir(parents=True, exist_ok=True)
    rej_lbl.mkdir(parents=True, exist_ok=True)

    print(f"{len(imgs)} frames. Keys: d/space=next  a=prev  x=reject  q=quit")
    i, rejected = 0, 0
    while 0 <= i < len(imgs):
        img_path = imgs[i]
        lbl_path = lbl_dir / f"{img_path.stem}.txt"
        img = cv2.imread(str(img_path))
        if img is None:
            i += 1
            continue
        n = draw(img, lbl_path, names)
        bar = f"[{i + 1}/{len(imgs)}]  {img_path.name}  boxes:{n}  rejected:{rejected}"
        cv2.rectangle(img, (0, 0), (img.shape[1], 26), (20, 20, 20), -1)
        cv2.putText(img, bar, (8, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.55,
                    (0, 220, 255), 1, cv2.LINE_AA)
        cv2.imshow("Review labels  (d=keep  a=prev  x=reject  q=quit)", img)

        k = cv2.waitKeyEx(0)
        if k in (ord("q"), 27):                       # q / Esc
            break
        elif k in (ord("a"), 2424832):                # a / left arrow
            i = max(0, i - 1)
        elif k in (ord("x"), 3014656, 0x2E):          # x / Delete
            shutil.move(str(img_path), str(rej_img / img_path.name))
            if lbl_path.exists():
                shutil.move(str(lbl_path), str(rej_lbl / lbl_path.name))
            imgs.pop(i)
            rejected += 1
            if i >= len(imgs):
                break
        else:                                          # d / space / right / anything
            i += 1

    cv2.destroyAllWindows()
    print(f"Done. Rejected {rejected} frame(s) -> {root / 'rejected'}")
    print(f"Remaining for training: {len(imgs)}")


if __name__ == "__main__":
    main()
