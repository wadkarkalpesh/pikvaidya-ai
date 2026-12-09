# PikVaidya AI — Reproducible Demonstration Guide

This guide walks through an end-to-end live demonstration of PikVaidya AI's verified capabilities.

## 1. Application Startup
```powershell
# Terminal 1 — Backend (http://127.0.0.1:8000)
.\backend\venv\Scripts\uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000

# Terminal 2 — Frontend (http://127.0.0.1:5173)
cd frontend; npm run dev
```
Verify readiness: open `http://127.0.0.1:8000/ready` (returns `status: "ready"`).

## 2. Farmer Login & Onboarding
1. Open `http://127.0.0.1:5173/`.
2. Click **Sign In / Register** in the sidebar to register or log in as a farmer.
3. Click **Setup My Farm** (`OnboardingModal`) to select language (`मराठी` / `हिन्दी` / `English`), State, District, Village, Taluka, `location_consent`, primary crop, and growth stage.

## 3. Conversational Interaction & Multilingual Support
- Switch languages via the sidebar (`मराठी` / `हिन्दी` / `English`).
- Ask a question in Marathi or English (e.g., *"माझ्या उसाच्या पिकासाठी आज फवारणी करावी का?"* or *"Does my soybean crop need irrigation?"*).

## 4. Crop Image Upload & Image Validation
- Click the camera/image icon in `InputBar` and upload a blurry or non-leaf image first to demonstrate the **7-step image quality gate** (HTTP 422 clear retake message).
- Upload a valid leaf photo (Sugarcane, Tomato, Onion, or select Soybean manually).

## 5. Disease Prediction & Grad-CAM Explainability
- Observe `InlineDiagnosisCard` displaying the predicted condition, calibrated confidence, **Grad-CAM** highlighted spot overlay toggle, and honest severity policy.

## 6. Weather-Aware Information & Agricultural Recommendations
- Observe `InlineWeatherCard` (spray window, stress summary) and the 7-section plain-language guidance (what is the problem, main cause, immediate actions, verified medicines + organic methods, application safety, prevention, when to check again).

## 7. Conversation History
- Create a new chat, rename/pin a previous thread in the sidebar, and reload the page to verify PostgreSQL/SQLite + local thread persistence.
