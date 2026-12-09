# PikVaidya AI — Crop Yield Model Guide

## Supported Crops & Agronomic Baselines (`backend/app/services/yield_service.py`)
- **Sugarcane:** `35–55 tonnes/acre` (expected `45.0`)
- **Tomato:** `12–22 tonnes/acre` (expected `17.0`)
- **Onion:** `8–15 tonnes/acre` (expected `11.5`)
- **Soybean:** `0.7–1.4 tonnes/acre` (expected `1.05`)

## Explainability & Uncertainty Rules
- Always outputs `(min, expected, max)` ranges — never deterministic single-point yield promises.
- Computes 5 transparent multipliers (`variety`, `soil`, `irrigation`, `disease_impact`, `weather_stress`).
- Missing `variety` or `soil_type` widens downside uncertainty (`+0.04` each) and is explicitly listed in `assumptions`.
- Historical ML regression models (Random Forest / XGBoost / LightGBM) are pending multi-season farm harvest ground-truth collection.
