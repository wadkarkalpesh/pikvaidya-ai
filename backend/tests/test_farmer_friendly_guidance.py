"""
PikVaidya AI — Automated Tests: Farmer-Friendly 8-Section Guidance & Safety
============================================================================
Verifies that disease responses follow the 8-section plain-language format in
English, Marathi, and Hindi, show verified product details (name, purpose,
approved crop & disease, dosage, method, PPE, REI, PHI), withhold unverified
chemicals with the exact required notice, distinguish Urea/fertilizers from
pesticides, localize disease names, and omit raw technical/Latin jargon.
"""

from app.services.rag.farmer_formatter import (
    UNVERIFIED_CHEMICAL_NOTICE,
    format_farmer_disease_guidance,
    format_urea_fertilizer_guidance,
    localize_disease_name,
)
from app.services.rag.grounding import AgriculturalGroundingEngine
from app.services.rag.indexer import rag_indexer


def test_eight_section_format_en_mr_hi():
    diag = {"crop": "tomato", "confidence": 0.91, "is_uncertain": False, "is_healthy": False}
    advisory_ak = {
        "is_chemical_permitted": True,
        "chemical_prescriptions": [
            {
                "chemical_name": "Mancozeb 75% WP",
                "target_disease_or_pest": "Early Blight fungal spots",
                "approved_dosage": "2.5 g/L water",
                "application_method": "Foliar spray on both sides of leaves",
                "re_entry_interval_rei": "24 hours",
                "pre_harvest_interval_phi": "7 days",
                "ppe": {"en": "Gloves, mask, goggles"},
            }
        ],
    }

    en = format_farmer_disease_guidance(
        "en", "Early_blight", diag_result=diag, advisory_ak=advisory_ak, crop_name="tomato"
    )
    for h in (
        "1. Your Crop:",
        "2. Problem Found:",
        "3. What Is Happening:",
        "4. Why It May Be Happening:",
        "5. How to Solve It:",
        "6. Products You Can Use:",
        "7. Safety:",
        "8. Next Step:",
        "Information source:",
    ):
        assert h in en
    assert "Mancozeb 75% WP" in en
    assert "2.5 g/L water" in en
    assert "24 hours" in en
    assert "7 days" in en
    assert "Early_blight" not in en
    assert "Early Blight" in en
    assert "not a confirmed lab diagnosis" in en

    mr = format_farmer_disease_guidance(
        "mr", "Early_blight", diag_result=diag, advisory_ak=advisory_ak, crop_name="tomato"
    )
    for h in (
        "१. तुमचे पीक:",
        "२. आढळलेली समस्या:",
        "३. पिकावर काय परिणाम होत आहे:",
        "४. हे का होत असावे:",
        "५. उपाय कसा करावा:",
        "६. वापरता येणारी औषधे / खते:",
        "७. सुरक्षितता आणि काळजी:",
        "८. पुढचे पाऊल:",
        "माहितीचा स्रोत:",
    ):
        assert h in mr
    assert "Mancozeb 75% WP" in mr
    assert "2.5 g/L water" in mr
    assert "लवकर येणारा करपा" in mr

    hi = format_farmer_disease_guidance(
        "hi", "Early_blight", diag_result=diag, advisory_ak=advisory_ak, crop_name="tomato"
    )
    for h in (
        "1. आपकी फसल:",
        "2. मिली समस्या:",
        "3. फसल पर क्या असर हो रहा है:",
        "4. यह क्यों हो रहा होगा:",
        "5. समाधान कैसे करें:",
        "6. उपयोग किए जाने वाले उत्पाद:",
        "7. सुरक्षा और सावधानियाँ:",
        "8. अगला कदम:",
        "जानकारी का स्रोत:",
    ):
        assert h in hi
    assert "Mancozeb 75% WP" in hi
    assert "2.5 g/L water" in hi
    assert "अगेती झुलसा" in hi


def test_uncertain_diagnosis_withholds_chemicals_and_asks_clear_photo():
    diag = {"crop": "sugarcane", "confidence": 0.42, "is_uncertain": True, "is_healthy": False}
    advisory_ak = {
        "is_chemical_permitted": False,
        "chemical_prescriptions": [],
    }
    text = format_farmer_disease_guidance(
        "en", "RedRot", diag_result=diag, advisory_ak=advisory_ak, crop_name="sugarcane"
    )
    assert "possible diagnosis, not a confirmed diagnosis" in text
    assert "clear, close-up photo in daylight" in text
    assert UNVERIFIED_CHEMICAL_NOTICE["en"] in text
    assert "42%" not in text


def test_healthy_leaf_omits_unnecessary_sections():
    diag = {"crop": "onion", "confidence": 0.94, "is_uncertain": False, "is_healthy": True}
    text = format_farmer_disease_guidance("en", "Onion___healthy", diag_result=diag, crop_name="onion")
    assert "1. Your Crop:" in text
    assert "2. Problem Found:" in text
    assert "4. Why It May Be Happening:" not in text
    assert "6. Products You Can Use:" not in text
    assert "7. Safety:" not in text


def test_urea_fertilizer_vs_pesticide_rule():
    en_no_def = format_urea_fertilizer_guidance("en", crop_name="sugarcane", has_nutrient_deficiency=False)
    assert "fertilizer" in en_no_def.lower()
    assert "not a treatment for crop diseases" in en_no_def.lower()

    mr_no_def = format_urea_fertilizer_guidance("mr", crop_name="sugarcane", has_nutrient_deficiency=False)
    assert "खत" in mr_no_def
    assert "औषध नाही" in mr_no_def

    hi_def = format_urea_fertilizer_guidance("hi", crop_name="onion", has_nutrient_deficiency=True)
    assert "खाद" in hi_def
    assert "बीमारी की दवा नहीं" in hi_def


def test_disease_name_localization_avoids_raw_keys():
    assert localize_disease_name("Onion___purple_blotch", "mr") == "जांभळा करपा"
    assert localize_disease_name("Onion___purple_blotch", "hi") == "बैंगनी धब्बा रोग (पर्पल ब्लॉच)"
    assert localize_disease_name("RedRot", "en") == "Red Rot"


def test_grounding_omits_latin_scientific_jargon_and_raw_percentages():
    results = rag_indexer.search("sugarcane red rot symptoms", top_k=2, crop_filter="sugarcane")
    assert results
    resp = AgriculturalGroundingEngine.synthesize_response(
        query="sugarcane red rot symptoms",
        retrieval_results=results,
        language="en",
        diagnostic_context={"predicted_disease": "RedRot", "confidence": 0.55},
    )
    assert "(Colletotrichum falcatum)" not in resp.answer
    assert "55%" not in resp.answer
    assert "possible diagnosis, not a confirmed diagnosis" in resp.answer
    assert "Information source:" in resp.answer
