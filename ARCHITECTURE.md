# PikVaidya AI — Unified Python Full-Stack Architecture & Optimization Report

## 1. Python-Centered Full-Stack Architecture
- **Unified Runtime (`backend/app/main.py`):** A single **Python FastAPI + Uvicorn** server serves both the REST/SSE API (`/api/v1/*`, `/api/crop-health/predict`, `/health`, `/ready`) and the compiled offline-capable PWA (`frontend/dist`, `/assets`, `/dashboard`, `sw.js`, `manifest.webmanifest`).
- **Why Not NiceGUI / Streamlit:** Replacing the compiled React + VitePWA layer with Streamlit or NiceGUI would break offline Service Worker precaching and client-side `onnxruntime-web` WASM inference required for low-bandwidth rural connectivity. Serving the pre-built PWA from FastAPI provides a single-process Python deployment (`Dockerfile`, `docker-compose.yml`) without sacrificing offline edge inference.
- **Database:** PostgreSQL 16 (production/staging) with SQLite support for local development and isolated pytest execution (`26` SQLAlchemy tables, automatic schema checks + Alembic migrations).

## 2. AI Model Inventory & Optimization Status
All 4 crop specialist models include PyTorch `.pth`, standard `.onnx`, and INT8 quantized `model_int8.onnx` exports without sacrificing validated accuracy:

| Model / Role | Architecture | Classes | PyTorch `.pth` Size | ONNX INT8 Size | Measured Accuracy | Macro F1 |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **Crop Gate** | MobileNetV3-Small | 3 | `3.84 MB` | PyTorch only | `99.67%` (caveat: small split) | `0.9967` |
| **Sugarcane** | EfficientNet-B0 | 5 | `46.38 MB` (pipeline: `18.79 MB`) | `15.31 MB` | `76.35%` (`351` samples) | `0.7649` |
| **Tomato** | MobileNetV3-Large | 10 | `15.57 MB` | `model.onnx`: `12.28 MB` + INT8 | `68.75%` (`400` samples) | `0.6694` |
| **Onion** | MobileNetV3-Large | 4 | `12.47 MB` | INT8 exported | `98.62%` (`797` samples) | `0.9885` |
| **Soybean** | MobileNetV3-Large | 3 | `13.06 MB` | INT8 exported | `90.16%` (`955` samples) | `0.8819` |

## 3. Dependency & Storage Optimization
- **Removed Unused Dependency:** `pyyaml>=6.0.1` (0 imports across Python codebase) removed from `requirements.txt` and `backend/requirements.txt`.
- **Removed Exact Duplicate Checkpoints (`65.17 MB` saved):** Deleted `checkpoints/best_model.pth` (`46.38 MB`) and `checkpoints/pipeline_trained/best_model.pth` (`18.79 MB`) after SHA-256 verification against `models/sugarcane/efficientnet_b0/`.
- **Removed Duplicate/Stale Root Artifacts:** Deleted `PikVaidya_AI_Master_Phases_Roadmap.pdf` (exact SHA-256 duplicate of `reports/` copy) and stale root `audit_evidence_dump.json` (canonical copy at `scripts/audit_evidence_dump.json`).
- **Consolidated Documentation:** Organized phase-specific `.md` guides into `docs/phases/`, leaving 9 authoritative root Markdown documents.
