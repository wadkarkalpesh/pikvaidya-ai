"""
Targeted Verification Tests for Sections 6, 8, and 9
====================================================
Verifies:
  - Section 6: Fallback/synthetic weather is NEVER cached; stale/unavailable honesty flags & EN/MR/HI notices.
  - Section 8: PROJECT_ROOT KB resolution, per-file/folder crop metadata inference, document_version in register,
               and non-hardcoded Marathi boundary refusal in grounding.py.
  - Section 9: DB DiseaseInformation without to_dict(), seed key preservation (dosage, dilution, PHI),
               crop-accurate CIBRC registration, explicit unknown disease response, viral fungicide blocking,
               incomplete chemical withholding, and structured A-K advisory + label verification fields.
"""

import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, patch
import httpx
import pytest
from sqlalchemy.orm import Session

from app.models.disease import DiseaseInformation
from app.schemas.advisory import AdvisoryGenerateRequest
from app.services.rag.document_pipeline import AgriculturalDocumentPipeline
from app.services.rag.grounding import AgriculturalGroundingEngine
from app.services.rag.indexer import DEFAULT_KB_DIR, rag_indexer
from app.services.recommendation_engine import recommendation_engine
from app.services.weather import weather_cache, weather_service
from app.services.weather.feature_engineer import weather_feature_engineer
from app.services.weather.schemas import CurrentWeatherPayload, SoilTelemetry


# ---------------------------------------------------------------------------
# Section 6: Weather Stale-Data Honesty
# ---------------------------------------------------------------------------
@pytest.mark.anyio
async def test_weather_fallback_is_not_cached_and_marks_stale():
    await weather_cache.clear()
    lat, lon = 17.6599, 75.9064  # Solapur

    with patch.object(
        weather_service.primary_provider,
        "fetch_current_and_forecast",
        side_effect=httpx.TimeoutException("Simulated Open-Meteo timeout"),
    ):
        report = await weather_service.get_comprehensive_weather(
            latitude=lat, longitude=lon, location_name="Solapur, Maharashtra"
        )
        assert report.is_stale_or_unavailable is True
        assert report.limitation_notice is not None
        assert all(lang in report.limitation_notice for lang in ("en", "mr", "hi"))
        assert await weather_cache.get(lat, lon, prefix="weather_comp") is None

        w_data = await weather_service.get_current_weather(latitude=lat, longitude=lon)
        assert w_data.is_stale_or_unavailable is True
        assert w_data.limitation_notice is not None

    # Subsequent call when upstream recovers must NOT be poisoned by cached fallback
    live_payload = {
        "current": CurrentWeatherPayload(
            temperature_c=29.0,
            apparent_temperature_c=30.0,
            relative_humidity_pct=62.0,
            surface_pressure_hpa=1012.0,
            cloud_cover_pct=15.0,
            wind_speed_kmh=9.0,
            wind_direction_deg=120.0,
            wind_gusts_kmh=13.0,
            precipitation_mm=0.0,
            precipitation_probability_6h=5.0,
            weather_condition="Clear sky",
            weather_code=0,
            is_live=True,
            data_source="open-meteo",
            fetched_at="2026-11-26T12:00:00+00:00",
            latitude=lat,
            longitude=lon,
            location_name="Solapur, Maharashtra",
        ),
        "soil": SoilTelemetry(
            soil_temperature_c=27.0,
            soil_moisture_m3m3=0.25,
            soil_moisture_percentage=25.0,
            is_modeled=True,
            moisture_status="OPTIMAL",
            description="Optimal",
        ),
        "hourly_24h": [],
        "daily_7d": [],
    }
    with patch.object(
        weather_service.primary_provider,
        "fetch_current_and_forecast",
        new=AsyncMock(return_value=live_payload),
    ):
        live_report = await weather_service.get_comprehensive_weather(
            latitude=lat, longitude=lon, location_name="Solapur, Maharashtra"
        )
        assert live_report.is_stale_or_unavailable is False
        assert live_report.current.is_live is True
        assert live_report.limitation_notice is None
        assert await weather_cache.get(lat, lon, prefix="weather_comp") is not None


@pytest.mark.anyio
async def test_historical_profile_synthetic_fallback_is_not_cached():
    await weather_cache.clear()
    lat, lon = 19.9975, 73.7898

    with patch.object(
        weather_feature_engineer,
        "_fetch_raw_telemetry",
        side_effect=RuntimeError("Open-Meteo archive unreachable"),
    ):
        profile = await weather_feature_engineer.get_historical_profile(
            latitude=lat, longitude=lon, crop_name="onion", location_name="Nashik"
        )
        assert profile.is_stale_or_unavailable is True
        assert profile.limitation_notice is not None
        assert all(lang in profile.limitation_notice for lang in ("en", "mr", "hi"))
        assert await weather_cache.get(lat, lon, prefix="hist_onion") is None


# ---------------------------------------------------------------------------
# Section 8: RAG Metadata & Grounding Fixes
# ---------------------------------------------------------------------------
def test_rag_kb_resolution_metadata_inference_and_marathi_boundary():
    assert DEFAULT_KB_DIR.exists()

    with tempfile.TemporaryDirectory() as tmpdir:
        pipeline = AgriculturalDocumentPipeline(str(Path(tmpdir) / "reg.json"))
        chunks = pipeline.ingest_directory(str(DEFAULT_KB_DIR))
        assert len(chunks) > 0

        docs_by_id = {d["document_id"]: d for d in pipeline.register.list_documents()}
        assert "sugarcane_icar_bulletin" in docs_by_id
        assert docs_by_id["sugarcane_icar_bulletin"]["crop"] == "sugarcane"
        assert "document_version" in docs_by_id["sugarcane_icar_bulletin"]

        onion_docs = [d for d in docs_by_id.values() if d["crop"] == "onion"]
        tomato_docs = [d for d in docs_by_id.values() if d["crop"] == "tomato"]
        general_docs = [d for d in docs_by_id.values() if d["crop"] == "general"]
        assert len(onion_docs) >= 1
        assert len(tomato_docs) >= 1
        assert len(general_docs) >= 1

    # Grounding Marathi boundary refusal must NOT hardcode 'ऊस' for general or tomato queries
    general_refusal = AgriculturalGroundingEngine.synthesize_response(
        query="नवीन स्मार्टफोन कोणता घ्यावा?",
        retrieval_results=[],
        language="mr",
    )
    assert general_refusal.is_grounded is False
    assert "ऊस, टोमॅटो आणि कांदा" in general_refusal.answer

    tomato_refusal = AgriculturalGroundingEngine.synthesize_response(
        query="टोमॅटो शेअर मार्केट भाव",
        retrieval_results=[],
        language="mr",
        diagnostic_context={"crop": "tomato"},
    )
    assert "टोमॅटो" in tomato_refusal.answer
    assert "ऊस" not in tomato_refusal.answer


# ---------------------------------------------------------------------------
# Section 9: Recommendation Engine A-K & CIBRC Chemical Safety
# ---------------------------------------------------------------------------
@pytest.mark.anyio
async def test_recommendation_db_orm_no_to_dict_and_tomato_onion_cibrc(db: Session):
    # Insert a DiseaseInformation row into DB (no .to_dict() method on ORM model)
    db_rec = DiseaseInformation(
        disease_id="tomato_early_blight",
        crop_name="tomato",
        disease_name="Tomato Early Blight",
        scientific_name="Alternaria solani",
        pathogen_type="Fungal",
        symptoms={"en": "Concentric rings", "mr": "गोलाकार वलये", "hi": "गोल छल्ले"},
        causes={"en": "Alternaria conidia", "mr": "बुरशी", "hi": "फफूंद"},
        favourable_conditions={"en": "Warm humid", "mr": "उष्ण व दमट", "hi": "गर्म व नम"},
        prevention_methods={"en": ["Stake plants"], "mr": ["आधार द्या"], "hi": ["सहारा दें"]},
        management_methods={
            "cultural": {"en": "Destroy debris", "mr": "अवशेष नष्ट करा", "hi": "अवशेष नष्ट करें"},
            "biological": {"en": "Trichoderma 4 g/L", "mr": "ट्रायकोडर्मा ४ ग्रॅम/लि.", "hi": "ट्राइकोडर्मा 4 ग्राम/ली."},
            "chemical": [
                {
                    "chemical_name": "Azoxystrobin 18.2% + Difenoconazole 11.4% SC",
                    "cibrc_status": "Registered / Approved",
                    "dosage": "1.0 ml/L water (500 ml/ha)",
                    "dilution": "500 L/ha water volume",
                    "application_method": "Foliar spray at initial detection",
                    "phi_days": 5,
                }
            ],
        },
        reference_sources=[{"source_name": "CIBRC", "organization": "CIBRC", "citation": "Tomato 2024"}],
        language="multilingual",
        is_verified=True,
        last_verified="2026-11-06",
    )
    db.add(db_rec)
    db.commit()

    req = AdvisoryGenerateRequest(
        crop_name="tomato",
        predicted_disease="Early_blight",
        confidence=0.91,
        severity="MODERATE",
        temperature=27.0,
        humidity=80.0,
    )
    res = await recommendation_engine.generate_advisory(req, db=db)
    assert res.is_disease_verified is True
    assert res.is_chemical_permitted is True
    assert len(res.chemical_prescriptions) == 1
    chem = res.chemical_prescriptions[0]
    assert chem.crop_registration == "CIBRC Registered for Tomato"
    assert "Sugarcane" not in chem.cibrc_status
    assert chem.phi_days == 5
    assert chem.approved_dosage == "1.0 ml/L water (500 ml/ha)"
    assert chem.product_label_verified is True
    assert chem.re_entry_interval_rei != ""
    assert chem.pre_harvest_interval_phi == "5 days before harvest"
    assert all(
        getattr(res.advisory_sections, k) is not None
        for k in (
            "problem_explanation",
            "possible_causes",
            "immediate_precautions",
            "cultural_management",
            "preventive_management",
            "irrigation_considerations",
            "nutrient_management",
            "biological_management",
            "chemical_management",
            "monitoring_schedule",
            "expert_consultation_guidance",
        )
    )

    # Onion Purple Blotch real dosages & PHI (from multiline string seed)
    onion_res = await recommendation_engine.generate_advisory(
        AdvisoryGenerateRequest(crop_name="onion", predicted_disease="Purple_blotch", confidence=0.88),
        db=None,
    )
    assert onion_res.is_chemical_permitted is True
    assert len(onion_res.chemical_prescriptions) >= 3
    assert onion_res.chemical_prescriptions[0].crop_registration == "CIBRC Registered for Onion"
    assert any(p.phi_days == 10 for p in onion_res.chemical_prescriptions)


@pytest.mark.anyio
async def test_recommendation_unknown_disease_and_viral_gating(db: Session):
    # 1. Unrecognized disease must NOT silently fall back to Early Blight / Purple Blotch / RedRot
    unk = await recommendation_engine.generate_advisory(
        AdvisoryGenerateRequest(crop_name="tomato", predicted_disease="AlienLeafSpotXYZ", confidence=0.95),
        db=None,
    )
    assert unk.is_disease_verified is False
    assert unk.is_chemical_permitted is False
    assert unk.chemical_prescriptions == []
    assert "unverified" in unk.disease_id
    assert "Early Blight" not in unk.disease_name["en"]

    # 2. Viral ToMV has no viricide -> 0 chemical prescriptions
    tomv = await recommendation_engine.generate_advisory(
        AdvisoryGenerateRequest(crop_name="tomato", predicted_disease="ToMV", confidence=0.92),
        db=None,
    )
    assert tomv.is_chemical_permitted is False
    assert tomv.chemical_prescriptions == []

    # 3. Viral Sugarcane Mosaic allows ONLY verified vector control (Imidacloprid/Thiamethoxam)
    mosaic = await recommendation_engine.generate_advisory(
        AdvisoryGenerateRequest(crop_name="sugarcane", predicted_disease="Mosaic", confidence=0.90),
        db=None,
    )
    assert mosaic.is_chemical_permitted is True
    assert len(mosaic.chemical_prescriptions) == 2
    assert all("vector" in p.target_disease_or_pest.lower() for p in mosaic.chemical_prescriptions)

    # 4. Viral disease with an incomplete/fungicide entry must be blocked/withheld
    bad_viral = DiseaseInformation(
        disease_id="tomato_bad_viral",
        crop_name="tomato",
        disease_name="Bad Viral Mock",
        scientific_name="Mock Virus",
        pathogen_type="Viral",
        symptoms={"en": "Mottling", "mr": "मोटलिंग", "hi": "मोटलिंग"},
        causes={"en": "Virus", "mr": "विषाणू", "hi": "वायरस"},
        favourable_conditions={"en": "Warm", "mr": "उष्ण", "hi": "गर्म"},
        prevention_methods={"en": ["Rogue"], "mr": ["काढून टाका"], "hi": ["उखाड़ें"]},
        management_methods={
            "cultural": {"en": "Rogue", "mr": "काढून टाका", "hi": "उखाड़ें"},
            "biological": {"en": "NSKE", "mr": "निंबोळी अर्क", "hi": "नीम"},
            "chemical": [
                {
                    "chemical_name": "Mancozeb 75% WP",
                    "cibrc_approved": True,
                    "dosage": "2.5 g/L",
                    "phi_days": 15,
                    "target": "Fungal control",
                },
                {
                    "chemical_name": "Imidacloprid",
                    "cibrc_approved": True,
                    # missing dosage & phi_days -> must be withheld!
                    "target": "Aphid vector control",
                },
            ],
        },
        reference_sources=[],
        language="multilingual",
        is_verified=True,
        last_verified="2026-11-06",
    )
    db.add(bad_viral)
    db.commit()

    gated = await recommendation_engine.generate_advisory(
        AdvisoryGenerateRequest(crop_name="tomato", predicted_disease="Bad Viral Mock", confidence=0.93),
        db=db,
    )
    assert gated.is_chemical_permitted is False
    assert gated.chemical_prescriptions == []
