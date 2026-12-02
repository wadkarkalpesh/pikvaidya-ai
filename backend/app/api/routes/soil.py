"""
PikVaidya AI — Soil & Nutrient Intelligence API Routes
======================================================
Provides endpoints for:
1. POST /api/v1/soil/analyze        - Interpret soil values against ICAR/MPKV standards
2. POST /api/v1/soil/upload-report  - Parse uploaded Soil Health Card PDF/text & analyze
3. GET  /api/v1/soil/reports        - List authenticated user's persisted soil reports
4. GET  /api/v1/soil/reports/{id}   - Retrieve specific soil report & interpretation
"""

import logging
from typing import List, Optional
import jwt
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.dependencies import get_current_active_user
from app.models.soil_report import SoilReport
from app.models.user import User
from app.schemas.soil import (
    SoilAnalysisRequest,
    SoilAnalysisResponse,
    SoilReportDetailResponse,
    SoilReportRecordSchema,
)
from app.services.soil_service import soil_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/soil", tags=["Soil & Nutrient Intelligence"])


def get_optional_current_user(
    request: Request,
    db: Session = Depends(get_db),
) -> Optional[User]:
    """Resolves authenticated User if a valid Bearer token is provided; returns None for anonymous requests."""
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.lower().startswith("bearer "):
        return None
    token = auth_header.split(" ", 1)[1].strip()
    if not token:
        return None
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        user_id_str = payload.get("sub")
        if user_id_str is None:
            return None
        user = db.query(User).filter(User.id == int(user_id_str)).first()
        if user and user.is_active:
            return user
    except (jwt.PyJWTError, ValueError):
        return None
    return None


@router.post(
    "/analyze",
    response_model=SoilAnalysisResponse,
    status_code=status.HTTP_200_OK,
    summary="Analyze Soil Health Metrics & Generate Stage-Specific Nutrient Advice",
)
def analyze_soil_metrics(
    request: SoilAnalysisRequest,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
) -> SoilAnalysisResponse:
    """
    Interprets provided soil parameters against ICAR Soil Health Card and MPKV Rahuri
    thresholds. Missing parameters remain None and are explicitly marked NOT_MEASURED.
    """
    return soil_service.analyze_soil(
        request=request,
        db=db,
        user_id=current_user.id if current_user else None,
    )


@router.post(
    "/upload-report",
    response_model=SoilAnalysisResponse,
    status_code=status.HTTP_200_OK,
    summary="Upload Soil Health Card PDF or Plain Text for Extraction & Analysis",
)
async def upload_soil_report(
    file: UploadFile = File(..., description="Soil Health Card PDF or plain text file"),
    crop_name: str = Form("sugarcane"),
    growth_stage: Optional[str] = Form("vegetative"),
    farm_id: Optional[int] = Form(None),
    district: Optional[str] = Form(None),
    soil_type: Optional[str] = Form(None),
    source_type: str = Form("measured_lab_report"),
    save_report: bool = Form(True),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
) -> SoilAnalysisResponse:
    """Extracts Soil Health Card values from PDF/text and evaluates measured parameters."""
    filename = (file.filename or "report.txt").strip()
    ext = ("." + filename.rsplit(".", 1)[-1].lower()) if "." in filename else ""
    if ext not in {".pdf", ".txt", ".csv"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported soil report format. Please upload a .pdf, .txt, or .csv file.",
        )

    max_bytes = 10 * 1024 * 1024
    content = await file.read(max_bytes + 1)
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Soil report file exceeds the 10 MB upload limit.",
        )
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded soil report file is empty.",
        )

    try:
        extracted_text = soil_service.extract_text_from_upload(content, filename)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Could not parse uploaded soil report: {exc}",
        )

    parsed = soil_service.parse_soil_report_text(extracted_text)
    analysis_req = SoilAnalysisRequest(
        farm_id=farm_id,
        crop_name=crop_name,
        growth_stage=growth_stage,
        soil_type=soil_type or parsed.get("soil_type"),
        district=district,
        ph=parsed.get("ph"),
        ec_ds_m=parsed.get("ec_ds_m"),
        organic_carbon_pct=parsed.get("organic_carbon_pct"),
        nitrogen_kg_ha=parsed.get("nitrogen_kg_ha"),
        phosphorus_kg_ha=parsed.get("phosphorus_kg_ha"),
        potassium_kg_ha=parsed.get("potassium_kg_ha"),
        zinc_ppm=parsed.get("zinc_ppm"),
        iron_ppm=parsed.get("iron_ppm"),
        boron_ppm=parsed.get("boron_ppm"),
        sulphur_ppm=parsed.get("sulphur_ppm"),
        manganese_ppm=parsed.get("manganese_ppm"),
        copper_ppm=parsed.get("copper_ppm"),
        soil_moisture_pct=parsed.get("soil_moisture_pct"),
        source_type=source_type,
        save_report=save_report,
    )

    return soil_service.analyze_soil(
        request=analysis_req,
        db=db,
        user_id=current_user.id if current_user else None,
        raw_report_filename=file.filename,
        raw_extracted_text=extracted_text,
    )


@router.get(
    "/reports",
    response_model=List[SoilReportRecordSchema],
    status_code=status.HTTP_200_OK,
    summary="List Authenticated Farmer's Soil Reports",
)
def list_user_soil_reports(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> List[SoilReport]:
    """Returns persisted soil reports belonging to the authenticated user."""
    return (
        db.query(SoilReport)
        .filter(SoilReport.user_id == current_user.id)
        .order_by(SoilReport.created_at.desc(), SoilReport.id.desc())
        .all()
    )


@router.get(
    "/reports/{report_id}",
    response_model=SoilReportDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Specific Soil Report & Nutrient Interpretation",
)
def get_soil_report_by_id(
    report_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> SoilReportDetailResponse:
    """Retrieves a specific soil report owned by the authenticated user along with its ICAR/MPKV evaluation."""
    report = db.query(SoilReport).filter(SoilReport.id == report_id).first()
    if not report:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Soil report not found.",
        )
    if report.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this soil report.",
        )

    req = SoilAnalysisRequest(
        farm_id=report.farm_id,
        crop_name=report.crop_name or "sugarcane",
        growth_stage=report.growth_stage,
        soil_type=report.soil_type,
        ph=report.ph,
        ec_ds_m=report.ec_ds_m,
        organic_carbon_pct=report.organic_carbon_pct,
        nitrogen_kg_ha=report.nitrogen_kg_ha,
        phosphorus_kg_ha=report.phosphorus_kg_ha,
        potassium_kg_ha=report.potassium_kg_ha,
        zinc_ppm=report.zinc_ppm,
        iron_ppm=report.iron_ppm,
        boron_ppm=report.boron_ppm,
        sulphur_ppm=report.sulphur_ppm,
        manganese_ppm=report.manganese_ppm,
        copper_ppm=report.copper_ppm,
        soil_moisture_pct=report.soil_moisture_pct,
        source_type=report.source_type,
        measured_at=report.measured_at,
        save_report=False,
    )
    analysis = soil_service.analyze_soil(request=req, db=None)
    analysis.report_id = report.id
    analysis.created_at = report.created_at

    return SoilReportDetailResponse(
        report=SoilReportRecordSchema.model_validate(report),
        analysis=analysis,
    )
