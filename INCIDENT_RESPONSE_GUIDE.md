# PikVaidya AI — Incident Response & Recovery Guide

## 1. Health & Readiness Checks
- **Liveness:** `GET /health`
- **Readiness (DB + ML model):** `GET /ready` (returns `503` if DB or primary model is unavailable)
- **Technical Telemetry:** `GET /api/v1/technical/monitoring/predictions`, `GET /api/v1/admin/audit-logs`

## 2. Model Incident & Rollback
If a newly activated model checkpoint causes elevated uncertainty rates or inference errors:
1. Inspect active versions: `GET /api/v1/technical/models/{crop}/versions`
2. Roll back immediately via Technical Portal (`Rollback` button) or `POST /api/v1/technical/models/{crop}/rollback`.
3. Verify `AuditLog` entry and `GET /ready` status.

## 3. Database Backup & Recovery
- **SQLite Backup:** `python scripts/backup_restore_db.py backup --sqlite-path backend/pikvaidya.db`
- **SQLite Restore:** `python scripts/backup_restore_db.py restore --sqlite-path backend/pikvaidya.db --file backups/<snapshot>.sqlite`
- **PostgreSQL Backup:** `python scripts/backup_restore_db.py backup --database-url "$DATABASE_URL"`
- **PostgreSQL Restore:** `python scripts/backup_restore_db.py restore --database-url "$DATABASE_URL" --file backups/<snapshot>.dump`

## 4. Security & Privacy Incidents
- Rate limiting (`SlidingWindowRateLimiter`) throttles auth/chat (60/min) and inference (120/min) per client IP (`X-Forwarded-For` aware).
- Compromised accounts can be deactivated via `PATCH /api/v1/admin/users/{id}/status` and all actions are recorded in immutable `audit_logs`.
