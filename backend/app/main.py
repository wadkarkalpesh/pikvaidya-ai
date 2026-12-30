import logging
import sys
from pathlib import Path
from contextlib import asynccontextmanager
from datetime import datetime, timezone

# Ensure backend directory is on sys.path for direct root execution
_backend_dir = Path(__file__).resolve().parent.parent
if str(_backend_dir) not in sys.path:
    sys.path.insert(0, str(_backend_dir))

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import text
from app.api.routes import api_router
from app.api.routes.diseases import router as diseases_router
from app.api.routes.crop_health import router as crop_health_router
from app.core.config import settings
from app.core.logging import configure_secure_logging
from app.services.model_service import model_service

configure_secure_logging()
from app.db.base import Base
from app.db.session import engine
import app.models

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifecycle manager: Pre-loads the primary ML model and verifies database schema at startup."""
    try:
        Base.metadata.create_all(bind=engine)
        from sqlalchemy import inspect as sa_inspect
        inspector = sa_inspect(engine)
        if "farms" in inspector.get_table_names():
            existing_cols = {c["name"] for c in inspector.get_columns("farms")}
            migrations = {
                "village": "ALTER TABLE farms ADD COLUMN village VARCHAR(120)",
                "taluka": "ALTER TABLE farms ADD COLUMN taluka VARCHAR(120)",
                "district": "ALTER TABLE farms ADD COLUMN district VARCHAR(120)",
                "state": "ALTER TABLE farms ADD COLUMN state VARCHAR(80) NOT NULL DEFAULT 'Maharashtra'",
                "country": "ALTER TABLE farms ADD COLUMN country VARCHAR(8) NOT NULL DEFAULT 'IN'",
                "location_consent": "ALTER TABLE farms ADD COLUMN location_consent BOOLEAN NOT NULL DEFAULT FALSE",
                "location_consent_at": "ALTER TABLE farms ADD COLUMN location_consent_at TIMESTAMP",
            }
            with engine.begin() as conn:
                for col_name, ddl in migrations.items():
                    if col_name not in existing_cols:
                        conn.execute(text(ddl))
        if "diagnoses" in inspector.get_table_names():
            diag_cols = {c["name"] for c in inspector.get_columns("diagnoses")}
            diag_migrations = {
                "verification_tier": "ALTER TABLE diagnoses ADD COLUMN verification_tier VARCHAR(32) NOT NULL DEFAULT 'ai_predicted'",
                "lab_confirmed": "ALTER TABLE diagnoses ADD COLUMN lab_confirmed BOOLEAN NOT NULL DEFAULT FALSE",
                "lab_report_id": "ALTER TABLE diagnoses ADD COLUMN lab_report_id VARCHAR(120)",
                "lab_institution": "ALTER TABLE diagnoses ADD COLUMN lab_institution VARCHAR(180)",
                "parent_diagnosis_id": "ALTER TABLE diagnoses ADD COLUMN parent_diagnosis_id INTEGER",
                "follow_up_history_json": "ALTER TABLE diagnoses ADD COLUMN follow_up_history_json TEXT",
            }
            with engine.begin() as conn:
                for col_name, ddl in diag_migrations.items():
                    if col_name not in diag_cols:
                        conn.execute(text(ddl))
        for tbl_name in ("farmer_memories", "surveillance_alerts"):
            if tbl_name in inspector.get_table_names():
                tbl_cols = {c["name"] for c in inspector.get_columns(tbl_name)}
                if "state" not in tbl_cols:
                    with engine.begin() as conn:
                        conn.execute(text(f"ALTER TABLE {tbl_name} ADD COLUMN state VARCHAR(80) NOT NULL DEFAULT 'Maharashtra'"))
                if "country" not in tbl_cols:
                    with engine.begin() as conn:
                        conn.execute(text(f"ALTER TABLE {tbl_name} ADD COLUMN country VARCHAR(8) NOT NULL DEFAULT 'IN'"))
        logger.info("Database schema verified/created successfully.")
    except Exception as e:
        logger.warning(f"Could not verify database schema at startup: {e}")

    try:
        model_service.load_model()
        logger.info(f"Model successfully loaded at application startup: {model_service.model_version}")
    except Exception as e:
        logger.warning(f"Could not pre-load model at application startup: {e}")
    yield


app = FastAPI(
    title=settings.PROJECT_NAME,
    description="Explainable Multimodal Agricultural Decision-Support Platform API",
    version=settings.VERSION,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# Set all CORS enabled origins
if settings.CORS_ORIGINS:
    has_wildcard = "*" in settings.CORS_ORIGINS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=not has_wildcard,
        allow_methods=["*"],
        allow_headers=["*"],
    )


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(self), microphone=(self), geolocation=(self)")
    if settings.ENVIRONMENT.lower() in ("production", "staging"):
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response


# Include API Router (under /api/v1)
app.include_router(api_router, prefix=settings.API_V1_STR)

# Mount unversioned endpoints under /api for platform contracts
app.include_router(diseases_router, prefix="/api", include_in_schema=False)
app.include_router(crop_health_router, prefix="/api/crop-health", tags=["Unified Multi-Crop Health Prediction"])


# Static file serving for uploaded images and generated Grad-CAM overlays
uploads_dir = Path("uploads")
uploads_dir.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=str(uploads_dir)), name="uploads")

# Model serving for Edge AI / PWA offline model caching
models_dir = _backend_dir.parent / "models"
if not models_dir.exists():
    models_dir = Path("models")
if models_dir.exists():
    app.mount("/models", StaticFiles(directory=str(models_dir)), name="models")

# Frontend static asset serving (if compiled)
frontend_dist = _backend_dir.parent / "frontend" / "dist"
if not frontend_dist.exists():
    frontend_dist = Path("frontend/dist")

if frontend_dist.exists() and (frontend_dist / "index.html").exists():
    app.mount("/assets", StaticFiles(directory=str(frontend_dist / "assets")), name="assets")
    app.mount("/dashboard", StaticFiles(directory=str(frontend_dist), html=True), name="dashboard")


@app.get("/", tags=["System"])
def root():
    if frontend_dist.exists() and (frontend_dist / "index.html").exists():
        return FileResponse(str(frontend_dist / "index.html"))
    return {
        "project": settings.PROJECT_NAME,
        "version": settings.VERSION,
        "docs_url": "/docs",
        "api_v1_prefix": settings.API_V1_STR,
        "status": "online"
    }


@app.get("/health", tags=["System"])
def health_check():
    return {
        "status": "healthy",
        "service": settings.PROJECT_NAME,
        "environment": settings.ENVIRONMENT,
        "timestamp": datetime.now(timezone.utc).isoformat()
    }


@app.get("/ready", tags=["System"])
def readiness_check():
    """Verifies database connectivity and primary ML model readiness."""
    db_ok = False
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        db_ok = True
    except Exception as exc:
        logger.warning("Readiness DB check failed: %s", exc)

    model_ok = bool(model_service.is_loaded or model_service.crop_models)
    payload = {
        "status": "ready" if (db_ok and model_ok) else "degraded",
        "database": "ok" if db_ok else "unavailable",
        "primary_model_loaded": model_ok,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    return JSONResponse(status_code=200 if db_ok else 503, content=payload)


# ── PWA & SPA static file routes (MUST be registered LAST so API & /health take priority) ──
@app.get("/{filename:path}", tags=["System"], include_in_schema=False)
def serve_spa(filename: str):
    """SPA catch-all: serve known PWA/static files from dist root, fall back to index.html."""
    if filename.startswith(("api/", "uploads/", "models/")):
        raise HTTPException(status_code=404, detail="Not found")
    if frontend_dist.exists():
        dist_root = frontend_dist.resolve()
        candidate = (dist_root / filename).resolve()
        if candidate.is_relative_to(dist_root) and candidate.exists() and candidate.is_file():
            return FileResponse(str(candidate))

        index = dist_root / "index.html"
        if index.exists():
            return FileResponse(str(index))

    return {
        "project": settings.PROJECT_NAME,
        "version": settings.VERSION,
        "docs_url": "/docs",
        "api_v1_prefix": settings.API_V1_STR,
        "status": "online",
    }
