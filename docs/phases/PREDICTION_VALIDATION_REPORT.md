# PikVaidya AI — Prediction Validation Report

## Current Validation Status
- **Heuristic Agronomic & Guardrail Engines:** Verified via automated unit/integration tests (`test_predictive_agriculture.py`: `3 passed`) for irrigation guardrails, soybean yield uncertainty widening, soil prescription withholding, frost stress (`frost_stress_index`), and crop monitoring timelines.
- **ML Yield / Regression Models (RF / XGBoost / LightGBM):** `PENDING_MULTI_SEASON_HARVEST_DATA`. Because multi-season farm harvest datasets are not yet collected, PikVaidya AI uses transparent, bounded agronomic baselines with explicit uncertainty intervals rather than claiming fabricated MAE/RMSE/R² metrics.
