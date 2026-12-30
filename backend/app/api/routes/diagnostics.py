import io
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional
from PIL import Image
from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form, Response
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

from app.core.config import settings
from app.core.rate_limit import inference_rate_limiter
from app.db.session import get_db
from app.dependencies import get_current_active_user
from app.models.user import User
from app.models.farm import Farm
from app.models.crop_cycle import CropCycle
from app.models.diagnosis import Diagnosis, DiagnosisStatus
from app.schemas.diagnosis import (
    DiagnosisDetailResponse,
    DiagnosisFollowUpComparisonResponse,
    DiagnosisFollowUpRequest,
    DiagnosisSummaryResponse,
    PredictResponse,
)
from app.schemas.advisory import AdvisoryGenerateRequest
from app.services.storage import storage_service
from app.services.ai_service import ai_service
from app.services.model_service import (
    model_service,
    ModelNotLoadedError,
    UnsupportedCropError,
    InferenceError,
)
from app.services.diagnostic_service import diagnostic_service
from app.services.recommendation_engine import recommendation_engine
from app.services.report_service import report_service

router = APIRouter()


@router.post(
    "/diagnose/predict",
    response_model=PredictResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(inference_rate_limiter.check)],
    summary="Direct ML model inference endpoint for crop disease diagnosis",
)
@router.post(
    "/diagnostics/predict",
    response_model=PredictResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(inference_rate_limiter.check)],
    include_in_schema=False,
)
async def predict_crop_disease(
    file: UploadFile = File(..., description="Crop leaf photograph (JPEG, PNG, WEBP)"),
    crop: str = Form("sugarcane", description="Target crop (default: sugarcane)"),
    generate_gradcam: bool = Form(False, description="Generate Grad-CAM activation heatmap"),
    save_heatmap: bool = Form(True, description="Persist generated heatmap to disk"),
    latitude: Optional[float] = Form(None, description="Farm latitude coordinate for multimodal weather fusion"),
    longitude: Optional[float] = Form(None, description="Farm longitude coordinate for multimodal weather fusion"),
    district: Optional[str] = Form(None, description="Maharashtra district name for weather risk assessment"),
):
    """Direct model-serving endpoint. Validates file integrity, evaluates PyTorch
    model inference, applies confidence safety evaluation, and optionally generates
    Grad-CAM visual lesion heatmaps. If coordinates or district are supplied, multi-window
    historical weather telemetry is fused for multimodal crop health assessment.
    Unauthenticated, ephemeral, and does not touch the farmer database.
    """
    try:
        result = await diagnostic_service.run_standalone_prediction(
            file=file,
            crop=crop,
            generate_gradcam=generate_gradcam,
            save_heatmap=save_heatmap,
            latitude=latitude,
            longitude=longitude,
            district=district,
        )
        return result
    except HTTPException:
        raise
    except UnsupportedCropError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
    except ModelNotLoadedError as e:
        logger.error(f"Model serving error: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Model serving error: Diagnostic model is currently unavailable.",
        )
    except InferenceError as e:
        logger.error(f"Inference failure: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Inference failure: Failed to execute model forward pass.",
        )
    except Exception as e:
        logger.error(f"Unexpected model execution failure: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected internal error occurred during model execution.",
        )


def _get_user_crop(crop_id: int, user_id: int, db: Session) -> CropCycle:
    crop = (
        db.query(CropCycle)
        .join(Farm, CropCycle.farm_id == Farm.id)
        .filter(CropCycle.id == crop_id)
        .first()
    )
    if not crop:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Crop cycle not found.",
        )
    if crop.farm.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this crop cycle.",
        )
    return crop


def _get_user_diagnosis(diagnosis_id: int, user_id: int, db: Session) -> Diagnosis:
    diagnosis = db.query(Diagnosis).filter(Diagnosis.id == diagnosis_id).first()
    if not diagnosis:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Diagnostic record not found.",
        )
    if diagnosis.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this diagnostic record.",
        )
    return diagnosis


@router.post(
    "/crops/{crop_id}/diagnoses",
    response_model=DiagnosisDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit crop leaf image for AI diagnosis",
)
async def create_crop_diagnosis(
    crop_id: int,
    file: UploadFile = File(..., description="Foliar leaf image (JPEG, PNG, WEBP)"),
    notes: Optional[str] = Form(None, description="Farmer notes or field observations"),
    temperature: Optional[float] = Form(None, description="Ambient temperature (°C)"),
    humidity: Optional[float] = Form(None, description="Relative humidity (%)"),
    soil_moisture: Optional[float] = Form(None, description="Soil moisture level (%)"),
    generate_gradcam: bool = Form(False, description="Generate Grad-CAM activation heatmap"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Submits a crop leaf photograph for an authenticated farmer's crop cycle.
    Validates crop ownership and image integrity, verifies genuine model availability,
    executes PyTorch inference with confidence safety gating, optionally generates Grad-CAM,
    and records the persistent diagnosis in the database.
    """
    try:
        diagnosis = await diagnostic_service.run_authenticated_crop_diagnosis(
            crop_id=crop_id,
            user_id=current_user.id,
            file=file,
            notes=notes,
            temperature=temperature,
            humidity=humidity,
            soil_moisture=soil_moisture,
            generate_gradcam=generate_gradcam,
            db=db,
        )
        return diagnosis
    except HTTPException:
        raise
    except UnsupportedCropError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
    except ModelNotLoadedError as e:
        logger.error(f"Model serving error during authenticated diagnosis: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Model serving error: Diagnostic model is currently unavailable.",
        )
    except InferenceError as e:
        logger.error(f"Inference failure during authenticated diagnosis: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Inference failure: Failed to execute model forward pass.",
        )


@router.get(
    "/crops/{crop_id}/diagnoses",
    response_model=List[DiagnosisSummaryResponse],
    summary="List all diagnostic records for a specific crop cycle",
)
def list_crop_diagnoses(
    crop_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Retrieve historical diagnostics for a given crop cycle."""
    _get_user_crop(crop_id, current_user.id, db)
    return (
        db.query(Diagnosis)
        .filter(Diagnosis.crop_cycle_id == crop_id)
        .order_by(Diagnosis.created_at.desc())
        .all()
    )


@router.get(
    "/diagnostics",
    response_model=List[DiagnosisSummaryResponse],
    summary="List all diagnostic records for authenticated farmer",
)
def list_farmer_diagnostics(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Retrieve all diagnostic records submitted by the authenticated farmer."""
    return (
        db.query(Diagnosis)
        .filter(Diagnosis.user_id == current_user.id)
        .order_by(Diagnosis.created_at.desc())
        .all()
    )


@router.get(
    "/diagnostics/{diagnosis_id}",
    response_model=DiagnosisDetailResponse,
    summary="Get details of a specific diagnosis",
)
def get_diagnosis_detail(
    diagnosis_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Fetch complete diagnostic report including bilingual symptoms, severity,
    and treatment recommendations.
    """
    return _get_user_diagnosis(diagnosis_id, current_user.id, db)


@router.patch(
    "/diagnostics/{diagnosis_id}/follow-up",
    response_model=DiagnosisDetailResponse,
    summary="Record farmer follow-up observation and crop health trend",
)
def record_diagnosis_follow_up(
    diagnosis_id: int,
    payload: DiagnosisFollowUpRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Records treatment applied and observed health trend (improving/worsening/unchanged)."""
    diagnosis = _get_user_diagnosis(diagnosis_id, current_user.id, db)
    if payload.treatment_applied is not None:
        diagnosis.treatment_applied = payload.treatment_applied.strip() or None
    if payload.follow_up_notes is not None:
        diagnosis.follow_up_notes = payload.follow_up_notes.strip() or None
    diagnosis.health_trend = payload.health_trend

    try:
        history = json.loads(diagnosis.follow_up_history_json) if diagnosis.follow_up_history_json else []
        if not isinstance(history, list):
            history = []
    except (ValueError, TypeError):
        history = []

    history.append({
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "health_trend": payload.health_trend,
        "treatment_applied": diagnosis.treatment_applied,
        "actions_taken": payload.actions_taken.strip() if payload.actions_taken else None,
        "follow_up_notes": diagnosis.follow_up_notes,
        "is_expert_verified": False,
    })
    diagnosis.follow_up_history_json = json.dumps(history[-25:], ensure_ascii=False)

    db.add(diagnosis)
    db.commit()
    db.refresh(diagnosis)
    return diagnosis


@router.post(
    "/diagnostics/{diagnosis_id}/follow-up-image",
    response_model=DiagnosisFollowUpComparisonResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a follow-up crop image linked to an existing diagnosis for comparison",
)
async def upload_follow_up_image(
    diagnosis_id: int,
    file: UploadFile = File(...),
    notes: Optional[str] = Form(None),
    treatment_applied: Optional[str] = Form(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Links a follow-up leaf photo to a baseline diagnosis and compares AI observations without claiming ground truth."""
    baseline = _get_user_diagnosis(diagnosis_id, current_user.id, db)
    followup = await diagnostic_service.run_authenticated_crop_diagnosis(
        crop_id=baseline.crop_cycle_id,
        file=file,
        notes=notes,
        db=db,
        current_user=current_user,
    )
    followup.parent_diagnosis_id = baseline.id
    if treatment_applied and treatment_applied.strip():
        followup.treatment_applied = treatment_applied.strip()[:255]
    db.add(followup)
    db.commit()
    db.refresh(followup)

    conf_delta = None
    if baseline.confidence is not None and followup.confidence is not None:
        conf_delta = round(float(followup.confidence) - float(baseline.confidence), 4)

    summary = (
        f"Baseline ({baseline.disease_name_en or 'Unknown'}, conf={baseline.confidence}) vs. "
        f"Follow-up ({followup.disease_name_en or 'Unknown'}, conf={followup.confidence})."
    )
    return DiagnosisFollowUpComparisonResponse(
        baseline_diagnosis_id=baseline.id,
        followup_diagnosis=followup,
        baseline_disease_en=baseline.disease_name_en,
        followup_disease_en=followup.disease_name_en,
        confidence_delta=conf_delta,
        comparison_summary=summary,
    )


@router.delete(
    "/diagnostics/{diagnosis_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a diagnostic record and its uploaded file",
)
def delete_diagnosis(
    diagnosis_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Delete a diagnostic record and unlink its stored image asset."""
    diagnosis = _get_user_diagnosis(diagnosis_id, current_user.id, db)
    file_path = diagnosis.image_path

    db.delete(diagnosis)
    db.commit()

    # Clean up physical file
    storage_service.remove_file(file_path)
    return None


@router.get(
    "/diagnose/{diagnosis_id}/pdf",
    status_code=status.HTTP_200_OK,
    summary="Download Official Field Diagnostic Advisory PDF for a saved diagnosis",
)
@router.get(
    "/diagnostics/{diagnosis_id}/pdf",
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
async def download_diagnosis_pdf(
    diagnosis_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> Response:
    """Generates an official PDF report for an existing diagnosis record."""
    diagnosis = _get_user_diagnosis(diagnosis_id, current_user.id, db)

    # Synthesize live advisory recommendations matching the diagnosed condition
    adv_req = AdvisoryGenerateRequest(
        crop_name=diagnosis.crop_name or "sugarcane",
        predicted_disease=diagnosis.disease_name_en or "Healthy",
        confidence=diagnosis.confidence or 0.95,
        severity=diagnosis.severity.value if diagnosis.severity else "UNAVAILABLE",
        affected_area_percentage=diagnosis.affected_area_percentage,
        temperature=diagnosis.temperature,
        humidity=diagnosis.humidity,
        preferred_language="en",
    )
    advisory = await recommendation_engine.generate_advisory(adv_req, db=db)

    pdf_bytes = report_service.generate_from_diagnosis(
        diagnosis=diagnosis,
        advisory=advisory,
        farmer_name=current_user.name,
    )

    filename = f"PikVaidya_Diagnosis_{diagnosis_id}_{diagnosis.crop_name}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename={filename}",
            "Content-Type": "application/pdf",
        },
    )

