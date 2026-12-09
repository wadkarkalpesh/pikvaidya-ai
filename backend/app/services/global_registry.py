"""
PikVaidya AI — Global Country Configuration, Regulatory Guardrails & Currency/Unit Registry
=========================================================================================
Provides configurable country profiles, international crop/language expansion status,
and strict country-specific pesticide registration guardrails.
"""

from typing import Any, Dict, List, Optional

COUNTRY_PROFILES_DEFAULT: Dict[str, Dict[str, Any]] = {
    "IN": {
        "country_code": "IN",
        "name": "India",
        "status": "active_pilot_india",
        "currency": "INR",
        "area_unit": "acres",
        "temperature_unit": "C",
        "languages": ["mr", "hi", "en"],
        "seasons": ["Kharif (Jun-Oct)", "Rabi (Oct-Mar)", "Zaid (Mar-Jun)"],
        "verified_crops": ["sugarcane", "tomato", "onion", "soybean"],
        "weather_provider": "open_meteo_and_optional_imd",
        "pesticide_regulator": "CIBRC (Central Insecticides Board & Registration Committee)",
        "privacy_framework": "DPDP Act 2023",
        "institutions": ["ICAR", "MPKV Rahuri", "VNMKV Parbhani", "Dr. PDKV Akola"],
    },
    "KE": {
        "country_code": "KE",
        "name": "Kenya",
        "status": "configurable_pending_regional_validation",
        "currency": "KES",
        "area_unit": "acres",
        "temperature_unit": "C",
        "languages": ["en", "sw (planned)"],
        "seasons": ["Long Rains (Mar-May)", "Short Rains (Oct-Dec)"],
        "verified_crops": [],
        "weather_provider": "open_meteo",
        "pesticide_regulator": "PCPB (Pest Control Products Board, Kenya)",
        "privacy_framework": "Kenya Data Protection Act 2019",
        "institutions": ["KALRO (reference only)"],
    },
    "BR": {
        "country_code": "BR",
        "name": "Brazil",
        "status": "configurable_pending_regional_validation",
        "currency": "BRL",
        "area_unit": "hectares",
        "temperature_unit": "C",
        "languages": ["pt (planned)", "en"],
        "seasons": ["Safra (Oct-Mar)", "Safrinha (Feb-Jul)"],
        "verified_crops": [],
        "weather_provider": "open_meteo",
        "pesticide_regulator": "MAPA / ANVISA",
        "privacy_framework": "LGPD (Lei Geral de Proteção de Dados)",
        "institutions": ["EMBRAPA (reference only)"],
    },
    "ID": {
        "country_code": "ID",
        "name": "Indonesia",
        "status": "configurable_pending_regional_validation",
        "currency": "IDR",
        "area_unit": "hectares",
        "temperature_unit": "C",
        "languages": ["id (planned)", "en"],
        "seasons": ["Wet Season (Oct-Mar)", "Dry Season (Apr-Sep)"],
        "verified_crops": [],
        "weather_provider": "open_meteo",
        "pesticide_regulator": "Ministry of Agriculture (Kementan)",
        "privacy_framework": "UU PDP Law No. 27/2022",
        "institutions": ["BRIN / IAARD (reference only)"],
    },
    "US": {
        "country_code": "US",
        "name": "United States",
        "status": "configurable_pending_regional_validation",
        "currency": "USD",
        "area_unit": "acres",
        "temperature_unit": "F",
        "languages": ["en", "es (planned)"],
        "seasons": ["Spring", "Summer", "Fall"],
        "verified_crops": [],
        "weather_provider": "open_meteo",
        "pesticide_regulator": "US EPA",
        "privacy_framework": "State Privacy Frameworks",
        "institutions": ["USDA Extension (reference only)"],
    },
}

GLOBAL_CROP_EXPANSION: List[Dict[str, Any]] = [
    {"crop": "sugarcane", "verified_countries": ["IN"], "status": "verified_in_IN_pending_elsewhere", "cross_country_transfer_validated": False},
    {"crop": "tomato", "verified_countries": ["IN"], "status": "verified_in_IN_pending_elsewhere", "cross_country_transfer_validated": False},
    {"crop": "onion", "verified_countries": ["IN"], "status": "verified_in_IN_pending_elsewhere", "cross_country_transfer_validated": False},
    {"crop": "soybean", "verified_countries": ["IN"], "status": "verified_in_IN_manual_select", "cross_country_transfer_validated": False},
    {"crop": "rice", "verified_countries": [], "status": "planned_pending_regional_dataset_and_validation", "cross_country_transfer_validated": False},
    {"crop": "wheat", "verified_countries": [], "status": "planned_pending_regional_dataset_and_validation", "cross_country_transfer_validated": False},
    {"crop": "maize", "verified_countries": [], "status": "planned_pending_regional_dataset_and_validation", "cross_country_transfer_validated": False},
    {"crop": "cotton", "verified_countries": [], "status": "planned_pending_regional_dataset_and_validation", "cross_country_transfer_validated": False},
    {"crop": "potato", "verified_countries": [], "status": "planned_pending_regional_dataset_and_validation", "cross_country_transfer_validated": False},
    {"crop": "coffee", "verified_countries": [], "status": "planned_pending_regional_dataset_and_validation", "cross_country_transfer_validated": False},
    {"crop": "tea", "verified_countries": [], "status": "planned_pending_regional_dataset_and_validation", "cross_country_transfer_validated": False},
    {"crop": "cocoa", "verified_countries": [], "status": "planned_pending_regional_dataset_and_validation", "cross_country_transfer_validated": False},
]

GLOBAL_LANGUAGES_CATALOG: List[Dict[str, Any]] = [
    {"code": "en", "name": "English", "status": "active_verified"},
    {"code": "mr", "name": "Marathi", "status": "active_verified"},
    {"code": "hi", "name": "Hindi", "status": "active_verified"},
    {"code": "es", "name": "Spanish", "status": "planned_pending_fluent_speaker_evaluation"},
    {"code": "fr", "name": "French", "status": "planned_pending_fluent_speaker_evaluation"},
    {"code": "pt", "name": "Portuguese", "status": "planned_pending_fluent_speaker_evaluation"},
    {"code": "ar", "name": "Arabic", "status": "planned_pending_fluent_speaker_evaluation"},
    {"code": "sw", "name": "Swahili", "status": "planned_pending_fluent_speaker_evaluation"},
    {"code": "id", "name": "Indonesian", "status": "planned_pending_fluent_speaker_evaluation"},
    {"code": "vi", "name": "Vietnamese", "status": "planned_pending_fluent_speaker_evaluation"},
    {"code": "th", "name": "Thai", "status": "planned_pending_fluent_speaker_evaluation"},
]

# Static reference FX rates relative to INR (for rough estimation only; live FX feed not connected)
REFERENCE_FX_PER_INR: Dict[str, float] = {
    "INR": 1.0,
    "USD": 0.012,
    "KES": 1.55,
    "BRL": 0.068,
    "IDR": 188.0,
}


def check_chemical_authorization(country_code: str, crop: str, disease: Optional[str] = None) -> Dict[str, Any]:
    """Enforces country-specific pesticide registration guardrails."""
    cc = (country_code or "IN").strip().upper()
    profile = COUNTRY_PROFILES_DEFAULT.get(cc)
    if not profile:
        return {
            "country_code": cc,
            "authorized_chemical_advice_available": False,
            "reason": f"Country '{cc}' is not configured; cannot verify local pesticide registration.",
            "guidance": "Consult your national agricultural extension authority before applying any chemical.",
        }

    crop_clean = (crop or "").strip().lower()
    if cc == "IN" and crop_clean in profile["verified_crops"]:
        return {
            "country_code": "IN",
            "crop": crop_clean,
            "disease": disease,
            "authorized_chemical_advice_available": True,
            "regulator": profile["pesticide_regulator"],
            "required_label_checks": ["CIBRC registration", "approved dosage", "PHI (Pre-Harvest Interval)", "REI (Re-Entry Interval)"],
            "guidance": "Use only CIBRC-registered formulations listed in PikVaidya's verified disease knowledgebase and follow label PHI/REI.",
        }

    return {
        "country_code": cc,
        "crop": crop_clean,
        "disease": disease,
        "authorized_chemical_advice_available": False,
        "regulator": profile["pesticide_regulator"],
        "reason": f"No verified local pesticide registration table is loaded for {profile['name']} ({cc}) / {crop_clean}.",
        "guidance": f"Chemical recommendations are withheld. Consult a licensed agronomist or {profile['pesticide_regulator']} label.",
    }
