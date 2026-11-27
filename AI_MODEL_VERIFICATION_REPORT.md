# PikVaidya AI — AI Model Verification Report

**Report Date:** November 27, 2026  
**Verification Method:** Empirical checkpoint inspection, `scripts/audit_evidence_dump.json`, `test_metrics.json` files  
**System Stage:** Pre-Field Staging *(NOT approved for unsupervised field production)*

---

## 1. Executive Summary

This report documents the verified AI/ML model artifacts, their measured accuracies, dataset provenance, and known limitations. **All metrics are sourced from actual test runs** recorded in `test_metrics.json` files and `scripts/audit_evidence_dump.json` — none are fabricated or assumed from documentation.

> [!IMPORTANT]
> The Tomato model (68.75%) and Sugarcane model (76.35%) are **below clinical field deployment thresholds**. The Onion model (98.62%) is production-ready for field evaluation. The Crop Detector (99.67%) was evaluated on a small leaked split and needs re-evaluation.

---

## 2. Model Inventory

### 2.1 Crop Detector (Gate Model)

| Property | Value |
|:---|:---|
| **Architecture** | MobileNetV3-Small |
| **Checkpoint** | `models/crop_detector/crop_detector.pth` (3.84 MB) |
| **Parameters** | 928,739 params + 12,146 buffers = 940,885 total |
| **Classes** | 3 (sugarcane, tomato, onion) |
| **Test Accuracy** | **99.67%** on 300 samples |
| **ONNX Export** | Not exported (`onnx_exists: false`) |

**Per-Class Metrics:**

| Class | Precision | Recall | F1 Score | Support |
|:---|:---:|:---:|:---:|:---:|
| Sugarcane | 1.000 | 0.990 | 0.995 | 100 |
| Tomato | 1.000 | 1.000 | 1.000 | 100 |
| Onion | 0.990 | 1.000 | 0.995 | 100 |

> [!WARNING]
> **Leaked Split Caveat:** Evaluated on a small 300-sample split with potential data leakage. No explicit OOD negative class. Needs re-evaluation on a strictly deduplicated, non-leaked split plus an OOD negative dataset (non-target crops, abiotic stresses, clutter).

### 2.2 Sugarcane Pathology Model (Primary)

| Property | Value |
|:---|:---|
| **Architecture** | EfficientNet-B0 |
| **Checkpoint** | `models/sugarcane/efficientnet_b0/pipeline_trained/best_model.pth` (19.7 MB) |
| **Parameters** | 4,426,113 params + 44,626 buffers = 4,470,739 total |
| **Classes** | 5 (Healthy, Mosaic, RedRot, Rust, Yellow) |
| **Test Accuracy** | **76.35%** on 351 deduplicated samples |
| **Macro F1** | 0.7649 |
| **Misclassifications** | 83 of 351 |
| **Calibration** | T = 1.0 (uncalibrated) |
| **ONNX** | FP32 ✅ + INT8 ✅ |

**Per-Class Metrics:**

| Class | Precision | Recall | F1 Score | Support |
|:---|:---:|:---:|:---:|:---:|
| Healthy | 0.838 | 0.792 | 0.814 | 72 |
| Mosaic | 0.707 | 0.719 | 0.713 | 57 |
| **RedRot** | **0.641** | 0.747 | 0.690 | 79 |
| Rust | 0.797 | 0.868 | 0.831 | 68 |
| Yellow | 0.881 | 0.693 | 0.776 | 75 |

**Confusion Matrix:**

|  | Healthy | Mosaic | RedRot | Rust | Yellow |
|:---|:---:|:---:|:---:|:---:|:---:|
| **Healthy** | 57 | 7 | 6 | 1 | 1 |
| **Mosaic** | 5 | 41 | 8 | 1 | 2 |
| **RedRot** | 4 | 3 | 59 | 10 | 3 |
| **Rust** | 1 | 2 | 5 | 59 | 1 |
| **Yellow** | 1 | 5 | 14 | 3 | 52 |

> [!CAUTION]
> **Field Deployment Blocker:** Previous historical accuracy was 93.95% on a non-deduplicated split (Δ = −17.6% after proper deduplication). RedRot precision (0.641) is especially low. Needs field-image retraining on expanded deduplicated smartphone captures.

### 2.3 Sugarcane MobileNetV3-Large (Alternative Backbone)

| Property | Value |
|:---|:---|
| **Checkpoint** | `models/sugarcane/mobilenet_v3/pipeline_trained/best_model.pth` |
| **Parameters** | 3,374,773 + 26,367 = 3,401,140 total |
| **Test Metrics** | `null` (no held-out test recorded) |
| **Validation Only** | val_acc 88.70%, val_macro_f1 0.8831 (1 epoch) |
| **Status** | **IMPLEMENTED BUT NOT VERIFIED** |

### 2.4 Tomato Pathology Model

| Property | Value |
|:---|:---|
| **Architecture** | MobileNetV3-Large |
| **Checkpoint** | `models/tomato/mobilenet_v3/best_model.pth` |
| **Parameters** | 3,376,058 + 26,367 = 3,402,425 total |
| **Classes** | 10 |
| **Test Accuracy** | **68.75%** on 400 PlantVillage studio samples |
| **Macro F1** | 0.6694 |
| **Misclassifications** | 125 of 400 |
| **Calibration** | T* = 0.835 (ECE improved 0.1059 → 0.0530) |
| **ONNX** | FP32 ✅ + INT8 ✅ |

**Disease Classes:** Bacterial_spot, Early_blight, Healthy, Late_blight, Leaf_Mold, Mosaic_virus, Septoria_leaf_spot, Spider_mites, Target_Spot, Yellow_Leaf_Curl_Virus

> [!CAUTION]
> **Field Deployment Blocker:** Trained on PlantVillage studio backgrounds, not field photographs. Needs smartphone field capture retraining and recalibration.

### 2.5 Onion Pathology Model

| Property | Value |
|:---|:---|
| **Architecture** | MobileNetV3-Large |
| **Checkpoint** | `models/onion/mobilenet_v3/best_model.pth` (13.08 MB) |
| **Parameters** | 3,374,516 + 26,367 = 3,400,883 total |
| **Classes** | 4 (healthy, iris_yellow_virus, purple_blotch, stemphylium_blight) |
| **Test Accuracy** | **98.62%** on 797 parent-grouped unseen samples |
| **Macro F1** | 0.9885 |
| **Calibration** | T* = 1.3047 |
| **Average Latency** | 22.41 ms (PyTorch) |
| **ONNX** | FP32 ✅ + INT8 ✅ |

**Per-Class Metrics:**

| Class | Precision | Recall | F1 Score | Support |
|:---|:---:|:---:|:---:|:---:|
| Healthy | 0.984 | 0.972 | 0.978 | 253 |
| Iris Yellow Virus | 0.974 | 0.983 | 0.979 | 232 |
| Purple Blotch | 1.000 | 1.000 | 1.000 | 115 |
| Stemphylium Blight | 0.995 | 1.000 | 0.997 | 197 |

> [!TIP]
> **Production-Ready:** This model meets field evaluation thresholds with strong per-class performance. The parent-grouped unseen test split provides reliable generalization evidence.

---

## 3. OOD Detection & Safety Gates

### 3.1 Crop-Level OOD (`crop_detector.py`)

`identify_crop_with_ood()` applies a 3-gate check:

| Gate | Threshold | Action |
|:---|:---|:---|
| Confidence | < 0.55 | Reject as `"unknown"` |
| Normalized Entropy | > 0.85 | Reject as `"unknown"` |
| Top1 − Top2 Margin | < 0.15 | Reject as `"unknown"` |

Unknown crops return a safe "unsupported crop" notice. **Images are never force-classified** into a supported crop.

### 3.2 Foliar Presence Validation (`segmentation_service.py`)

| Check | Threshold |
|:---|:---|
| HSV green plant-matter | ≥ 8% of pixels |
| ExG vegetation index | ≥ 4% of pixels |
| Center-50% foliar presence | ≥ 5% of center crop |

Non-foliar images (humans, animals, objects) are rejected before model inference.

---

## 4. Honest Severity Policy

`get_honest_severity()` in `segmentation_service.py` returns:

| Prediction | Severity Output | Reason |
|:---|:---|:---|
| Healthy | `HEALTHY (0.0%)` | Deterministic |
| Diseased / Uncertain | `UNAVAILABLE` (`affected_area_percentage = None`) | No ground-truth pixel-level lesion segmentation masks exist |

> [!NOTE]
> This is a **deliberate safety decision**. Fabricating severity percentages without validated segmentation masks would be clinically irresponsible. The system tags this as `UNVALIDATED_NO_SEGMENTATION_MASKS`.

---

## 5. Grad-CAM Explainability

- **Method:** Backprop gradients extracted from final convolutional layer of each model
- **Output:** Normalized heatmap overlaid on original image as PNG
- **Storage:** `uploads/diagnostics/YYYY-MM/<uuid4_hex>.png`
- **Purpose:** Visual explanation showing which leaf regions drove the disease prediction

---

## 6. Dataset Provenance

| Crop | Source | Train Samples (approx.) | Test Samples | Deduplication | Quality |
|:---|:---|:---:|:---:|:---|:---|
| Sugarcane | Field collection | ~1,400 | 351 | Perceptual hash deduplication | Field photos |
| Tomato | PlantVillage | ~4,000 | 400 | Standard split | Studio images (NOT field) |
| Onion | Field + web | ~3,200 | 797 | Parent-grouped unseen split | Mixed quality |
| Crop Detector | Mixed | ~900 | 300 | Small leaked split | Mixed sources |

---

## 7. Unsupported Crops

| Crop | Local Images | Status |
|:---|:---:|:---|
| Cotton | 0 | Explicitly rejected via `UnsupportedCropError` / OOD check |
| Soybean | 0 (healthy-only in archive) | Explicitly rejected; training would yield 100% false-healthy bias |

---

## 8. ONNX Export Summary

| Model | FP32 ONNX | INT8 ONNX | Root INT8 Copy |
|:---|:---:|:---:|:---|
| Crop Detector | ❌ | ❌ | — |
| Sugarcane EfficientNet-B0 | ✅ | ✅ | `models/sugarcane_mobilenetv3_int8.onnx` |
| Tomato MobileNetV3-Large | ✅ | ✅ | `models/tomato_mobilenetv3_int8.onnx` |
| Onion MobileNetV3-Large | ✅ | ✅ | `models/onion_mobilenetv3_large_int8.onnx` |

---

## 9. Confidence Calibration

| Model | Temperature (T*) | ECE Before | ECE After | Method |
|:---|:---:|:---:|:---:|:---|
| Sugarcane | 1.0 | — | — | Uncalibrated |
| Tomato | 0.835 | 0.1059 | 0.0530 | Platt Temperature Scaling |
| Onion | 1.3047 | — | — | Platt Temperature Scaling |
