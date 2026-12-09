# PikVaidya AI — Agricultural Data Integration Guide

## Verified Active Integrations vs. Local Knowledge Bases
1. **Weather Telemetry (Live External API):**
   - **Open-Meteo** (`https://api.open-meteo.com/v1/forecast` & `archive-api.open-meteo.com`) via `OpenMeteoProvider` and `WeatherFeatureEngineer`.
   - `POST /api/v1/risk/environmental` includes `risk_category`, `geographic_scope`, `time_period`, `supporting_evidence`, `data_freshness`, `uncertainty`, and `recommended_precautions`, clearly separating weather conduciveness from confirmed diagnosis.
2. **IMD Warnings:**
   - `IMDWeatherProvider.fetch_weather_alerts()` (`app/services/weather/imd_provider.py`) queries `https://api.imd.gov.in/public/warnings/district` **only when `IMD_API_KEY` is configured**; otherwise PikVaidya applies local IMD threshold rules to Open-Meteo telemetry.
3. **ICAR & Maharashtra Agricultural Universities (MPKV / VNMKV / Dr. PDKV):**
   - Stored as curated local knowledge documents in `data/knowledge_base/` and `app/db/seeds/`, indexed locally by `rag_indexer`. No unverified external scraping or fabricated institutional APIs are used.
