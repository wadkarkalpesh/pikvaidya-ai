# PikVaidya AI — Feature Verification Matrix

**Date:** 2026-12-24

| Feature Area | Classification | Verification Evidence |
| :--- | :--- | :--- |
| **FastAPI Backend & 179 API Routes** | Working and verified | `http://127.0.0.1:8000/api/v1/health` (`200`, `6.9 ms`); 486/486 `pytest` passed |
| **React / Vite PWA Frontend** | Working and verified | `http://localhost:3000/` (`200`, `40.4 ms`); `npm test` 9/9 passed; `vite build` succeeded (`4.34s`) |
| **Email/Password Auth, JWT & Refresh Cookies** | Working and verified | Live Register (`201`), Login (`200`), `/me` (`200`), Unauthorized (`401`), `test_auth.py` passed |
| **User Profile Edit, Export & Account Deletion** | Working and verified | Live `PUT /me` (`200`), `DELETE /me` (`200`); `ProfileSettingsModal.jsx` built |
| **Google OAuth 2.0 / PKCE Backend Flow** | Blocked by external configuration | Backend PKCE/state/token logic verified in `test_google_oauth.py` (mocked); live login blocked because `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` are not configured in `.env` |
| **Chat History Persistence, Search, Rename, Delete, Pin** | Working and verified | Live `POST /multimodal-chat`, `GET /threads`, `GET /threads?q=`, `PATCH`, `DELETE` all `200`; `Sidebar.jsx` date grouping & pinning |
| **4-Crop Vision Inference (Sugarcane, Tomato, Onion, Soybean)** | Working and verified | Live CPU inference `200` for all 4 crops; blurry/dark/non-leaf/corrupted/unsupported rejected |
| **Grad-CAM Visual Explainability** | Working and verified | Verified in `tests/test_gradcam.py` and `test_master_acceptance_25.py` |
| **Multilingual Chat (Marathi, Hindi, English + Romanized)** | Working and verified | 108/108 tests passed in `test_100_farmer_questions.py` |
| **5-Section Agronomy & 8-Section Disease Guidance** | Working and verified | `agronomy_advisor.py` & `farmer_formatter.py` verified across `en`, `mr`, `hi` |
| **Weather, Soil Health Card, Yield & Economics** | Working and verified | Verified in `test_multimodal_orchestrator.py` and `test_soil_intelligence.py` |
| **Light/Dark Theme, Drag-Drop Uploads, Feedback, Retry** | Working and verified (code & build) | Built cleanly in `vite build`; live browser click-through blocked by inactive Chrome DevTools port |
| **Live Browser UI Testing (Desktop & Mobile)** | Blocked by external configuration | `chrome_devtools` MCP requires Chrome remote debugging (`DevToolsActivePort`), which is not enabled on host |
