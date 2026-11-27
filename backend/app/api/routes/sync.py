"""PikVaidya AI - Offline Synchronization API Endpoints.

Handles bidirectional synchronization between offline edge PWA clients (IndexedDB)
and the backend, resolving conflicts and updating server state.
"""

import hashlib
import json
import logging
from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.dependencies import get_current_active_user
from app.models.user import User
from app.models.farm import Farm
from app.models.crop_cycle import CropCycle
from app.models.diagnosis import Diagnosis, DiagnosisStatus
from app.models.audit_log import AuditLog
from app.schemas.sync import (
    OfflineDiagnosisItem,
    SyncPushRequest,
    SyncPushResponse,
    SyncPullResponse,
    SyncConflictItem,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/sync", tags=["Offline Edge Synchronization"])


def _resolve_sync_crop_cycle(db: Session, user: User, item: OfflineDiagnosisItem) -> CropCycle:
    """Finds an owned CropCycle for an offline diagnosis, or provisions a default farm/crop cycle."""
    if item.crop_cycle_id is not None:
        crop_cycle = (
            db.query(CropCycle)
            .join(Farm, CropCycle.farm_id == Farm.id)
            .filter(CropCycle.id == item.crop_cycle_id)
            .first()
        )
        if not crop_cycle or crop_cycle.farm.user_id != user.id:
            raise ValueError(f"Crop cycle {item.crop_cycle_id} not found or not owned by user.")
        return crop_cycle

    crop_name_clean = item.crop.strip()
    existing_cycle = (
        db.query(CropCycle)
        .join(Farm, CropCycle.farm_id == Farm.id)
        .filter(
            Farm.user_id == user.id,
            func.lower(CropCycle.crop) == crop_name_clean.lower(),
        )
        .first()
    )
    if existing_cycle:
        return existing_cycle

    farm = db.query(Farm).filter(Farm.user_id == user.id).first()
    if not farm:
        farm = Farm(
            user_id=user.id,
            name="Offline Synced Farm",
            area=1.0,
            soil_type="Unknown",
            irrigation="Unknown",
            latitude=item.latitude,
            longitude=item.longitude,
        )
        db.add(farm)
        db.flush()

    new_cycle = CropCycle(
        farm_id=farm.id,
        crop=crop_name_clean,
        status="active",
    )
    db.add(new_cycle)
    db.flush()
    return new_cycle


@router.post(
    "/push",
    response_model=SyncPushResponse,
    status_code=status.HTTP_200_OK,
    summary="Push offline captured diagnoses and records to central backend",
)
async def push_offline_records(
    payload: SyncPushRequest,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> SyncPushResponse:
    """Ingests offline diagnoses, records, and farm observations with idempotency deduplication."""
    synced_count = 0
    conflicts = []

    for item in payload.diagnoses:
        client_key = item.client_id or f"{item.crop}:{item.captured_at}:{item.disease_prediction or ''}"
        dedup_seed = f"offline_sync:{current_user.id}:{client_key}"
        sync_hash = hashlib.sha256(dedup_seed.encode("utf-8")).hexdigest()
        sync_tag = f"[offline_client_id:{item.client_id}]" if item.client_id else f"[offline_captured_at:{item.captured_at}]"

        try:
            existing = db.query(Diagnosis).filter(
                Diagnosis.user_id == current_user.id,
                Diagnosis.image_hash == sync_hash,
            ).first()
            if not existing and item.client_id:
                existing = db.query(Diagnosis).filter(
                    Diagnosis.user_id == current_user.id,
                    Diagnosis.notes.contains(sync_tag),
                ).first()

            if existing:
                conflicts.append(
                    SyncConflictItem(
                        entity_type="diagnosis",
                        client_id=item.client_id or sync_hash[:12],
                        reason="Offline diagnosis already synchronized (idempotent duplicate).",
                        resolution="kept_existing",
                    )
                )
                continue

            with db.begin_nested():
                crop_cycle = _resolve_sync_crop_cycle(db, current_user, item)
                merged_notes = f"{item.notes} {sync_tag}".strip() if item.notes else sync_tag
                diagnosis = Diagnosis(
                    user_id=current_user.id,
                    crop_cycle_id=crop_cycle.id,
                    image_path=f"offline-sync/{item.client_id or sync_hash[:16]}",
                    image_filename=f"{item.client_id or sync_hash[:16]}.offline",
                    image_hash=sync_hash,
                    crop_name=item.crop.strip(),
                    disease_name_en=item.disease_prediction,
                    confidence=item.confidence,
                    advisory_status="OFFLINE_SYNCED",
                    status=DiagnosisStatus.COMPLETED if item.disease_prediction else DiagnosisStatus.PENDING,
                    notes=merged_notes,
                )
                db.add(diagnosis)
                db.flush()
            synced_count += 1
        except Exception as exc:
            logger.error("Failed to process synced diagnosis %s: %s", item.client_id, exc)
            conflicts.append(
                SyncConflictItem(
                    entity_type="diagnosis",
                    client_id=item.client_id or "unknown",
                    reason=str(exc),
                    resolution="rejected",
                )
            )

    # Log audit entry
    try:
        audit_entry = AuditLog(
            user_id=current_user.id,
            action="OFFLINE_SYNC_PUSH",
            target_type="SYNC_BATCH",
            target_id=f"device_{payload.device_id or 'unknown'}",
            details=json.dumps({
                "client_timestamp": payload.client_timestamp,
                "diagnoses_count": len(payload.diagnoses),
                "synced_count": synced_count,
                "conflicts_count": len(conflicts),
            }),
        )
        db.add(audit_entry)
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.warning("Audit log commit failed during sync push: %s", exc)

    return SyncPushResponse(
        status="success",
        synced_count=synced_count,
        conflicts=conflicts,
        server_timestamp=datetime.now(timezone.utc).isoformat(),
        message=f"Successfully processed {synced_count} offline records.",
    )


@router.get(
    "/pull",
    response_model=SyncPullResponse,
    status_code=status.HTTP_200_OK,
    summary="Pull latest master crop catalogs and model hashes for edge cache",
)
async def pull_master_catalog(
    since: Optional[str] = None,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> SyncPullResponse:
    """Provides differential or full sync catalog for offline PWA operation."""
    return SyncPullResponse(
        status="success",
        server_timestamp=datetime.now(timezone.utc).isoformat(),
        supported_crops=["sugarcane", "tomato", "onion"],
        offline_model_versions={
            "sugarcane": "sugarcane_mobilenetv3_large_v1.0.onnx",
            "tomato": "tomato_mobilenetv3_large_v1.0.onnx",
            "onion": "onion_mobilenetv3_large_v1.0.onnx",
        },
        disease_catalog_checksum="sha256:d8a9f24e1b8c",
    )
