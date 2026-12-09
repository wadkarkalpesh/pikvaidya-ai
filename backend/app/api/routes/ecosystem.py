"""
PikVaidya AI — Agricultural Ecosystem Network & Partner Integration API (/api/v1/ecosystem)
==========================================================================================
Connects farmers with verified directories (ICAR/SAU/KVKs, labs, services),
consent-gated soil & disease lab referrals, expert-approved knowledge contributions,
and resilient partner webhook integrations.
"""

import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.dependencies import get_current_active_user, require_admin_portal, require_roles
from app.models.audit_log import AuditLog
from app.models.diagnosis import Diagnosis
from app.models.knowledge_contribution import KnowledgeContribution, KnowledgeStatus
from app.models.lab_referral import LabReferral, ReferralStatus, ReferralType
from app.models.notification import Notification, NotificationSeverity, NotificationType
from app.models.user import User, UserRole
from app.services.ecosystem_directory import (
    AGRI_SERVICE_DIRECTORY,
    LABORATORY_DIRECTORY,
    query_institutions,
    query_laboratories,
)
from app.services.partner_gateway import partner_gateway

router = APIRouter()
require_expert_or_admin = require_roles([UserRole.EXPERT, UserRole.ADMIN, UserRole.SUPER_ADMIN])


class LabReferralCreate(BaseModel):
    referral_type: ReferralType
    lab_id: str = Field(..., min_length=1, max_length=80)
    crop: str = Field(..., min_length=1, max_length=64)
    state: str = "Maharashtra"
    district: Optional[str] = None
    diagnosis_id: Optional[int] = None
    soil_report_id: Optional[int] = None
    farmer_share_consent: bool = False
    expert_notes: Optional[str] = None


class LabReferralVerifyRequest(BaseModel):
    status: ReferralStatus
    lab_result_summary: str = Field(..., min_length=3)
    lab_report_url: Optional[str] = None


class KnowledgeSubmitRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=255)
    crop: str = Field(..., min_length=2, max_length=64)
    state: str = "Maharashtra"
    category: str = "advisory"
    content: str = Field(..., min_length=10)
    source_name: str = Field(..., min_length=2, max_length=200)
    source_url: Optional[str] = None
    ttl_days: int = Field(180, ge=7, le=1095)


@router.get("/institutions", summary="Directory of ICAR, SAU & KVK institutions")
def list_institutions(state: Optional[str] = Query(None), crop: Optional[str] = Query(None)):
    items = query_institutions(state=state, crop=crop)
    return {
        "total": len(items),
        "institutions": items,
        "disclaimer": "Public institutional reference directory. Formal partnerships are only active where explicitly signed.",
    }


@router.get("/laboratories", summary="Directory of soil testing & plant pathology laboratories")
def list_laboratories(state: Optional[str] = Query(None), district: Optional[str] = Query(None)):
    items = query_laboratories(state=state, district=district)
    return {"total": len(items), "laboratories": items}


@router.get("/services", summary="Directory of verified agricultural services & portals")
def list_agri_services(category: Optional[str] = Query(None)):
    items = [
        s for s in AGRI_SERVICE_DIRECTORY
        if not category or s["category"].lower() == category.strip().lower()
    ]
    return {"total": len(items), "services": items}


@router.post("/referrals", status_code=status.HTTP_201_CREATED, summary="Register a consent-gated soil or disease lab referral")
def create_lab_referral(
    payload: LabReferralCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    if not payload.farmer_share_consent:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit farmer_share_consent=True is required before sharing farm/sample records with a laboratory.",
        )
    lab = next((l for l in LABORATORY_DIRECTORY if l["id"] == payload.lab_id), None)
    lab_name = lab["name"] if lab else payload.lab_id
    tracking_code = f"PV-{payload.referral_type.value[:4].upper()}-{secrets.token_hex(4).upper()}"

    referral = LabReferral(
        user_id=current_user.id,
        diagnosis_id=payload.diagnosis_id,
        soil_report_id=payload.soil_report_id,
        referral_type=payload.referral_type,
        lab_id=payload.lab_id,
        lab_name=lab_name,
        crop=payload.crop.strip().lower(),
        state=payload.state,
        district=payload.district,
        sample_tracking_code=tracking_code,
        farmer_share_consent=True,
        status=ReferralStatus.REGISTERED,
        expert_notes=payload.expert_notes,
    )
    db.add(referral)
    db.add(AuditLog(
        user_id=current_user.id,
        action="LAB_REFERRAL_CREATED",
        target_type="LAB_REFERRAL",
        target_id=tracking_code,
        details=f"Registered {payload.referral_type.value} referral to {lab_name} with farmer consent.",
    ))
    db.commit()
    db.refresh(referral)
    return {
        "id": referral.id,
        "sample_tracking_code": referral.sample_tracking_code,
        "lab_name": referral.lab_name,
        "status": referral.status.value,
        "farmer_share_consent": referral.farmer_share_consent,
    }


@router.get("/referrals", summary="List soil/disease lab referrals (RBAC-isolated)")
def list_lab_referrals(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    q = db.query(LabReferral)
    if current_user.role == UserRole.FARMER:
        q = q.filter(LabReferral.user_id == current_user.id)
    rows = q.order_by(LabReferral.id.desc()).limit(50).all()
    return {
        "total": len(rows),
        "referrals": [
            {
                "id": r.id,
                "sample_tracking_code": r.sample_tracking_code,
                "referral_type": r.referral_type.value,
                "lab_name": r.lab_name,
                "crop": r.crop,
                "state": r.state,
                "district": r.district,
                "status": r.status.value,
                "lab_result_summary": r.lab_result_summary,
                "diagnosis_id": r.diagnosis_id,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
    }


@router.patch("/referrals/{referral_id}/verify", summary="Verify lab result and update Diagnosis if lab-confirmed")
def verify_lab_referral(
    referral_id: int,
    payload: LabReferralVerifyRequest,
    db: Session = Depends(get_db),
    expert_user: User = Depends(require_expert_or_admin),
):
    ref = db.query(LabReferral).filter(LabReferral.id == referral_id).first()
    if not ref:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lab referral not found")

    ref.status = payload.status
    ref.lab_result_summary = payload.lab_result_summary
    ref.lab_report_url = payload.lab_report_url
    ref.verified_by_user_id = expert_user.id
    ref.verified_at = datetime.now(timezone.utc)

    if payload.status == ReferralStatus.LAB_CONFIRMED and ref.diagnosis_id:
        diag = db.query(Diagnosis).filter(Diagnosis.id == ref.diagnosis_id).first()
        if diag:
            diag.lab_confirmed = True
            diag.verification_tier = "laboratory_confirmed"
            diag.lab_report_id = ref.sample_tracking_code
            diag.lab_institution = ref.lab_name

    db.add(Notification(
        user_id=ref.user_id,
        title=f"Lab Result Update: {ref.sample_tracking_code}",
        message=f"Status: {payload.status.value}. Summary: {payload.lab_result_summary}",
        notification_type=NotificationType.DIAGNOSIS_UPDATE,
        severity=NotificationSeverity.INFO,
        related_diagnosis_id=ref.diagnosis_id,
    ))
    db.add(AuditLog(
        user_id=expert_user.id,
        action="LAB_REFERRAL_VERIFIED",
        target_type="LAB_REFERRAL",
        target_id=str(ref.id),
        details=f"Verified {ref.sample_tracking_code} as {payload.status.value}.",
    ))
    db.commit()
    return {"id": ref.id, "status": ref.status.value, "sample_tracking_code": ref.sample_tracking_code}


@router.post("/knowledge/submit", status_code=status.HTTP_201_CREATED, summary="Submit expert knowledge contribution (pending approval)")
def submit_knowledge_contribution(
    payload: KnowledgeSubmitRequest,
    db: Session = Depends(get_db),
    expert_user: User = Depends(require_expert_or_admin),
):
    kc = KnowledgeContribution(
        submitted_by_user_id=expert_user.id,
        title=payload.title,
        crop=payload.crop.strip().lower(),
        state=payload.state,
        category=payload.category,
        content=payload.content,
        source_name=payload.source_name,
        source_url=payload.source_url,
        status=KnowledgeStatus.PENDING_REVIEW,
        expires_at=datetime.now(timezone.utc) + timedelta(days=payload.ttl_days),
    )
    db.add(kc)
    db.commit()
    db.refresh(kc)
    return {"id": kc.id, "status": kc.status.value, "version": kc.version}


@router.post("/knowledge/{contribution_id}/approve", summary="Approve a pending knowledge contribution")
def approve_knowledge_contribution(
    contribution_id: int,
    db: Session = Depends(get_db),
    admin_user: User = Depends(require_admin_portal),
):
    kc = db.query(KnowledgeContribution).filter(KnowledgeContribution.id == contribution_id).first()
    if not kc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge contribution not found")
    kc.status = KnowledgeStatus.APPROVED
    kc.reviewed_by_user_id = admin_user.id
    kc.reviewed_at = datetime.now(timezone.utc)
    db.add(AuditLog(
        user_id=admin_user.id,
        action="KNOWLEDGE_CONTRIBUTION_APPROVED",
        target_type="KNOWLEDGE_CONTRIBUTION",
        target_id=str(kc.id),
        details=f"Approved '{kc.title}' from {kc.source_name}.",
    ))
    db.commit()
    return {"id": kc.id, "status": kc.status.value}


@router.get("/knowledge", summary="List approved expert knowledge contributions")
def list_approved_knowledge(crop: Optional[str] = Query(None), db: Session = Depends(get_db)):
    q = db.query(KnowledgeContribution).filter(KnowledgeContribution.status == KnowledgeStatus.APPROVED)
    if crop:
        q = q.filter(KnowledgeContribution.crop.ilike(crop.strip()))
    rows = q.order_by(KnowledgeContribution.id.desc()).limit(50).all()
    return {
        "total": len(rows),
        "items": [
            {
                "id": r.id,
                "title": r.title,
                "crop": r.crop,
                "state": r.state,
                "source_name": r.source_name,
                "source_url": r.source_url,
                "version": r.version,
            }
            for r in rows
        ],
    }


@router.get("/partners/status", summary="External partner API integration status")
def get_partner_integration_status():
    return partner_gateway.get_integration_status()


@router.post("/partners/webhook", summary="HMAC-SHA256 authenticated partner webhook receiver")
async def receive_partner_webhook(
    request: Request,
    x_pikvaidya_signature: str = Header(..., alias="X-PikVaidya-Signature"),
):
    raw_body = await request.body()
    secret = settings.SECRET_KEY
    if not partner_gateway.verify_webhook_signature(raw_body, x_pikvaidya_signature, secret):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid partner webhook signature")
    return {"accepted": True, "bytes_verified": len(raw_body)}
