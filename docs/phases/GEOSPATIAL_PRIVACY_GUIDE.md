# PikVaidya AI — Geospatial Privacy Guide

## Privacy & k-Anonymity Controls
- **No Public Coordinates or Farmer PII:** `GET /api/v1/risk/surveillance`, `GET /api/v1/risk/outbreaks`, and `GET /api/v1/admin/surveillance` never return farmer names, emails, mobile numbers, or exact `latitude`/`longitude`.
- **Consent-Gated Coordinates:** `Farm` coordinates are stored only when `location_consent=True` (with `location_consent_at` timestamp).
- **k-Anonymity Threshold (`min_farmers=3`):** Sub-district buckets (`granularity="taluka"` or `"village"`) with fewer than `min_farmers` distinct farmers are suppressed (`privacy_suppressed_buckets`) to prevent small-area re-identification.
- **Portal RBAC:** Full surveillance, alert evaluation, approval, and dismissal endpoints require `ADMIN` / `SUPER_ADMIN` / `SUPPORT_OPERATOR` authentication (`401`/`403` otherwise).
