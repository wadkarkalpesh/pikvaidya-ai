# PikVaidya AI — Crop Model Expansion Guide

## Verified Active Models vs. Planned Crops (`CROP_EXPANSION_CATALOG`)
- **Verified Active:** `sugarcane` (5 classes), `tomato` (10 classes), `onion` (4 classes), `soybean` (3 classes, manual selection).
- **Planned (`planned_pending_dataset_and_validation`):** `rice`, `wheat`, `cotton`, `maize`, `chickpea`, `groundnut`, `pulses`, `millets`.

## Gatekeeping Rules
Every new crop must pass:
1. Licensed dataset provenance & class balance audit.
2. Expert-reviewed ground-truth labels.
3. Independent test evaluation + temperature-scaled calibration.
4. Dummy-tensor forward pass validation via `POST /api/v1/technical/models/{crop}/activate-version`.
5. Independent regional field validation (`GET /api/v1/technical/field-validation/summary`).
