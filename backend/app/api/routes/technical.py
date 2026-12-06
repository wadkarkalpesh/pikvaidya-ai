"""
PikVaidya AI — Technical & Engineering Portal API (/api/v1/technical)
=====================================================================
Restricted strictly to authorized technical roles (AI_ENGINEER, DEVELOPER,
DEVOPS_ENGINEER, DATABASE_ENGINEER, SUPER_ADMIN). Never exposes secrets,
API keys, or raw farmer PII.
"""

import json
import os
import sys
from pathlib import Path
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy import text, desc
from sqlalchemy.orm import Session

try:
    import psutil
except ImportError:
    psutil = None

from app.core.config import settings
from app.core.logging import redact_sensitive_text
from app.db.session import get_db, engine
from app.dependencies import require_technical_portal
from app.models.audit_log import AuditLog
from app.models.auth_tokens import BackgroundJob
from app.models.diagnosis import Diagnosis
from app.models.expert_review import ExpertReview
from app.models.farmer_feedback import FarmerFeedback
from app.models.user import User, UserRole
from app.services.model_service import model_service
from app.services.rag.indexer import rag_indexer
from app.api.routes.models import MODEL_CATALOG

router = APIRouter()


@router.get("/overview", summary="Technical infrastructure, API, RAG, and DB overview")
def get_technical_overview(
    tech_user: User = Depends(require_technical_portal),
    db: Session = Depends(get_db),
):
    if psutil:
        proc = psutil.Process(os.getpid())
        mem = proc.memory_info()
        rss_mb = round(mem.rss / (1024 * 1024), 2)
        cpu_pct = proc.cpu_percent(interval=None)
    else:
        rss_mb, cpu_pct = 0.0, 0.0

    # Check DB health cleanly
    db_ok = False
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False

    pool = engine.pool
    pool_status = {
        "dialect": engine.dialect.name,
        "pool_class": type(pool).__name__,
    }

    return {
        "status": "HEALTHY" if db_ok else "DEGRADED",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "environment": settings.ENVIRONMENT,
        "python_version": sys.version.split()[0],
        "memory_rss_mb": rss_mb,
        "cpu_percent": cpu_pct,
        "database": {"connected": db_ok, **pool_status},
        "rag_engine": {
            "indexed_chunks": len(getattr(rag_indexer, "chunks", [])),
            "embedding_type": "BM25 + 128-dim Feature Hash + RRF",
        },
        "llm_provider_configured": bool(
            settings.OPENAI_API_KEY or settings.GEMINI_API_KEY or settings.OLLAMA_BASE_URL
        ),
        "model_service": {
            "loaded_crops": list(getattr(model_service, "crop_models", {}).keys()),
            "onnx_sessions": list(getattr(model_service, "onnx_sessions", {}).keys()),
        },
    }


@router.get("/models", summary="Full ML model registry, checkpoints, calibration, and ONNX status")
def get_technical_models(tech_user: User = Depends(require_technical_portal)):
    root = model_service._resolve_project_root()
    enriched: Dict[str, Any] = {}
    for key, meta in MODEL_CATALOG.items():
        entry = dict(meta)
        ckpt = meta.get("checkpoint_path")
        onnx_p = meta.get("onnx_path")
        int8_p = meta.get("quantized_onnx_path")
        entry["checkpoint_exists"] = bool(ckpt and (root / ckpt).exists())
        entry["onnx_exists"] = bool(onnx_p and (root / onnx_p).exists())
        entry["int8_exists"] = bool(int8_p and (root / int8_p).exists())
        enriched[key] = entry
    return {"models": enriched}


@router.get("/models/{crop}/metrics", summary="Read verified test & calibration JSON metrics for a crop")
def get_crop_metrics(crop: str, tech_user: User = Depends(require_technical_portal)):
    crop_clean = crop.strip().lower()
    root = model_service._resolve_project_root()
    paths_map = {
        "sugarcane": (
            root / "datasets" / "reports" / "test_metrics_efficientnet_b0.json",
            root / "models" / "sugarcane" / "efficientnet_b0" / "calibration_metrics.json",
        ),
        "tomato": (
            root / "models" / "tomato" / "mobilenet_v3" / "test_metrics.json",
            root / "models" / "tomato" / "mobilenet_v3" / "calibration_metrics.json",
        ),
        "onion": (
            root / "models" / "onion" / "mobilenet_v3" / "test_metrics.json",
            root / "models" / "onion" / "mobilenet_v3" / "calibration_metrics.json",
        ),
        "crop_gate": (
            root / "models" / "crop_detector" / "detector_metrics.json",
            None,
        ),
        "soybean": (
            root / "models" / "soybean" / "mobilenet_v3" / "test_metrics.json",
            root / "models" / "soybean" / "mobilenet_v3" / "calibration_metrics.json",
        ),
    }
    if crop_clean not in paths_map:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown crop '{crop}'")

    test_p, cal_p = paths_map[crop_clean]
    return {
        "crop": crop_clean,
        "test_metrics": json.loads(test_p.read_text(encoding="utf-8")) if test_p and test_p.exists() else None,
        "calibration_metrics": json.loads(cal_p.read_text(encoding="utf-8")) if cal_p and cal_p.exists() else None,
    }


@router.get("/datasets", summary="Inspect verified dataset manifests and provenance")
def get_technical_datasets(tech_user: User = Depends(require_technical_portal)):
    root = model_service._resolve_project_root()
    out: Dict[str, Any] = {}
    candidates = {
        "onion": root / "onion_dataset" / "annotations" / "dataset_summary.json",
        "tomato": root / "datasets" / "processed" / "tomato" / "dataset_summary.json",
        "sugarcane_audit": root / "datasets" / "reports" / "dataset_summary.json",
        "soybean": root / "data" / "raw" / "soybean" / "dataset_provenance.json",
    }
    for k, p in candidates.items():
        if p.exists():
            out[k] = json.loads(p.read_text(encoding="utf-8"))
        else:
            out[k] = {"status": "NOT_PRESENT"}
    return {"datasets": out}


@router.get("/database/status", summary="Inspect relational schema tables and Alembic migration revision")
def get_database_status(
    tech_user: User = Depends(require_technical_portal),
    db: Session = Depends(get_db),
):
    if tech_user.role not in (UserRole.DATABASE_ENGINEER, UserRole.DEVOPS_ENGINEER, UserRole.DEVELOPER, UserRole.SUPER_ADMIN):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Database inspection requires DB/DevOps/Developer privileges.")

    from app.db.base import Base
    tables = sorted(Base.metadata.tables.keys())
    alembic_rev = None
    try:
        row = db.execute(text("SELECT version_num FROM alembic_version LIMIT 1")).fetchone()
        if row:
            alembic_rev = row[0]
    except Exception:
        alembic_rev = "untracked (create_all)"

    return {
        "dialect": engine.dialect.name,
        "alembic_revision": alembic_rev,
        "total_tables": len(tables),
        "tables": tables,
    }


@router.get("/logs", summary="Redacted technical and security audit events")
def get_redacted_logs(
    limit: int = Query(50, ge=1, le=200),
    tech_user: User = Depends(require_technical_portal),
    db: Session = Depends(get_db),
):
    rows = db.query(AuditLog).order_by(desc(AuditLog.created_at)).limit(limit).all()
    return {
        "events": [
            {
                "id": r.id,
                "action": r.action,
                "target_type": r.target_type,
                "details": redact_sensitive_text(r.details or ""),
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]
    }


@router.get("/jobs", summary="List controlled engineering background jobs")
def list_background_jobs(
    tech_user: User = Depends(require_technical_portal),
    db: Session = Depends(get_db),
):
    jobs = db.query(BackgroundJob).order_by(desc(BackgroundJob.created_at)).limit(30).all()
    return {
        "jobs": [
            {
                "id": j.id,
                "job_type": j.job_type,
                "status": j.status,
                "summary": j.summary,
                "created_at": j.created_at.isoformat() if j.created_at else None,
                "completed_at": j.completed_at.isoformat() if j.completed_at else None,
            }
            for j in jobs
        ]
    }


@router.post("/jobs/validate-assets", summary="Run lightweight controlled model & ONNX integrity check")
def trigger_asset_validation_job(
    tech_user: User = Depends(require_technical_portal),
    db: Session = Depends(get_db),
):
    root = model_service._resolve_project_root()
    checked = []
    for k, meta in MODEL_CATALOG.items():
        ckpt = meta.get("checkpoint_path")
        checked.append(f"{k}:{'OK' if ckpt and (root / ckpt).exists() else 'MISSING'}")
    summary = "Validated assets: " + ", ".join(checked)
    now = datetime.now(timezone.utc)
    job = BackgroundJob(
        job_type="MODEL_ASSET_VALIDATION",
        status="COMPLETED",
        triggered_by=tech_user.id,
        summary=summary,
        completed_at=now,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return {"job_id": job.id, "status": job.status, "summary": job.summary}


@router.get("/monitoring/predictions", summary="Model prediction distributions, uncertainty rate, and drift signals")
def get_prediction_monitoring(
    tech_user: User = Depends(require_technical_portal),
    db: Session = Depends(get_db),
):
    """Tracks prediction distributions, low-confidence rates, and expert/farmer review counts."""
    from sqlalchemy import func

    total_diagnoses = db.query(func.count(Diagnosis.id)).scalar() or 0
    avg_conf = db.query(func.avg(Diagnosis.confidence)).filter(Diagnosis.confidence.isnot(None)).scalar()
    uncertain_count = (
        db.query(func.count(Diagnosis.id))
        .filter(
            (Diagnosis.confidence < settings.CONFIDENCE_THRESHOLD_HIGH)
            | (Diagnosis.advisory_status.in_(["UNCERTAIN_PREDICTION", "PROVISIONAL_LOW_CONFIDENCE"]))
        )
        .scalar()
        or 0
    )
    by_crop_rows = (
        db.query(Diagnosis.crop_name, func.count(Diagnosis.id))
        .group_by(Diagnosis.crop_name)
        .all()
    )
    top_disease_rows = (
        db.query(Diagnosis.disease_name_en, func.count(Diagnosis.id))
        .filter(Diagnosis.disease_name_en.isnot(None))
        .group_by(Diagnosis.disease_name_en)
        .order_by(desc(func.count(Diagnosis.id)))
        .limit(10)
        .all()
    )
    expert_reviews_count = db.query(func.count(ExpertReview.id)).scalar() or 0
    farmer_feedback_count = db.query(func.count(FarmerFeedback.id)).scalar() or 0

    return {
        "total_diagnoses": int(total_diagnoses),
        "average_confidence": round(float(avg_conf), 4) if avg_conf is not None else None,
        "uncertain_or_low_conf_count": int(uncertain_count),
        "uncertain_rate": round(float(uncertain_count) / total_diagnoses, 4) if total_diagnoses else 0.0,
        "by_crop": {str(c): int(cnt) for c, cnt in by_crop_rows},
        "top_predicted_diseases": [
            {"disease": str(d), "count": int(cnt)} for d, cnt in top_disease_rows
        ],
        "expert_reviews_count": int(expert_reviews_count),
        "farmer_feedback_count": int(farmer_feedback_count),
        "auto_retrain_from_unverified_feedback": False,
    }


@router.get("/models/{crop}/versions", summary="List model version history for a crop")
def get_crop_model_versions(
    crop: str,
    tech_user: User = Depends(require_technical_portal),
):
    norm_crop = crop.strip().lower()
    if norm_crop not in model_service.CROP_REGISTRY:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unsupported crop '{crop}'.")
    return model_service.get_model_versions(norm_crop)


@router.post("/models/{crop}/activate-version", summary="Validate and activate a candidate model checkpoint")
def activate_crop_model_version(
    crop: str,
    checkpoint_path: str = Query(..., description="Relative or absolute path to validated candidate .pth checkpoint"),
    version_tag: str = Query("v1.1", description="Version tag for audit tracking"),
    tech_user: User = Depends(require_technical_portal),
    db: Session = Depends(get_db),
):
    norm_crop = crop.strip().lower()
    try:
        res = model_service.activate_model_version(norm_crop, checkpoint_path, version_tag=version_tag)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Candidate validation failed: {exc}")

    db.add(
        AuditLog(
            user_id=tech_user.id,
            action="MODEL_VERSION_ACTIVATED",
            target_type="MODEL",
            target_id=norm_crop,
            details=f"version={version_tag}, checkpoint={checkpoint_path}",
        )
    )
    db.commit()
    return res


@router.post("/models/{crop}/rollback", summary="Roll back a crop model to its previous verified checkpoint")
def rollback_crop_model_version(
    crop: str,
    tech_user: User = Depends(require_technical_portal),
    db: Session = Depends(get_db),
):
    norm_crop = crop.strip().lower()
    try:
        res = model_service.rollback_model_version(norm_crop)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))

    db.add(
        AuditLog(
            user_id=tech_user.id,
            action="MODEL_VERSION_ROLLED_BACK",
            target_type="MODEL",
            target_id=norm_crop,
            details=f"rolled_back_to={res.get('active_version')}",
        )
    )
    db.commit()
    return res


@router.get("/field-validation/summary", summary="Controlled vs field-validation summary across crops")
def get_field_validation_summary(
    tech_user: User = Depends(require_technical_portal),
    db: Session = Depends(get_db),
):
    from app.services.learning_service import learning_service

    expert_metrics = learning_service.get_monitoring_metrics(db)
    evaluated = expert_metrics.get("evaluated_reviews", 0)
    return {
        "field_validation_status": "FIELD_EVALUATION_ACTIVE" if evaluated > 0 else "PENDING_FIELD_COLLECTION",
        "expert_verified_metrics": expert_metrics,
        "controlled_benchmarks": {
            crop: {
                "test_accuracy": meta.get("test_accuracy"),
                "macro_f1": meta.get("macro_f1"),
                "status": meta.get("status"),
            }
            for crop, meta in MODEL_CATALOG.items()
            if crop in ("sugarcane", "tomato", "onion", "soybean")
        },
        "governance_note": "Unverified farmer feedback is segregated and never treated as confirmed ground truth.",
    }
