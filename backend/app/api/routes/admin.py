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
                "outcome": r.outcome.value if hasattr(r.outcome, "value") else str(r.outcome),
                "notes": r.farmer_notes,
                "is_verified_by_expert": r.is_verified_by_expert,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
    }
