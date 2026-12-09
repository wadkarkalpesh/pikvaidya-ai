# PikVaidya AI — India Expansion Architecture

## Multi-State Platform Design
- **Configurable Regional Registry:** `backend/app/services/regional_registry.py` (`INDIA_STATES_CONFIG`, `CROP_EXPANSION_CATALOG`, `INDIAN_LANGUAGES_REGISTRY`, `CENTRAL_GOVERNMENT_SCHEMES`).
- **Geospatial Hierarchy:** `state` → `district` → `taluka` → `village` across `Farm`, `FarmerMemory`, and `SurveillanceAlert` models, with `INDIA_DISTRICTS` in `backend/app/services/weather/locations.py`.
- **APIs (`/api/v1/regions`):**
  - `GET /api/v1/regions/states`
  - `GET /api/v1/regions/districts?state=...`
  - `GET /api/v1/regions/crops`
  - `GET /api/v1/regions/languages`
  - `GET /api/v1/regions/schemes?state=...`
  - `GET /api/v1/regions/market-prices?state=...&crop=...`
- **Single Farmer Conversational UI:** `OnboardingModal.jsx` dynamically filters districts by selected state while preserving the unified chat interface.
