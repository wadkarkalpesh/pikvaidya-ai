"""
PikVaidya AI — International Expansion & Global Agricultural Intelligence API (/api/v1/global)
=============================================================================================
Manages configurable country profiles, international crop/language readiness,
country-specific pesticide regulatory guardrails, and reference currency conversion.
"""

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.dependencies import require_admin_portal
from app.models.audit_log import AuditLog
from app.models.country_config import CountryConfig
from app.models.user import User
from app.services.global_registry import (
    COUNTRY_PROFILES_DEFAULT,
    GLOBAL_CROP_EXPANSION,
    GLOBAL_LANGUAGES_CATALOG,
    REFERENCE_FX_PER_INR,
    check_chemical_authorization,
)

router = APIRouter()


class CountryConfigUpsert(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    status: str = "configurable_pending_regional_validation"
    currency: str = Field("USD", min_length=3, max_length=12)
    area_unit: str = "hectares"
    temperature_unit: str = "C"
    pesticide_regulator: Optional[str] = None
    privacy_framework: Optional[str] = None
    config_json: Optional[Dict[str, Any]] = None


class RegulatoryCheckRequest(BaseModel):
    country_code: str = Field(..., min_length=2, max_length=8)
    crop: str = Field(..., min_length=2, max_length=64)
    disease: Optional[str] = None


@router.get("/countries", summary="List configured country profiles (DB overrides merged with defaults)")
def list_countries(db: Session = Depends(get_db)):
    merged = {k: dict(v) for k, v in COUNTRY_PROFILES_DEFAULT.items()}
    for row in db.query(CountryConfig).all():
        merged[row.country_code.upper()] = {
            "country_code": row.country_code.upper(),
            "name": row.name,
            "status": row.status,
            "currency": row.currency,
            "area_unit": row.area_unit,
            "temperature_unit": row.temperature_unit,
            "pesticide_regulator": row.pesticide_regulator,
            "privacy_framework": row.privacy_framework,
            **(row.config_json or {}),
        }
    return {"total": len(merged), "countries": list(merged.values())}


@router.get("/countries/{country_code}", summary="Get one country configuration profile")
def get_country(country_code: str, db: Session = Depends(get_db)):
    cc = country_code.strip().upper()
    row = db.query(CountryConfig).filter(CountryConfig.country_code == cc).first()
    if row:
        return {
            "country_code": row.country_code,
            "name": row.name,
            "status": row.status,
            "currency": row.currency,
            "area_unit": row.area_unit,
            "temperature_unit": row.temperature_unit,
            "pesticide_regulator": row.pesticide_regulator,
            "privacy_framework": row.privacy_framework,
            **(row.config_json or {}),
        }
    if cc in COUNTRY_PROFILES_DEFAULT:
        return COUNTRY_PROFILES_DEFAULT[cc]
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Country '{cc}' not configured.")


@router.put("/countries/{country_code}", summary="Admin: create or update country configuration")
def upsert_country_config(
    country_code: str,
    payload: CountryConfigUpsert,
    db: Session = Depends(get_db),
    admin_user: User = Depends(require_admin_portal),
):
    cc = country_code.strip().upper()
    row = db.query(CountryConfig).filter(CountryConfig.country_code == cc).first()
    if not row:
        row = CountryConfig(country_code=cc, name=payload.name)
        db.add(row)
    row.name = payload.name
    row.status = payload.status
    row.currency = payload.currency.upper()
    row.area_unit = payload.area_unit
    row.temperature_unit = payload.temperature_unit
    row.pesticide_regulator = payload.pesticide_regulator
    row.privacy_framework = payload.privacy_framework
    row.config_json = payload.config_json
    db.add(AuditLog(
        user_id=admin_user.id,
        action="COUNTRY_CONFIG_UPDATED",
        target_type="COUNTRY_CONFIG",
        target_id=cc,
        details=f"Updated country profile {cc} ({payload.name}, currency={payload.currency}).",
    ))
    db.commit()
    db.refresh(row)
    return {"country_code": row.country_code, "name": row.name, "status": row.status, "currency": row.currency}


@router.get("/crops", summary="Global crop model expansion status (with cross-country validation flag)")
def list_global_crops():
    return {
        "total": len(GLOBAL_CROP_EXPANSION),
        "crops": GLOBAL_CROP_EXPANSION,
        "note": "Models validated in one country are NOT assumed to generalize to another without independent regional field validation.",
    }


@router.get("/languages", summary="International language support status")
def list_global_languages():
    return {
        "active_languages": [l for l in GLOBAL_LANGUAGES_CATALOG if l["status"] == "active_verified"],
        "planned_languages": [l for l in GLOBAL_LANGUAGES_CATALOG if l["status"] != "active_verified"],
        "languages": GLOBAL_LANGUAGES_CATALOG,
    }


@router.post("/regulatory-check", summary="Verify country-specific chemical registration authorization")
def regulatory_check(payload: RegulatoryCheckRequest):
    return check_chemical_authorization(payload.country_code, payload.crop, payload.disease)


@router.get("/market-convert", summary="Reference currency conversion (static estimate, not live FX)")
def convert_reference_currency(
    amount_inr: float = Query(..., ge=0.0),
    target_currency: str = Query("USD"),
):
    tc = target_currency.strip().upper()
    if tc not in REFERENCE_FX_PER_INR:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unsupported currency '{tc}'.")
    converted = round(amount_inr * REFERENCE_FX_PER_INR[tc], 2)
    return {
        "amount_inr": amount_inr,
        "target_currency": tc,
        "converted_amount": converted,
        "rate_used": REFERENCE_FX_PER_INR[tc],
        "data_type": "static_reference_fx_estimate",
        "disclaimer": "Approximate reference conversion only; live FX and market prices are not guaranteed.",
    }
