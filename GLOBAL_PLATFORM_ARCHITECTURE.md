# PikVaidya AI — Global Platform Architecture

## Multi-Country Design
- **Country Registry & DB Overrides:** `backend/app/services/global_registry.py` (`COUNTRY_PROFILES_DEFAULT`) + `CountryConfig` (`backend/app/models/country_config.py`) + `/api/v1/global` (`backend/app/api/routes/global_intel.py`).
- **Geospatial Isolation:** `country` → `state` → `district` → `taluka` → `village` across `Farm`, `FarmerMemory`, and `SurveillanceAlert`, with `country` filtering on `GET /api/v1/risk/surveillance` and `GET /api/v1/admin/surveillance`.
- **Single Farmer Experience:** Preserves the unified conversational interface while scoping weather, surveillance, and regulatory guardrails by country.
