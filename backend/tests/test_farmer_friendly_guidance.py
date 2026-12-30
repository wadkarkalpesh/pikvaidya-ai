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
        "1. What Problem Is Visible?",
        "2. What May Be Causing It?",
        "3. How Serious Does It Appear?",
        "4. What Should You Do Now?",
        "5. What Treatment Options Are Supported by Evidence?",
        "6. What Precautions Are Necessary?",
        "7. What Should You Check Next?",
        "Information source:",
    ):
        assert h in en
    assert "Mancozeb 75% WP" in en
    assert "2.5 g/L water" in en
    assert "24 hours" in en
    assert "7 days" in en
    assert "Early_blight" not in en
    assert "Early Blight" in en
    assert "Tomato" in en

    mr = format_farmer_disease_guidance(
        "mr", "Early_blight", diag_result=diag, advisory_ak=advisory_ak, crop_name="tomato"
    )
    for h in (
        "१. कोणती समस्या दिसत आहे?",
        "२. यामागे काय कारणे असू शकतात?",
        "३. समस्या किती गंभीर दिसते?",
        "४. आता काय करावे?",
        "५. पुराव्यावर आधारित उपचार कोणते आहेत?",
        "६. कोणती काळजी घेणे आवश्यक आहे?",
        "७. पुढे काय तपासावे?",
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
        "1. क्या समस्या दिख रही है?",
        "2. इसके क्या कारण हो सकते हैं?",
        "3. यह समस्या कितनी गंभीर दिखती है?",
        "4. अभी आपको क्या करना चाहिए?",
        "5. सबूत के आधार पर कौन से उपचार उपलब्ध हैं?",
        "6. कौन सी सावधानियां जरूरी हैं?",
        "7. आगे क्या जांच करनी चाहिए?",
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
    assert "possible finding, not a confirmed diagnosis" in text
    assert "clear, close-up photo in daylight" in text
    assert UNVERIFIED_CHEMICAL_NOTICE["en"] in text
    assert "42%" not in text


def test_healthy_leaf_omits_unnecessary_sections():
    diag = {"crop": "onion", "confidence": 0.94, "is_uncertain": False, "is_healthy": True}
    text = format_farmer_disease_guidance("en", "Onion___healthy", diag_result=diag, crop_name="onion")
    assert "1. What Problem Is Visible?" in text
    assert "3. How Serious Does It Appear?" in text
    assert "2. What May Be Causing It?" not in text
    assert "5. What Treatment Options Are Supported by Evidence?" not in text
    assert "6. What Precautions Are Necessary?" not in text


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
