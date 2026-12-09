# PikVaidya AI — Remaining Issues, Data Blockers & Technical Debt

**Document Version:** 3.0  
**Updated:** November 27, 2026  
**System Stage:** Pre-Field Staging *(Not approved for unsupervised field production)*

---

## 1. Executive Summary

This register records all verified **model/dataset blockers**, **external/optional runtime dependencies**, and **engineering/security technical debt** observed in the PikVaidya AI repository as of November 27, 2026.

While the software architecture, 7-step image quality & OOD gates, Soil/Yield/Economics modules, DB-backed threads & consent-gated `FarmerMemory`, A–K CIBRC advisories, and unified chat UI are implemented and verified in automated tests, **clinical/agronomic field deployment remains blocked** on dataset curation, model retraining, and prospective multi-KVK field validation.

---

## 2. Data & Model Blockers (Clinical / Field Deployment)

| Domain / Artifact | Observed State (`scripts/audit_evidence_dump.json`) | Blocker / Risk | Required Resolution |
| :--- | :--- | :--- | :--- |
| **Cotton Pathology** | `0` local images in `data/raw/` | Unsupported crop; explicitly rejected via `UnsupportedCropError` / OOD crop check | Curate, deduplicate, and label field cotton pathology datasets before training. |
| **Soybean Pathology** | PlantVillage/PlantDoc archive contains healthy-only images (`0` diseased classes) | Training would yield 100% false-healthy bias; crop remains unsupported | Acquire and audit infected field soybean imagery (e.g., Soybean Rust, Frogeye Leaf Spot) before modeling. |
| **Tomato Model** (`models/tomato/mobilenet_v3`) | **68.75%** test accuracy, `0.6694` macro F1 on `400` PlantVillage studio test samples (`125` misclassifications) | Below clinical field threshold; trained on studio backgrounds | Curate deduplicated smartphone field captures and retrain + recalibrate. |
| **Sugarcane Model** (`models/sugarcane/efficientnet_b0/pipeline_trained`) | **76.35%** test accuracy, `0.7649` macro F1 on `351` deduplicated test samples (`83` misclassifications; `RedRot` precision `0.6413`); `sugarcane/mobilenet_v3/pipeline_trained` has `test_metrics: null` | Below clinical field threshold; incomplete metrics on MobileNetV3 variant | Retrain on expanded deduplicated field imagery and record full held-out test metrics for both backbones. |
| **Crop Detector Gate** (`models/crop_detector`) | **99.67%** accuracy (`300` test samples) on a **small leaked split**; `onnx_exists: false` | Optimistic accuracy due to split leakage; no explicit negative OOD class | Retrain and evaluate on a strictly deduplicated non-leaked field split plus an explicit OOD negative dataset (non-target crops, abiotic stresses, clutter). |
| **Lesion Segmentation Masks** | Zero ground-truth pixel-level lesion segmentation masks in repository | Quantitative lesion `%` severity cannot be clinically validated | `FoliarSegmentationService.get_honest_severity()` deliberately returns `HEALTHY (0.0%)` or `UNAVAILABLE / None` (`UNVALIDATED_NO_SEGMENTATION_MASKS`). Annotate pathologist-verified masks if `%` severity is needed later. |

---

## 3. External & Optional Runtime Dependencies

1. **No Default External LLM API Key Configured:**
   - `OPENAI_API_KEY`, `GEMINI_API_KEY`, and `OLLAMA_BASE_URL` default to `None` in `backend/app/core/config.py`.
   - When absent (or offline), `backend/app/services/rag/orchestrator.py` automatically runs `_synthesize_deterministic_reply`, providing offline-capable, grounded trilingual synthesis without external LLM calls.
2. **Internet Dependency for Live Open-Meteo / IMD Telemetry:**
   - `WeatherService` (`backend/app/services/weather/service.py`) requires live network access to Open-Meteo/IMD for real-time forecasts and 14-day microclimate history.
   - When offline or unreachable, it avoids caching fallback data, returns `is_stale_or_unavailable=True` and `data_source="fallback"`, and surfaces explicit multilingual `limitation_notice` warnings so farmers do not mistake baseline estimates for live spray conditions.
3. **PostgreSQL 16 + `pgvector` & Prospective KVK Field Trials Not Yet Executed Locally:**
   - The automated test suite runs against in-memory SQLite (`sqlite:///:memory:` with `StaticPool`).
   - Live PostgreSQL 16 + `pgvector` staging execution and prospective multi-KVK (Krishi Vigyan Kendra) agronomic field trials remain pending before production sign-off.

---

## 4. Engineering & Security Technical Debt

1. **No Centralized PII / Secret Log Redaction (`backend/app/core/logging.py` Missing):**
   - The repository does not yet contain `backend/app/core/logging.py` or a centralized log formatter/filter to redact tokens, credentials, or farmer PII from application logs.
2. **Unauthenticated `/uploads` Static Mount (`backend/app/main.py`):**
   - `app.mount("/uploads", StaticFiles(...))` serves stored leaf images and Grad-CAM heatmaps without per-request JWT authorization. Migrate to an authenticated file-serving endpoint or signed URLs before multi-tenant public deployment.
3. **Single-Process In-Memory Rate Limiter (`backend/app/core/rate_limit.py`):**
   - `SlidingWindowRateLimiter` uses an in-memory dictionary (`--workers 1` required). Multi-worker or multi-instance horizontal scaling requires a shared Redis rate-limiting store.
4. **Placeholder Credentials in `docker-compose.yml`:**
   - `docker-compose.yml` includes sample dev credentials (`pikvaidya_secret`, placeholder `SECRET_KEY`). Must be externalized via secrets management / `.env` injection in staging and production.
5. **Browser E2E Playwright DOM Tests Not Executed:**
   - Frontend logic, i18n parity, persistence helpers, and architecture invariants are verified via Node's built-in test runner (`frontend/tests/frontend.test.mjs`) plus Vite production compilation (`npm run build`), and backend contracts are verified via FastAPI `TestClient`. Full headless-browser Playwright DOM/SSE interaction tests have not yet been executed.
