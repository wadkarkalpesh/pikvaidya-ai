# PikVaidya AI — Bug Fix Report

**Date:** 2026-12-30

## Bugs Discovered & Resolved

1. **Onion Crop Detection Blind Spot (`scripts/train_crop_detector.py`, `models/crop_detector/crop_detector.pth`)**
   - **Symptom:** `test_04_supported_crop_real_dataset_images[onion]` failed because `crop_detector` classified `onion_dataset` images as `sugarcane` (`0.9999`).
   - **Root Cause:** `crop_detector.pth` was trained only on `datasets/processed/onion/` and had zero samples from the `onion_dataset/processed/` domain.
   - **Fix:** Updated `scripts/train_crop_detector.py` to sample evenly from both `datasets/processed/onion/{split}` and `onion_dataset/processed/{split}`, and retrained `crop_detector.pth` to **100.00%** held-out test accuracy across 600 images (150 per crop).
   - **Verification:** `test_04_supported_crop_real_dataset_images[onion]` and all 500 backend tests passed.

2. **Out-of-Domain Non-Agricultural Queries Triggering Live Web Search (`backend/app/services/rag/web_researcher.py`)**
   - **Symptom:** `test_15_rag_citations_and_out_of_domain_boundary` failed because `"What is the latest stock market valuation of Microsoft and Nvidia?"` triggered `LiveAgriculturalWebResearcher`.
   - **Root Cause:** `should_trigger_research` triggered whenever `is_grounded=False`, without verifying agricultural domain relevance.
   - **Fix:** Added `AGRI_DOMAIN_MARKERS` domain-gating check in `should_trigger_research` so non-agricultural queries return `(False, "out_of_domain_non_agricultural", False)`.

3. **Static `/models` Route 404 When Started From `backend/` (`backend/app/main.py`, `backend/tests/test_offline_phase8.py`)**
   - **Symptom:** `test_models_static_route_serving` returned `404` for `/models/*.onnx` and `test_offline_phase8.py` failed to locate `models/` and `frontend/dist/` when pytest ran from `backend/`.
   - **Root Cause:** `main.py` used relative `Path("models")` instead of `_backend_dir.parent / "models"`.
   - **Fix:** Updated `main.py` to resolve `_backend_dir.parent / "models"` first and updated `test_offline_phase8.py` to resolve paths via `Path(__file__).resolve().parents[2]`.

4. **Upload Progress Bar Never Rendered on Send (`frontend/src/App.jsx`, `frontend/src/components/InputBar.jsx`)**
   - **Symptom:** `InputBar.jsx` checked `isLoading && hasAttachments`, which was always `false` after `handleSend` cleared `attachedImages` / `attachedPdf`.
   - **Fix:** Added `isUploadingAttachments` state in `App.jsx` and passed `isUploading` to `InputBar`.

5. **Stale Test Assertions After 7-Part Response & 4-Crop Upgrade**
   - **Files:** `backend/tests/test_ai_trust_and_monitoring.py`, `backend/tests/test_farmer_e2e_scenarios.py`, `backend/tests/test_offline_sync.py`.
   - **Fix:** Updated assertions to match the 7-part farmer response headers and 4-crop detector output (`["sugarcane", "tomato", "onion", "soybean"]`).
