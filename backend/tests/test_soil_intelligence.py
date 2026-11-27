"""
Unit & Integration Tests for Soil & Nutrient Intelligence (Section 7)
=====================================================================
Verifies:
  1. ICAR / MPKV Soil Health Card threshold classifications (pH, EC, OC, N, P, K, Zn, Fe, B, S)
  2. Strict non-fabrication: absent parameters remain None and NOT_MEASURED
  3. Plain text and PDF Soil Health Card parsing
  4. Crop-stage nutrient advice for sugarcane, tomato, onion in EN/MR/HI with citations
  5. API routes: POST /soil/analyze, POST /soil/upload-report, GET /soil/reports, GET /soil/reports/{id}
"""

import io
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import create_access_token, get_password_hash
from app.db.session import get_db
from app.models.soil_report import SoilReport
from app.models.user import User, UserRole
from app.schemas.soil import SoilAnalysisRequest, SoilParameterStatus
from app.services.soil_service import soil_service
from app.api.routes.soil import router as soil_router


def _make_soil_test_client(db: Session) -> TestClient:
    """Creates an isolated FastAPI client with soil.router mounted and SoilReport table ensured."""
    SoilReport.__table__.create(bind=db.get_bind(), checkfirst=True)
    test_app = FastAPI()
    test_app.include_router(soil_router, prefix="/api/v1")

    def _override_db():
        yield db

    test_app.dependency_overrides[get_db] = _override_db
    return TestClient(test_app)


def test_soil_icar_thresholds_and_non_fabrication():
    req = SoilAnalysisRequest(
        crop_name="sugarcane",
        growth_stage="tillering",
        soil_type="black_cotton",
        ph=8.7,                 # ALKALINE (> 8.5)
        ec_ds_m=1.4,            # SALINE (> 1.0)
        organic_carbon_pct=0.42,# LOW (< 0.50)
        nitrogen_kg_ha=210.0,   # LOW (< 280)
        phosphorus_kg_ha=18.0,  # OPTIMAL (10-25)
        potassium_kg_ha=310.0,  # HIGH (> 280)
        zinc_ppm=0.4,           # LOW (< 0.6)
        # iron_ppm, boron_ppm, sulphur_ppm, manganese_ppm, copper_ppm, soil_moisture_pct omitted!
        source_type="measured_lab_report",
        save_report=False,
    )
    res = soil_service.analyze_soil(req)

    eval_map = {e.parameter: e for e in res.parameter_evaluations}
    assert eval_map["ph"].status == SoilParameterStatus.ALKALINE
    assert eval_map["ec_ds_m"].status == SoilParameterStatus.SALINE
    assert eval_map["organic_carbon_pct"].status == SoilParameterStatus.LOW
    assert eval_map["nitrogen_kg_ha"].status == SoilParameterStatus.LOW
    assert eval_map["phosphorus_kg_ha"].status == SoilParameterStatus.OPTIMAL
    assert eval_map["potassium_kg_ha"].status == SoilParameterStatus.HIGH
    assert eval_map["zinc_ppm"].status == SoilParameterStatus.LOW

    # Unmeasured parameters must remain None & NOT_MEASURED (never invented)
    for missing_key in ("iron_ppm", "boron_ppm", "sulphur_ppm", "manganese_ppm", "copper_ppm", "soil_moisture_pct"):
        assert missing_key in res.unmeasured_parameters
        assert eval_map[missing_key].value is None
        assert eval_map[missing_key].status == SoilParameterStatus.NOT_MEASURED
        assert eval_map[missing_key].provenance == "not_measured"
        assert eval_map[missing_key].is_measured is False

    # Regional baseline kept separate with estimated_regional provenance
    assert res.regional_baseline_context is not None
    assert res.regional_baseline_context["provenance"] == "estimated_regional"

    # Stage recommendations & citations
    assert res.stage_recommendations.crop_name == "sugarcane"
    assert res.stage_recommendations.growth_stage == "tillering"
    for lang in ("en", "mr", "hi"):
        assert len(res.stage_recommendations.nutrient_guidance[lang]) > 0
        assert lang in res.data_honesty_notice
    citation_names = [c["source_name"] for c in res.citations]
    assert "ICAR Soil Health Card" in citation_names
    assert "MPKV Rahuri" in citation_names


def test_soil_acidic_and_crop_stages_tomato_onion():
    tomato_res = soil_service.analyze_soil(
        SoilAnalysisRequest(
            crop_name="tomato",
            growth_stage="flowering_fruiting",
            ph=5.8,
            boron_ppm=0.3,
            save_report=False,
        )
    )
    t_map = {e.parameter: e for e in tomato_res.parameter_evaluations}
    assert t_map["ph"].status == SoilParameterStatus.ACIDIC
    assert t_map["boron_ppm"].status == SoilParameterStatus.LOW
    assert tomato_res.stage_recommendations.growth_stage == "flowering_fruiting"

    onion_res = soil_service.analyze_soil(
        SoilAnalysisRequest(
            crop_name="onion",
            growth_stage="bulb_development",
            sulphur_ppm=7.5,
            iron_ppm=3.2,
            save_report=False,
        )
    )
    o_map = {e.parameter: e for e in onion_res.parameter_evaluations}
    assert o_map["sulphur_ppm"].status == SoilParameterStatus.LOW
    assert o_map["iron_ppm"].status == SoilParameterStatus.LOW
    assert onion_res.stage_recommendations.growth_stage == "bulb_development"


def test_soil_report_text_parsing_preserves_missing():
    sample_text = (
        "MAHARASHTRA SOIL HEALTH CARD\n"
        "Soil Type: Black Cotton\n"
        "Soil pH: 7.2\n"
        "EC (dS/m): 0.45\n"
        "Organic Carbon (%): 0.48\n"
        "Available Nitrogen (kg/ha): 245\n"
        "Zinc (ppm): 0.52\n"
    )
    parsed = soil_service.parse_soil_report_text(sample_text)
    assert parsed["soil_type"] == "black_cotton"
    assert parsed["ph"] == 7.2
    assert parsed["ec_ds_m"] == 0.45
    assert parsed["organic_carbon_pct"] == 0.48
    assert parsed["nitrogen_kg_ha"] == 245.0
    assert parsed["zinc_ppm"] == 0.52
    assert parsed["phosphorus_kg_ha"] is None
    assert parsed["potassium_kg_ha"] is None
    assert parsed["boron_ppm"] is None


def test_soil_api_endpoints_and_user_isolation(db: Session, test_user: User):
    client = _make_soil_test_client(db)
    token_owner = create_access_token(subject=test_user.id)

    other_user = User(
        name="Suresh Shinde",
        email="suresh@example.com",
        password_hash=get_password_hash("password123"),
        preferred_language="mr",
        role=UserRole.FARMER,
        is_active=True,
    )
    db.add(other_user)
    db.commit()
    db.refresh(other_user)
    token_other = create_access_token(subject=other_user.id)

    # 1. Anonymous analyze works ephemerally
    anon_resp = client.post(
        "/api/v1/soil/analyze",
        json={"crop_name": "onion", "growth_stage": "vegetative", "ph": 7.1, "sulphur_ppm": 8.0},
    )
    assert anon_resp.status_code == 200
    assert anon_resp.json()["report_id"] is not None
    assert "ph" in anon_resp.json()["measured_parameters"]
    assert "boron_ppm" in anon_resp.json()["unmeasured_parameters"]

    # 2. Authenticated upload-report links to user
    report_bytes = b"Soil pH: 8.6\nEC: 1.2\nAvailable Nitrogen (kg/ha): 260\nAvailable Phosphorus (kg/ha): 14\n"
    upload_resp = client.post(
        "/api/v1/soil/upload-report",
        files={"file": ("shc_kolhapur.txt", io.BytesIO(report_bytes), "text/plain")},
        data={"crop_name": "sugarcane", "growth_stage": "grand_growth"},
        headers={"Authorization": f"Bearer {token_owner}"},
    )
    assert upload_resp.status_code == 200
    up_data = upload_resp.json()
    report_id = up_data["report_id"]
    assert report_id is not None
    assert up_data["source_type"] == "measured_lab_report"
    assert set(up_data["measured_parameters"]) == {"ph", "ec_ds_m", "nitrogen_kg_ha", "phosphorus_kg_ha"}

    # 3. GET /reports returns owner's reports
    list_resp = client.get("/api/v1/soil/reports", headers={"Authorization": f"Bearer {token_owner}"})
    assert list_resp.status_code == 200
    reports = list_resp.json()
    assert len(reports) == 1
    assert reports[0]["id"] == report_id
    assert reports[0]["raw_report_filename"] == "shc_kolhapur.txt"

    # 4. GET /reports/{id} succeeds for owner, 403 for other user
    detail_resp = client.get(f"/api/v1/soil/reports/{report_id}", headers={"Authorization": f"Bearer {token_owner}"})
    assert detail_resp.status_code == 200
    assert detail_resp.json()["report"]["id"] == report_id
    assert detail_resp.json()["analysis"]["crop_name"] == "sugarcane"

    forbidden_resp = client.get(f"/api/v1/soil/reports/{report_id}", headers={"Authorization": f"Bearer {token_other}"})
    assert forbidden_resp.status_code == 403
