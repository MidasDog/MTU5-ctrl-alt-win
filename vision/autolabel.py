#!/usr/bin/env python3
"""
Step 2 of the dataset pipeline: auto-label frames with YOLOE text prompts.

YOLOE is open-vocabulary — you tell it class names in plain text and it draws
boxes with NO training. We use it here ONLY as a labeling assistant (it is never
deployed; master doc §3). Output is YOLO-format labels + a data.yaml ready to
fine-tune yolo26n.

>>> These are DRAFT labels, not ground truth. <<<
Always eyeball the previews and fix mistakes (delete bad boxes / images, or clean
in Roboflow) before training. Garbage labels => garbage model.

Run with the convert venv (first run downloads the YOLOE weights):
    convert\\Scripts\\python.exe vision\\autolabel.py --images dataset\\images\\train --out dataset --classes person,helmet,vest --preview
"""
import argparse
import shutil
import sys
from pathlib import Path

import cv2

IMG_EXT = {".jpg", ".jpeg", ".png", ".bmp"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--images", required=True, help="folder of frames to label")
    ap.add_argument("--out", default="dataset",
                    help="dataset root (writes images/train, labels/train, data.yaml)")
    ap.add_argument("--classes", default="person,helmet,vest",
                    help="class names = YOLOE text prompts, in order")
    ap.add_argument("--model", default="yoloe-11s-seg.pt",
                    help="YOLOE weights (use yoloe-11l-seg.pt for better recall)")
    ap.add_argument("--conf", type=float, default=0.25,
                    help="keep boxes above this confidence (lower = more, noisier)")
    ap.add_argument("--preview", action="store_true",
                    help="save annotated images to dataset/preview for QC")
    args = ap.parse_args()

    try:
        from ultralytics import YOLOE
    except ImportError:
        sys.exit("YOLOE not found in this ultralytics build. Upgrade:\n"
                 "  convert\\Scripts\\python.exe -m pip install -U ultralytics")

    names = [c.strip() for c in args.classes.split(",") if c.strip()]
    if not names:
        sys.exit("No classes given.")
    print(f"Classes (= prompts): {names}")

    images_dir = Path(args.images)
    imgs = [p for p in sorted(images_dir.iterdir()) if p.suffix.lower() in IMG_EXT]
    if not imgs:
        sys.exit(f"No images in {images_dir}")
    print(f"Found {len(imgs)} frames.")

    print(f"Loading {args.model} (downloads on first run)...")
    model = YOLOE(args.model)
    model.set_classes(names, model.get_text_pe(names))

    out = Path(args.out)
    target_images = out / "images" / "train"
    label_dir = out / "labels" / "train"
    target_images.mkdir(parents=True, exist_ok=True)
    label_dir.mkdir(parents=True, exist_ok=True)
    prev_dir = out / "preview"
    if args.preview:
        prev_dir.mkdir(parents=True, exist_ok=True)

    # Ultralytics finds labels by swapping 'images' -> 'labels' in the path, so the
    # frames must live under images/train. Copy them in if they aren't already.
    same_location = images_dir.resolve() == target_images.resolve()

    labeled = boxes_total = 0
    for img in imgs:
        res = model.predict(str(img), conf=args.conf, verbose=False)[0]
        lines = []
        if res.boxes is not None:
            for b in res.boxes:
                cid = int(b.cls)
                cx, cy, w, h = b.xywhn[0].tolist()
                lines.append(f"{cid} {cx:.6f} {cy:.6f} {w:.6f} {h:.6f}")

        dest_img = img if same_location else target_images / img.name
        if not same_location:
            shutil.copy2(img, dest_img)
        (label_dir / f"{dest_img.stem}.txt").write_text("\n".join(lines))

        boxes_total += len(lines)
        labeled += 1 if lines else 0
        if args.preview:
            cv2.imwrite(str(prev_dir / img.name), res.plot())

    yaml = out / "data.yaml"
    yaml.write_text(
        f"path: {out.resolve().as_posix()}\n"
        "train: images/train\n"
        "val: images/train\n"
        "names:\n" + "".join(f"  {i}: {n}\n" for i, n in enumerate(names))
    )

    print(f"\nLabeled {labeled}/{len(imgs)} images ({boxes_total} boxes).")
    print(f"  labels:   {label_dir}")
    if args.preview:
        print(f"  previews: {prev_dir}   <-- REVIEW THESE before training")
    print(f"  data.yaml: {yaml}")
    print("\nNEXT (do this on a GPU, e.g. Google Colab — CPU training is very slow):")
    print(f"  yolo detect train model=yolo26n.pt data={yaml.as_posix()} epochs=80 imgsz=640")


if __name__ == "__main__":
    main()
