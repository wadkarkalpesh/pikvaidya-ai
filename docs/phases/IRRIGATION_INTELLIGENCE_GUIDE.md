# PikVaidya AI — Irrigation Intelligence Guide

## Service & Endpoint
- **Service:** `backend/app/services/irrigation_service.py` (`IrrigationIntelligenceService`)
- **API:** `POST /api/v1/risk/irrigation`
- **Conversational Tool:** `irrigation_intelligence_tool` + `InlineIrrigationCard`

## Guardrails & Explainability
- Uses FAO-56 stage crop coefficients (`CROP_STAGE_KC` for `sugarcane`, `tomato`, `onion`, `soybean`), soil water-holding factors, soil moisture %, and 7d/48h rainfall.
- **No Fabricated Volumes:** `estimated_water_requirement_mm` is returned **only** when `crop`, `growth_stage`, and soil context (`soil_moisture_pct` or `soil_type`) are provided; otherwise returns `INSUFFICIENT_DATA` with `estimated_water_requirement_mm: null`.
- Every response includes `explainability` (`what_predicted`, `why_predicted`, `data_used`, `influencing_factors`, `uncertainty`, `missing_information`, `next_steps`).
