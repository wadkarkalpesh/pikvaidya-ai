# PikVaidya AI — Maharashtra Pilot Launch Guide

**Status:** `PRE_PILOT_READY` (Code & infrastructure verified; live field deployment and external partner onboarding pending)

## 1. Verified Four-Crop Capabilities
| Crop | Trained Model | Classes | Auto-Detect (`crop="auto"`) | Weather Risk Model | Field Validation Status |
| :--- | :--- | :---: | :---: | :--- | :--- |
| **Sugarcane** | `efficientnet_b0` | 5 | Yes (`sugarcane`) | Sugarcane conduciveness | `PENDING_FIELD_COLLECTION` |
| **Tomato** | `mobilenet_v3` | 10 | Yes (`tomato`) | Tom-Cast / Wallin | `PENDING_FIELD_COLLECTION` |
| **Onion** | `mobilenet_v3` | 4 | Yes (`onion`) | Onion blight/blotch | `PENDING_FIELD_COLLECTION` |
| **Soybean** | `mobilenet_v3` | 3 (Brazilian pest dataset) | **No — manual selection required** | Soybean defoliator/pest | `PENDING_FIELD_COLLECTION` |

## 2. Pilot Readiness Checklist
- **Authentication & Portal Isolation:** Email/password + Google OAuth, JWT + refresh cookie, RBAC across Farmer (`/`), Admin (`/admin`), and Technical (`/technical`) portals.
- **Database Reliability & Schema:** 22 SQLAlchemy models, automatic `farms` column migration (`village`, `taluka`, `district`, `location_consent`, `location_consent_at`), SQLite & PostgreSQL backup/restore (`scripts/backup_restore_db.py`).
- **Farmer Data Protection:** Explicit `location_consent` gating coordinates; `GET /api/v1/auth/me/export` & `DELETE /api/v1/auth/me` (cascades DB rows + unlinks physical diagnosis images).
- **Low-Bandwidth & Offline:** Client-side JPEG compression (`compressImageFile`, max 1024px), IndexedDB offline queue + authenticated background sync (`syncManager.js`), PWA precache for ONNX/WASM models.
- **External Launch Dependencies (Not Yet Connected):**
  1. Live Maharashtra KVK / institutional agronomist roster assigned to `/api/v1/experts/pending-reviews`.
  2. Production HTTPS domain + SMS/WhatsApp notification gateway (currently in-app notifications only).
  3. Consented farmer pilot cohort in target Maharashtra districts.
