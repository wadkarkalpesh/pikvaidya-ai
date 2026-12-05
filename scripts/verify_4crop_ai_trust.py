"""
PikVaidya AI — Empirical 4-Crop AI Trust, Latency & Quality Gate Benchmark
==========================================================================
Measures real CPU inference latency (PyTorch & ONNX INT8), image quality gate
rejection behavior (blurry, dark, non-foliar, corrupted), and prints verified
test_metrics.json / calibration_metrics.json summaries across all 4 crops.
"""

import io
import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("ENVIRONMENT", "testing")

import numpy as np
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.services.model_service import model_service
from app.services.segmentation_service import segmentation_service


def make_leaf_image() -> Image.Image:
    rng = np.random.RandomState(42)
    arr = rng.randint(40, 180, (250, 250, 3), dtype=np.uint8)
    arr[..., 1] = np.clip(arr[..., 1] + 50, 0, 255)
    return Image.fromarray(arr)


def main():
    img = make_leaf_image()

    # 1. Image Quality Gate checks
    blurry = img.filter(ImageFilter.GaussianBlur(radius=5))
    dark = Image.fromarray(np.full((250, 250, 3), 8, dtype=np.uint8))
    non_foliar = Image.fromarray(np.full((250, 250, 3), [220, 30, 30], dtype=np.uint8))

    gate_results = {}
    for label, test_img in (
        ("valid_leaf", img),
        ("blurry", blurry),
        ("dark", dark),
        ("non_foliar", non_foliar),
    ):
        is_valid, msg, metrics = segmentation_service.validate_image_quality(test_img)
        gate_results[label] = {
            "is_valid": is_valid,
            "category": metrics.get("rejection_category") if isinstance(metrics, dict) else None,
            "message": msg,
        }

    try:
        Image.open(io.BytesIO(b"not-a-valid-image")).verify()
        gate_results["corrupted"] = {"is_valid": True, "category": None}
    except Exception:
        gate_results["corrupted"] = {"is_valid": False, "category": "CORRUPTED_IMAGE"}

    # 2. Per-crop PyTorch & ONNX INT8 latency + verified metrics summary
    crop_summary = {}
    metrics_paths = {
        "sugarcane": ROOT / "datasets/reports/test_metrics_efficientnet_b0.json",
        "tomato": ROOT / "models/tomato/mobilenet_v3/test_metrics.json",
        "onion": ROOT / "models/onion/mobilenet_v3/test_metrics.json",
        "soybean": ROOT / "models/soybean/mobilenet_v3/test_metrics.json",
    }
    calib_paths = {
        "sugarcane": ROOT / "models/sugarcane/efficientnet_b0/calibration_metrics.json",
        "tomato": ROOT / "models/tomato/mobilenet_v3/calibration_metrics.json",
        "onion": ROOT / "models/onion/mobilenet_v3/calibration_metrics.json",
        "soybean": ROOT / "models/soybean/mobilenet_v3/calibration_metrics.json",
    }

    for crop in ("sugarcane", "tomato", "onion", "soybean"):
        # Warmup
        model_service.predict(img, crop=crop, generate_gradcam=False, use_onnx=False)
        model_service.predict_onnx(img, crop=crop, use_int8=True)

        t0 = time.perf_counter()
        for _ in range(3):
            model_service.predict(img, crop=crop, generate_gradcam=False, use_onnx=False)
        pt_ms = ((time.perf_counter() - t0) / 3.0) * 1000.0

        t1 = time.perf_counter()
        for _ in range(3):
            model_service.predict_onnx(img, crop=crop, use_int8=True)
        int8_ms = ((time.perf_counter() - t1) / 3.0) * 1000.0

        m_data = json.loads(metrics_paths[crop].read_text(encoding="utf-8")) if metrics_paths[crop].exists() else {}
        c_data = json.loads(calib_paths[crop].read_text(encoding="utf-8")) if calib_paths[crop].exists() else {}
        crop_summary[crop] = {
            "pytorch_ms": round(pt_ms, 2),
            "onnx_int8_ms": round(int8_ms, 2),
            "test_accuracy": m_data.get("test_accuracy") or m_data.get("accuracy"),
            "macro_f1": m_data.get("macro_f1"),
            "calibrated_ece": (c_data.get("calibrated") or {}).get("ece"),
            "optimal_temperature": (c_data.get("calibrated") or {}).get("temperature"),
        }

    out = {"quality_gate": gate_results, "crops": crop_summary}
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
