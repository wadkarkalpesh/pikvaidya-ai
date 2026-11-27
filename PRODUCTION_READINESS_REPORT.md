# PikVaidya AI — Pre-Field Staging & Audit Compliance Report

**Project:** PikVaidya AI (Explainable Multimodal Crop-Health & Farm Advisory Platform)  
**Evaluation Date:** November 27, 2026  
**Auditor Roles:** Principal Technical Writer, Audit Engineer, AI/ML Validation Reviewer, Agricultural Safety Reviewer  
**Overall Readiness Classification:** **PRE-FIELD STAGING — NOT APPROVED FOR UNSUPERVISED FIELD PRODUCTION (FIELD VALIDATION REQUIRED)**  
**Empirical Repository Evidence:** [`scripts/audit_evidence_dump.json`](scripts/audit_evidence_dump.json) (`104` FastAPI `APIRoute` entries, `78` OpenAPI paths, `4` mounts, `17` SQLAlchemy tables)  
**Historical Test Archive:** [`TEST_REPORT.md`](TEST_REPORT.md) *(historical pre-transformation snapshot; re-run `pytest` after any release cut rather than relying on archived totals)*  

---

## 1. Executive Summary & Honesty Statement (Master Prompt Section 17)

PikVaidya AI implements an extensive end-to-end software architecture spanning FastAPI microservices, SQLAlchemy persistence (`17` tables), multi-crop PyTorch/ONNX pathology inference, 7-step image quality & Out-of-Distribution (OOD) gating, 14-day Open-Meteo & IoT microclimate fusion, Soil Health Card parsing, yield range & 12-category farm economics modeling, structured A–K CIBRC-verified advisories, DB-backed conversation memory, and a unified conversational React frontend.

**However, PikVaidya AI is NOT ready for unsupervised field production deployment.** Several critical model accuracy, dataset leakage, segmentation, and agronomic field-validation gaps remain open and must be resolved through supervised multi-KVK trials before general farmer rollout.

| Evaluation Domain | Audit Focus Area | Status | Empirical Finding & Limitation |
| :--- | :--- | :---: | :--- |
| **Sugarcane Vision** | `sugarcane/efficientnet_b0/pipeline_trained` (5 classes) | **CONDITIONAL / NEEDS RETRAINING** | Measured **76.35%** test accuracy (`0.7649` macro F1, `351` deduplicated test samples). Below clinical/field deployment bar; RedRot precision is `0.6413` (`83` misclassifications). |
| **Sugarcane Alt.** | `sugarcane/mobilenet_v3/pipeline_trained` (5 classes) | **INCOMPLETE METRICS** | `test_metrics` is `null` in `scripts/audit_evidence_dump.json` (only 1-epoch validation history `val_acc: 88.70%` recorded). |
| **Tomato Vision** | `tomato/mobilenet_v3` (10 classes) | **FAILS FIELD BAR / NEEDS RETRAINING** | Measured **68.75%** test accuracy (`0.6694` macro F1, `400` test samples; `125` misclassifications, e.g., Early Blight recall `0.225`). Calibrated $T^* = 0.835$, ECE reduced from `0.1059` to `0.0530`. |
| **Onion Vision** | `onion/mobilenet_v3` (4 classes) | **PASS (BENCHMARK) / FIELD TRIAL PENDING** | Measured **98.62%** test accuracy (`0.9885` macro F1, `797` unseen parent-grouped test samples, $T^* = 1.3047$, `22.41 ms` PyTorch avg latency). Still requires multi-location Maharashtra field trials. |
| **Crop Gate** | `crop_detector` (3 classes) | **LEAKAGE CAVEAT** | Measured **99.67%** test accuracy (`support = 300`) on a **small leaked split**; must be retrained and evaluated on a strictly deduplicated external field split. |
| **Lesion Severity %** | Foliar Segmentation Masks | **UNVALIDATED (DISABLED)** | Pixel-level lesion segmentation masks are **not available/validated**. Production endpoints call `get_honest_severity()` and return `HEALTHY (0.0%)` or `UNAVAILABLE / None`—**no severity % is claimed**. |
| **Image & OOD Gates** | 7-Step Quality & Crop OOD | **IMPLEMENTED (LAB-VERIFIED)** | Enforces upload magic bytes/size, resolution (`150–6000 px`), luminance, tonal entropy (`>= 1.5`), JPEG blockiness (`<= 4.0`), Laplacian blur (`>= 65.0`), HSV/ExG/center foliage checks, and softmax/entropy/margin crop OOD rejection. |
| **Agronomic Safety** | Confidence & CIBRC Label Gating | **IMPLEMENTED (PROVISIONAL THRESHOLDS)** | Confidence `< 0.50` (Inconclusive) and `0.50–0.75` (Moderate) suppress chemical recommendations; structured A–K guidance enforces CIBRC crop registration, active ingredient, dosage, REI, PHI, and viral fungicide blocking. Thresholds (`0.75` / `0.50`) remain provisional pending field calibration. |
| **Soil, Yield & Econ** | Soil / Yield / 12-Cost Economics | **IMPLEMENTED (HONESTY-GATED)** | Absent soil parameters stay `None` (`NOT_MEASURED`); yield returns `(min, expected, max)` ranges with disclaimers; economics tags `farmer_entered` vs `market_reference` vs `model_estimated` provenance. |
| **Memory & Learning** | DB Threads, Consent & Monitoring | **IMPLEMENTED** | `conversation_threads`, `conversation_messages`, consent-gated `farmer_memories`, and `farmer_feedback` (strictly segregated from `ExpertReview` `CONFIRMED`/`CORRECTED` exports). |
| **Security & API** | Auth, RBAC, Rate Limits, IoT | **HARDENED** | `104` FastAPI routes (`78` OpenAPI paths), `17` DB tables, non-default `SECRET_KEY`/non-wildcard CORS checks in staging/prod, sliding-window rate limits, constant-time LoRaWAN webhook secret check, and ownership enforcement. |

---

## 2. Verified Model Metrics (`scripts/audit_evidence_dump.json`)

All model metrics below are extracted directly from [`scripts/audit_evidence_dump.json`](scripts/audit_evidence_dump.json):

| Model Key | Architecture & Path | Classes | Parameters (`params` / `buffers`) | Measured Test Accuracy | Macro F1 | Test Samples | Artifacts Present |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **`crop_detector`** | MobileNetV3-Small (`models/crop_detector/crop_detector.pth`) | 3 (`sugarcane`, `tomato`, `onion`) | `928,739` / `12,146` (`940,885` total) | **99.67%** *(small leaked split)* | `0.9967` | `300` | `.pth` (`3.84 MB`); ONNX: `False` |
| **`sugarcane/efficientnet_b0`** | EfficientNet-B0 (`models/sugarcane/efficientnet_b0/pipeline_trained`) | 5 (`Healthy`, `Mosaic`, `RedRot`, `Rust`, `Yellow`) | `4,426,113` / `44,626` (`4,470,739` total) | **76.35%** | `0.7649` | `351` | `.pth` (`19.70 MB`), `.onnx`, `model_int8.onnx` |
| **`sugarcane/mobilenet_v3`** | MobileNetV3-Large (`models/sugarcane/mobilenet_v3/pipeline_trained`) | 5 (`Healthy`, `Mosaic`, `RedRot`, `Rust`, `Yellow`) | `3,374,773` / `26,367` (`3,401,140` total) | **Not Recorded (`null`)** *(val_acc: `88.70%`)* | `null` *(val: `0.8831`)* | `—` | `.pth` (`15.06 MB`), `.onnx`, `model_int8.onnx` |
| **`tomato/mobilenet_v3`** | MobileNetV3-Large (`models/tomato/mobilenet_v3`) | 10 (PlantVillage classes) | `3,376,058` / `26,367` (`3,402,425` total) | **68.75%** | `0.6694` | `400` | `.pth` (`16.32 MB`), `.onnx`, `model_int8.onnx` |
| **`onion/mobilenet_v3`** | MobileNetV3-Large (`models/onion/mobilenet_v3`) | 4 (`healthy`, `iris_yellow_virus`, `purple_blotch`, `stemphylium_blight`) | `3,374,516` / `26,367` (`3,400,883` total) | **98.62%** | `0.9885` | `797` | `.pth` (`13.08 MB`), `.onnx`, `model_int8.onnx` |

> [!WARNING]
> **Historical Metric Correction:** Earlier documentation claimed $>93\%$ accuracy across all models and $96\%$ on Tomato. Empirical evaluation on deduplicated test splits in `scripts/audit_evidence_dump.json` confirms **`sugarcane/efficientnet_b0/pipeline_trained` is `76.35%`** (compared against a historical `93.95%` baseline with `delta_accuracy: -0.176`) and **`tomato/mobilenet_v3` is `68.75%`**. Root-level quantized files also exist at `models/onion_mobilenetv3_large_int8.onnx`, `models/sugarcane_mobilenetv3_int8.onnx`, and `models/tomato_mobilenetv3_int8.onnx`.

---

## 3. Known Architectural Limitations & Honesty Safeguards

1. **Missing Pixel-Level Segmentation Masks (No Severity % Claimed):**
   - Ground-truth pixel-level lesion segmentation annotations do not exist in the repository datasets.
   - Consequently, `FoliarSegmentationService.get_honest_severity()` (`backend/app/services/segmentation_service.py`) returns `DiagnosisSeverity.HEALTHY` (`0.0%`) only for healthy predictions, and returns `DiagnosisSeverity.UNAVAILABLE` (`affected_area_percentage = None`, reason `"UNVALIDATED_NO_SEGMENTATION_MASKS"`) for diseased or uncertain predictions.
   - The legacy HSV/ExG `estimate_foliar_severity()` heuristic is retained solely for backward-compatible unit testing and is **not** used to claim clinical lesion area percentages in production diagnostic responses.
2. **Crop Detector Split Leakage:**
   - `crop_detector` reports `99.67%` across `300` test samples (`100` per class), evaluated on a small, leaked split rather than an independent deduplicated multi-farm capture set.
   - To mitigate false routing in the interim, `CropDetectionService.identify_crop_with_ood()` enforces probability (`>= 0.55`), normalized Shannon entropy (`<= 0.85`), and top-1/top-2 margin (`>= 0.15`) thresholds and rejects uncertain inputs as `"unknown"` instead of falling back to `"sugarcane"`.
3. **Provisional Confidence & Calibration Thresholds:**
   - `CONFIDENCE_THRESHOLD_HIGH = 0.75` and `CONFIDENCE_THRESHOLD_MODERATE = 0.50` are provisional safety thresholds. Only `tomato/mobilenet_v3` (`T* = 0.835`, `ECE = 0.053`) and `onion/mobilenet_v3` (`T* = 1.3047`) include recorded temperature calibration metadata in `audit_evidence_dump.json`.

---

## 4. Remaining Field-Validation Prerequisites (Mandatory Before Production)

Before PikVaidya AI can be promoted from **Pre-Field Staging** to **Field Production**, all of the following prerequisites must be completed and empirically signed off:

1. **Multi-KVK Agronomic Field Trials:**
   - Conduct prospective, blinded field trials across multiple Krishi Vigyan Kendras (KVKs) in Maharashtra (e.g., Kolhapur, Pune, Nashik, Ahmednagar, Satara, Sangli) comparing model predictions, A–K advisories, and spray-window recommendations against certified agricultural officer / plant pathologist ground truth.
2. **Tomato & Sugarcane Field-Image Retraining:**
   - Collect, cryptographically deduplicate, and parent-group-split authentic smartphone field imagery for **Tomato** (currently `68.75%`) and **Sugarcane** (currently `76.35%`) across varied lighting, backgrounds, cultivars, and disease stages, then retrain and recalibrate until both reach clinically acceptable field accuracy and macro F1.
3. **External Out-of-Distribution (OOD) Validation:**
   - Benchmark the 7-step image validator and `identify_crop_with_ood()` gate on an external OOD suite containing non-target crops (cotton, soybean, chilli, grape, weeds), abiotic nutrient deficiencies, insect feeding damage, soil/hand/sky clutter, and real rural low-end smartphone captures.
   - Retrain and evaluate `crop_detector` on a strictly deduplicated, non-leaked field split and export/verify ONNX parity if edge deployment is required.
4. **Validated Segmentation Mask Dataset (If Severity % Is Needed):**
   - Annotate pixel-level lesion masks reviewed by plant pathologists before re-enabling quantitative `%` lesion severity reporting; otherwise keep `UNAVAILABLE / None`.
5. **Post-Transformation Regression & Load Verification:**
   - Execute full-stack `pytest` across `backend/tests/` and `tests/` and benchmark real hardware latency before any release tag.

---

## 5. Sign-Off Classification

**Status:** **NOT APPROVED FOR GENERAL FIELD PRODUCTION — APPROVED FOR CONTROLLED KVK / STAGING EVALUATION ONLY.**

- Software architecture, safety gating, data-honesty invariants, and security controls are implemented and verified against repository code and `scripts/audit_evidence_dump.json`.
- Field deployment remains blocked on Section 4 prerequisites (multi-KVK field trials, tomato/sugarcane field-image retraining, and external OOD validation).
