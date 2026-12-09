# PikVaidya AI — India Deployment Guide

## Production & Multi-State Readiness
- **Health & Readiness:** `GET /health` and `GET /ready` (verifies DB + ML model).
- **Database Migrations & Backups:** Automatic schema verification in `app/main.py` lifespan + `scripts/backup_restore_db.py` (SQLite binary backup/restore and PostgreSQL `pg_dump`/`pg_restore`).
- **Rate Limiting & Security:** `SlidingWindowRateLimiter` (`X-Forwarded-For` aware), security headers middleware, and strict Farmer / Admin / Technical RBAC.
- **External Dependencies for Nationwide Rollout:**
  - Live Agmarknet/e-NAM API credentials for real-time mandi prices (currently static reference estimates only).
  - Formal institutional agreements with State Agricultural Universities (SAUs) / KVKs outside Maharashtra.
  - Regional crop dataset collection and native-speaker validation for planned states/languages.
