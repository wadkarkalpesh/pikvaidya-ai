# PikVaidya AI — State Configuration Guide

## Configured States (`INDIA_STATES_CONFIG`)
| State | Code | Status | Verified Vision Crops | Weather & RAG |
| :--- | :---: | :--- | :--- | :---: |
| **Maharashtra** | `MH` | `pilot_active` | `sugarcane`, `tomato`, `onion`, `soybean` | Active |
| **Karnataka** | `KA` | `weather_and_rag_ready_models_pending_regional_validation` | Pending regional validation | Active |
| **Madhya Pradesh** | `MP` | `weather_and_rag_ready_models_pending_regional_validation` | Pending regional validation | Active |
| **Punjab** | `PB` | `weather_and_rag_ready_models_pending_regional_validation` | Pending regional validation | Active |
| **Gujarat** | `GJ` | `weather_and_rag_ready_models_pending_regional_validation` | Pending regional validation | Active |
| **Uttar Pradesh** | `UP` | `weather_and_rag_ready_models_pending_regional_validation` | Pending regional validation | Active |

Adding a new state requires adding its entry to `INDIA_STATES_CONFIG` (`regional_registry.py`) and district centroids to `MULTI_STATE_EXTRA_DISTRICTS` (`locations.py`) — zero code changes in core routes.
