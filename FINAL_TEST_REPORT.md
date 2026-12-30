# PikVaidya AI — Final Test Report

**Date:** 2026-12-30  
**Environment:** Windows, Python 3.13.17, Node.js (`npm test`), Vite 6.4.5, FastAPI (`127.0.0.1:8000`), React (`127.0.0.1:5173`)

## 1. Automated Test Suites

| Suite | Command | Passed | Failed | Skipped | Notes |
|---|---|---:|---:|---:|---|
| Backend Full Suite | `python -m pytest tests/ -q --tb=short` | 500 | 0 | 1 | Ran in `348.12s (0:05:48)` after all fixes |
| Frontend Unit & Architecture Suite | `npm test` (`node --test tests/frontend.test.mjs`) | 9 | 0 | 0 | Ran in `224.39ms` |
| Frontend Production Build | `npm run build` (`vite build`) | 1 | 0 | 0 | Built in `10.94s`, PWA `sw.js` generated |

## 2. Live HTTP End-to-End Workflows (`http://127.0.0.1:8000`)

| Workflow | Result | Details |
|---|---|---|
| Workflow A: New Farmer (Register -> Login -> Marathi Chat -> History) | PASS | `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `POST /api/v1/assistant/multimodal-chat` (`"usa madhe lagvad kiti taku"` -> `language="mr"`), `GET /api/v1/assistant/threads` |
| Workflow B: Crop Diagnosis (Image Upload -> Quality -> Model -> Advisory) | PASS | `POST /api/v1/assistant/multimodal-chat` with tomato leaf image returned `diagnostic_result` |
| Workflow D: Weather-Based Advice (Pune Spray Risk) | PASS | Returned live `weather_result` with `last_updated` and risk-only disclaimer |
| Workflow E: Returning Farmer & Cross-User Isolation | PASS | Owner thread retrieval returned `200`; second user returned `403`; unauthenticated returned `401` |

## 3. External / Blocked Verification

- **Live Chrome DevTools Browser Inspection & Screenshots:** Blocked (`DevToolsActivePort` not found at `C:\Users\DEEPAK\AppData\Local\Google\Chrome\User Data\DevToolsActivePort`). Frontend HTTP serving (`200 OK` at `http://127.0.0.1:5173/`), `npm test` (9/9), and `vite build` passed.
- **Live Google OAuth Interactive Consent:** Blocked in automated headless run because real Google user consent requires an interactive browser session; OAuth endpoint routing, state validation, and error handling are verified in backend tests.
