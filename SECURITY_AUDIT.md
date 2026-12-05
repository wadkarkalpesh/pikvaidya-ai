# PikVaidya AI — Complete Security & Vulnerability Audit

**Document Version:** 3.0  
**Audit Date:** November 27, 2026  
**Auditor:** Principal Security, DevOps & Technical Documentation Engineer  
**Security Standard:** OWASP Top 10 (2021) & Digital Personal Data Protection Act, 2023 (India)  
**Security Posture:** Hardened for Pre-Field Staging *(see Section 7 for honest remaining gaps)*

---

## 1. Executive Summary

This security audit documents the **actual cryptographic, authorization, upload-hardening, rate-limiting, and privacy controls** implemented in the PikVaidya AI repository, verified directly against source files in `backend/app/`.

All critical authentication, privilege escalation, IDOR, file-upload, webhook-secret, and consent-gated memory controls verified below are enforced in application code and covered by automated `pytest` tests (`backend/tests/test_auth.py`, `backend/tests/test_master_acceptance_25.py`, `backend/tests/test_experts_and_admin.py`, `backend/tests/test_iot_telemetry.py`, `backend/tests/test_notifications.py`). Remaining operational gaps (missing centralized PII log redaction filter, unauthenticated `/uploads` static mount, in-memory rate limiter scope, and placeholder Docker Compose credentials) are disclosed transparently in Section 7.

---

## 2. Threat Vector Assessment & Hardening Matrix

| Vulnerability Vector | Risk Level | Implementation File(s) | Observed Control & Verification |
| :--- | :--- | :--- | :--- |
| **Broken Authentication** | Critical | `backend/app/core/security.py`<br>`backend/app/core/config.py`<br>`backend/app/dependencies.py` | `bcrypt` password hashing (`bcrypt.gensalt()` default 12 rounds + `hashpw`/`checkpw`). `PyJWT` `HS256` tokens with `sub` + `exp` claims (`ACCESS_TOKEN_EXPIRE_MINUTES = 60` default). Production/staging startup fails if `SECRET_KEY` is default or `< 32` chars. |
| **Privilege Escalation** | Critical | `backend/app/schemas/user.py`<br>`backend/app/api/routes/auth.py` | `UserCreate` schema excludes `role`; `POST /api/v1/auth/register` unconditionally assigns `UserRole.FARMER`. Privileged roles (`EXPERT`, `ADMIN`) cannot be self-registered. |
| **Broken Access Control (IDOR & RBAC)** | Critical | `backend/app/dependencies.py`<br>`backend/app/api/routes/{farms,crops,diagnostics,experts,admin,notifications,sync,iot,assistant,economics,soil}.py` | `get_current_active_user` enforced on protected farmer/expert/admin routes; `require_admin` enforces `UserRole.ADMIN` on `/api/v1/admin/*`; `experts` enforces `EXPERT`/`ADMIN` on pending queue, submission, monitoring, and approved dataset export; resource ownership checks enforced on farms, crop cycles, diagnoses, soil reports, expenses, IoT devices/farms, threads, and assistant `farm_id`/`diagnosis_id` context. |
| **Rate Limiting & Brute Force / DoS** | High | `backend/app/core/rate_limit.py`<br>`backend/app/api/routes/{auth,assistant,crop_health,diagnostics,multimodal}.py` | `SlidingWindowRateLimiter` protects auth (`60/min`), chat/SSE (`60/min`), and inference (`120/min`) endpoints with HTTP `429` + `Retry-After`. `X-Test-Bypass-Rate-Limit: 1` bypass is restricted strictly to `ENVIRONMENT == "testing"`. |
| **Malicious File Uploads & Metadata Leaks** | High | `backend/app/services/storage.py`<br>`backend/app/services/segmentation_service.py` | `Image.MAX_IMAGE_PIXELS = 40_000_000` (40 MP), extension allowlist (`.jpg`, `.jpeg`, `.png`, `.webp`), strict JPEG/PNG/`RIFF+WEBP` magic bytes, chunked `1 MB` read enforcing `MAX_UPLOAD_SIZE_MB` (`10 MB`) with HTTP `413`, `Image.verify()` + `Image.load()`, pixel-reconstruction EXIF/GPS/XMP stripping, and UUIDv4 filenames. |
| **IoT & LoRaWAN Spoofing** | High | `backend/app/api/routes/iot.py`<br>`backend/app/services/iot_service.py` | Direct telemetry requires SHA-256 device API key (`authenticate_device`). LoRaWAN `/lorawan/uplink` validates `x_lorawan_secret` with constant-time `secrets.compare_digest` (mandatory outside `development`). `PATCH /devices/{device_id}` checks ownership of destination `farm_id`. |
| **Workflow Integrity & Notification Spoofing** | Medium | `backend/app/api/routes/experts.py`<br>`backend/app/api/routes/notifications.py` | `POST /api/v1/experts/reviews/{review_id}/submit` returns HTTP `409 Conflict` once finalized (`CONFIRMED`, `CORRECTED`, `REJECTED`). `POST /api/v1/notifications/create` blocks farmers from targeting third-party `user_id`s or forging `EXPERT_REVIEW`, `WEATHER_ALERT`, or `SYSTEM_ALERT`. |
| **SQL Injection (SQLi)** | Critical | `backend/app/db/session.py`<br>`backend/app/models/*.py` | Parameterized queries via SQLAlchemy 2.0 ORM across all `17` mapped tables; no raw string-interpolated SQL statements. |
| **CORS Misconfiguration** | Medium | `backend/app/core/config.py`<br>`backend/app/main.py` | Explicit `CORS_ORIGINS` list; wildcard `*` disables `allow_credentials` and raises a startup `ValueError` when `ENVIRONMENT` is `production` or `staging`. |

---

## 3. Cryptographic & Configuration Standards

### 3.1 Password Hashing (`backend/app/core/security.py`)
- **Algorithm:** `bcrypt` via `bcrypt.gensalt()` (default work factor **12 rounds**) and `bcrypt.hashpw(...)` / `bcrypt.checkpw(...)` over UTF-8 encoded password bytes.
- *(Correction from prior audit v2.0: the codebase uses `bcrypt`, not PBKDF2-SHA256.)*

### 3.2 Session Tokens (`backend/app/core/security.py` & `backend/app/core/config.py`)
- **Format:** JSON Web Tokens (JWT) encoded via `PyJWT` (`jwt.encode` / `jwt.decode`).
- **Algorithm:** `HS256` (`settings.ALGORITHM`).
- **Claims:**
  - `sub`: Stringified `User.id`
  - `exp`: UTC expiration timestamp (`datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)`)
- **Default Expiration:** `ACCESS_TOKEN_EXPIRE_MINUTES = 60` (configurable via environment).

### 3.3 Environment Security Validators (`backend/app/core/config.py`)
When `ENVIRONMENT` is `"production"` or `"staging"` (case-insensitive):
1. `validate_secret_key` rejects empty values, `INSECURE_DEFAULT_SECRET_KEY`, or any `SECRET_KEY` shorter than `32` characters.
2. `validate_cors` rejects any `CORS_ORIGINS` entry equal to `"*"`.

---

## 4. Rate Limiting & Resource Protection (`backend/app/core/rate_limit.py`)

`SlidingWindowRateLimiter` tracks per-client-IP request timestamps inside a thread-safe (`threading.Lock`) sliding window:

| Limiter Instance | Limit | Protected Endpoints |
| :--- | :---: | :--- |
| `auth_rate_limiter` | `60 req / 60s` | `POST /api/v1/auth/register`, `POST /api/v1/auth/login` |
| `chat_rate_limiter` | `60 req / 60s` | `POST /api/v1/assistant/multimodal-chat`, `POST /api/v1/assistant/chat-stream` |
| `inference_rate_limiter` | `120 req / 60s` | `POST /api/v1/diagnose/predict`, `POST /api/v1/diagnostics/predict`, `POST /api/v1/crop-health/predict`, `POST /api/crop-health/predict`, `POST /api/v1/multimodal/predict` |

- **Test Bypass Restriction:** Header `X-Test-Bypass-Rate-Limit: 1` is honored **only** when `settings.ENVIRONMENT.lower() == "testing"`. In `development`, `staging`, or `production`, the header is ignored and excess requests receive HTTP `429 Too Many Requests` with `Retry-After`.
- **Deployment Caveat:** `SlidingWindowRateLimiter` is a **single-process in-memory** structure (`Dict[str, List[float]]`). Multi-worker deployments do not share counters across worker processes (see `DEPLOYMENT_GUIDE.md` for `--workers 1` guidance or Redis replacement).

---

## 5. Upload & Storage Hardening Pipeline (`backend/app/services/storage.py`)

Diagnostic image uploads pass through `StorageService.validate_upload_content()` and `StorageService.save_image()`:

1. **Extension Allowlist:** Rejects filenames lacking `.jpg`, `.jpeg`, `.png`, or `.webp` (`settings.ALLOWED_IMAGE_EXTENSIONS`) with HTTP `400`.
2. **Magic-Byte Header Inspection (first 16 bytes):**
   - `.jpg` / `.jpeg`: must start with `\xff\xd8\xff`
   - `.png`: must start with `\x89PNG\r\n\x1a\n`
   - `.webp`: must start with `RIFF` and contain `WEBP` at bytes `[8:12]`
3. **Chunked Size Cap (`MAX_UPLOAD_SIZE_MB = 10`):** Reads stream in `1 MB` chunks and aborts immediately with **HTTP `413`** if total bytes exceed `MAX_UPLOAD_SIZE_MB * 1024 * 1024`.
4. **Decompression-Bomb & Integrity Check:**
   - Module sets `Image.MAX_IMAGE_PIXELS = 40_000_000` (40 megapixels).
   - Opens buffer with Pillow `img.verify()`, re-opens to assert `img.width * img.height <= 40_000_000`, and executes `img.load()` inside protected `try/except` (HTTP `400` on invalid/corrupted content).
5. **EXIF/GPS/Metadata Stripping & UUID Storage:**
   - `save_image()` applies `ImageOps.exif_transpose()`, converts mode cleanly, and rebuilds a brand-new raster with `Image.frombytes(img.mode, img.size, img.tobytes())`, stripping all EXIF, GPS, XMP, and camera device metadata.
   - Persists under `uploads/diagnostics/YYYY-MM/<uuid4_hex><ext>` and computes a SHA-256 digest of the sanitized bytes.

---

## 6. Authorization, IoT Security & Privacy Controls

### 6.1 Endpoint Authentication & RBAC
- **`get_current_active_user`** (`backend/app/dependencies.py`) is enforced across:
  - `experts` (`/request-review`, `/pending-reviews`, `/reviews/{id}/submit`, `/feedback`, `/monitoring`, `/approved-dataset`)
  - `admin` (`require_admin` -> `UserRole.ADMIN` only on `/telemetry`, `/summary`, `/audit-logs`, `/users`)
  - `notifications` (`""`, `/unread-count`, `/{id}/read`, `/create`)
  - `sync` (`/push`, `/pull`)
  - `farms`, `crops`, `farmer`, `diagnostics` (CRUD, list, PDF by ID), `iot` device management & farm telemetry queries, `economics` (`/expenses*`), and `soil` (`/reports*`).

### 6.2 Expert Review Immutability & Feedback Segregation
- **`ExpertReview` 409 Lock (`backend/app/api/routes/experts.py`):** Once an expert review reaches `CONFIRMED`, `CORRECTED`, or `REJECTED`, subsequent `POST /api/v1/experts/reviews/{review_id}/submit` calls are rejected with HTTP `409 Conflict`.
- **Segregated `FarmerFeedback`:** `POST /api/v1/experts/feedback` persists farmer treatment outcomes in the `farmer_feedback` table with `is_verified_by_expert=False` forced server-side. `LearningMonitoringService.export_approved_dataset()` (`GET /api/v1/experts/approved-dataset`) exports only `ExpertReview` (`CONFIRMED`/`CORRECTED`) records and never mixes unverified farmer feedback into curated training exports.

### 6.3 Notification Spoof Restriction (`backend/app/api/routes/notifications.py`)
- `POST /api/v1/notifications/create` restricts non-`ADMIN`/non-`EXPERT` callers:
  - Cannot dispatch notifications to any `user_id != current_user.id` (`HTTP 403`).
  - Cannot create `PRIVILEGED_NOTIFICATION_TYPES` (`EXPERT_REVIEW`, `WEATHER_ALERT`, `SYSTEM_ALERT`) (`HTTP 403`).

### 6.4 IoT & LoRaWAN Security (`backend/app/api/routes/iot.py`)
- **LoRaWAN Webhook (`POST /api/v1/iot/lorawan/uplink`):** Validates `x_lorawan_secret` header against `settings.LORAWAN_WEBHOOK_SECRET` using constant-time `secrets.compare_digest`. Missing headers are rejected (`401`) whenever `LORAWAN_WEBHOOK_SECRET` is configured or `ENVIRONMENT != "development"`; unconfigured secrets return `503` when a header is supplied.
- **Destination `farm_id` Ownership (`PATCH /api/v1/iot/devices/{device_id}`):** Validates that the target `farm_id` exists (`404`) and belongs to `current_user` (unless `ADMIN`, `403`) before reassigning a device.

### 6.5 Assistant Context Ownership & Consent-Gated `FarmerMemory` (`backend/app/api/routes/assistant.py`)
- **`_enforce_context_ownership`:** Validates ownership of `farm_id` and `diagnosis_id` (`401` if unauthenticated, `404` if missing, `403` if owned by another user) on `/chat`, `/query`, `/multimodal-chat`, and `/chat-stream`.
- **`_verify_thread_access`:** Protects `/threads/{session_id}` (`GET`/`DELETE`) by verifying either `thread.user_id == current_user.id` or matching anonymous `client_session_key`.
- **`FarmerMemory` Consent & Erasure:** Memory updates respect `consent_granted`, `PUT /api/v1/assistant/memory` allows inspection, editing, consent toggling, or clearing fields, and **`DELETE /api/v1/assistant/memory`** permanently deletes the `FarmerMemory` database row (also wired to the `Clear Memory` control in `frontend/src/components/FarmMemoryModal.jsx`).

---

## 7. Honest Remaining Security Gaps

The following gaps were directly observed in the repository and **must** be addressed prior to multi-tenant public production:

1. **Centralized Log Redaction Filter (`backend/app/core/logging.py` — RESOLVED):**
   - `PIIRedactionFilter` is attached at startup in `backend/app/main.py` and scrubs JWTs, passwords, `client_secret`, `id_token`, `code_verifier`, OAuth query codes/states, emails, and Indian mobile numbers.
2. **Unauthenticated `/uploads` Static Mount (`backend/app/main.py`):**
   - `app.mount("/uploads", StaticFiles(directory=str(uploads_dir)), name="uploads")` serves uploaded foliar images and Grad-CAM heatmaps directly without per-request JWT verification. While filenames use random 32-hex UUIDv4 tokens, anyone holding a direct URL can fetch the file. Replace with an authenticated download endpoint or signed time-limited URLs before production.
3. **Placeholder Credentials in `docker-compose.yml`:**
   - Root `docker-compose.yml` contains hard-coded placeholder values (`POSTGRES_PASSWORD=pikvaidya_secret`, `SECRET_KEY=pikvaidya-production-key-change-in-real-deployment-32chars`) intended for local container testing. Production deployments must inject secrets via an untracked `.env` file or secrets manager.
4. **Process-Local In-Memory Rate Limiter:**
   - `SlidingWindowRateLimiter` (`backend/app/core/rate_limit.py`) stores counters in per-process memory. Running multiple Uvicorn/Gunicorn workers multiplies effective rate limits per IP unless replaced by a shared Redis backend.
5. **Intentionally Public Ephemeral Screening Endpoints:**
   - `POST /api/v1/diagnose/predict`, `POST /api/crop-health/predict`, `POST /api/v1/multimodal/predict`, `POST /api/v1/soil/analyze`, `POST /api/v1/soil/upload-report`, and `POST /api/v1/yield/estimate` allow unauthenticated usage for frictionless farmer screening and are bounded by rate limits and input validation rather than JWT auth.

---

## 8. Google OAuth 2.0 / OpenID Connect Setup & API Reference

### 8.1 Authentication Endpoints
- `GET /api/v1/auth/google/status` — Returns `{enabled, redirect_uri}` (never exposes `GOOGLE_CLIENT_SECRET`).
- `GET /api/v1/auth/google/login` — Validates `redirect_uri` against `GOOGLE_ALLOWED_REDIRECT_URIS`, generates PKCE `S256` challenge and DB-backed single-use CSRF `state` (`OAuthStateToken`, 10-minute TTL), returns `{authorization_url, state, expires_in}`.
- `POST /api/v1/auth/google/link/start` — Authenticated endpoint to start Google account linking (`flow_type="link"`).
- `POST /api/v1/auth/google/callback` — Validates `state`, exchanges `code` + `code_verifier`, verifies Google ID token (`iss`, `aud`, signature, `exp`, `email_verified=True`) via `google-auth`, links/registers `FARMER` by default, enforces privileged MFA checks, sets `HttpOnly; SameSite=Lax` refresh cookie, and returns PikVaidya JWT + refresh token + `portal_redirect`.
- `POST /api/v1/auth/google/unlink` — Authenticated endpoint to disconnect Google Sign-In (requires a local `password_hash` to prevent account lockout).

### 8.2 Google Cloud Console Configuration
1. Open **Google Cloud Console → APIs & Services → Credentials → Create Credentials → OAuth client ID → Web application**.
2. Add **Authorized JavaScript origins**:
   - Local Vite dev: `http://localhost:5173`, `http://127.0.0.1:5173`
   - Local Docker/Nginx: `http://localhost:3000`, `http://127.0.0.1:3000`
   - Production: `https://<your-production-domain>`
3. Add **Authorized redirect URIs**:
   - Local Vite dev: `http://localhost:5173/auth/google/callback`, `http://127.0.0.1:5173/auth/google/callback`
   - Local Docker/Nginx: `http://localhost:3000/auth/google/callback`, `http://127.0.0.1:3000/auth/google/callback`
   - Production: `https://<your-production-domain>/auth/google/callback`
4. Set `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI`, and `GOOGLE_ALLOWED_REDIRECT_URIS` in `backend/.env` (never in frontend code or Git).
