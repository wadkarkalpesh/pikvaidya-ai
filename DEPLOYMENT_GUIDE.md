# PikVaidya AI — Deployment & Operations Guide

**Document Version:** 3.0  
**Updated:** November 27, 2026  
**Deployment Readiness:** Pre-Field Staging / Controlled KVK Evaluation *(see [`PRODUCTION_READINESS_REPORT.md`](PRODUCTION_READINESS_REPORT.md))*

---

## 1. System Prerequisites & Runtime Stack

Verified directly against `Dockerfile`, `docker-compose.yml`, `backend/requirements.txt`, and `frontend/package.json`:

| Component | Verified Requirement / Configuration |
| :--- | :--- |
| **Python Runtime** | Python `3.11` (Docker image: `python:3.11-slim`), `3.12`, or `3.13` locally |
| **Node.js Runtime** | Node.js `20` (`node:20-alpine` in `Dockerfile`) for React 18 + Vite 6 SPA build |
| **Database Driver** | **`psycopg[binary]>=3.1.18`** (`postgresql+psycopg://`, **psycopg3** — NOT `psycopg2`) |
| **Relational Database** | PostgreSQL `16` (`postgres:16-alpine` in `docker-compose.yml`) for staging/prod; SQLite supported for local dev & `pytest` |
| **ML Runtime** | CPU-optimized `torch`, `torchvision`, `onnxruntime>=1.17.0` |
| **System Packages (Linux)** | `curl`, `libgomp1` (OpenMP runtime required by PyTorch/ONNX Runtime) |

---

## 2. Environment Variables (`backend/app/core/config.py`)

Exact `Settings` fields defined in [`backend/app/core/config.py`](backend/app/core/config.py) (loaded from `.env` or `backend/.env` via `pydantic-settings`):

| Variable | Default Value | Required / Notes |
| :--- | :--- | :--- |
| `ENVIRONMENT` | `"development"` | Set `"staging"` or `"production"` to enforce strict `SECRET_KEY` and `CORS_ORIGINS` validators. |
| `SECRET_KEY` | `INSECURE_DEFAULT_SECRET_KEY` | **Mandatory in `staging`/`production`:** must be non-default and `>= 32` characters. |
| `DATABASE_URL` | `postgresql+psycopg://postgres:postgres@localhost:5432/pikvaidya` | Must use **`postgresql+psycopg://`** (psycopg3) for PostgreSQL, or `sqlite:///...` for local single-node dev. |
| `CORS_ORIGINS` | `["http://localhost:3000","http://localhost:5173","http://127.0.0.1:3000","http://127.0.0.1:5173"]` | JSON array of allowed origins. Wildcard `"*"` is **forbidden** in `staging`/`production`. |
| `UPLOAD_DIR` | `"uploads"` | Directory for sanitized diagnostic uploads and Grad-CAM heatmaps. |
| `MAX_UPLOAD_SIZE_MB` | `10` | Maximum image upload size in megabytes (returns HTTP `413` if exceeded). |
| `LORAWAN_WEBHOOK_SECRET` | `None` | Optional in `development`; **required** (`X-LoRaWAN-Secret` header) in `staging`/`production` for `POST /api/v1/iot/lorawan/uplink`. |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `60` | JWT expiration window in minutes (`HS256`). |
| `OPENAI_API_KEY` | `None` | Optional external LLM synthesis key (`OPENAI_MODEL` defaults to `"gpt-4o-mini"`). |
| `GEMINI_API_KEY` | `None` | Optional external LLM synthesis key (`GEMINI_MODEL` defaults to `"gemini-2.0-flash"`). |
| `OLLAMA_BASE_URL` | `None` | Optional local Ollama server URL (`OLLAMA_MODEL` defaults to `"llama3.1"`). |

> [!NOTE]
> When none of `OPENAI_API_KEY`, `GEMINI_API_KEY`, or `OLLAMA_BASE_URL` is set, the orchestrator automatically uses its **deterministic grounded synthesizer** (`_synthesize_deterministic_reply`) offline with zero external LLM calls.

### Example `.env` / `backend/.env`
```bash
ENVIRONMENT=production
SECRET_KEY=<generate-with-python-secrets.token_urlsafe(48)>
ACCESS_TOKEN_EXPIRE_MINUTES=60
DATABASE_URL=postgresql+psycopg://pikvaidya_user:<strong-password>@127.0.0.1:5432/pikvaidya_db
CORS_ORIGINS=["https://app.example.org"]
UPLOAD_DIR=/app/uploads
MAX_UPLOAD_SIZE_MB=10
LORAWAN_WEBHOOK_SECRET=<strong-webhook-secret>
```

---

## 3. Containerized Deployment (`Dockerfile` & `docker-compose.yml`)

PikVaidya AI uses a **root multi-stage `Dockerfile`** ([`Dockerfile`](Dockerfile)) and **root `docker-compose.yml`** ([`docker-compose.yml`](docker-compose.yml)):

### 3.1 Multi-Stage Build Summary (`Dockerfile`)
1. **Stage 1 (`frontend-builder` — `node:20-alpine`):** Copies `frontend/package*.json`, runs `npm ci --prefer-offline --no-audit`, copies `frontend/`, and runs `npm run build` to produce `/build/frontend/dist`.
2. **Stage 2 (`production-runtime` — `python:3.11-slim`):**
   - Installs `curl` and `libgomp1`.
   - Installs CPU-only `torch` and `torchvision` from `https://download.pytorch.org/whl/cpu`.
   - Installs [`backend/requirements.txt`](backend/requirements.txt).
   - Copies `backend/`, `models/`, `data/`, and compiled `/app/frontend/dist`.
   - Creates non-root user `pikvaidya` and exposes port `8000`.
   - Healthcheck: `curl -f http://127.0.0.1:8000/health || exit 1`.
   - Entrypoint: `python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --app-dir backend` (single worker).

### 3.2 Docker Compose Stack (`docker-compose.yml`)
- `postgres`: `postgres:16-alpine` with `pikvaidya_pgdata` volume and `pg_isready` healthcheck on port `5432`.
- `api`: builds root `Dockerfile`, depends on healthy `postgres`, mounts `pikvaidya_uploads:/app/uploads`, binds port `8000:8000`.

> [!WARNING]
> `docker-compose.yml` contains placeholder development credentials (`POSTGRES_PASSWORD=pikvaidya_secret`, `SECRET_KEY=pikvaidya-production-key-change-in-real-deployment-32chars`). Override `POSTGRES_PASSWORD`, `DATABASE_URL`, `SECRET_KEY`, and `CORS_ORIGINS` via an untracked `.env` or secrets manager before deploying beyond local Docker testing.

```bash
# Build and start PostgreSQL 16 + unified FastAPI/SPA container
docker compose up --build -d

# Run Alembic migrations inside the running API container
docker compose exec api alembic -c backend/alembic.ini upgrade head
```

---

## 4. Database Migrations (`backend/alembic.ini`)

Alembic is configured in [`backend/alembic.ini`](backend/alembic.ini) and [`backend/alembic/env.py`](backend/alembic/env.py), which automatically overrides `sqlalchemy.url` with `settings.DATABASE_URL`.

### Migration Commands
```bash
# Recommended (from backend/ directory, since backend/alembic.ini sets script_location = alembic):
cd backend && alembic upgrade head

# On Windows using the backend venv from repository root:
Push-Location backend; .\venv\Scripts\python.exe -m alembic upgrade head; Pop-Location
```

> [!NOTE]
> `backend/alembic.ini` configures `script_location = alembic`. Running `alembic -c backend/alembic.ini upgrade head` from the repository root will fail with `Path doesn't exist: alembic` unless executed with `backend/` as the working directory (or with `script_location` adjusted). Inside `backend/`, revisions `001`–`004` execute cleanly on both PostgreSQL (`postgresql+psycopg://`) and SQLite.

### Revision History (`001` – `004`)
| Revision | File | Schema Changes |
| :--- | :--- | :--- |
| `001` | `001_initial_schema.py` | Creates `users`, `farms`, `crop_cycles` |
| `002` | `002_add_diagnostics_schema.py` | Creates `diagnoses` |
| `003` | `003_add_diagnostic_metadata.py` | Adds `heatmap_path`, `advisory_status` to `diagnoses` |
| `004` | `004_add_conversational_soil_economics_tables.py` | Creates `soil_reports`, `farm_expenses`, `farmer_feedback`, `conversation_threads`, `conversation_messages`, `farmer_memories` |

*(Remaining ORM tables—`disease_knowledge`, `weather_observations`, `notifications`, `expert_reviews`, `audit_logs`, `iot_devices`, `iot_telemetry`—are initialized via `Base.metadata.create_all(bind=engine)` in `backend/app/main.py` lifespan startup, giving all `17` tables in SQLAlchemy metadata.)*

---

## 5. Local Development & Single-Worker Uvicorn Execution

### 5.1 Uvicorn Worker Guidance
Because [`backend/app/core/rate_limit.py`](backend/app/core/rate_limit.py) uses an **in-process in-memory `SlidingWindowRateLimiter`**, run Uvicorn with **`--workers 1`** unless you replace the rate limiter with a shared Redis store. Running multiple workers without Redis gives each worker process an independent IP counter and degrades per-IP throttling accuracy.

### 5.2 Local Windows / Linux Startup
```powershell
# 1. Build frontend production bundle (optional if using Vite dev server on :5173)
cd frontend
npm install
npm run build
cd ..

# 2. Apply database migrations (when using PostgreSQL or persistent SQLite)
.\backend\venv\Scripts\python.exe -m alembic -c backend/alembic.ini upgrade head

# 3. Start FastAPI backend (single worker; serves API + compiled frontend/dist if present)
.\backend\venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --workers 1
```

For hot-reload frontend development alongside the backend:
```bash
cd frontend && npm run dev
```

---

## 6. Health Probes & Operational Verification

- **Liveness Probe:** `GET /health` -> `200 OK` (`{"status": "healthy", ...}`)
- **Readiness Probe:** `GET /ready` -> `200 OK` when DB (`SELECT 1`) and primary ML model are ready, `503` if DB is unavailable.
- **Versioned API Readiness:** `GET /api/v1/health` -> `200 OK`
- **Admin Runtime Telemetry:** `GET /api/v1/admin/telemetry` (requires `UserRole.ADMIN` Bearer JWT; reports Python version, `psutil` RSS/VMS memory & CPU, loaded ML model metadata, and DB record counts)
- **Nginx Reverse Proxy:** If placing Nginx in front of Uvicorn (`127.0.0.1:8000`), set `client_max_body_size 12M;` (above `MAX_UPLOAD_SIZE_MB = 10`) and disable proxy buffering (`proxy_buffering off;`) on `/api/v1/assistant/chat-stream` so Server-Sent Events (SSE) stream incrementally.

---

## 7. Staging vs. Production, Backups & Rollback

### 7.1 Staging & Production Separation
- **Staging:** `docker compose -f docker-compose.yml -f docker-compose.staging.yml up -d` (exposes `:8001` with `.env.staging` and `ENVIRONMENT=staging`).
- **Production:** Inject secrets via an untracked `.env` file (`SECRET_KEY` >= 32 chars, PostgreSQL credentials, `GOOGLE_CLIENT_ID`/`GOOGLE_CLIENT_SECRET`, HTTPS reverse proxy with HSTS enabled).

### 7.2 Automated Backup & Restore
```powershell
.\backend\venv\Scripts\python.exe scripts/backup_restore_db.py backup --sqlite-path pikvaidya.db
.\backend\venv\Scripts\python.exe scripts/backup_restore_db.py restore --sqlite-path pikvaidya.db --file backups/<snapshot>.sqlite
```
For PostgreSQL production deployments, use `pg_dump -Fc` before running schema migrations.

### 7.3 Rollback Procedure
1. Stop or drain traffic to the new container/revision.
2. Downgrade Alembic revision if a schema change must be reverted: `cd backend; .\venv\Scripts\alembic.exe downgrade -1`.
3. Restore the pre-deploy database snapshot if data rollback is required, then re-deploy the previous tagged image/commit (`git checkout <previous-tag>`).
