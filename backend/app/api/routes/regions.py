"""
PikVaidya AI — India Multi-State Regions, Crop Catalog, Languages, Schemes & Market Reference API
=================================================================================================
Provides configurable state profiles, verified vs. planned crop/language registries,
official government scheme links, and transparent reference market benchmarks.
"""

from typing import Optional
from fastapi import APIRouter, Query

from app.services.regional_registry import (
    INDIA_STATES_CONFIG,
    CROP_EXPANSION_CATALOG,
    INDIAN_LANGUAGES_REGISTRY,
    CENTRAL_GOVERNMENT_SCHEMES,
    get_state_profile,
)
from app.services.economics_service import REFERENCE_MARKET_PRICES
from app.services.weather.locations import list_supported_districts

router = APIRouter()


@router.get("/states", summary="List configured Indian states and regional profiles")
def list_states():
    return {
        "country": "India",
        "total_states": len(INDIA_STATES_CONFIG),
        "states": list(INDIA_STATES_CONFIG.values()),
    }


@router.get("/districts", summary="List districts across India (optionally filtered by state)")
def list_districts(state: Optional[str] = Query(None, description="Optional state name filter")):
    items = list_supported_districts(state=state)
    return {
        "state": state or "All Configured States",
        "total_districts": len(items),
        "districts": items,
    }


@router.get("/crops", summary="List verified active crops vs. planned expansion crops")
def list_crop_expansion_status():
    verified = [c for c in CROP_EXPANSION_CATALOG if str(c["status"]).startswith("verified")]
    planned = [c for c in CROP_EXPANSION_CATALOG if str(c["status"]).startswith("planned")]
    return {
        "verified_count": len(verified),
        "planned_count": len(planned),
        "crops": CROP_EXPANSION_CATALOG,
    }


@router.get("/languages", summary="List active verified languages vs. planned Indian languages")
def list_language_status():
    return {
        "active_languages": [l for l in INDIAN_LANGUAGES_REGISTRY if l["status"] == "active_verified"],
        "planned_languages": [l for l in INDIAN_LANGUAGES_REGISTRY if l["status"] != "active_verified"],
        "languages": INDIAN_LANGUAGES_REGISTRY,
    }


@router.get("/schemes", summary="Official central & state agricultural schemes (reference links only)")
def list_government_schemes(state: Optional[str] = Query("Maharashtra")):
    profile = get_state_profile(state)
    return {
        "state": profile["name"],
        "state_agri_portal": profile["state_agri_portal"],
        "institutions": profile["institutions"],
        "central_schemes": CENTRAL_GOVERNMENT_SCHEMES,
        "disclaimer": (
            "Information is provided from static official portal references. "
            "PikVaidya AI does not process scheme applications or guarantee benefit/insurance approval."
        ),
    }


@router.get("/market-prices", summary="Reference market price benchmarks (not live mandi feed)")
def get_market_price_reference(
    state: Optional[str] = Query("Maharashtra"),
    crop: Optional[str] = Query(None),
):
    profile = get_state_profile(state)
    crop_key = crop.strip().lower() if crop else None
    items = []
    for k, val in REFERENCE_MARKET_PRICES.items():
        if crop_key and k != crop_key:
            continue
        items.append({"crop": k, **val})
    return {
        "state": profile["name"],
        "data_type": "reference_estimate_not_live_mandi",
        "live_mandi_api_connected": False,
        "items": items,
        "disclaimer": (
            "Reference benchmark prices only (live Agmarknet/e-NAM API is not connected). "
            "Actual mandi rates vary daily by grade, moisture, and local arrivals; prices and profits are not guaranteed."
        ),
    }
