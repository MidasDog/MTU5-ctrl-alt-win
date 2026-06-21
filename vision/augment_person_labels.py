#!/usr/bin/env python3
"""
Fix the dataset's weak 'Person' class by letting stock yolo26n re-label the people.

The Roboflow PPE set is head/PPE-centric: ~29k Hardhat labels but only ~1k Person.
A single combined model (the OAK target) trained on that detects people poorly. Stock
yolo26n.pt, however, is an excellent COCO person detector. So we use it as a TEACHER:
run it over every dataset image, take its 'person' boxes, and merge them into the
existing label files as class 11 (Person) — keeping all the gear labels intact. Then a
retrain produces ONE network strong at both person and gear.

This edits labels IN PLACE but first backs up each split's labels/ to labels.orig/
(the dataset is gitignored + re-downloadable, so this is safe and reversible).

Run with the convert venv AFTER training has freed the GPU:
    convert\\Scripts\\python.exe vision\\augment_person_labels.py --preview
    convert\\Scripts\\python.exe vision\\augment_person_labels.py          # do it for real

--preview only reports how many person boxes WOULD be added (writes nothing).
"""
import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PERSON_CLASS_ID = 11          # 'Person' index in dataset/ppe-public/data.yaml
IMG_EXT = {".jpg", ".jpeg", ".png", ".bmp"}


def to_xyxy(cx, cy, w, h):
    return (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)


def iou(a, b):
    ax1, ay1, ax2, ay2 = to_xyxy(*a)
    bx1, by1, bx2, by2 = to_xyxy(*b)
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    if inter <= 0:
        return 0.0
    area_a = (ax2 - ax1) * (ay2 - ay1)
    area_b = (bx2 - bx1) * (by2 - by1)
    return inter / (area_a + area_b - inter)


def existing_person_boxes(label_path: Path):
    """Return list of (cx,cy,w,h) for class-11 lines already in the label file."""
    boxes = []
    if label_path.exists():
        for line in label_path.read_text().splitlines():
            p = line.split()
            if len(p) == 5 and int(float(p[0])) == PERSON_CLASS_ID:
                boxes.append(tuple(float(x) for x in p[1:]))
    return boxes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default=str(ROOT / "dataset" / "ppe-public"),
                    help="dataset root containing train/ and valid/")
    ap.add_argument("--splits", default="train,valid", help="comma list of splits to label")
    ap.add_argument("--model", default=str(ROOT / "yolo26n.pt"),
                    help="the person-expert weights (stock yolo26n.pt)")
    ap.add_argument("--conf", type=float, default=0.35,
                    help="min confidence to accept a person box")
    ap.add_argument("--iou-dedup", type=float, default=0.5,
                    help="skip a new box overlapping an existing Person box above this IoU")
    ap.add_argument("--device", default="0", help="0 for GPU, cpu otherwise")
    ap.add_argument("--preview", action="store_true",
                    help="report counts only; write nothing and make no backup")
    args = ap.parse_args()

    try:
        from ultralytics import YOLO
    except ImportError:
        sys.exit("ultralytics not found. Use the convert venv:\n"
                 "  convert\\Scripts\\python.exe vision\\augment_person_labels.py")

    model = YOLO(args.model)
    person_idx = next((i for i, n in model.names.items() if n == "person"), None)
    if person_idx is None:
        sys.exit(f"{Path(args.model).name} has no 'person' class — wrong model.")
    print(f"Teacher: {Path(args.model).name}  (person idx {person_idx})")

    root = Path(args.dataset)
    total_added = total_imgs = total_skipped = 0

    for split in (s.strip() for s in args.splits.split(",") if s.strip()):
        img_dir = root / split / "images"
        lbl_dir = root / split / "labels"
        if not img_dir.is_dir():
            print(f"skip '{split}': no {img_dir}")
            continue

        # one-time backup so the original Roboflow labels are always recoverable
        backup = root / split / "labels.orig"
        if not args.preview and not backup.exists():
            shutil.copytree(lbl_dir, backup)
            print(f"backed up {lbl_dir}  ->  {backup}")

        imgs = [p for p in sorted(img_dir.iterdir()) if p.suffix.lower() in IMG_EXT]
        print(f"[{split}] {len(imgs)} images...")

        for img in imgs:
            lbl = lbl_dir / f"{img.stem}.txt"
            have = existing_person_boxes(lbl)
            res = model.predict(str(img), classes=[person_idx], conf=args.conf,
                                device=args.device, verbose=False)[0]
            new_lines = []
            if res.boxes is not None:
                for b in res.boxes:
                    box = tuple(b.xywhn[0].tolist())
                    if any(iou(box, e) >= args.iou_dedup for e in have):
                        total_skipped += 1
                        continue
                    have.append(box)
                    new_lines.append(
                        f"{PERSON_CLASS_ID} {box[0]:.6f} {box[1]:.6f} {box[2]:.6f} {box[3]:.6f}")

            if new_lines and not args.preview:
                with lbl.open("a") as f:
                    if lbl.stat().st_size > 0:
                        f.write("\n")
                    f.write("\n".join(new_lines))
            total_added += len(new_lines)
            total_imgs += 1

    verb = "would add" if args.preview else "added"
    print(f"\nDone. {verb} {total_added} person boxes across {total_imgs} images "
          f"({total_skipped} skipped as duplicates).")
    if args.preview:
        print("Preview only — nothing written. Re-run without --preview to apply.")
    else:
        print("Now retrain from yolo26n on the augmented set (output e.g. ppe_oak.pt).")


if __name__ == "__main__":
    main()
