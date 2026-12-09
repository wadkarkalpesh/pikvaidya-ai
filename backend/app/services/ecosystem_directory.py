"""
PikVaidya AI — Configurable Agricultural Ecosystem Directory
==========================================================
Reference directory of ICAR institutes, SAUs, KVKs, soil/pathology labs,
and verified service categories. Explicitly marks partnership_status so no
unverified institutional partnerships are claimed.
"""

from typing import Any, Dict, List, Optional

INSTITUTIONAL_DIRECTORY: List[Dict[str, Any]] = [
    {
        "id": "mpkv_rahuri",
        "name": "Mahatma Phule Krishi Vidyapeeth (MPKV)",
        "type": "state_agricultural_university",
        "state": "Maharashtra",
        "district": "Ahmednagar",
        "expertise": ["sugarcane", "tomato", "onion", "soil_science", "plant_pathology"],
        "contact": "https://mpkv.ac.in",
        "partnership_status": "public_reference_directory_no_formal_mou",
        "last_updated": "2026-12-01",
    },
    {
        "id": "icar_dogr_pune",
        "name": "ICAR - Directorate of Onion and Garlic Research (DOGR)",
        "type": "icar_institute",
        "state": "Maharashtra",
        "district": "Pune",
        "expertise": ["onion", "garlic", "post_harvest_curing"],
        "contact": "https://dogr.icar.gov.in",
        "partnership_status": "public_reference_directory_no_formal_mou",
        "last_updated": "2026-12-01",
    },
    {
        "id": "vnmkv_parbhani",
        "name": "Vasantrao Naik Marathwada Krishi Vidyapeeth (VNMKV)",
        "type": "state_agricultural_university",
        "state": "Maharashtra",
        "district": "Parbhani",
        "expertise": ["soybean", "cotton", "pulses", "plant_pathology"],
        "contact": "https://vnmkv.ac.in",
        "partnership_status": "public_reference_directory_no_formal_mou",
        "last_updated": "2026-12-01",
    },
    {
        "id": "kvk_baramati",
        "name": "Krishi Vigyan Kendra (KVK) Baramati",
        "type": "kvk_extension",
        "state": "Maharashtra",
        "district": "Pune",
        "expertise": ["sugarcane", "tomato", "soil_testing", "horticulture"],
        "contact": "https://kvkbaramati.com",
        "partnership_status": "public_reference_directory_no_formal_mou",
        "last_updated": "2026-12-01",
    },
    {
        "id": "uas_dharwad",
        "name": "University of Agricultural Sciences (UAS) Dharwad",
        "type": "state_agricultural_university",
        "state": "Karnataka",
        "district": "Dharwad",
        "expertise": ["soybean", "cotton", "onion", "plant_pathology"],
        "contact": "https://uasd.edu",
        "partnership_status": "public_reference_directory_no_formal_mou",
        "last_updated": "2026-12-01",
    },
    {
        "id": "icar_iisr_indore",
        "name": "ICAR - Indian Institute of Soybean Research (IISR)",
        "type": "icar_institute",
        "state": "Madhya Pradesh",
        "district": "Indore",
        "expertise": ["soybean", "entomology", "plant_pathology"],
        "contact": "https://iisrindore.icar.gov.in",
        "partnership_status": "public_reference_directory_no_formal_mou",
        "last_updated": "2026-12-01",
    },
    {
        "id": "pau_ludhiana",
        "name": "Punjab Agricultural University (PAU)",
        "type": "state_agricultural_university",
        "state": "Punjab",
        "district": "Ludhiana",
        "expertise": ["wheat", "rice", "soil_science", "extension"],
        "contact": "https://pau.edu",
        "partnership_status": "public_reference_directory_no_formal_mou",
        "last_updated": "2026-12-01",
    },
]

LABORATORY_DIRECTORY: List[Dict[str, Any]] = [
    {
        "id": "lab_pune_shc",
        "name": "District Soil Testing Laboratory, Pune",
        "lab_type": "soil_and_water",
        "state": "Maharashtra",
        "district": "Pune",
        "supports_api": False,
        "manual_upload_supported": True,
        "verification_status": "government_public_facility_reference",
        "last_updated": "2026-12-01",
    },
    {
        "id": "lab_kolhapur_pathology",
        "name": "Regional Plant Pathology & Soil Clinic, Kolhapur",
        "lab_type": "plant_pathology_and_soil",
        "state": "Maharashtra",
        "district": "Kolhapur",
        "supports_api": False,
        "manual_upload_supported": True,
        "verification_status": "public_facility_reference",
        "last_updated": "2026-12-01",
    },
    {
        "id": "lab_indore_soy_path",
        "name": "Soybean Pathology Referral Lab Reference, Indore",
        "lab_type": "plant_pathology",
        "state": "Madhya Pradesh",
        "district": "Indore",
        "supports_api": False,
        "manual_upload_supported": True,
        "verification_status": "public_facility_reference",
        "last_updated": "2026-12-01",
    },
]

AGRI_SERVICE_DIRECTORY: List[Dict[str, Any]] = [
    {
        "id": "srv_shc_portal",
        "name": "Soil Health Card & Accredited Soil Testing Locator",
        "category": "soil_testing_facility",
        "state": "All India",
        "verification_status": "official_government_portal",
        "url": "https://soilhealth.dac.gov.in",
        "last_updated": "2026-12-01",
    },
    {
        "id": "srv_enam_mandi",
        "name": "e-NAM National Agriculture Market Directory",
        "category": "market_and_mandi",
        "state": "All India",
        "verification_status": "official_government_portal",
        "url": "https://enam.gov.in",
        "last_updated": "2026-12-01",
    },
    {
        "id": "srv_csc_pmfby",
        "name": "PMFBY Crop Insurance & CSC Farmer Support",
        "category": "crop_insurance_and_advisory",
        "state": "All India",
        "verification_status": "official_government_portal",
        "url": "https://pmfby.gov.in",
        "last_updated": "2026-12-01",
    },
]


def query_institutions(state: Optional[str] = None, crop: Optional[str] = None) -> List[Dict[str, Any]]:
    res = []
    for inst in INSTITUTIONAL_DIRECTORY:
        if state and inst["state"].lower() != state.strip().lower():
            continue
        if crop and crop.strip().lower() not in [e.lower() for e in inst["expertise"]]:
            continue
        res.append(inst)
    return res


def query_laboratories(state: Optional[str] = None, district: Optional[str] = None) -> List[Dict[str, Any]]:
    res = []
    for lab in LABORATORY_DIRECTORY:
        if state and lab["state"].lower() != state.strip().lower():
            continue
        if district and lab["district"].lower() != district.strip().lower():
            continue
        res.append(lab)
    return res
