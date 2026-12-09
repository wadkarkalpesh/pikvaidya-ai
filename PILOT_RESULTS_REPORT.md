# PikVaidya AI — Pilot Results Report

**Current Pilot State:** `PRE_PILOT_READY` (Automated pre-launch verification complete; live Maharashtra farmer cohort has not yet been onboarded).

## Success Metrics & Baseline Targets
| Metric | Target | Current Observed Value | Source |
| :--- | :---: | :---: | :--- |
| Farmer Onboarding Completion Rate | >= 80% | `PENDING_PILOT_DATA` | Pilot cohort tracking |
| Diagnosis Completion Rate | >= 90% | `PENDING_PILOT_DATA` | `GET /api/v1/admin/pilot-analytics` |
| Uncertain Prediction Rate (`conf < 0.65`) | <= 20% | `PENDING_PILOT_DATA` (live DB) | `GET /api/v1/admin/pilot-analytics` |
| Expert Review Agreement Rate | >= 85% | `PENDING_FIELD_COLLECTION` (`evaluated_reviews == 0`) | `GET /api/v1/technical/field-validation/summary` |
| Farmer Satisfaction (1-5) | >= 4.0 | `PENDING_PILOT_DATA` | `FarmerFeedback` |
| Offline Sync Success Rate | >= 95% | Verified in unit/integration tests | `syncManager.js` |

*Note: No pilot participant counts, field accuracy scores, or satisfaction ratings are fabricated in this report. Actual values populate automatically once consenting farmers and authorized experts use the deployed system.*
