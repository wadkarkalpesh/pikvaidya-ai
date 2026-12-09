# PikVaidya AI — Global Deployment Guide

## Readiness & External Dependencies
- **Current Status:** India/Maharashtra pilot architecture is `PRE_PILOT_READY`; international country profiles (`KE`, `BR`, `ID`, `US`) are `configurable_pending_regional_validation`.
- **Health & Backup:** `/health`, `/ready`, `scripts/backup_restore_db.py` (SQLite + PostgreSQL), and `X-Forwarded-For` rate limiting.
- **External Dependencies for International Rollout:**
  - Regional crop disease datasets, fluent-speaker language evaluations, local pesticide registration databases, live FX/mandi feeds, and regional hosting/data-residency deployments.
