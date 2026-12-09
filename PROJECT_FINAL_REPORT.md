# PikVaidya AI (पीकवैद्य AI) — Final Academic Project Report

## 1. Abstract
PikVaidya AI is an explainable, multilingual agricultural decision-support platform built for Indian farmers (with Maharashtra pilot readiness and extensible multi-state/global configuration). It combines a unified conversational React 18 PWA (`Marathi`, `Hindi`, `English`, with voice STT/TTS) and a FastAPI backend (`179` verified `APIRoute`s, `26` SQLAlchemy tables) integrating 4-crop PyTorch/ONNX pathology inference (`Sugarcane`, `Tomato`, `Onion`, `Soybean`), Grad-CAM visual explainability, 7-step image quality & OOD gating, 14-day Open-Meteo weather/irrigation intelligence, Soil Health Card analysis, yield & 12-category farm economics modeling, k-anonymized district disease surveillance, and consent-gated expert/laboratory referrals.

## 2. Introduction
Smallholder farmers frequently face delayed disease identification, complex scientific terminology, and unverified chemical advice. PikVaidya AI addresses these gaps through plain-language conversational guidance backed by calibrated deep learning models, retrieval-augmented generation (RAG) over ICAR/SAU packages of practices, and strict agronomic safety guardrails.

## 3. Problem Statement
1. Farmers lack accessible, local-language (`mr`, `hi`, `en`) diagnostic tools that work on low-bandwidth mobile connections.
2. Naive image classifiers force predictions on blurry or non-leaf photos and treat raw softmax outputs as certainty.
3. Unverified chemical recommendations risk crop damage, residue violations (PHI/REI), and environmental harm.

## 4. Objectives
1. Deliver a unified conversational interface supporting text, leaf images, Soil Health Card PDFs, and voice input/output.
2. Enforce 7-step image quality validation, OOD crop gating, temperature-scaled calibration, and Grad-CAM visual attribution.
3. Integrate weather-aware disease risk, precision irrigation guardrails, soil interpretation, yield ranges, and farm economics.
4. Maintain role-isolated Farmer (`/`), Admin (`/admin`), and Technical (`/technical`) portals with privacy-preserving k-anonymized surveillance.

## 5. Literature Review
- MobileNetV3-Large & EfficientNet-B0 architectures for resource-efficient foliar pathology classification and INT8 ONNX edge inference.
- Temperature scaling ($T^*$) for Expected Calibration Error (ECE) reduction and Grad-CAM for spatial saliency attribution.
- Tom-Cast DSV / Wallin epidemiological models for weather-driven foliar disease conduciveness.
- Hybrid BM25 + dense vector Retrieval-Augmented Generation (RRF) for grounded agricultural advisories.

## 6. Existing System
Existing farmer tools are fragmented across separate weather apps, static PDF advisories, and uncalibrated single-crop classifiers without image quality gates, offline ONNX fallback, or expert verification loops.

## 7. Proposed System
PikVaidya AI unifies computer vision, RAG knowledge retrieval, weather/irrigation/soil/economics tools, offline IndexedDB + ONNX WASM inference, and an expert/laboratory verification workflow behind a single conversational interface.

## 8. Methodology
1. **Image Validation & OOD Gate:** Magic bytes + PIL verification + 7-step quality checks (luminance, entropy, blockiness, Laplacian blur, HSV/ExG foliage) + MobileNetV3-Small 3-class crop gate with entropy/margin OOD rejection.
2. **Disease Inference & Calibration:** PyTorch/ONNX inference with temperature scaling ($T^*$) and Grad-CAM overlays, adhering to an honest severity policy (`UNAVAILABLE` where lesion segmentation masks are unvalidated).
3. **Multimodal Orchestration:** `LLMOrchestrator` (`backend/app/services/rag/orchestrator.py`) routes queries across diagnosis, weather, irrigation, district surveillance, soil, yield, economics, RAG, PDF, and ecosystem directory tools.

## 9. System Architecture & Diagrams

### 9.1 System Architecture Diagram
```mermaid
flowchart TD
    UI["Unified React 18 PWA (Chat, Voice STT/TTS, Offline ONNX)"] --> API["FastAPI Gateway (JWT, RBAC, Rate Limits, Security Headers)"]
    API --> Vision["7-Step Quality Gate + Crop Gate + PyTorch/ONNX + Grad-CAM"]
    API --> Orch["LLMOrchestrator (10 Domain Tools, SSE Streaming)"]
    Orch --> RAG["Hybrid BM25 + Dense RAG (ICAR / MPKV / CIBRC)"]
    Orch --> Weather["Open-Meteo + Optional IMD + Irrigation Service"]
    Orch --> Surv["SurveillanceService (k-Anonymity & Alert Lifecycle)"]
    API <--> DB["SQLAlchemy ORM (26 Tables: SQLite / PostgreSQL)"]
```

### 9.2 Data Flow Diagram (DFD)
```mermaid
flowchart LR
    Farmer((Farmer)) -->|Image / Text / PDF / Voice| App["Frontend PWA"]
    App -->|HTTPS / REST / SSE| FastAPI["FastAPI Backend"]
    FastAPI -->|Validate & Infer| ML["Vision & Grad-CAM Engine"]
    FastAPI -->|Query| WeatherAPI["Open-Meteo Weather API"]
    FastAPI <-->|Read / Write| Database[("SQLite / PostgreSQL")]
    FastAPI -->|Plain-Language Guidance| App
    Expert((Agronomist)) -->|Review / Confirm| FastAPI
```

### 9.3 Use-Case Diagram
```mermaid
flowchart LR
    Farmer((Farmer)) --> UC1["Multilingual Chat & Voice"]
    Farmer --> UC2["Upload Leaf Photo & Diagnose"]
    Farmer --> UC3["Soil PDF & Irrigation Advice"]
    Farmer --> UC4["Yield, Economics & Weather Risk"]
    Farmer --> UC5["Request Expert / Lab Referral"]
    Expert((Expert)) --> UC6["Review Pending Diagnoses & Lab Results"]
    Admin((Admin)) --> UC7["District Surveillance, Alerts & User RBAC"]
    Tech((Technical)) --> UC8["Model Versioning, Rollback & Drift Monitoring"]
```

### 9.4 Database ER Diagram
```mermaid
erDiagram
    USERS ||--o{ FARMS : owns
    USERS ||--o{ DIAGNOSES : submits
    USERS ||--o{ CONVERSATION_THREADS : has
    FARMS ||--o{ CROP_CYCLES : tracks
    CROP_CYCLES ||--o{ DIAGNOSES : records
    DIAGNOSES ||--o| EXPERT_REVIEWS : reviewed_by
    DIAGNOSES ||--o{ LAB_REFERRALS : escalated_to
    CONVERSATION_THREADS ||--o{ CONVERSATION_MESSAGES : contains
    USERS ||--o{ NOTIFICATIONS : receives
```

### 9.5 AI Model Workflow
```mermaid
flowchart TD
    Img["Uploaded Leaf Image"] --> Sec["Magic Bytes & PIL Verify"]
    Sec --> Qual["7-Step Quality Gate (Blur, Light, ExG Foliage)"]
    Qual -->|Fail| Reject["HTTP 422 Clear Retake Guidance"]
    Qual -->|Pass| Gate["Crop Gate + Entropy/Margin OOD"]
    Gate --> Spec["Specialist Model (Sugarcane/Tomato/Onion/Soybean)"]
    Spec --> Cal["Temperature Scaling (T*) + Top-K Candidates"]
    Cal --> Cam["Grad-CAM Heatmap Overlay + Honest Severity"]
```

### 9.6 Conversational Assistant Workflow
```mermaid
flowchart TD
    Msg["Farmer Query (mr / hi / en)"] --> Mem["Load Consent-Gated FarmerMemory & Farm Context"]
    Mem --> Route["Select Relevant Tools (Diagnosis, Weather, Irrigation, Soil, Surveillance, RAG, Yield, Eco)"]
    Route --> Guard["Apply Safety & Regulatory Guardrails"]
    Guard --> Synth["Synthesize 7-Section Plain-Language Response (SSE)"]
    Synth --> Persist["Persist Turn in conversation_messages"]
```

### 9.7 Deployment Architecture
```mermaid
flowchart LR
    Browser["Farmer / Admin / Tech Browsers (PWA + Service Worker)"] --> Proxy["Reverse Proxy (HTTPS / X-Forwarded-For)"]
    Proxy --> Uvicorn["FastAPI / Uvicorn App Server (/health, /ready)"]
    Uvicorn --> Storage["Local / Volume Storage (/uploads, /models)"]
    Uvicorn --> PG[("PostgreSQL / SQLite + backup_restore_db.py")]
    Uvicorn --> Ext["Open-Meteo API (+ Optional IMD)"]
```

## 10. Implementation
- **Backend (`backend/app/`):** FastAPI routers (`auth`, `farms`, `crops`, `diagnostics`, `crop_health`, `assistant`, `weather`, `risk`, `soil`, `economics`, `experts`, `notifications`, `admin`, `technical`, `regions`, `ecosystem`, `global_intel`, `sync`, `iot`).
- **Frontend (`frontend/src/`):** React 18 + Vite PWA (`App.jsx`, `Sidebar.jsx`, `InputBar.jsx`, `OnboardingModal.jsx`, `FarmMemoryModal.jsx`, `InlineAssistantCards.jsx`, `AdminPortal.jsx`, `TechnicalPortal.jsx`, `syncManager.js`, `edgeInference.js`).

## 11. Results (Empirical Model Metrics from `scripts/audit_evidence_dump.json`)
- **Sugarcane (`efficientnet_b0`, 5 classes):** `76.35%` accuracy, `0.7649` Macro F1 (`351` test samples).
- **Tomato (`mobilenet_v3`, 10 classes):** `68.75%` accuracy, `0.6694` Macro F1 (`400` test samples, $T^*=0.835$, ECE `0.0530`).
- **Onion (`mobilenet_v3`, 4 classes):** `98.62%` accuracy, `0.9885` Macro F1 (`797` test samples, $T^*=1.3047$).
- **Soybean (`mobilenet_v3`, 3 classes):** `90.16%` accuracy, `0.8819` Macro F1 (`955` test samples, $T^*=0.8178$, ECE `0.0630`).

## 12. Testing
- **Backend (`pytest backend/tests -q`):** `361 passed`, `0 failed` (covering auth, RBAC, image quality/OOD, diagnosis, RAG, weather, irrigation, soil, economics, surveillance k-anonymity, multi-state/global guardrails, and ecosystem referrals).
- **Frontend (`npm test`):** `9 passed`, `0 failed`; **Vite Production Build (`npm run build`):** exited `0` (PWA precache `20 entries`).

## 13. Known Limitations
1. Tomato (`68.75%`) and Sugarcane (`76.35%`) need field-image retraining before unsupervised clinical deployment.
2. Soybean model is trained on Brazilian pest damage (`Caterpillar`, `Diabrotica_speciosa`, `Healthy`) and requires manual crop selection (`crop="soybean"`).
3. Lesion severity % is marked `UNAVAILABLE` for diseased leaves due to lack of validated segmentation masks.
4. External KVK/lab APIs, live Agmarknet mandi feeds, and multi-season ML yield harvest datasets are pending external partnerships.

## 14. Future Scope
- Prospective multi-KVK field validation, Indian soybean fungal disease dataset collection, pixel-level lesion segmentation, and native-speaker evaluation for additional Indian/international languages.

## 15. Conclusion
PikVaidya AI delivers a verified, privacy-preserving, explainable agricultural AI platform ready for academic evaluation and controlled pilot demonstration.

## 16. References
1. ICAR & Maharashtra Agricultural Universities (MPKV Rahuri, VNMKV Parbhani, Dr. PDKV Akola) Packages of Practices.
2. Central Insecticides Board & Registration Committee (CIBRC) Official Pesticide Labels.
3. Open-Meteo Historical & Forecast Weather API Documentation.
4. Howard et al., *Searching for MobileNetV3*; Tan & Le, *EfficientNet*; Selvaraju et al., *Grad-CAM*.
