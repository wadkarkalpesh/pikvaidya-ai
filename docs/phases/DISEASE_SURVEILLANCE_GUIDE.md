# PikVaidya AI — Disease Surveillance Guide

## 4-Tier Case Verification Classification
PikVaidya AI strictly separates diagnosis records (`Diagnosis.verification_tier` & `Diagnosis.lab_confirmed`) into four tiers:
1. `suspected`: Unreviewed low-confidence (`< 0.65`) or farmer-reported observations.
2. `ai_predicted`: Unreviewed model predictions (`confidence >= 0.65`).
3. `expert_reviewed`: Verified by an authorized agricultural expert via `ExpertReview` (`CONFIRMED` or `CORRECTED`).
4. `laboratory_confirmed`: Confirmed via laboratory test (`Diagnosis.lab_confirmed=True`).

## Trend & Spike Detection
- Compares confirmed cases in the most recent 7 days (`recent_7d_confirmed`) against the prior 7-day baseline (`baseline_7d_confirmed`).
- Classifies trends as `RISING` (`recent_7d >= 3` and `spike_ratio >= 1.5`), `STABLE`, or `INSUFFICIENT_DATA`.
- **Coverage Disclaimer:** Every surveillance response states that absence of reports does not guarantee a disease-free area.
