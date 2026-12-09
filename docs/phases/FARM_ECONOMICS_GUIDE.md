# PikVaidya AI — Farm Economics Guide

## Cost & Profitability Engine (`backend/app/services/economics_service.py`)
- Tracks all 12 standardized expense categories (`ExpenseCategory` in `app/models/farm_economics.py`).
- Supports `sugarcane`, `tomato`, `onion`, and `soybean` (`REFERENCE_COST_PER_ACRE` & `REFERENCE_MARKET_PRICES`).
- Calculates `total_production_cost`, `cost_per_acre`, `cost_per_unit`, `break_even_selling_price`, `yield_scenarios` (`conservative`, `baseline`, `optimistic`), and 4 `scenario_comparisons`.
- Every monetary figure is tagged with provenance (`farmer_entered`, `market_reference`, `model_estimated`) and a strict non-guarantee disclaimer.
