# PikVaidya AI — Soil & Nutrient Intelligence Guide

## Supported Parameters (`backend/app/services/soil_service.py`)
- Macronutrients & Chemistry: `ph`, `ec_ds_m`, `organic_carbon_pct`, `nitrogen_kg_ha`, `phosphorus_kg_ha`, `potassium_kg_ha`
- Micronutrients & Moisture: `zinc_ppm`, `iron_ppm`, `boron_ppm`, `sulphur_ppm`, `manganese_ppm`, `copper_ppm`, `soil_moisture_pct`
- Supported Crops: `sugarcane`, `tomato`, `onion`, `soybean`

## Measured vs. Estimated Guardrails
- Every parameter is tagged with `is_measured` and `provenance` (`measured_lab_report`, `farmer_reported`, `estimated_regional`, or `not_measured`).
- When **zero** measured parameters are supplied, `recommended_npk_ratio` is set to `"Not prescribed (measured soil report values required)"` and exact kg/ha fertilizer doses are withheld.
