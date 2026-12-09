# PikVaidya AI — District-Wide Agricultural Intelligence Guide

## Architecture
- **Engine:** `backend/app/services/surveillance_service.py` (`SurveillanceService`)
- **Supported Crops:** `sugarcane`, `tomato`, `onion`, `soybean` (extensible via `ModelServingService.CROP_REGISTRY` and `CropCycle.crop`).
- **Geographic Hierarchy:** `district` → `taluka` → `village`, paired with `crop` and `growth_stage`.
- **Conversational AI Integration:** `LLMOrchestrator.execute_district_surveillance_tool()` (`backend/app/services/rag/orchestrator.py`) automatically retrieves district-level confirmed vs. suspected counts and active approved alerts when farmers ask about district warnings or nearby reports in Marathi, Hindi, or English, rendering `InlineSurveillanceCard` in `frontend/src/components/InlineAssistantCards.jsx`.
- **Admin Dashboard:** `AdminPortal.jsx` (`Surveillance & Alerts` tab) backed by `GET /api/v1/admin/surveillance`.
