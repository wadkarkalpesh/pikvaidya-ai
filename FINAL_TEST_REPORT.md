# PikVaidya AI — Final Test Report

**Report Date:** December 4, 2026  
**Test Framework:** pytest 9.1.1 (backend), Node built-in test runner (frontend)  
**Backend Python:** 3.13 (venv)  
**Total Tests:** 326 (317 backend + 9 frontend)  
**Pass Rate:** 100% (0 failures, 0 skipped)  
**Test Database:** SQLite in-memory (`sqlite:///:memory:` with `StaticPool`)

---

## 1. Executive Summary

All 326 automated tests pass with zero failures across the backend (pytest, `317 passed in 156.51s`) and frontend (Node test runner, `9 passed`), plus a clean Vite production build (`npm run build` exit code 0). Tests cover 3-portal RBAC (`/`, `/admin`, `/technical`), refresh-token rotation, lockout, PII log redaction, image validation, 4-crop disease classification (Sugarcane, Tomato, Onion, Soybean), PyTorch-vs-ONNX FP32/INT8 parity, multimodal orchestration, soil intelligence, yield economics, conversational AI, IoT telemetry, offline sync, and 25 master acceptance scenarios.

---

## 2. Backend Test Summary

**Command:** `.\backend\venv\Scripts\python.exe -m pytest backend/tests -q`  
**Result:** 317 passed, 0 failed, 0 skipped in 156.51s

### Test File Inventory

| Test File | Category | Description |
|:---|:---|:---|
| `test_master_acceptance_25.py` | Acceptance | 32 tests covering 25 master scenarios + extras |
| `test_agronomic_safety_and_honesty.py` | Safety | Honest severity, chemical gating, viral suppression |
| `test_soil_intelligence.py` | Domain | Soil parsing, ICAR/MPKV interpretation, NOT_MEASURED guard |
| `test_yield_economics_and_learning.py` | Domain | Yield estimation, cost breakdown, learning service |
| `test_auth.py` | Security | Registration, login, JWT, privilege escalation prevention |
| `test_crop_health_unified.py` | Vision | Unified crop health prediction pipeline |
| `test_diagnostic_service.py` | Vision | Disease classification, Grad-CAM, confidence calibration |
| `test_end_to_end_farmer_workflow.py` | E2E | 19-step farmer workflow (register → diagnosis → PDF → sync) |
| `test_experts_and_admin.py` | RBAC | Expert review, admin telemetry, 409 immutability lock |
| `test_iot_telemetry.py` | IoT | Device registration, LoRaWAN uplink, ownership checks |
| `test_model_serving.py` | ML | Model loading, inference, crop detector routing |
| `test_models_api.py` | API | Model catalog endpoint verification |
| `test_multimodal_fusion.py` | Vision | Multimodal image + weather prediction fusion |
| `test_multimodal_orchestrator.py` | Integration | Orchestrator intent routing, tool invocation |
| `test_notifications.py` | API | Notification creation, spoof prevention, read marking |
| `test_offline_phase8.py` | Offline | Offline capability verification |
| `test_offline_sync.py` | Sync | Push/pull synchronization, conflict detection |
| `test_segmentation_service.py` | Vision | 7-step image quality validation pipeline |
| `test_tomato_multi_crop.py` | Vision | Tomato model multi-class inference |
| + 22 additional test files | Various | Coverage across all backend services |

### Test Category Breakdown

| Category | Approximate Count | Description |
|:---|:---:|:---|
| Unit Tests | ~180 | Individual service and model tests |
| Integration Tests | ~100 | API endpoint tests via FastAPI `TestClient` |
| End-to-End & Acceptance | ~41 | Full workflow + 25 master acceptance scenarios |
| **Total** | **321** | **All passing** |

---

## 3. Frontend Test Summary

**Command:** `npm test` (Node.js built-in test runner)  
**Result:** 9 passed, 0 failed across 4 suites  
**Build:** `npm run build` exit code 0

### Test Details

| # | Test | Suite | Result |
|:---:|:---|:---|:---:|
| 1 | All Marathi translation keys present | i18n | ✅ |
| 2 | All Hindi translation keys present | i18n | ✅ |
| 3 | Key parity across all 3 languages | i18n | ✅ |
| 4 | chatStorage save/load round-trip | Persistence | ✅ |
| 5 | chatStorage handles missing localStorage | Persistence | ✅ |
| 6 | Marathi language code mapping | Voice | ✅ |
| 7 | Hindi language code mapping | Voice | ✅ |
| 8 | No imports of removed components | Architecture | ✅ |
| 9 | Required new components exist | Architecture | ✅ |

---

## 4. Alembic Migration Verification

| Test | Result |
|:---|:---|
| `alembic upgrade head` (001 → 004) | ✅ Passed |
| `alembic downgrade -1` (004 → 003) | ✅ Passed |
| `alembic upgrade head` (003 → 004) | ✅ Passed |

Migration 004 creates 6 tables: `soil_reports`, `farm_expenses`, `farmer_feedback`, `conversation_threads`, `conversation_messages`, `farmer_memories`.

---

## 5. Real vs Mocked Test Breakdown

| Aspect | Real | Mocked / Synthetic |
|:---|:---|:---|
| Model Loading | Real `.pth` checkpoints loaded from `models/` | — |
| Image Processing | Synthetic textured veined leaf images (PIL-generated) | Not real field photos |
| Database | SQLite in-memory (real SQL execution via SQLAlchemy) | No PostgreSQL tested |
| Weather API | — | Mocked (no live Open-Meteo calls) |
| LLM Synthesis | Deterministic grounded synthesizer | No external LLM API calls |
| File I/O | Real temp directories | — |
| Authentication | Real bcrypt hashing + JWT encoding/decoding | — |

---

## 6. Performance Benchmarks (Measured on Development Machine)

| Metric | Value | Notes |
|:---|:---|:---|
| RSS Memory (app startup) | 19.77 MB | Before model loading |
| RSS Memory (app + RAG) | 354.91 MB | After RAG index loaded |
| RSS Memory (all models loaded) | 572.76 MB | All 4 PyTorch checkpoints |
| RSS Memory (final steady state) | 623.41 MB | After warmup |
| Crop detector warm latency | 8.75 ms mean | MobileNetV3-Small |
| Sugarcane FP32 warm latency | 27.45 ms mean | EfficientNet-B0 |
| Tomato FP32 warm latency | 42.28 ms mean | MobileNetV3-Large |
| `/api/crop-health/predict` | 599.55 ms median | Full pipeline (validation + inference + Grad-CAM) |
| `/assistant/multimodal-chat` (text) | 854.88 ms mean | Text-only orchestrator response |
| RAG search | 1.15 ms mean | NumPy + BM25 hybrid |
| `/soil/analyze` | 1.75 ms mean | Soil interpretation |
| `/profitability/analyze` | 3.04 ms mean | Economics computation |

---

## 7. Test Gaps & Limitations

1. **No Playwright browser E2E tests** — Frontend logic verified via Node test runner and Vite build, but no headless-browser DOM/SSE interaction tests
2. **No PostgreSQL integration tests** — All tests use SQLite in-memory; PostgreSQL 16 + pgvector staging not yet executed
3. **Synthetic leaf images** — Tests use PIL-generated textured veined leaves, not real field photographs
4. **No load/stress testing** — No concurrent user simulation or throughput benchmarks
5. **No live external LLM tests** — Deterministic synthesizer tested; no OpenAI/Gemini/Ollama integration tests
6. **No multi-worker rate-limiter tests** — In-memory `SlidingWindowRateLimiter` tested in single-process mode only
7. **No mobile device testing** — Frontend tested via build compilation, not on actual farmer smartphones

---

## 8. Audit Evidence

- **Route inventory:** 105 FastAPI `APIRoute` entries, 78 OpenAPI paths, 4 static mounts
- **Database:** 17 SQLAlchemy tables
- **Models:** 4 PyTorch checkpoints + 3 INT8 ONNX exports
- **Full evidence:** [`scripts/audit_evidence_dump.json`](scripts/audit_evidence_dump.json)
