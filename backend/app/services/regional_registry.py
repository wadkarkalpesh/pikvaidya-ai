"""
PikVaidya AI — India Multi-State Regional Configuration Registry
=================================================================
Configurable per-state profiles, verified vs. planned crop models,
Indian language support status, official government service portals,
and transparent reference market benchmarks.
"""

from typing import Any, Dict, List, Optional

INDIA_STATES_CONFIG: Dict[str, Dict[str, Any]] = {
    "Maharashtra": {
        "code": "MH",
        "name": "Maharashtra",
        "status": "pilot_active",
        "primary_languages": ["mr", "hi", "en"],
        "verified_vision_crops": ["sugarcane", "tomato", "onion", "soybean"],
        "institutions": ["MPKV Rahuri", "VNMKV Parbhani", "Dr. PDKV Akola", "ICAR-DOGR Pune"],
        "seasons": ["Kharif (Jun-Oct)", "Rabi (Oct-Mar)", "Summer (Mar-May)", "Adsali/Suru (Sugarcane)"],
        "state_agri_portal": "https://mahadbt.maharashtra.gov.in",
    },
    "Karnataka": {
        "code": "KA",
        "name": "Karnataka",
        "status": "weather_and_rag_ready_models_pending_regional_validation",
        "primary_languages": ["kn", "hi", "en"],
        "verified_vision_crops": [],
        "institutions": ["UAS Dharwad", "UAS Bengaluru", "UAS Raichur"],
        "seasons": ["Kharif", "Rabi", "Summer"],
        "state_agri_portal": "https://raitamitra.karnataka.gov.in",
    },
    "Madhya Pradesh": {
        "code": "MP",
        "name": "Madhya Pradesh",
        "status": "weather_and_rag_ready_models_pending_regional_validation",
        "primary_languages": ["hi", "en"],
        "verified_vision_crops": [],
        "institutions": ["JNKVV Jabalpur", "RVSKVV Gwalior", "ICAR-IISR Indore"],
        "seasons": ["Kharif", "Rabi"],
        "state_agri_portal": "https://mpkrishi.mp.gov.in",
    },
    "Punjab": {
        "code": "PB",
        "name": "Punjab",
        "status": "weather_and_rag_ready_models_pending_regional_validation",
        "primary_languages": ["pa", "hi", "en"],
        "verified_vision_crops": [],
        "institutions": ["PAU Ludhiana", "ICAR-ATARI Ludhiana"],
        "seasons": ["Kharif (Paddy/Cotton)", "Rabi (Wheat)"],
        "state_agri_portal": "https://agri.punjab.gov.in",
    },
    "Gujarat": {
        "code": "GJ",
        "name": "Gujarat",
        "status": "weather_and_rag_ready_models_pending_regional_validation",
        "primary_languages": ["gu", "hi", "en"],
        "verified_vision_crops": [],
        "institutions": ["AAU Anand", "JAU Junagadh", "NAU Navsari"],
        "seasons": ["Kharif", "Rabi", "Summer"],
        "state_agri_portal": "https://ikhedut.gujarat.gov.in",
    },
    "Uttar Pradesh": {
        "code": "UP",
        "name": "Uttar Pradesh",
        "status": "weather_and_rag_ready_models_pending_regional_validation",
        "primary_languages": ["hi", "en"],
        "verified_vision_crops": [],
        "institutions": ["ICAR-IISR Lucknow", "CSAUA&T Kanpur", "ANDUAT Ayodhya"],
        "seasons": ["Kharif", "Rabi", "Zaid"],
        "state_agri_portal": "https://upagriculture.com",
    },
}


CROP_EXPANSION_CATALOG: List[Dict[str, Any]] = [
    {"crop": "sugarcane", "status": "verified_active", "classes": 5, "auto_detect": True, "notes": "Validated checkpoint; field collection in Maharashtra pilot"},
    {"crop": "tomato", "status": "verified_active", "classes": 10, "auto_detect": True, "notes": "Validated checkpoint; field collection in Maharashtra pilot"},
    {"crop": "onion", "status": "verified_active", "classes": 4, "auto_detect": True, "notes": "Validated checkpoint; field collection in Maharashtra pilot"},
    {"crop": "soybean", "status": "verified_active_manual_select", "classes": 3, "auto_detect": False, "notes": "Brazilian pest dataset; Indian fungal foliar diseases pending Phase 2"},
    {"crop": "rice", "status": "planned_pending_dataset_and_validation", "classes": 0, "auto_detect": False, "notes": "Model training & regional field validation pending"},
    {"crop": "wheat", "status": "planned_pending_dataset_and_validation", "classes": 0, "auto_detect": False, "notes": "Model training & regional field validation pending"},
    {"crop": "cotton", "status": "planned_pending_dataset_and_validation", "classes": 0, "auto_detect": False, "notes": "Model training & regional field validation pending"},
    {"crop": "maize", "status": "planned_pending_dataset_and_validation", "classes": 0, "auto_detect": False, "notes": "Model training & regional field validation pending"},
    {"crop": "chickpea", "status": "planned_pending_dataset_and_validation", "classes": 0, "auto_detect": False, "notes": "Model training & regional field validation pending"},
    {"crop": "groundnut", "status": "planned_pending_dataset_and_validation", "classes": 0, "auto_detect": False, "notes": "Model training & regional field validation pending"},
    {"crop": "pulses", "status": "planned_pending_dataset_and_validation", "classes": 0, "auto_detect": False, "notes": "Model training & regional field validation pending"},
    {"crop": "millets", "status": "planned_pending_dataset_and_validation", "classes": 0, "auto_detect": False, "notes": "Model training & regional field validation pending"},
]


INDIAN_LANGUAGES_REGISTRY: List[Dict[str, Any]] = [
    {"code": "mr", "name": "Marathi", "native": "मराठी", "status": "active_verified", "voice_supported": True},
    {"code": "hi", "name": "Hindi", "native": "हिन्दी", "status": "active_verified", "voice_supported": True},
    {"code": "en", "name": "English", "native": "English", "status": "active_verified", "voice_supported": True},
    {"code": "gu", "name": "Gujarati", "native": "ગુજરાતી", "status": "planned_pending_native_speaker_validation", "voice_supported": False},
    {"code": "pa", "name": "Punjabi", "native": "ਪੰਜਾਬੀ", "status": "planned_pending_native_speaker_validation", "voice_supported": False},
    {"code": "bn", "name": "Bengali", "native": "বাংলা", "status": "planned_pending_native_speaker_validation", "voice_supported": False},
    {"code": "te", "name": "Telugu", "native": "తెలుగు", "status": "planned_pending_native_speaker_validation", "voice_supported": False},
    {"code": "ta", "name": "Tamil", "native": "தமிழ்", "status": "planned_pending_native_speaker_validation", "voice_supported": False},
    {"code": "kn", "name": "Kannada", "native": "ಕನ್ನಡ", "status": "planned_pending_native_speaker_validation", "voice_supported": False},
    {"code": "ml", "name": "Malayalam", "native": "മലയാളം", "status": "planned_pending_native_speaker_validation", "voice_supported": False},
    {"code": "or", "name": "Odia", "native": "ଓଡ଼ିଆ", "status": "planned_pending_native_speaker_validation", "voice_supported": False},
    {"code": "as", "name": "Assamese", "native": "অসমীয়া", "status": "planned_pending_native_speaker_validation", "voice_supported": False},
]


CENTRAL_GOVERNMENT_SCHEMES: List[Dict[str, Any]] = [
    {
        "scheme_id": "pm_kisan",
        "name": "PM-KISAN Samman Nidhi",
        "category": "income_support",
        "official_url": "https://pmkisan.gov.in",
        "eligibility_summary": "Eligible landholding farmer families subject to Aadhaar-seeded land records and eKYC verification.",
        "data_freshness": "static_reference_verify_on_official_portal",
    },
    {
        "scheme_id": "pmfby",
        "name": "Pradhan Mantri Fasal Bima Yojana (PMFBY)",
        "category": "crop_insurance",
        "official_url": "https://pmfby.gov.in",
        "eligibility_summary": "Farmers cultivating notified crops in notified areas during Kharif/Rabi cut-off windows.",
        "data_freshness": "static_reference_verify_on_official_portal",
    },
    {
        "scheme_id": "soil_health_card",
        "name": "Soil Health Card Scheme",
        "category": "soil_testing",
        "official_url": "https://soilhealth.dac.gov.in",
        "eligibility_summary": "Provides soil nutrient diagnostics and fertilizer recommendations through state soil testing laboratories.",
        "data_freshness": "static_reference_verify_on_official_portal",
    },
    {
        "scheme_id": "enam",
        "name": "National Agriculture Market (e-NAM)",
        "category": "market_access",
        "official_url": "https://enam.gov.in",
        "eligibility_summary": "Pan-India electronic trading portal networking APMC mandis.",
        "data_freshness": "static_reference_verify_on_official_portal",
    },
]


def get_state_profile(state_name: Optional[str]) -> Dict[str, Any]:
    if not state_name:
        return INDIA_STATES_CONFIG["Maharashtra"]
    norm = state_name.strip().lower()
    for k, v in INDIA_STATES_CONFIG.items():
        if k.lower() == norm or v["code"].lower() == norm:
            return v
    return INDIA_STATES_CONFIG["Maharashtra"]
