# PikVaidya AI — Laboratory Integration Guide

## Soil Sample & Crop Disease Referrals (`LabReferral`)
- **Model & API:** `backend/app/models/lab_referral.py` + `POST/GET /api/v1/ecosystem/referrals`, `PATCH /api/v1/ecosystem/referrals/{id}/verify`.
- **Consent Gate:** `farmer_share_consent=True` is strictly enforced (`400 Bad Request` if `False`) before registering any referral.
- **Laboratory Confirmation Sync:** When an `EXPERT`/`ADMIN` verifies a `disease_sample` referral as `LAB_CONFIRMED`, `Diagnosis.lab_confirmed` is set to `True`, `Diagnosis.verification_tier` becomes `"laboratory_confirmed"`, `Diagnosis.lab_report_id` records the `sample_tracking_code`, and the farmer receives an in-app notification.
- **Manual Fallback:** Because public soil/pathology labs do not yet expose live APIs (`supports_api: False`), PikVaidya supports tracking codes and manual document upload/verification.
