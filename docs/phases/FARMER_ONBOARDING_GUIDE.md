# PikVaidya AI — Farmer Onboarding Guide (Maharashtra Pilot)

## Supported Languages
- **Marathi (`mr`)** — Default conversational & UI language
- **Hindi (`hi`)**
- **English (`en`)**

## 3-Step Onboarding Workflow (`OnboardingModal.jsx` & `FarmMemoryModal.jsx`)
1. **Language & Identity:** Select `मराठी` / `हिन्दी` / `English`, enter farmer name and 10-digit mobile number.
2. **Location & Consent:** Enter **Village**, **Taluka**, and **District** (Maharashtra registry). Explicitly opt in via `location_consent` before any coordinates are stored or used for local weather advisories.
3. **Farm & Crop Details:** Enter land area (acres), soil type, irrigation method, primary crop (`sugarcane`, `tomato`, `onion`, `soybean`), and **Crop Growth Stage** (`germination`, `vegetative`, `flowering`, `fruiting`).

## Privacy Rules
- Coordinates (`latitude`, `longitude`) are discarded on `POST/PUT /api/v1/farms` unless `location_consent=True`.
- Farmers can export (`GET /api/v1/auth/me/export`) or permanently delete (`DELETE /api/v1/auth/me`) their account, farm records, and uploaded photos at any time.
