# PikVaidya AI — National Data Governance

## Privacy, Consent & Data Protection Controls
- **Consent Management:** `Farm.location_consent` (+ `location_consent_at`) and `FarmerMemory.consent_granted` gate GPS coordinate storage and weather advisories.
- **Data Minimization & Anonymization:** District/state surveillance (`GET /api/v1/risk/surveillance`) enforces `min_farmers=3` k-anonymity on sub-district buckets and never exposes farmer PII or exact coordinates.
- **Data Portability & Right to Erasure:** `GET /api/v1/auth/me/export` exports user/farm/diagnosis/memory records; `DELETE /api/v1/auth/me` cascades DB deletion and unlinks uploaded diagnosis images.
- **Audit Logging:** Immutable `audit_logs` track auth, role updates, expert reviews, model rollbacks, and alert approvals/dismissals.
