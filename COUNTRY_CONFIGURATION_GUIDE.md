# PikVaidya AI — Country Configuration Guide

## Configured Profiles (`GET /api/v1/global/countries`)
- **IN (India):** `active_pilot_india`, currency `INR`, `acres`, `C`, `mr`/`hi`/`en`, `CIBRC`, `DPDP Act 2023`.
- **KE (Kenya):** `configurable_pending_regional_validation`, currency `KES`, `acres`, `C`, `en` (`sw` planned), `PCPB`, `Kenya Data Protection Act 2019`.
- **BR (Brazil):** `configurable_pending_regional_validation`, currency `BRL`, `hectares`, `C`, `en` (`pt` planned), `MAPA / ANVISA`, `LGPD`.
- **ID (Indonesia):** `configurable_pending_regional_validation`, currency `IDR`, `hectares`, `C`, `en` (`id` planned), `Kementan`, `UU PDP 2022`.
- **US (United States):** `configurable_pending_regional_validation`, currency `USD`, `acres`, `F`, `en` (`es` planned), `US EPA`.

Administrators (`ADMIN`/`SUPER_ADMIN`) can add or update country profiles via `PUT /api/v1/global/countries/{country_code}` with immutable `AuditLog` tracking.
