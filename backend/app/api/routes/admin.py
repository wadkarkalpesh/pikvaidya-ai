"""
PikVaidya AI — Administrative Portal Management & Governance API (/api/v1/admin)
================================================================================
Provides platform oversight, user lifecycle management, knowledge approval,
farmer feedback review, and immutable audit trails. Restricted to ADMIN / SUPER_ADMIN.
"""

import json
import os
import sys
from pathlib import Path
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, ConfigDict
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from sqlalchemy import func, desc, or_

try:
    import psutil
except ImportError:
    psutil = None

from app.core.config import settings
from app.db.session import get_db
from app.dependencies import require_admin_portal
from app.models.user import User, UserRole, ADMIN_PORTAL_ROLES
from app.models.farm import Farm
from app.models.crop_cycle import CropCycle
from app.models.diagnosis import Diagnosis
from app.models.expert_review import ExpertReview
from app.models.farmer_feedback import FarmerFeedback
from app.models.conversation import ConversationThread, ConversationMessage
from app.models.audit_log import AuditLog
from app.services.model_service import model_service

router = APIRouter()


class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: Optional[int]
    action: str
    target_type: str
    target_id: Optional[str]
    details: Optional[str]
    ip_address: Optional[str]
    created_at: datetime


class UserAdminResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    mobile_number: Optional[str] = None
    role: UserRole
    is_active: bool
    is_verified: bool = False
    preferred_language: str
    last_login_at: Optional[datetime] = None
    created_at: datetime


class UserStatusUpdate(BaseModel):
    is_active: bool
    reason: Optional[str] = None


class UserRoleUpdate(BaseModel):
    role: UserRole
    reason: Optional[str] = None


def require_admin(current_user: User = Depends(require_admin_portal)) -> User:
    """Backwards-compatible alias enforcing ADMIN/SUPER_ADMIN/SUPPORT_OPERATOR."""
    return current_user


def _log_admin_action(db: Session, admin_id: int, action: str, target_type: str, target_id: str, details: str) -> None:
    db.add(
        AuditLog(
            user_id=admin_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            details=details,
        )
    )


@router.get("/telemetry", summary="Platform telemetry and runtime health")
def get_system_telemetry(
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if psutil:
        process = psutil.Process(os.getpid())
        mem_info = process.memory_info()
        cpu_pct = process.cpu_percent(interval=None)
        rss_mb = round(mem_info.rss / (1024 * 1024), 2)
        vms_mb = round(mem_info.vms / (1024 * 1024), 2)
    else:
        cpu_pct, rss_mb, vms_mb = 0.0, 0.0, 0.0

    uploads_path = Path(settings.UPLOAD_DIR)
    upload_bytes = sum(f.stat().st_size for f in uploads_path.rglob("*") if f.is_file()) if uploads_path.exists() else 0

    return {
        "status": "OPERATIONAL",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "runtime": {
            "python_version": sys.version.split()[0],
            "pid": os.getpid(),
            "cpu_percent": cpu_pct,
            "memory_rss_mb": rss_mb,
            "memory_vms_mb": vms_mb,
            "uploads_storage_mb": round(upload_bytes / (1024 * 1024), 2),
        },
        "model_service": {
            "loaded": getattr(model_service, "is_loaded", False),
            "loaded_crops": list(getattr(model_service, "crop_models", {}).keys()),
            "version": getattr(model_service, "model_version", "1.0.0"),
        },
        "database": {
            "users_count": db.query(User).count(),
            "farms_count": db.query(Farm).count(),
            "crops_count": db.query(CropCycle).count(),
            "diagnoses_count": db.query(Diagnosis).count(),
            "expert_reviews_count": db.query(ExpertReview).count(),
            "threads_count": db.query(ConversationThread).count(),
            "messages_count": db.query(ConversationMessage).count(),
        },
    }


@router.get("/summary", summary="System business summary counts")
def get_system_summary(
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return {
        "farmers": db.query(User).filter(User.role == UserRole.FARMER).count(),
        "experts": db.query(User).filter(User.role == UserRole.EXPERT).count(),
        "admins": db.query(User).filter(User.role.in_(list(ADMIN_PORTAL_ROLES))).count(),
        "farms": db.query(Farm).count(),
        "crop_cycles": db.query(CropCycle).count(),
        "diagnoses_total": db.query(Diagnosis).count(),
        "threads_total": db.query(ConversationThread).count(),
        "messages_total": db.query(ConversationMessage).count(),
        "expert_reviews_pending": db.query(ExpertReview).filter(ExpertReview.status == "PENDING").count(),
        "expert_reviews_completed": db.query(ExpertReview).filter(ExpertReview.status.in_(["CONFIRMED", "CORRECTED"])).count(),
        "farmer_feedback_total": db.query(FarmerFeedback).count(),
    }


@router.get("/analytics", summary="Crop-wise diagnosis and usage analytics")
def get_platform_analytics(
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    crop_rows = (
        db.query(Diagnosis.crop_name, func.count(Diagnosis.id))
        .group_by(Diagnosis.crop_name)
        .all()
    )
    lang_rows = (
        db.query(User.preferred_language, func.count(User.id))
        .group_by(User.preferred_language)
        .all()
    )
    return {
        "crop_wise_diagnoses": {c or "unknown": int(n) for c, n in crop_rows},
        "users_by_language": {lang or "en": int(n) for lang, n in lang_rows},
        "active_users": db.query(User).filter(User.is_active == True).count(),
        "inactive_users": db.query(User).filter(User.is_active == False).count(),
    }


@router.get("/pilot-analytics", summary="District-level Maharashtra pilot analytics and success metrics")
def get_pilot_analytics(
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    from app.models.conversation import FarmerMemory
    from app.models.expert_review import ReviewStatus
    from app.models.farmer_feedback import TreatmentOutcome
    from app.services.weather.locations import MAHARASHTRA_DISTRICTS

    registered_farmers = db.query(User).filter(User.role == UserRole.FARMER).count()
    farms = db.query(Farm).all()
    active_farms = len(farms)
    active_crop_cycles = db.query(CropCycle).filter(CropCycle.status == "active").count()

    diagnoses = db.query(Diagnosis).all()
    diagnosis_requests = len(diagnoses)
    uncertain_predictions = sum(1 for d in diagnoses if (d.confidence or 0.0) < 0.65)
    model_uncertainty_rate = round(uncertain_predictions / diagnosis_requests, 4) if diagnosis_requests else 0.0

    reviews = db.query(ExpertReview).all()
    pending_reviews = sum(1 for r in reviews if r.status in (ReviewStatus.PENDING, ReviewStatus.UNDER_REVIEW))
    confirmed_reviews = sum(1 for r in reviews if r.status == ReviewStatus.CONFIRMED)
    corrected_reviews = sum(1 for r in reviews if r.status == ReviewStatus.CORRECTED)
    total_reviewed = confirmed_reviews + corrected_reviews

    feedback_rows = db.query(FarmerFeedback).all()
    feedback_total = len(feedback_rows)
    avg_rating = round(sum(f.rating for f in feedback_rows) / feedback_total, 2) if feedback_total else None
    improved_count = sum(1 for f in feedback_rows if f.treatment_outcome == TreatmentOutcome.IMPROVED)

    # Privacy-preserving district aggregation (no farmer PII or exact lat/lon)
    memories = db.query(FarmerMemory).filter(FarmerMemory.consent_granted.is_(True)).all()
    user_district: Dict[int, str] = {}
    for f in farms:
        d_name = (f.district or "").strip().title()
        if not d_name and f.location_consent and f.latitude is not None and f.longitude is not None:
            best_dist = float("inf")
            for key, coords in MAHARASHTRA_DISTRICTS.items():
                d_lat = coords.get("latitude") if isinstance(coords, dict) else coords[0]
                d_lon = coords.get("longitude") if isinstance(coords, dict) else coords[1]
                dist_sq = (f.latitude - d_lat) ** 2 + (f.longitude - d_lon) ** 2
                if dist_sq < best_dist:
                    best_dist = dist_sq
                    d_name = key.title()
        if d_name:
            user_district[f.user_id] = d_name
    for m in memories:
        if m.user_id and m.district and m.user_id not in user_district:
            user_district[m.user_id] = m.district.strip().title()

    reviewed_diag_ids = {
        r.diagnosis_id for r in reviews if r.status in (ReviewStatus.CONFIRMED, ReviewStatus.CORRECTED)
    }

    district_buckets: Dict[str, Dict[str, Any]] = {}
    for uid, d_name in user_district.items():
        b = district_buckets.setdefault(
            d_name,
            {"district": d_name, "farmers_count": 0, "farms_count": 0, "suspected_cases": 0, "confirmed_cases": 0, "crops": {}},
        )
        b["farmers_count"] += 1
    for f in farms:
        d_name = (f.district or "").strip().title() or user_district.get(f.user_id)
        if d_name and d_name in district_buckets:
            district_buckets[d_name]["farms_count"] += 1
    for diag in diagnoses:
        d_name = user_district.get(diag.user_id, "Unspecified")
        b = district_buckets.setdefault(
            d_name,
            {"district": d_name, "farmers_count": 0, "farms_count": 0, "suspected_cases": 0, "confirmed_cases": 0, "crops": {}},
        )
        crop_key = (diag.crop_name or "unknown").lower()
        b["crops"][crop_key] = b["crops"].get(crop_key, 0) + 1
        if diag.id in reviewed_diag_ids:
            b["confirmed_cases"] += 1
        elif diag.disease_name_en and "healthy" not in diag.disease_name_en.lower():
            b["suspected_cases"] += 1

    supported_crops = []
    for crop_name, info in model_service.CROP_REGISTRY.items():
        supported_crops.append(
            {
                "crop": crop_name,
                "model_available": True,
                "auto_detect_supported": crop_name in ("sugarcane", "tomato", "onion"),
                "requires_manual_selection": crop_name == "soybean",
                "classes_count": info.get("num_classes"),
                "field_validation_status": "FIELD_EVALUATION_ACTIVE" if total_reviewed > 0 else "PENDING_FIELD_COLLECTION",
            }
        )

    return {
        "pilot_status": "ACTIVE_DATA_COLLECTION" if diagnosis_requests > 0 else "PRE_PILOT_READY",
        "registered_farmers": registered_farmers,
        "active_farms": active_farms,
        "active_crop_cycles": active_crop_cycles,
        "supported_crops": supported_crops,
        "diagnosis_requests": diagnosis_requests,
        "uncertain_predictions": uncertain_predictions,
        "model_uncertainty_rate": model_uncertainty_rate,
        "expert_reviews": {
            "pending": pending_reviews,
            "confirmed": confirmed_reviews,
            "corrected": corrected_reviews,
            "total_reviewed": total_reviewed,
        },
        "farmer_feedback": {
            "total": feedback_total,
            "average_rating": avg_rating,
            "improved_outcomes": improved_count,
        },
        "district_trends": sorted(district_buckets.values(), key=lambda x: -(x["confirmed_cases"] + x["suspected_cases"] + x["farms_count"])),
        "success_metrics": {
            "expert_review_rate": round(total_reviewed / diagnosis_requests, 4) if diagnosis_requests else 0.0,
            "uncertain_prediction_rate": model_uncertainty_rate,
            "farmer_satisfaction_avg": avg_rating,
            "targets": {
                "onboarding_completion_target": 0.80,
                "diagnosis_completion_target": 0.90,
                "uncertain_prediction_max": 0.20,
                "farmer_satisfaction_target": 4.0,
                "offline_sync_success_target": 0.95,
            },
        },
    }


@router.get("/audit-logs", response_model=List[AuditLogResponse], summary="List security and admin audit logs")
def get_audit_logs(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    action: Optional[str] = Query(None, description="Filter by action name"),
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    query = db.query(AuditLog)
    if action:
        query = query.filter(AuditLog.action == action)
    return query.order_by(desc(AuditLog.created_at)).offset(offset).limit(limit).all()


@router.get("/users", response_model=List[UserAdminResponse], summary="List and search platform users")
def list_users(
    role: Optional[UserRole] = Query(None, description="Filter by user role"),
    is_active: Optional[bool] = Query(None, description="Filter by active status"),
    search: Optional[str] = Query(None, description="Search by name, email, or mobile"),
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    query = db.query(User)
    if role:
        query = query.filter(User.role == role)
    if is_active is not None:
        query = query.filter(User.is_active == is_active)
    if search and search.strip():
        like = f"%{search.strip()}%"
        query = query.filter(
            or_(User.name.ilike(like), User.email.ilike(like), User.mobile_number.ilike(like))
        )
    return query.order_by(desc(User.created_at)).offset(offset).limit(limit).all()


@router.patch("/users/{user_id}/status", response_model=UserAdminResponse, summary="Activate or deactivate user account")
def update_user_status(
    user_id: int,
    payload: UserStatusUpdate,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if admin_user.role == UserRole.SUPPORT_OPERATOR:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Support operators cannot modify user status.")
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if user.id == admin_user.id and not payload.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot deactivate your own account.")
    if user.role == UserRole.SUPER_ADMIN and admin_user.role != UserRole.SUPER_ADMIN:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only SUPER_ADMIN can modify SUPER_ADMIN accounts.")

    user.is_active = payload.is_active
    _log_admin_action(
        db, admin_user.id, "USER_STATUS_UPDATED", "USER", str(user.id),
        f"is_active={payload.is_active}; reason={payload.reason or 'n/a'}",
    )
    db.commit()
    db.refresh(user)
    return user


@router.patch("/users/{user_id}/role", response_model=UserAdminResponse, summary="Update user role with strict RBAC")
def update_user_role(
    user_id: int,
    payload: UserRoleUpdate,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if admin_user.role not in (UserRole.ADMIN, UserRole.SUPER_ADMIN):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Role assignment requires ADMIN or SUPER_ADMIN.")
    if payload.role == UserRole.SUPER_ADMIN and admin_user.role != UserRole.SUPER_ADMIN:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only SUPER_ADMIN can assign SUPER_ADMIN.")

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if user.id == admin_user.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot modify your own role.")

    old_role = user.role.value
    user.role = payload.role
    _log_admin_action(
        db, admin_user.id, "USER_ROLE_UPDATED", "USER", str(user.id),
        f"{old_role} -> {payload.role.value}; reason={payload.reason or 'n/a'}",
    )
    db.commit()
    db.refresh(user)
    return user


@router.get("/knowledge", summary="List agricultural knowledge documents and approval status")
def list_knowledge_sources(admin_user: User = Depends(require_admin)):
    root = model_service._resolve_project_root()
    reg_path = root / "data" / "knowledge_base" / "document_register.json"
    if not reg_path.exists():
        return {"documents": []}
    data = json.loads(reg_path.read_text(encoding="utf-8"))
    docs = data.get("documents", data if isinstance(data, list) else [])
    return {"total": len(docs), "documents": docs}


@router.get("/feedback", summary="Review farmer treatment feedback")
def list_farmer_feedback(
    limit: int = Query(50, ge=1, le=200),
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    rows = db.query(FarmerFeedback).order_by(desc(FarmerFeedback.id)).limit(limit).all()
    return {
        "total": len(rows),
        "items": [
            {
                "id": r.id,
                "diagnosis_id": r.diagnosis_id,
                "outcome": r.treatment_outcome.value if hasattr(r.treatment_outcome, "value") else str(r.treatment_outcome),
                "notes": r.feedback_text,
                "is_verified_by_expert": r.is_verified_by_expert,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
    }


class AlertDismissRequest(BaseModel):
    reason: str = "False alert dismissed after verification"


@router.get("/surveillance", summary="Authorized district surveillance, 4-tier verification, and alerts")
def get_admin_surveillance(
    country: Optional[str] = Query(None),
    state: Optional[str] = Query(None),
    district: Optional[str] = Query(None),
    taluka: Optional[str] = Query(None),
    crop: Optional[str] = Query(None),
    growth_stage: Optional[str] = Query(None),
    days: int = Query(30, ge=1, le=365),
    granularity: str = Query("district", pattern="^(district|taluka|village)$"),
    min_farmers: int = Query(3, ge=1, le=50),
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    from app.services.surveillance_service import surveillance_service
    agg = surveillance_service.aggregate_surveillance(
        db,
        country=country,
        state=state,
        district=district,
        taluka=taluka,
        crop=crop,
        growth_stage=growth_stage,
        days=days,
        min_farmers=min_farmers,
        granularity=granularity,
    )
    alerts = surveillance_service.get_alerts_summary(db, district=district, crop=crop, active_only=False)
    return {
        **agg,
        "alert_summary": alerts,
    }


@router.post("/alerts/evaluate", summary="Evaluate confirmed disease trends and generate duplicate-suppressed alerts")
def evaluate_surveillance_alerts(
    district: Optional[str] = Query(None),
    min_confirmed: int = Query(3, ge=1, le=50),
    ttl_hours: int = Query(72, ge=1, le=720),
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    from app.services.surveillance_service import surveillance_service
    res = surveillance_service.evaluate_and_generate_alerts(
        db, district=district, min_confirmed=min_confirmed, ttl_hours=ttl_hours
    )
    db.add(AuditLog(
        user_id=admin_user.id,
        action="SURVEILLANCE_ALERTS_EVALUATED",
        target_type="SURVEILLANCE",
        target_id=district or "ALL",
        details=f"Created {res['created_count']} alerts, suppressed {res['suppressed_duplicates']} duplicates.",
    ))
    db.commit()
    return res


@router.post("/alerts/{alert_id}/approve", summary="Approve a pending surveillance alert for farmer visibility")
def approve_surveillance_alert(
    alert_id: int,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    from app.services.surveillance_service import surveillance_service
    alert = surveillance_service.approve_alert(db, alert_id, admin_user.id)
    if not alert:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Surveillance alert not found")
    db.add(AuditLog(
        user_id=admin_user.id,
        action="SURVEILLANCE_ALERT_APPROVED",
        target_type="SURVEILLANCE_ALERT",
        target_id=str(alert_id),
        details=f"Approved {alert.alert_type.value} alert for {alert.district} ({alert.crop}/{alert.disease_name}).",
    ))
    db.commit()
    return {"id": alert.id, "status": alert.status.value}


@router.post("/alerts/{alert_id}/dismiss", summary="Dismiss a surveillance alert as a false alert")
def dismiss_surveillance_alert(
    alert_id: int,
    payload: AlertDismissRequest,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    from app.services.surveillance_service import surveillance_service
    alert = surveillance_service.dismiss_false_alert(db, alert_id, admin_user.id, payload.reason)
    if not alert:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Surveillance alert not found")
    db.add(AuditLog(
        user_id=admin_user.id,
        action="SURVEILLANCE_FALSE_ALERT_DISMISSED",
        target_type="SURVEILLANCE_ALERT",
        target_id=str(alert_id),
        details=f"Dismissed alert {alert_id}: {payload.reason}",
    ))
    db.commit()
    return {"id": alert.id, "status": alert.status.value, "false_alert_reason": alert.false_alert_reason}
