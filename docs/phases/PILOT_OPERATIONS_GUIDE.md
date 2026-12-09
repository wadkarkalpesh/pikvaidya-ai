# PikVaidya AI — Pilot Operations Guide

## 12-Step Pilot Execution Workflow
1. Select pilot districts/talukas (e.g., Pune/Baramati, Kolhapur, Nashik, Latur) and confirm institutional/KVK participation.
2. Provision authorized `EXPERT` and `ADMIN` accounts via `/admin`.
3. Onboard consenting farmers in Marathi, Hindi, or English via `OnboardingModal` / `/api/v1/farms`.
4. Register active `CropCycle`s with sowing date and growth stage.
5. Enable conversational AI, leaf photo diagnosis, soil PDF analysis, weather risk checks, and yield/cost estimation.
6. Monitor district-level anonymized trends (`GET /api/v1/admin/pilot-analytics` and `AdminPortal.jsx`), distinguishing **suspected** AI cases from **expert-confirmed** cases.
7. Route low-confidence (`< 0.65`) or farmer-escalated cases to the Expert Review Queue (`POST /api/v1/experts/request-review`).
8. Authorized experts confirm or correct diagnoses (`POST /api/v1/experts/reviews/{id}/submit`), triggering in-app `EXPERT_REVIEW` notifications.
9. Collect optional farmer feedback (`POST /api/v1/experts/feedback`); keep `FarmerFeedback` strictly segregated from ground-truth training labels.
10. Track field agreement vs. controlled benchmarks via `GET /api/v1/technical/field-validation/summary`.
11. Run scheduled database backups (`scripts/backup_restore_db.py backup`) and monitor `/ready` + `/api/v1/technical/monitoring/predictions`.
12. Retrain/promote candidate checkpoints only after offline benchmark + dummy-tensor validation (`POST /api/v1/technical/models/{crop}/activate-version`).
