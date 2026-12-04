#!/usr/bin/env python3
"""
PikVaidya AI — Reproducible Soybean Foliar Pathology Training & Calibration
===========================================================================
Trains MobileNetV3-Large on deduplicated, stratified `datasets/processed/soybean/`
(Caterpillar, Diabrotica_speciosa, Healthy), evaluates on held-out test set,
calibrates temperature T* + ECE, and exports ONNX FP32 + INT8.
"""

import csv
import json
import os
import sys
import time
from pathlib import Path

os.environ["ENVIRONMENT"] = "development"
os.environ["SECRET_KEY"] = "train-soybean-development-key-32-chars"

import numpy as np
import onnx
import onnxruntime as ort
from onnxruntime.quantization import quantize_dynamic, QuantType
import torch
import torch.nn as nn
from torch.utils.data import DataLoader

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from src.data.dataset import SugarcaneDataset, get_transforms
from src.training.models import build_model
from src.training.train_pipeline import set_seed, calculate_class_weights
from src.evaluation.metrics import compute_classification_metrics
from src.evaluation.calibration import run_full_calibration_pipeline

PROC_DIR = PROJECT_ROOT / "datasets" / "processed" / "soybean"
OUT_DIR = PROJECT_ROOT / "models" / "soybean" / "mobilenet_v3"


def main():
    set_seed(42)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    device = torch.device("cpu")

    train_ds = SugarcaneDataset(PROC_DIR / "train_manifest.csv", transform=get_transforms("train", 224))
    val_ds = SugarcaneDataset(PROC_DIR / "val_manifest.csv", transform=get_transforms("val", 224))
    test_ds = SugarcaneDataset(PROC_DIR / "test_manifest.csv", transform=get_transforms("test", 224))

    mapping = json.loads((PROC_DIR / "class_mapping.json").read_text(encoding="utf-8"))
    (OUT_DIR / "class_mapping.json").write_text(json.dumps(mapping, indent=2), encoding="utf-8")
    num_classes = len(mapping["idx_to_class"])
    class_names = [mapping["idx_to_class"][str(i)] for i in range(num_classes)]

    train_loader = DataLoader(train_ds, batch_size=32, shuffle=True, num_workers=0)
    val_loader = DataLoader(val_ds, batch_size=32, shuffle=False, num_workers=0)
    test_loader = DataLoader(test_ds, batch_size=32, shuffle=False, num_workers=0)

    model = build_model("mobilenet_v3", num_classes=num_classes, pretrained=True).to(device)
    weights = calculate_class_weights(train_ds, num_classes).to(device)
    criterion = nn.CrossEntropyLoss(weight=weights, label_smoothing=0.1)

    # Stage 1: freeze backbone, train classifier head (2 epochs)
    for p in model.features.parameters():
        p.requires_grad = False
    optimizer = torch.optim.AdamW(model.classifier.parameters(), lr=1e-3, weight_decay=1e-4)

    best_val_acc = -1.0
    best_state = None
    epochs_total = 4

    for epoch in range(1, epochs_total + 1):
        if epoch == 3:
            # Stage 2: unfreeze last 3 blocks for fine-tuning
            for p in model.features[-3:].parameters():
                p.requires_grad = True
            optimizer = torch.optim.AdamW(
                [p for p in model.parameters() if p.requires_grad], lr=2e-4, weight_decay=1e-4
            )

        model.train()
        t0 = time.time()
        for imgs, labels, _ in train_loader:
            imgs, labels = imgs.to(device), labels.to(device)
            optimizer.zero_grad()
            loss = criterion(model(imgs), labels)
            loss.backward()
            optimizer.step()

        model.eval()
        val_preds, val_true = [], []
        with torch.no_grad():
            for imgs, labels, _ in val_loader:
                preds = torch.argmax(model(imgs.to(device)), dim=1)
                val_preds.extend(preds.cpu().tolist())
                val_true.extend(labels.tolist())
        val_acc = sum(1 for a, b in zip(val_preds, val_true) if a == b) / max(len(val_true), 1)
        print(f"Epoch {epoch}/{epochs_total} | val_acc={val_acc:.4f} | elapsed={time.time()-t0:.1f}s", flush=True)
        if val_acc > best_val_acc:
            best_val_acc = val_acc
            best_state = {k: v.cpu().clone() for k, v in model.state_dict().items()}

    model.load_state_dict(best_state)
    model.eval()

    # Evaluate on held-out test set
    y_true, y_pred = [], []
    with torch.no_grad():
        for imgs, labels, _ in test_loader:
            preds = torch.argmax(model(imgs.to(device)), dim=1)
            y_pred.extend(preds.cpu().tolist())
            y_true.extend(labels.tolist())

    metrics = compute_classification_metrics(y_true, y_pred, class_names=class_names)
    metrics["model_architecture"] = "MobileNetV3-Large"
    metrics["test_samples"] = len(y_true)
    (OUT_DIR / "test_metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")

    with open(OUT_DIR / "confusion_matrix.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["true\\pred"] + class_names)
        for cls_name, row in zip(class_names, metrics["confusion_matrix"]):
            w.writerow([cls_name] + row)

    # Calibrate temperature T* + ECE
    cal = run_full_calibration_pipeline(model, val_loader, test_loader, device, output_dir=OUT_DIR)
    t_star = float(cal["optimal_temperature"])

    torch.save({
        "state_dict": best_state,
        "class_mapping": mapping,
        "temperature": t_star,
        "val_accuracy": best_val_acc,
        "test_accuracy": metrics["accuracy"],
        "macro_f1": metrics["macro_f1"],
    }, OUT_DIR / "best_model.pth")

    # Export ONNX FP32 + INT8
    dummy = torch.randn(1, 3, 224, 224)
    onnx_fp32 = OUT_DIR / "model.onnx"
    onnx_int8 = OUT_DIR / "model_int8.onnx"
    torch.onnx.export(
        model, dummy, str(onnx_fp32),
        export_params=True, opset_version=18, do_constant_folding=True,
        input_names=["input"], output_names=["output"],
        dynamic_axes={"input": {0: "batch_size"}, "output": {0: "batch_size"}},
        dynamo=False,
    )
    onnx.checker.check_model(onnx.load(str(onnx_fp32)))
    quantize_dynamic(
        model_input=str(onnx_fp32),
        model_output=str(onnx_int8),
        op_types_to_quantize=["MatMul", "Gemm"],
        weight_type=QuantType.QInt8,
        per_channel=True,
    )
    print("SOYBEAN MODEL COMPLETE:", json.dumps({
        "test_accuracy": metrics["accuracy"],
        "macro_f1": metrics["macro_f1"],
        "optimal_temperature": t_star,
        "calibrated_ece": cal["calibrated"]["ece"],
    }, indent=2), flush=True)


if __name__ == "__main__":
    main()
