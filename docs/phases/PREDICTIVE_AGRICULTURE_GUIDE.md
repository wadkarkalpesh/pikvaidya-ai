# PikVaidya AI — Predictive Agriculture & Precision Farming Guide

## Decision Intelligence Engine (`LLMOrchestrator`)
`backend/app/services/rag/orchestrator.py` automatically selects from 10 domain tools based on the farmer's question and saved farm context:
1. `crop_diagnosis_tool`
2. `weather_risk_tool` (including `frost_stress_index`, heat, drought, waterlogging, wind)
3. `irrigation_intelligence_tool`
4. `district_surveillance_tool`
5. `soil_analysis_tool`
6. `yield_estimation_tool`
7. `farm_economics_tool`
8. `rag_knowledge_tool`
9. `document_analysis_tool`
10. `expert_referral_tool`

## Periodic Crop Growth Monitoring
- Endpoint: `GET /api/v1/crops/{crop_id}/monitoring-timeline` (`backend/app/api/routes/crops.py`)
- Tracks chronological `Diagnosis` + `ExpertReview` observations for a `CropCycle`, explicitly warning against inferring growth rate from unrelated or inconsistently framed photographs.
