# PikVaidya AI (पीकवैद्य AI)
## An Explainable Multimodal AI Framework for Crop Disease Diagnosis, Soil & Farm Economics, and Context-Aware Smart Farming

[![Stage](https://img.shields.io/badge/stage-Pre--Field_Staging-B45309?style=for-the-badge)](PRODUCTION_READINESS_REPORT.md)
[![Tests](https://img.shields.io/badge/Tests-361_Backend_%7C_9_Frontend-15803D?style=for-the-badge)](FINAL_TEST_REPORT.md)
[![Audit Evidence](https://img.shields.io/badge/Audit-179_Routes_%7C_26_DB_Tables-15803D?style=for-the-badge)](scripts/audit_evidence_dump.json)
[![Python](https://img.shields.io/badge/Python-3.11%20%7C%203.12%20%7C%203.13-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![PyTorch](https://img.shields.io/badge/PyTorch-2.x-EE4C2C?style=for-the-badge&logo=pytorch&logoColor=white)](https://pytorch.org/)
[![ONNX Runtime](https://img.shields.io/badge/ONNX_Runtime-INT8_Supported-005CED?style=for-the-badge&logo=onnx&logoColor=white)](https://onnxruntime.ai/)
[![Docker](https://img.shields.io/badge/Docker-Multi--stage-2496ED?style=for-the-badge&logo=docker&logoColor=white)](https://www.docker.com/)

**PikVaidya AI (पीकवैद्य AI)** is an explainable agricultural computer vision and multimodal agronomic decision-support platform designed for Indian agrarian ecosystems (initially targeting Maharashtra), operating natively in **Marathi (मराठी)**, **Hindi (हिन्दी)**, and **English**.

> [!IMPORTANT]
> **Pre-Field Staging Status:** PikVaidya AI is an active research & pre-field staging platform and is **NOT approved for unsupervised field production** without multi-KVK field validation, Tomato (`68.75%`) and Sugarcane (`76.35%`) field-image retraining, external OOD benchmarking, and ground-truth lesion segmentation annotation. See [`PRODUCTION_READINESS_REPORT.md`](PRODUCTION_READINESS_REPORT.md) and [`scripts/audit_evidence_dump.json`](scripts/audit_evidence_dump.json).

The platform integrates **three role-isolated portals** (`/` Farmer Portal, `/admin` Admin Portal, `/technical` Technical & MLOps Portal), **Google OAuth 2.0 / OIDC Sign-In (PKCE)** & **RFC 6238 TOTP MFA**, **7-action farmer chat shortcuts** (Crop Diagnosis, Disease Help, Medicines, Organic Solutions, Weather, Soil Reports, My Farm), **8-section plain-language guidance** in Marathi/Hindi/English, **7-step image quality & OOD foliar validation**, **4-crop PyTorch/ONNX pathology inference (Sugarcane, Tomato, Onion, Soybean)**, **Grad-CAM visual explainability**, **14-day Open-Meteo & in-situ IoT microclimate spray gating**, **Soil Health Card PDF/text analysis**, **yield range & 12-category farm economics modeling**, **structured A–K CIBRC-verified prescriptions**, and **DB-backed renameable conversation threads & consent-gated farmer memory**.

---

## 📑 Key Repository Audit & Documentation Artifacts

- ⚖️ **[`PRODUCTION_READINESS_REPORT.md`](PRODUCTION_READINESS_REPORT.md)** — Honest pre-field staging assessment, measured model accuracies, missing segmentation mask disclosure, and mandatory field-validation prerequisites.
- 🧠 **[`AI_CURRENT_STATE_AUDIT.md`](AI_CURRENT_STATE_AUDIT.md)** & **[`AI_MODEL_DEVELOPMENT_ROADMAP.md`](AI_MODEL_DEVELOPMENT_ROADMAP.md)** — Comprehensive AI/ML system audit & prioritized development roadmap.
- 🔬 **[`AI_MODEL_VERIFICATION_REPORT.md`](AI_MODEL_VERIFICATION_REPORT.md)** — Empirical model metrics, calibration (`T*`, ECE), ONNX parity, and dataset provenance.
- 📜 **[`IMPLEMENTATION_LOG.md`](IMPLEMENTATION_LOG.md)** — Chronological engineering log covering Phase 11–16 milestones and the Master Prompt transformation.
- 🎓 **[`PROJECT_FINAL_REPORT.md`](PROJECT_FINAL_REPORT.md)** — Complete academic evaluation report (16 sections) with 7 verified Mermaid architecture, ER, DFD, use-case, AI, and deployment diagrams.
- 🎬 **[`DEMONSTRATION_GUIDE.md`](DEMONSTRATION_GUIDE.md)** — Reproducible 11-step live demonstration script covering farmer login, multilingual chat, image diagnosis, Grad-CAM, weather, and history.
- 🔍 **[`scripts/audit_evidence_dump.json`](scripts/audit_evidence_dump.json)** — Machine-generated empirical repository snapshot (`179` FastAPI `APIRoute` entries across `145` OpenAPI paths + `4` mounts, `26` SQLAlchemy tables, model checkpoints, and dataset counts).
- 🧪 **[`FINAL_TEST_REPORT.md`](FINAL_TEST_REPORT.md)** — Verified test suite report (`361` backend `pytest` + `9` frontend `npm test`, `0` failures) & concurrent load benchmark (`scripts/load_benchmark.py`).
- 🏛️ **[`BACKEND_ARCHITECTURE.md`](BACKEND_ARCHITECTURE.md)**, **[`BACKEND_API_INVENTORY.md`](BACKEND_API_INVENTORY.md)**, **[`DATABASE_AUDIT.md`](DATABASE_AUDIT.md)**, **[`AI_MODEL_INTEGRATION_AUDIT.md`](AI_MODEL_INTEGRATION_AUDIT.md)**, **[`SECURITY_AUDIT.md`](SECURITY_AUDIT.md)**, **[`DEPLOYMENT_GUIDE.md`](DEPLOYMENT_GUIDE.md)** — Supporting architecture and operations documents.

---

## 🏛️ System Architecture Topology

```mermaid
flowchart TD
    Client["Unified Chat UI (React 18 / PWA / Voice STT+TTS)"] -->|Text, up to 3 Images, Soil PDF, Lat/Lon| Gateway["FastAPI API Gateway (JWT, RBAC, Sliding-Window Rate Limits)"]
    Gateway --> UploadVal["Upload Validation (Size, Magic Bytes incl. RIFF+WEBP, PIL verify)"]
    UploadVal --> QualityGate["7-Step Image Quality & Foliar OOD Check (Res, Light, Entropy, Blockiness, Blur >= 65, HSV/ExG >= 8%)"]
    QualityGate -->|Failed Quality / Non-Leaf| Error422["HTTP 422: Specific Rejection Category"]
    QualityGate -->|Foliage Verified| CropGate["Crop Gate (MobileNetV3-Small + Softmax/Entropy/Margin OOD Check)"]
    CropGate -->|OOD / Unknown Crop| UnknownOut["Safe Unknown Crop Notice (No Silent Sugarcane Fallback)"]

    subgraph Inference_Engine ["Vision & Explainability Engine"]
        CropGate -->|sugarcane / tomato / onion| DiseaseModel["Crop Specialist Classifier (PyTorch / ONNX / INT8)"]
        DiseaseModel --> TempScale["Temperature Scaling & Class Probabilities"]
        TempScale --> GradCAM["Grad-CAM Saliency Overlay"]
        TempScale --> HonestSev["Honest Severity Policy (HEALTHY 0% or UNAVAILABLE - No Unvalidated Masks)"]
    end

    subgraph Orchestrator ["7-Tool Multimodal RAG Orchestrator & DB Memory"]
        Gateway --> Orch["Multimodal Agent Orchestrator (SSE Streaming)"]
        Orch --> Tool1["1. crop_diagnosis_tool"]
        Orch --> Tool2["2. weather_risk_tool (14d Open-Meteo + In-Situ IoT)"]
        Orch --> Tool3["3. soil_analysis_tool (ICAR / MPKV, NOT_MEASURED Guard)"]
        Orch --> Tool4["4. rag_knowledge_tool (Hybrid BM25+Dense RRF & A-K CIBRC Prescriptions)"]
        Orch --> Tool5["5. yield_estimation_tool (Min / Expected / Max Ranges)"]
        Orch --> Tool6["6. farm_economics_tool (12 Cost Categories + Provenance)"]
        Orch --> Tool7["7. expert_referral_tool (KVK Escalation & ExpertReview)"]
        Orch <--> DBMem["PostgreSQL/SQLAlchemy (17 Tables: Threads, Messages, Consent-Gated FarmerMemory)"]
    end
```

---

## 🔬 Multi-Crop Neural Pathology Models (Empirical Metrics)

All model metrics, parameter counts, and artifact statuses below are sourced directly from [`scripts/audit_evidence_dump.json`](scripts/audit_evidence_dump.json):

| Target Crop / Role | Architecture & Checkpoint Path | Classes | Parameters (`params` + `buffers`) | Measured Test Accuracy | Macro F1 | Test Samples | Calibration / Notes | ONNX / INT8 |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- | :---: |
| **Crop Gate** | MobileNetV3-Small (`models/crop_detector/crop_detector.pth`) | 3 | `940,885` (`928,739` + `12,146`) | **99.67%** | `0.9967` | `300` | **Caveat:** Evaluated on small leaked split; guarded by runtime OOD check | PyTorch only (`onnx_exists: false`) |
| **Sugarcane** *(Saccharum)* | EfficientNet-B0 (`models/sugarcane/efficientnet_b0/pipeline_trained/best_model.pth`) | 5 | `4,470,739` (`4,426,113` + `44,626`) | **76.35%** | `0.7649` | `351` | Deduplicated held-out split; needs field-image retraining | `ONNX: True` / `INT8: True` |
| **Sugarcane** *(Alt. Backbone)* | MobileNetV3-Large (`models/sugarcane/mobilenet_v3/pipeline_trained/best_model.pth`) | 5 | `3,401,140` (`3,374,773` + `26,367`) | *Not recorded (`null`)* | *`null`* | `—` | Validation history only (`val_acc: 88.70%`, `val_macro_f1: 0.8831`, 1 epoch) | `ONNX: True` / `INT8: True` |
| **Tomato** *(Solanum)* | MobileNetV3-Large (`models/tomato/mobilenet_v3/best_model.pth`) | 10 | `3,402,425` (`3,376,058` + `26,367`) | **68.75%** | `0.6694` | `400` | Calibrated $T^* = 0.835$ (ECE `0.1059 -> 0.0530`); needs field-image retraining | `ONNX: True` / `INT8: True` |
| **Onion** *(Allium cepa)* | MobileNetV3-Large (`models/onion/mobilenet_v3/best_model.pth`) | 4 | `3,400,883` (`3,374,516` + `26,367`) | **98.62%** | `0.9885` | `797` | Parent-grouped unseen test split; $T^* = 1.3047$; PyTorch avg latency `22.41 ms` | `ONNX: True` / `INT8: True` |
| **Soybean** *(Glycine max)* | MobileNetV3-Large (`models/soybean/mobilenet_v3/best_model.pth`) | 3 | `3,400,626` (`3,374,259` + `26,367`) | **90.16%** | `0.8819` | `955` | MD5-deduplicated split (`Caterpillar`, `Diabrotica_speciosa`, `Healthy`); $T^* = 0.8178$ (ECE `0.1061 -> 0.0630`) | `ONNX: True` / `INT8: True` |

Additional root-level INT8 ONNX exports present in `models/`: `onion_mobilenetv3_large_int8.onnx`, `sugarcane_mobilenetv3_int8.onnx`, `tomato_mobilenetv3_int8.onnx`, and `soybean_mobilenetv3_int8.onnx`.

### Pathological Taxonomy Coverage (19 Disease & Healthy Classes)
- **Sugarcane (5 classes):** `Healthy`, `Mosaic`, `RedRot`, `Rust`, `Yellow`.
- **Tomato (10 classes):** `Bacterial_spot`, `Early_blight`, `Healthy`, `Late_blight`, `Leaf_Mold`, `Mosaic_virus`, `Septoria_leaf_spot`, `Spider_mites`, `Target_Spot`, `Yellow_Leaf_Curl_Virus`.
- **Onion (4 classes):** `Onion___healthy`, `Onion___iris_yellow_virus`, `Onion___purple_blotch`, `Onion___stemphylium_blight`.

---

## 🛡️ Agronomic Honesty, Safety & Intelligence Modules

1. **7-Step Image Quality & OOD Gating (`storage.py`, `segmentation_service.py`, `crop_detector.py`):**
   - Validates extension allowlist, magic bytes (JPEG/PNG/RIFF+WEBP), size limits, and PIL decodability (`40 MP` decompression-bomb cap).
   - Enforces resolution (`150–6000 px`), luminance (`0.14 <= mean <= 0.89`), tonal entropy (`>= 1.5` bits), 8x8 JPEG blockiness (`<= 4.0`), aspect-preserving 2D Laplacian blur variance (`>= 65.0`), and HSV (`>= 8%`) + ExG (`>= 4%`) + center-50% (`>= 5%`) foliar presence.
   - `identify_crop_with_ood()` rejects ambiguous/OOD foliage (`conf < 0.55`, `normalized_entropy > 0.85`, or `top1-top2 margin < 0.15`) as `"unknown"` instead of forcing a fallback crop.
2. **Honest Severity Policy:**
   - Because pixel-level lesion segmentation masks are not validated against ground-truth field annotations, `get_honest_severity()` returns `HEALTHY (0.0%)` for healthy predictions and `UNAVAILABLE` (`affected_area_percentage = None`) for diseased or uncertain predictions.
3. **Structured A–K CIBRC-Verified Prescriptions (`recommendation_engine.py`, `advisory.py`):**
   - Generates 11 structured agronomic sections (A–K) in English, Marathi, and Hindi.
   - Provisional confidence thresholds gate chemicals: `< 0.50` (`LOW_INCONCLUSIVE`) and `0.50–0.75` (`MODERATE`) suppress chemical prescriptions; viral diseases block fungicides; all chemical prescriptions require verified crop registration, active ingredient, dosage, REI, PHI, and PPE metadata.
4. **Soil & Nutrient Intelligence (`soil_service.py`):**
   - Parses Soil Health Card PDFs (`pypdf`) and text against ICAR / MPKV Rahuri limits. Unmeasured parameters remain `None` (`NOT_MEASURED`, `is_measured=False`) and are never fabricated.
5. **Crop Yield & Farm Economics (`yield_service.py`, `economics_service.py`):**
   - Returns `(min, expected, max)` yield ranges (`tonnes/acre`) with adjustment factors and non-guarantee disclaimers, plus 12-category cost breakdowns, break-even metrics, and scenario comparisons tagged with `farmer_entered`, `market_reference`, or `model_estimated` provenance.
6. **DB-Backed Memory, Expert Monitoring & Governance (`conversation.py`, `learning_service.py`):**
   - Persists `conversation_threads`, `conversation_messages`, and consent-gated `farmer_memories`.
   - Segregates unverified `farmer_feedback` from `ExpertReview` (`CONFIRMED`/`CORRECTED`) curated dataset exports (`/api/v1/experts/approved-dataset`) and monitoring telemetry (`/api/v1/experts/monitoring`).

---

## 📡 Verified Backend API Surface (`179` APIRoutes, `145` OpenAPI Paths, `4` Mounts)

The FastAPI backend exposes `179` verified `APIRoute` entries and `4` static/asset mounts (`/uploads`, `/models`, `/assets`, `/dashboard`) across `26` SQLAlchemy tables (full list in [`scripts/audit_evidence_dump.json`](scripts/audit_evidence_dump.json)):

- **Authentication & Profile:** `/api/v1/auth/{register,login,me}`, `/api/v1/farmer/profile`
- **Farms & Crop Cycles:** `/api/v1/farms*`, `/api/v1/farms/{farm_id}/crops`, `/api/v1/crops/{crop_id}`
- **Diagnostics & PDF Reports:** `/api/v1/diagnose/predict`, `/api/v1/crops/{crop_id}/diagnoses`, `/api/v1/diagnostics*`, `/api/v1/diagnose/{diagnosis_id}/pdf`, `/api/v1/advisory/{generate,weather,pdf}`
- **Multimodal & Unified Crop Health:** `/api/v1/crop-health/predict` (and `/api/crop-health/predict`), `/api/v1/multimodal/{predict,weather-risk,crops}`
- **Conversational RAG Assistant & DB Memory:** `/api/v1/assistant/{chat,query,multimodal-chat,chat-stream,chunks}`, `/api/v1/assistant/threads*`, `/api/v1/assistant/memory`
- **Soil & Nutrient Intelligence:** `/api/v1/soil/{analyze,upload-report,reports,reports/{report_id}}`
- **Yield & Farm Economics:** `/api/v1/yield/estimate`, `/api/v1/expenses*`, `/api/v1/profitability/analyze`
- **Weather, Risk & IoT Telemetry:** `/api/v1/weather/{current,forecast,district/{district_name},locations,historical,alerts}`, `/api/v1/risk/{environmental,districts}`, `/api/v1/iot/{devices*,telemetry,lorawan/uplink,farms/{farm_id}/{latest,history,summary}}`
- **Expert Loop, Admin, Models, Notifications & Sync:** `/api/v1/experts/{request-review,pending-reviews,reviews/{review_id}/submit,feedback,monitoring,approved-dataset}`, `/api/v1/models*`, `/api/v1/notifications*`, `/api/v1/admin/{telemetry,summary,audit-logs,users}`, `/api/v1/sync/{push,pull}`, `/api/v1/health`

---

## 🚀 Quickstart & Setup Guide

### 1. Prerequisites
- Python 3.11, 3.12, or 3.13
- Node.js 18+ (for the unified React frontend)
- PostgreSQL 16 (or SQLite for local dev/testing; Docker Compose supported)

### 2. Backend Installation & Execution

```bash
git clone https://github.com/wadkarkalpesh/pikvaidya-ai.git
cd pikvaidya-ai

# Create/activate virtual environment
python -m venv backend/venv
.\backend\venv\Scripts\Activate.ps1   # Windows
# source backend/venv/bin/activate     # Linux / macOS

# Install dependencies
pip install -r backend/requirements.txt
pip install -r requirements.txt

# Configure environment (set non-default SECRET_KEY >= 32 chars in staging/production)
cp backend/.env.example backend/.env

# Start FastAPI Backend (Port 8000)
uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --reload
```

### 3. Unified Chat Frontend (Port 5173)

```bash
cd frontend
npm install
npm run dev
```

- **Interactive API Docs:** [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
- **Web Chat Workspace:** [http://127.0.0.1:5173/](http://127.0.0.1:5173/)

---

## 🧪 Verification & Empirical Repository Audit

Run the automated repository audit collector and `pytest` suites directly in your environment:

```bash
# Refresh empirical repository audit dump (models, routes, DB tables, datasets)
.\backend\venv\Scripts\python.exe scripts\audit_collector.py

# Run backend and root test suites
.\backend\venv\Scripts\python.exe -m pytest backend/tests -v
.\backend\venv\Scripts\python.exe -m pytest tests/ -v
```

- Empirical model metrics, database table inventory (`26` tables), and route inventory (`179` FastAPI `APIRoute` entries) are tracked in [`scripts/audit_evidence_dump.json`](scripts/audit_evidence_dump.json).
- Verified test suite results are documented in [`FINAL_TEST_REPORT.md`](FINAL_TEST_REPORT.md).

---

## 🗺️ Mandatory Roadmap Before Field Deployment

As detailed in [`PRODUCTION_READINESS_REPORT.md`](PRODUCTION_READINESS_REPORT.md), field deployment requires:
1. **Multi-KVK Field Trials:** Prospective evaluation across Maharashtra Krishi Vigyan Kendras against certified agronomist diagnoses.
2. **Tomato & Sugarcane Field-Image Retraining:** Curate deduplicated smartphone field captures to raise Tomato (`68.75%`) and Sugarcane (`76.35%`) performance to clinical thresholds.
3. **External OOD & Crop-Gate Validation:** Retrain `crop_detector` on a non-leaked split and benchmark OOD rejection on non-target crops and abiotic stresses.
4. **Pixel-Level Segmentation Annotation:** Collect expert-annotated lesion masks before enabling quantitative foliar severity percentages.

---

## ⚖️ License & Statutory Notice

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for details.  
Under the *Insecticides Act, 1968* & *Insecticides Rules, 1971*, pesticide recommendations are informational decision support compiled from ICAR/CIBRC packages of practices and must be verified against physical product labels and a local Krishi Vigyan Kendra (KVK) or Agricultural Officer prior to application.
