# PikVaidya AI — Global Knowledgebase & Regulatory Guardrail Guide

## Country-Aware Regulatory Guardrails (`POST /api/v1/global/regulatory-check`)
- Before chemical advice is issued, `check_chemical_authorization(country_code, crop)` verifies whether an authorized local pesticide registration table exists.
- Currently only **India (`IN`)** has curated CIBRC/ICAR crop-protection entries for `sugarcane`, `tomato`, `onion`, and `soybean`.
- For all other countries (`KE`, `BR`, `ID`, `US`, etc.), `authorized_chemical_advice_available` is `False` and chemical recommendations are withheld with referral to the local regulator (`PCPB`, `MAPA`, `EPA`, etc.).

## International Languages (`GET /api/v1/global/languages`)
- Active verified: `en`, `mr`, `hi`.
- Planned (`planned_pending_fluent_speaker_evaluation`): `es`, `fr`, `pt`, `ar`, `sw`, `id`, `vi`, `th`.
