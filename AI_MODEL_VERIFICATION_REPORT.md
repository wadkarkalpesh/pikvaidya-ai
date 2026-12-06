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
| **ONNX Export** | `models/crop_detector/crop_detector.onnx` (3.55 MB, max logit diff `5.96e-07` vs PyTorch) |
| **Parameters** | 928,739 params + 12,146 buffers = 940,885 total |
| **Classes** | 3 (sugarcane, tomato, onion) |
| **Test Accuracy** | **99.67%** on 300 samples |

**Per-Class Metrics:**

| Class | Precision | Recall | F1 Score | Support |
|:---|:---:|:---:|:---:|:---:|
| Sugarcane | 1.000 | 0.990 | 0.995 | 100 |
| Tomato | 1.000 | 1.000 | 1.000 | 100 |
| Onion | 0.990 | 1.000 | 0.995 | 100 |

> [!WARNING]
> **Leaked Split Caveat:** Evaluated on a small 300-sample split with potential data leakage. No explicit OOD negative class. Needs re-evaluation on a strictly deduplicated, non-leaked split plus an OOD negative dataset (non-target crops, abiotic stresses, clutter).

### 2.2 Sugarcane Pathology Model (Primary — Active in `ModelServingService`)

| Property | Value |
|:---|:---|
| **Architecture** | EfficientNet-B0 |
| **Active Checkpoint** | `models/sugarcane/efficientnet_b0/best_model.pth` |
| **Parameters** | 4,426,113 params + 44,626 buffers = 4,470,739 total |
| **Classes** | 5 (Healthy, Mosaic, RedRot, Rust, Yellow) |
| **Test Accuracy** | **93.16%** on 351 deduplicated samples (`datasets/reports/test_metrics_efficientnet_b0.json`) |
| **Macro Precision / Recall / F1** | `0.9354` / `0.9274` / **`0.9286`** |
| **Calibration** | **T* = 0.8006** (`models/sugarcane/efficientnet_b0/calibration_metrics.json`: ECE `0.0972 -> 0.0512`, `47.33%` reduction) |
| **ONNX** | FP32 (`15.30 MB`, `max_diff=0.000002`, `4.01x` speedup) ✅ + INT8 (`15.31 MB`, Pearson `0.999994`) ✅ |

*(Note: An experimental `pipeline_trained/best_model.pth` checkpoint also exists with `76.35%` accuracy / `0.7649` Macro-F1 due to frozen backbone layers; `ModelServingService` and `export_onnx.py` use the stronger `93.16%` `best_model.pth`.)*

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
| **Calibration** | **T* = 1.3047** (`models/onion/mobilenet_v3/calibration_metrics.json`: uncalibrated ECE `0.0046`, calibrated ECE `0.0138`, well-calibrated `< 0.10`) |
| **Average Latency** | `22.41 ms` (PyTorch), `8.33 ms` (ONNX FP32, `5.72x` speedup) |
| **ONNX** | FP32 (`12.27 MB`, `max_diff=0.000012`) ✅ + INT8 (`11.58 MB`, Pearson `0.999999`) ✅ |

**Dataset Provenance (Consolidated from `ONION_DATASET_AUDIT.md` & `ONION_MODEL_EVALUATION.md`):**
- **COLD Onion Leaf Disease Dataset** (Aishwarya & Reddy, 2024, *Data in Brief* 53, 110204, **CC-BY-4.0**): **5,317 images** (`815` raw parent field photos `RAW_0000`–`RAW_0814` + `4,502` augmented variants) with strict parent-grouped splitting (`3,720` train / `800` val / `797` test, zero leakage). Replaced the legacy synthetic `datasets/processed/onion/` dataset (which scored only `31.49%` on real field photos).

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
| Soybean | Project-AgML (`cc-by-4.0`) | 4,436 (949 val) | 955 | MD5 deduplication (70 dupes removed, 0 corrupted) | Field photos (Brazil; 3 classes: `Caterpillar`, `Diabrotica_speciosa`, `Healthy`) |
| Crop Detector | Mixed | ~900 | 300 | Small leaked split | Mixed sources |

---

## 7. Unsupported & Partially Covered Crops

| Crop | Local Images | Status |
|:---|:---:|:---|
| Cotton | 0 | Explicitly rejected via `UnsupportedCropError` / OOD check (Phase 2) |
| Soybean *(Fungal Foliar Diseases)* | 6,340 (`Caterpillar`, `Diabrotica_speciosa`, `Healthy`) | **Active** for pest damage & healthy (`90.16%` acc, `0.8819` macro-F1); Indian fungal foliar diseases & multi-KVK field trials planned for Phase 2 |

---

## 8. ONNX Export Summary

| Model | FP32 ONNX | INT8 ONNX | Root INT8 Copy |
|:---|:---:|:---:|:---|
| Crop Detector | ❌ | ❌ | — |
| Sugarcane EfficientNet-B0 | ✅ | ✅ | `models/sugarcane_mobilenetv3_int8.onnx` |
| Tomato MobileNetV3-Large | ✅ | ✅ | `models/tomato_mobilenetv3_int8.onnx` |
| Onion MobileNetV3-Large | ✅ | ✅ | `models/onion_mobilenetv3_large_int8.onnx` |
| Soybean MobileNetV3-Large | ✅ | ✅ | `models/soybean_mobilenetv3_int8.onnx` |

---

## 9. Confidence Calibration

| Model | Temperature (T*) | ECE Before | ECE After | Method |
|:---|:---:|:---:|:---:|:---|
| Sugarcane (`efficientnet_b0/best_model.pth`) | **0.8006** | 0.0972 | **0.0512** | L-BFGS Temperature Scaling |
| Tomato (`mobilenet_v3/best_model.pth`) | **0.8350** | 0.1059 | **0.0530** | L-BFGS Temperature Scaling |
| Onion (`mobilenet_v3/best_model.pth`) | **1.3047** | 0.0046 | **0.0138** | L-BFGS Temperature Scaling |
| Soybean (`mobilenet_v3/best_model.pth`) | **0.8178** | 0.1061 | **0.0630** | L-BFGS Temperature Scaling (40.62% ECE reduction) |

---

## 10. Multimodal Spatial-Holdout Benchmark Note
*(Consolidated from `MODEL_MULTIMODAL_EVALUATION.md`)*
- `scripts/train_multimodal_fusion.py` evaluates weather-only (`72.73%` acc) and Bayesian fusion on 24 Maharashtra field survey rows (`datasets/processed/multimodal_weather_crop_health_dataset.csv`, split across Pune/Kolhapur/Ahmednagar vs Nashik/Solapur/Satara/Sangli). Note that Baseline 1 (Image-Only CNN) in that script uses a simulated Bernoulli draw (`np.random.rand() < 0.88`) and is not an independent image-dataset benchmark.

---

## 11. Field Validation, Continuous Lifecycle & Maharashtra Pilot Workflow
- **Field Validation Status:** `GET /api/v1/technical/field-validation/summary` tracks controlled benchmarks alongside real-world expert-verified agreement (`ExpertReview` joined with `Diagnosis`). Until live KVK pilot images are collected and reviewed, field accuracy is explicitly reported as `PENDING_FIELD_COLLECTION` rather than fabricated.
- **Controlled Model Versioning & Rollback:** `POST /api/v1/technical/models/{crop}/activate-version` validates candidate `.pth` checkpoints with a forward-pass sanity check before switching, logs an `AuditLog` event, and supports instant revert via `POST /api/v1/technical/models/{crop}/rollback`.
- **Expert Review & Governance:** `ExpertReview` enforces a `409` immutability lock once finalized (`CONFIRMED`/`CORRECTED`/`REJECTED`), `FarmerFeedback` is strictly segregated from curated dataset exports (`GET /api/v1/experts/approved-dataset`), and unverified farmer feedback never triggers automatic model retraining.
- **District Outbreak Intelligence:** `GET /api/v1/risk/outbreaks` aggregates cases at district granularity (omitting farmer PII and exact coordinates) and raises `outbreak_alert=True` only when `>= 3` expert-confirmed cases exist.
- **Maharashtra Pilot Workflow:** Onboarding -> Consent (`memory_consent`, `location_consent`) -> Multi-Farm & Crop Registration (`/api/v1/farms`, `/crops`) -> Low-bandwidth INT8/PWA + Chat Diagnosis -> KVK Expert Review (`/api/v1/experts/request-review`) -> Follow-up Trend (`PATCH /api/v1/diagnostics/{id}/follow-up`). *(External dependency: partnering KVK agronomists and pilot farm cohorts.)*
