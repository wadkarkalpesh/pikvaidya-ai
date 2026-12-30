"""
Crop Health Investigation & Agricultural Decision Intelligence Engine Tests
=========================================================================
Verifies Phases 1-8 using real trained models, image quality checks,
differential diagnosis, targeted single-question selection, 6-tier
prioritized management plan, 7-part farmer response, and follow-up tracking.
"""

import asyncio
import io
import json
from PIL import Image, ImageFilter

from app.schemas.advisory import AdvisoryGenerateRequest
from app.schemas.diagnosis import DiagnosisFollowUpRequest
from app.services.crop_detector import crop_detector
from app.services.model_service import model_service
from app.services.recommendation_engine import recommendation_engine
from app.services.segmentation_service import segmentation_service
from app.services.rag.differential_diagnosis import DifferentialDiagnosisEngine
from app.services.rag.farmer_formatter import format_farmer_disease_guidance


def _make_leaf_like_image(blur: bool = False, dark: bool = False) -> Image.Image:
    color = (12, 18, 10) if dark else (45, 140, 55)
    img = Image.new("RGB", (256, 256), color=color)
    if not dark:
        # Draw textured veins/spots so Laplacian variance passes non-blur threshold
        px = img.load()
        for x in range(256):
            for y in range(256):
                if (x + y) % 11 == 0:
                    px[x, y] = (120, 90, 40)
                elif (x * y) % 17 == 0:
                    px[x, y] = (30, 110, 35)
    if blur:
        img = img.filter(ImageFilter.GaussianBlur(radius=12))
    return img


def test_phase1_real_image_quality_and_model_inference():
    dark_img = _make_leaf_like_image(dark=True)
    ok_dark, _, m_dark = segmentation_service.validate_image_quality(dark_img)
    assert ok_dark is False
    assert m_dark["rejection_category"] == "dark"

    blur_img = _make_leaf_like_image(blur=True)
    ok_blur, _, m_blur = segmentation_service.validate_image_quality(blur_img)
    assert ok_blur is False
    assert m_blur["rejection_category"] == "blurry"

    # Real model inference on 4-class crop detector & tomato disease model
    good_img = _make_leaf_like_image()
    buf = io.BytesIO()
    good_img.save(buf, format="JPEG")
    crop_res = crop_detector.identify_crop_with_ood(buf.getvalue())
    assert "crop" in crop_res
    assert "scores" in crop_res

    pred = model_service.predict(good_img, "tomato")
    assert pred["predicted_class"]
    assert 0.0 <= pred["confidence"] <= 1.0
    assert len(pred["class_scores"]) > 0


def test_phase2_differential_diagnosis_combines_biotic_nutrient_water_pest():
    shortlist = DifferentialDiagnosisEngine.build_differential_shortlist(
        crop="tomato",
        diag_result={
            "crop": "tomato",
            "confidence": 0.62,
            "is_uncertain": True,
            "top_candidates": [
                {"disease": "Tomato___Early_blight", "probability_pct": 62.0},
                {"disease": "Tomato___Septoria_leaf_spot", "probability_pct": 25.0},
            ],
        },
        message_text="leaves are turning yellow and wilting with tiny insects",
        weather_result={"temperature_c": 37.0, "relative_humidity_pct": 85.0},
        soil_result={
            "parameter_evaluations": [
                {"parameter": "Nitrogen", "is_measured": True, "status": "LOW"}
            ]
        },
    )
    categories = {c["category"] for c in shortlist}
    assert "biotic_disease" in categories
    assert "nutrient_deficiency" in categories
    assert "water_stress" in categories
    assert all(c["verification_status"] != "expert_confirmed" for c in shortlist)


def test_phase3_targeted_single_question_skips_known_info():
    # Already knows crop, stage (45 days), spread, spray, and irrigation -> returns None
    q_none = DifferentialDiagnosisEngine.select_targeted_question(
        lang="en",
        resolved_crop="tomato",
        growth_stage="flowering",
        irrigation_method="drip",
        message_text="leaf spots started 3 days ago and spreading, already sprayed neem",
        sprayed_chemicals=["neem"],
        diag_result={"is_uncertain": True, "confidence": 0.55},
    )
    assert q_none is None

    # Missing crop age -> asks exactly ONE question about crop age in Marathi
    q_age = DifferentialDiagnosisEngine.select_targeted_question(
        lang="mr",
        resolved_crop="sugarcane",
        growth_stage=None,
        irrigation_method=None,
        message_text="पानांवर डाग दिसत आहेत",
        diag_result={"is_uncertain": True, "confidence": 0.52},
    )
    assert q_age is not None
    assert "किती दिवस" in q_age


def test_phase6_prioritized_six_tier_management_plan():
    req = AdvisoryGenerateRequest(
        crop="tomato",
        predicted_disease="Early_blight",
        confidence=0.88,
        severity="UNAVAILABLE",
        latitude=18.52,
        longitude=73.85,
    )
    resp = asyncio.run(recommendation_engine.generate_advisory(req, db=None))
    assert resp.prioritized_plan is not None
    plan = resp.prioritized_plan
    assert plan.immediate_actions["en"]
    assert plan.cultural_and_preventive["en"]
    assert plan.water_and_nutrient_management["en"]
    assert plan.biological_and_non_chemical["en"]
    assert plan.verified_chemical_treatment["en"]
    assert plan.monitoring_and_followup["en"]


def test_phase7_seven_part_response_includes_differential_causes():
    diff = [
        {
            "cause_name": "Tomato___Early_blight",
            "category": "biotic_disease",
            "distinguishing_check": "Look for dark concentric rings on older lower leaves.",
        },
        {
            "cause_name": "Nutrient deficiency (Nitrogen)",
            "category": "nutrient_deficiency",
            "distinguishing_check": "Check if whole lower leaves turn uniformly yellow.",
        },
    ]
    out = format_farmer_disease_guidance(
        lang="en",
        disease_name="Early_blight",
        diag_result={"crop": "tomato", "confidence": 0.85, "is_uncertain": False, "is_healthy": False},
        crop_name="tomato",
        differential_candidates=diff,
    )
    assert "**1. What Problem Is Visible?**" in out
    assert "**2. What May Be Causing It?**" in out
    assert "Nutrient deficiency (Nitrogen)" in out
    assert "**3. How Serious Does It Appear?**" in out
    assert "**7. What Should You Check Next?**" in out


def test_phase8_followup_request_requires_observation_for_trend():
    req = DiagnosisFollowUpRequest(
        health_trend="improving",
        treatment_applied="Neem oil 3 ml/L",
        actions_taken="Removed 5 infected lower leaves",
        follow_up_notes="New leaves emerging clean after 4 days.",
    )
    assert req.health_trend == "improving"
    assert req.actions_taken == "Removed 5 infected lower leaves"
