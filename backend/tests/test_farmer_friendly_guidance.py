"""
PikVaidya AI — Automated Tests: Farmer-Friendly 7-Section Guidance & Safety
============================================================================
Verifies that disease responses follow the 7-section plain-language format in
English, Marathi, and Hindi, separate Chemical vs Organic options, withhold
unverified/uncertain chemicals, never guarantee cures, and omit Latin jargon.
"""

from app.services.rag.farmer_formatter import format_farmer_disease_guidance
from app.services.rag.grounding import AgriculturalGroundingEngine
from app.services.rag.indexer import rag_indexer


def test_seven_section_format_en_mr_hi():
    diag = {"confidence": 0.91, "is_uncertain": False, "is_healthy": False}
    advisory_ak = {
        "is_chemical_permitted": True,
        "chemical_prescriptions": [
            {
                "chemical_name": "Mancozeb 75% WP",
                "approved_dosage": "2.5 g/L water",
                "pre_harvest_interval_phi": "7 days",
            }
        ],
    }

    en = format_farmer_disease_guidance("en", "Early Blight", diag_result=diag, advisory_ak=advisory_ak)
    for h in (
        "1. What is the problem?",
        "2. Main reason",
        "3. What should you do now?",
        "4. Which treatment can help?",
        "A. Chemical treatment",
        "B. Organic and natural methods",
        "5. How to apply the treatment",
        "6. How to prevent it",
        "7. When to check again",
        "Information source:",
    ):
        assert h in en
    assert "Mancozeb 75% WP" in en
    assert "not a 100% guarantee" in en
    assert "100% cure" in en

    mr = format_farmer_disease_guidance("mr", "लवकर येणारा करपा", diag_result=diag, advisory_ak=advisory_ak)
    assert "१. काय समस्या आहे?" in mr
    assert "७. पुन्हा पीक कधी तपासावे?" in mr
    assert "माहितीचा स्रोत:" in mr

    hi = format_farmer_disease_guidance("hi", "अगेती झुलसा", diag_result=diag, advisory_ak=advisory_ak)
    assert "1. समस्या क्या है?" in hi
    assert "7. फसल की दोबारा जांच कब करें?" in hi
    assert "जानकारी का स्रोत:" in hi


def test_uncertain_diagnosis_withholds_chemicals_and_asks_clear_photo():
    diag = {"confidence": 0.42, "is_uncertain": True, "is_healthy": False}
    advisory_ak = {
        "is_chemical_permitted": False,
        "chemical_prescriptions": [],
        "chemical_suppression_reason": {
            "en": "Prediction confidence is too low; chemical spray is withheld."
        },
    }
    text = format_farmer_disease_guidance("en", "Uncertain", diag_result=diag, advisory_ak=advisory_ak)
    assert "clearer close-up photo in daylight" in text
    assert "chemical spray is withheld" in text


def test_healthy_leaf_avoids_chemical_spray():
    diag = {"confidence": 0.94, "is_uncertain": False, "is_healthy": True}
    text = format_farmer_disease_guidance("en", "Healthy", diag_result=diag)
    assert "Not needed right now because the leaf appears healthy" in text


def test_grounding_omits_latin_scientific_jargon_and_includes_source():
    results = rag_indexer.search("sugarcane red rot symptoms", top_k=2, crop_filter="sugarcane")
    assert results
    resp = AgriculturalGroundingEngine.synthesize_response(
        query="sugarcane red rot symptoms",
        retrieval_results=results,
        language="en",
    )
    assert "(Colletotrichum falcatum)" not in resp.answer
    assert "Information source:" in resp.answer
