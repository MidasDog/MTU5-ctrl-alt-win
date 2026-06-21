#!/usr/bin/env python3
"""
Train the deployable PPE model: one yolo26n network that detects person + gear
together (the shape the OAK-1 needs — the Myriad X can't run two nets).

This trains on the Roboflow "PPE Combined" dataset (14 classes). We keep all 14
classes for training signal but only *enforce* Person / Hardhat / Safety Vest at
inference (see run_webcam_vision.py --ppe-classes). Base weights are yolo26n.pt so
the result matches the OAK conversion spike.

Run with the convert venv (has CUDA torch + ultralytics). It's a long run, so launch
it in the background:
    convert\\Scripts\\python.exe vision\\train_ppe.py

best.pt is rewritten on every val-mAP improvement and last.pt every epoch, so the run
can be stopped early and still leave a usable checkpoint. On completion this copies
the best weights to the project root as ppe_trained.pt.
"""
import shutil
import sys
from pathlib import Path
import torch
from ultralytics import YOLO

ROOT = Path(__file__).resolve().parent.parent
BASE_MODEL = Path(r"C:\Users\dhana\WorkProjects\ctrl-alt-win\runs\detect\ppe\weights\best.pt")
DATA_YAML = ROOT / "dataset" / "ppe-public" / "data.yaml"
OUTPUT_WEIGHTS = ROOT / "ppe_trained.pt"

# Hyperparameters agreed with the user: balanced quality on an RTX 4060 (8 GB).
EPOCHS = 30
PATIENCE = 20        # early-stop if val mAP plateaus for this many epochs
BATCH = 16
IMGSZ = 640
DEVICE = 0           # the 4060; set to "cpu" only as a last resort


def main():
    if not BASE_MODEL.exists():
        sys.exit(f"Base model not found: {BASE_MODEL}")
    if not DATA_YAML.exists():
        sys.exit(f"data.yaml not found: {DATA_YAML}")

    if not torch.cuda.is_available():
        print("WARNING: CUDA not available — training would fall back to CPU (very slow).")
        print("Fix the convert venv's torch before continuing. Aborting.")
        sys.exit(1)
    print(f"GPU: {torch.cuda.get_device_name(0)}  (torch {torch.__version__})")

    print(f"Base model: {BASE_MODEL.name}")
    print(f"Dataset:    {DATA_YAML}")
    print(f"Config:     epochs={EPOCHS} patience={PATIENCE} batch={BATCH} "
          f"imgsz={IMGSZ} device={DEVICE}")

    model = YOLO(str(BASE_MODEL))
    results = model.train(
        data=str(DATA_YAML),
        batch=0.8,
        epochs=EPOCHS,
        patience=PATIENCE,
        imgsz=IMGSZ,
        device=DEVICE,
        project=str(ROOT / "runs" / "detect"),
        name="ppe",
        exist_ok=False,
        fraction=0.8,
        resume=False,
        
        cls=1.5,
        translate=0.5,
        scale=0.7,
        shear=90,
        perspective=5e-4,
        erasing=0.0
    )

    # results.save_dir points at runs/detect/ppe[N]; best.pt lives under weights/.
    best = Path(results.save_dir) / "weights" / "best.pt"
    if not best.exists():
        sys.exit(f"Training finished but best.pt not found at {best}")
    shutil.copy2(best, OUTPUT_WEIGHTS)

    print("\n=== DONE ===")
    print(f"Best weights: {best}")
    print(f"Copied to:    {OUTPUT_WEIGHTS}")
    print("\nSmoke-test on the webcam (single-model PPE mode):")
    print('  convert\\Scripts\\python.exe vision\\run_webcam_vision.py '
          '--model ppe_trained.pt --ppe --ppe-classes Hardhat,"Safety Vest"')


if __name__ == "__main__":
    main()
