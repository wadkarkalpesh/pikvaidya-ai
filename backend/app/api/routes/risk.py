"""
PikVaidya AI — Environmental Crop-Health Risk API
=================================================
Dedicated REST endpoints evaluating microclimatic disease conduciveness,
Tom-Cast DSV, Wallin Late Blight, and physiological crop stress.
"""

from collections import defaultdict
from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.conversation import FarmerMemory
from app.models.crop_cycle import CropCycle
from app.models.diagnosis import Diagnosis
from app.models.expert_review import ExpertReview, ReviewStatus
from app.models.farm import Farm

from app.services.weather.locations import resolve_location, MAHARASHTRA_DISTRICTS
from app.services.weather.feature_engineer import weather_feature_engineer
from app.services.weather.crop_health_risk import weather_crop_health_risk_engine
from app.services.surveillance_service import surveillance_service
from app.schemas.multimodal import AgriculturalContextInput

router = APIRouter()


class EnvironmentalRiskRequest(BaseModel):
    crop: str = Field(..., description="Target crop: sugarcane, tomato, or onion")
    district: Optional[str] = Field(None, description="Maharashtra district name")
    latitude: Optional[float] = Field(None, description="Field latitude")
    longitude: Optional[float] = Field(None, description="Field longitude")
    growth_stage: Optional[str] = Field(None, description="Optional crop growth stage")
    soil_type: Optional[str] = Field(None, description="Optional soil classification")


@router.post("/environmental", response_model=Dict[str, Any], summary="Assess environmental disease risk")
async def evaluate_environmental_risk(payload: EnvironmentalRiskRequest):
    """
    Evaluates microclimate and 14-day rolling historical epidemiological risk.
    Crucial: Distinguishes environmental conduciveness from confirmed foliar diagnosis.
    """
    normalized_crop = payload.crop.strip().lower()
    if normalized_crop not in ("sugarcane", "tomato", "onion", "soybean"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported crop '{payload.crop}'. Supported: sugarcane, tomato, onion, soybean."
        )

    # Resolve coordinates
    resolved_lat, resolved_lon, loc_name = resolve_location(
        location_query=payload.district,
        latitude=payload.latitude,
        longitude=payload.longitude,
    )

    # Fetch 14-day rolling agrometeorological profile
    weather_profile = await weather_feature_engineer.get_historical_profile(
        latitude=resolved_lat,
        longitude=resolved_lon,
        location_name=loc_name,
    )

    # Compute crop-specific environmental risk
    raw_stage = (payload.growth_stage or "unknown").strip().lower().replace(" ", "_")
    stage_map = {
        "flowering": "flowering_fruiting",
        "fruiting": "flowering_fruiting",
        "germination": "germination",
        "vegetative": "vegetative",
        "tillering": "tillering",
        "flowering_fruiting": "flowering_fruiting",
        "grand_growth": "grand_growth",
        "bulb_development": "bulb_development",
        "maturity": "maturity",
    }
    raw_soil = (payload.soil_type or "unknown").strip().lower().replace(" ", "_")
    soil_map = {
        "black_cotton": "black_cotton",
        "loamy": "loamy",
        "alluvial": "loamy",
        "clay_loam": "clay_loam",
        "sandy_loam": "sandy_loam",
        "red_soil": "red_soil",
        "red_loam": "red_soil",
        "laterite": "laterite",
    }
    context_input = AgriculturalContextInput(
        crop_type=normalized_crop,
        growth_stage=stage_map.get(raw_stage, "unknown"),
        soil_type=soil_map.get(raw_soil, "unknown"),
        location_district=payload.district,
    )
    assessment = weather_crop_health_risk_engine.evaluate_weather_risk(
        crop_name=normalized_crop,
        profile=weather_profile,
        context=context_input,
    )

    evidence_list = []
    for d in assessment.disease_conduciveness_profile:
        for cond in getattr(d, "favourable_conditions_met", []) or []:
            if cond not in evidence_list:
                evidence_list.append(cond)

    precautions = []
    if assessment.spray_guidance:
        precautions.append(assessment.spray_guidance)
    if not assessment.is_safe_to_spray:
        precautions.append("Delay foliar spraying until wind/rain conditions stabilize.")
    if assessment.overall_disease_pressure in ("HIGH", "CRITICAL"):
        precautions.append("Inspect field margins and lower canopy every 48 hours; confirm symptoms before chemical treatment.")
    else:
        precautions.append("Continue routine field monitoring and maintain balanced irrigation/drainage.")

    is_stale = bool(getattr(weather_profile, "is_stale_or_unavailable", False))
    completeness = getattr(weather_profile, "data_completeness_pct", 100.0)

    return {
        "crop": normalized_crop,
        "risk_category": "weather_conduciveness_not_diagnosis",
        "geographic_scope": {
            "level": "district" if payload.district else "coordinates",
            "name": loc_name,
        },
        "time_period": "14d_historical_plus_forecast",
        "location": {
            "name": loc_name,
            "latitude": resolved_lat,
            "longitude": resolved_lon,
        },
        "environmental_risk_level": assessment.dominant_weather_risk,
        "overall_disease_pressure": assessment.overall_disease_pressure,
        "is_safe_to_spray": assessment.is_safe_to_spray,
        "spray_suitability": assessment.spray_suitability,
        "spray_guidance": assessment.spray_guidance,
        "supporting_evidence": evidence_list,
        "data_freshness": {
            "resolved_at": getattr(weather_profile, "resolved_at", None),
            "data_completeness_pct": completeness,
            "is_stale_or_unavailable": is_stale,
        },
        "uncertainty": {
            "level": "HIGH" if is_stale or (completeness is not None and completeness < 70) else "MODERATE",
            "is_weather_only_not_diagnosis": True,
            "note": getattr(weather_profile, "limitation_notice", None) or "Weather risk estimates microclimate suitability only; physical leaf inspection is required to confirm disease.",
        },
        "recommended_precautions": precautions,
        "epidemiological_conduciveness": [
            {
                "disease": getattr(d, "disease_name_en", getattr(d, "disease_name", "Unknown")),
                "disease_name_mr": getattr(d, "disease_name_mr", ""),
                "conduciveness_score": d.conduciveness_score,
                "risk_tier": d.risk_tier,
                "favourable_conditions_met": d.favourable_conditions_met,
                "epidemiological_rationale": d.epidemiological_rationale,
            }
            for d in assessment.disease_conduciveness_profile
        ],
        "weather_summary": assessment.weather_summary,
        "disclaimer": "Environmental risk indicates disease-favourable microclimates only; it does not confirm physical pathogen presence on foliage."
    }


class IrrigationRecommendRequest(BaseModel):
    crop: str = Field(..., description="Crop name: sugarcane, tomato, onion, or soybean")
    growth_stage: Optional[str] = None
    soil_type: Optional[str] = None
    irrigation_method: Optional[str] = None
    soil_moisture_pct: Optional[float] = Field(None, ge=0.0, le=100.0)
    rainfall_last_7d_mm: Optional[float] = Field(None, ge=0.0)
    forecast_rain_48h_mm: Optional[float] = Field(None, ge=0.0)
    temp_max_c: Optional[float] = None
    language: str = "en"


@router.post("/irrigation", summary="Explainable precision irrigation recommendation")
def recommend_irrigation(payload: IrrigationRecommendRequest):
    from app.services.irrigation_service import irrigation_service
    return irrigation_service.recommend_irrigation(
        crop=payload.crop,
        growth_stage=payload.growth_stage,
        soil_type=payload.soil_type,
        irrigation_method=payload.irrigation_method,
        soil_moisture_pct=payload.soil_moisture_pct,
        rainfall_last_7d_mm=payload.rainfall_last_7d_mm,
        forecast_rain_48h_mm=payload.forecast_rain_48h_mm,
        temp_max_c=payload.temp_max_c,
        language=payload.language,
    )


@router.get("/districts", response_model=List[str], summary="List monitored Maharashtra districts")
def list_monitored_districts():
    """Returns list of supported agrarian districts in Maharashtra."""
    return list(MAHARASHTRA_DISTRICTS.keys())


@router.get("/surveillance", summary="K-anonymized district agricultural surveillance & active alerts")
def get_public_surveillance_summary(
    country: Optional[str] = Query(None, description="Optional ISO country code (e.g. IN, KE, BR)"),
    state: Optional[str] = Query(None, description="Optional state/province"),
    district: Optional[str] = Query(None, description="Optional district"),
    taluka: Optional[str] = Query(None, description="Optional taluka"),
    crop: Optional[str] = Query(None, description="Optional crop filter"),
    growth_stage: Optional[str] = Query(None, description="Optional growth stage"),
    days: int = Query(30, ge=1, le=365),
    granularity: str = Query("district", pattern="^(district|taluka|village)$"),
    min_farmers: int = Query(3, ge=1, le=50),
    db: Session = Depends(get_db),
):
    """Returns k-anonymized surveillance summary and active expert-approved alerts without farmer PII."""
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
    alerts = surveillance_service.get_alerts_summary(
        db, district=district, crop=crop, active_only=True
    )
    return {
        **agg,
        "active_alerts": alerts["alerts"],
    }


@router.get("/outbreaks", summary="District-level disease outbreak intelligence (privacy-preserving)")
def get_district_outbreak_intelligence(
    crop: Optional[str] = Query(None, description="Optional crop filter"),
    db: Session = Depends(get_db),
):
    """Aggregates expert-confirmed vs suspected AI cases at district level without exposing farmer PII or exact coordinates."""
    rows = (
        db.query(Diagnosis, ExpertReview, CropCycle, Farm)
        .outerjoin(ExpertReview, ExpertReview.diagnosis_id == Diagnosis.id)
        .outerjoin(CropCycle, Diagnosis.crop_cycle_id == CropCycle.id)
        .outerjoin(Farm, CropCycle.farm_id == Farm.id)
        .all()
    )
    mem_districts = {
        m.user_id: m.district
        for m in db.query(FarmerMemory).filter(FarmerMemory.user_id.isnot(None), FarmerMemory.consent_granted.is_(True)).all()
        if m.district
    }

    buckets: Dict[tuple, Dict[str, Any]] = defaultdict(
        lambda: {"confirmed_cases": 0, "suspected_cases": 0, "diseases": defaultdict(int)}
    )
    crop_filter = crop.strip().lower() if crop else None

    for diag, rev, _cycle, farm in rows:
        c_name = (diag.crop_name or "unknown").strip().lower()
        if crop_filter and c_name != crop_filter:
            continue
        district = mem_districts.get(diag.user_id)
        if not district and farm and farm.latitude is not None and farm.longitude is not None:
            # Map coordinates to nearest monitored district center without exposing exact lat/lon
            best_d, best_dist = "Maharashtra (Regional)", 1e9
            for d_name, coords in MAHARASHTRA_DISTRICTS.items():
                dist = (coords["latitude"] - farm.latitude) ** 2 + (coords["longitude"] - farm.longitude) ** 2
                if dist < best_dist:
                    best_dist = dist
                    best_d = d_name
            district = best_d
        district = district or "Unspecified District"

        is_confirmed = bool(rev and rev.status in (ReviewStatus.CONFIRMED, ReviewStatus.CORRECTED))
        b = buckets[(district, c_name)]
        if is_confirmed:
            b["confirmed_cases"] += 1
            lbl = rev.corrected_disease_en if (rev.status == ReviewStatus.CORRECTED and rev.corrected_disease_en) else (diag.disease_name_en or "Confirmed")
            b["diseases"][lbl] += 1
        else:
            b["suspected_cases"] += 1

    alerts = []
    for (district, c_name), stats in sorted(buckets.items()):
        confirmed = stats["confirmed_cases"]
        suspected = stats["suspected_cases"]
        outbreak_alert = confirmed >= 3
        alerts.append(
            {
                "district": district,
                "crop": c_name,
                "confirmed_cases": confirmed,
                "suspected_unverified_cases": suspected,
                "outbreak_alert": outbreak_alert,
                "alert_basis": "expert_confirmed_threshold" if outbreak_alert else "insufficient_confirmed_evidence",
                "top_confirmed_diseases": dict(stats["diseases"]),
            }
        )

    return {
        "districts": alerts,
        "privacy_notice": "Aggregated at district level only; farmer identities and exact farm coordinates are omitted.",
        "uncertainty_notice": "Outbreak alerts require >= 3 expert-confirmed cases and are never triggered by weather or unverified AI predictions alone.",
    }
