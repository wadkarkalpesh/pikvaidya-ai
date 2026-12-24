# PikVaidya AI — Final Test Report

**Verification Date:** 2026-12-24  
**Environment:** Windows, Python 3.13.17, Node.js (`node --test`), Vite 6.4.5, FastAPI + SQLAlchemy

---

## 1. Automated Test Suite Results

| Suite | Command | Total | Passed | Failed | Skipped | Duration |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **Backend & AI Model Pytest (`backend/tests` + `tests/`)** | `.\backend\venv\Scripts\python.exe -m pytest backend/tests tests -q --tb=short` | **486** | **486** | **0** | **0** | `268.50s` |
| **Frontend Component & i18n Suite (`frontend/tests`)** | `npm test` | **9** | **9** | **0** | **0** | `130.01ms` |
| **Frontend Production Bundle (`vite build`)** | `npm run build` | **1** | **1** | **0** | **0** | `4.34s` |

- **106-Question Multilingual Suite (`backend/tests/test_100_farmer_questions.py`):** 108/108 test cases passed across Marathi (Devanagari & Romanized), Hindi (Devanagari & Romanized), and Basic English covering Seed Quantity, Fertilizer Quantity, Irrigation, Disease Diagnosis, Chemical Recommendations, Crop Spacing, Sowing & Planting, Soil Problems, Weather, and Harvesting.
- **Note on Mocked vs. Live Integration:** Google OAuth token exchange & ID token verification in `test_google_oauth.py` use mocked Google endpoints because `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` are not configured in `.env`.

---

## 2. Live Server & Endpoint Verification (`http://127.0.0.1:8000` & `http://localhost:3000`)

- **Frontend (`http://localhost:3000/`):** HTTP `200` (`40.4 ms`).
- **Backend Health (`http://127.0.0.1:8000/api/v1/health`):** HTTP `200` (`6.9 ms`).
- **Auth Lifecycle:** Register (`201`) → Login (`200`) → `/me` (`200`) → Profile Update (`200`) → Unauthorized `/me` (`401`) → Delete Account (`200`).
- **Chat & DB Lifecycle:** Multimodal Chat (`200`, `613.2 ms`, `lang: "mr"`) → List Threads (`200`) → Search Threads `?q=sugarcane` (`200`) → Rename Thread (`200`) → Delete Thread (`200`).
- **Real AI Image Inference (CPU):**
  - Clear textured leaf across `sugarcane` (`1882.3 ms`), `tomato` (`713.9 ms`), `onion` (`858.8 ms`), `soybean` (`737.7 ms`) → HTTP `200`, `has_diag: true`.
  - Blurry (`424.0 ms`), Dark (`442.9 ms`), Non-leaf (`490.1 ms`), Corrupted (`790.1 ms`) → cleanly rejected (`has_diag: false`).
  - Unsupported crop (`cotton`) → HTTP `200` with explicit supported-crop notice.
- **Concurrency (5 parallel workers, 10 requests):** `10/10` HTTP `200`, `p50: 11.8 ms`, `max: 28.4 ms`.
- **Browser DevTools QA:** Blocked (`chrome_devtools` MCP could not connect because Chrome remote debugging `DevToolsActivePort` is not active on this machine; `playwright` is not installed).
