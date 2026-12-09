# PikVaidya AI — AI Model Development & Integration Roadmap

**Created:** December 2, 2026  
**Objective:** Resolve all verified AI/ML bugs, calibration gaps, ONNX parity issues, backend/frontend integration defects, and documentation clutter identified in `AI_CURRENT_STATE_AUDIT.md`.

---

## Priority 1 — Critical AI & Inference Fixes (Immediate)
1. **Fix `backend/app/main.py` SPA catch-all route ordering**: Ensure `/health` and `/` are registered before `/{filename:path}` so `/health` always returns JSON.
2. **Fix Sugarcane Model Selection & ONNX Export (`scripts/export_onnx.py` & `backend/app/services/model_service.py`)**:
   - Export the stronger `models/sugarcane/efficientnet_b0/best_model.pth` (`93.16%` test acc) and `models/sugarcane/mobilenet_v3/best_model.pth` (`84.05%` test acc) OR verify/re-evaluate so the best validated checkpoint is served consistently across PyTorch and ONNX.
   - Fix `model_service.py` `predict_onnx()` so it does not needlessly load full PyTorch `.pth` weights when reading metadata, and fix `get_onnx_session()` so it never mislabels an FP32 fallback as `ONNX-INT8`.
3. **Fix Crop Detector (`scripts/train_crop_detector.py` & `backend/app/services/crop_detector.py`)**:
   - Export `crop_detector` to ONNX for parity/edge readiness, ensure `LeafListDataset` raises/skips corrupted images cleanly rather than returning zero tensors, and verify OOD gating thresholds.

## Priority 2 — Confidence Calibration & Evaluation Parity (Phase 4 & 12)
4. **Compute & Persist Missing Calibration Metrics (`calibration_metrics.json`)**:
   - Run `TemperatureScaler` + `compute_calibration_ece` on `sugarcane` (`efficientnet_b0` and `mobilenet_v3`) validation/test manifests and `onion/mobilenet_v3` test set (`T*=1.3047` ECE verification).
5. **Verify PyTorch vs ONNX FP32 vs ONNX INT8 Parity**:
   - Add automated parity tests comparing PyTorch, ONNX FP32, and ONNX INT8 logits/argmax/latency/size across all 3 crops (`sugarcane`, `tomato`, `onion`).

## Priority 3 — Backend & Frontend AI Integration Fixes (Phase 7–14)
6. **Fix `diagnostic_service.py`**: Forward `latitude`, `longitude`, and `district` in `run_standalone_prediction()` to `AdvisoryGenerateRequest` so weather context is not stuck on Kolhapur.
7. **Fix `segmentation_service.py`**: Remove duplicate `_compute_foliar_metrics()` call in `validate_image_quality()`.
8. **Fix `multimodal.py` & `soil.py` / `soil_service.py`**:
   - Wrap `weather_feature_engineer.get_historical_profile()` in `assess_standalone_weather_risk()` with graceful fallback.
   - Add upload size cap (10 MB) and extension/magic-byte check to `upload_soil_report()`.
   - Stop silently defaulting unsupported `crop_name` to `"sugarcane"` in `analyze_soil()` and `execute_soil_analysis_tool()` (return explicit unsupported-crop warning/guidance).
9. **Fix `frontend/src/offline/edgeInference.js` & `syncManager.js`**:
   - Align `MODEL_CONFIG` paths with actual `/models/*_int8.onnx` files in `frontend/public/models/` and apply calibrated `T*` temperature scaling (`0.835` tomato, `1.3047` onion, plus sugarcane `T*`).
   - Fix `syncManager.js` field mapping to match `UnifiedCropHealthPredictResponse` (`crop_type`, `gradcam_image_url`, `advisory_recommendations`, `weather_risk`).
10. **Fix `scripts/train_multimodal_fusion.py`**: Replace simulated `np.random.rand() < 0.88` Baseline A with real `model_service` / checkpoint inference on the 24 survey points (where images exist) or clearly mark image-only baseline as unavailable if survey images are absent.

## Priority 4 — Testing, Documentation Consolidation & Cleanup (Phase 15–17 + Mandatory Cleanup)
11. **Comprehensive AI & Integration Testing**: Run real-model inference tests, OOD/blur/dark/corrupt/unsupported-crop tests, ONNX parity tests, backend `pytest`, and frontend `npm test` + `npm run build`.
12. **Documentation Consolidation & `.md` Cleanup**:
    - Consolidate the 8 redundant docs into authoritative guides, permanently delete the 55 obsolete/superseded `.md` files, update `README.md` and script references, and verify zero broken links.
13. **GitHub Push**: Commit all verified fixes and cleaned documentation and push to `origin/main`.
