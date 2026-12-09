# PikVaidya AI — Early Warning System

## Evidence-Based Alert Lifecycle (`SurveillanceAlert`)
- **Model:** `backend/app/models/surveillance_alert.py` (`AlertType`, `AlertSeverity`, `AlertStatus`)
- **Threshold Rule:** `OUTBREAK_SPIKE` / `REPEATED_REPORTS` alerts are generated **only** when `confirmed_cases >= 3` (`min_confirmed`). Weather data or unverified AI predictions alone never trigger outbreak alerts.
- **Duplicate Suppression:** `alert_key = "{district}:{crop}:{disease}:{alert_type}"` prevents duplicate `PENDING_APPROVAL` or `ACTIVE` alerts.
- **Expert Approval:** Newly generated alerts start as `PENDING_APPROVAL` and become visible on `GET /api/v1/risk/surveillance` and conversational AI only after `POST /api/v1/admin/alerts/{id}/approve`.
- **Expiry & False-Alert Monitoring:** `expire_stale_alerts()` transitions alerts past `expires_at` to `EXPIRED`. Admins can dismiss false positives via `POST /api/v1/admin/alerts/{id}/dismiss`, updating `false_alert_rate`.
