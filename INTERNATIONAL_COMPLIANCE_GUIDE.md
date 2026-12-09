# PikVaidya AI — International Compliance & Privacy Guide

## Regional Privacy & Governance Controls
- **Country-Specific Privacy Frameworks:** Tracked per country profile (`DPDP Act 2023`, `Kenya DPA 2019`, `LGPD`, `UU PDP 2022`).
- **Consent & Data Minimization:** `Farm.location_consent`, `FarmerMemory.consent_granted`, and `LabReferral.farmer_share_consent` enforce opt-in data sharing.
- **Cross-Region Isolation:** Surveillance and farm queries filter strictly by `country` and `state`, with `min_farmers=3` k-anonymity on sub-district buckets.
- **Portability & Deletion:** `GET /api/v1/auth/me/export` and `DELETE /api/v1/auth/me` work across all farmer accounts.
