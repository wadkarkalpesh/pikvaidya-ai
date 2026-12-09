from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import get_password_hash
from app.models.crop_cycle import CropCycle
from app.models.diagnosis import Diagnosis, DiagnosisSeverity, DiagnosisStatus
from app.models.farm import Farm
from app.models.user import User, UserRole
from app.schemas.soil import SoilAnalysisRequest
from app.schemas.yield_economics import YieldEstimateRequest, ProfitabilityRequest
from app.services.economics_service import economics_service
from app.services.rag.orchestrator import llm_orchestrator
from app.services.soil_service import soil_service
from app.services.weather.crop_health_risk import weather_crop_health_risk_engine
from app.schemas.multimodal import HistoricalWeatherProfile, HistoricalWindowMetrics
from app.services.yield_service import yield_service


def test_irrigation_intelligence_guardrails_and_explainability(client: TestClient):
    # 1. Insufficient inputs -> must NOT invent estimated_water_requirement_mm
    r_missing = client.post(
        "/api/v1/risk/irrigation",
        json={"crop": "soybean", "language": "en"},
    )
    assert r_missing.status_code == 200
    d_missing = r_missing.json()
    assert d_missing["irrigation_necessity"] == "INSUFFICIENT_DATA"
    assert d_missing["estimated_water_requirement_mm"] is None
    assert "soil_moisture_pct" in d_missing["explainability"]["missing_information"]

    # 2. Dry soil + flowering stage -> IMMEDIATE with mm estimate & explainability
    r_dry = client.post(
        "/api/v1/risk/irrigation",
        json={
            "crop": "soybean",
            "growth_stage": "flowering",
            "soil_type": "black_cotton",
            "irrigation_method": "drip",
            "soil_moisture_pct": 14.0,
            "rainfall_last_7d_mm": 2.0,
            "forecast_rain_48h_mm": 0.0,
            "temp_max_c": 36.5,
            "language": "mr",
        },
    )
    assert r_dry.status_code == 200
    d_dry = r_dry.json()
    assert d_dry["irrigation_necessity"] == "IMMEDIATE"
    assert d_dry["estimated_water_requirement_mm"] is not None
    assert d_dry["explainability"]["uncertainty"]["level"]

    # 3. Heavy forecast rain -> DEFER_RAIN_EXPECTED
    r_rain = client.post(
        "/api/v1/risk/irrigation",
        json={
            "crop": "tomato",
            "growth_stage": "flowering",
            "soil_type": "loamy",
            "soil_moisture_pct": 22.0,
            "forecast_rain_48h_mm": 28.0,
        },
    )
    assert r_rain.status_code == 200
    assert r_rain.json()["irrigation_necessity"] == "DEFER_RAIN_EXPECTED"

    # 4. Orchestrator irrigation tool
    irr_res, irr_trace = llm_orchestrator.execute_irrigation_tool(
        crop="soybean",
        growth_stage="flowering",
        soil_type="black_cotton",
        irrigation_method="drip",
        weather_result={"soil_moisture_pct": 14.0, "rainfall_7d_mm": 0.0, "temperature_c": 36.0},
        lang="en",
    )
    assert irr_trace.tool_name == "irrigation_intelligence_tool"
    assert irr_res["irrigation_necessity"] == "IMMEDIATE"


def test_soybean_yield_soil_guardrail_and_economics():
    # Yield with missing inputs widens downside uncertainty
    y_res = yield_service.estimate_yield(YieldEstimateRequest(crop_name="soybean", area_acres=2.0))
    assert y_res.crop_name == "soybean"
    assert y_res.expected_yield_min < y_res.expected_yield_expected <= y_res.expected_yield_max
    assert any("Missing inputs" in a for a in y_res.assumptions)

    # Soil without measured values must NOT prescribe NPK kg/ha quantities
    s_res = soil_service.analyze_soil(SoilAnalysisRequest(crop_name="soybean", growth_stage="vegetative"))
    assert s_res.crop_name == "soybean"
    assert "Not prescribed" in s_res.stage_recommendations.recommended_npk_ratio

    # Economics supports soybean
    p_res = economics_service.analyze_profitability(ProfitabilityRequest(crop_name="soybean", area_acres=2.0))
    assert p_res.crop_name == "soybean"
    assert p_res.break_even_selling_price.value > 0


def test_frost_stress_and_crop_monitoring_timeline(client: TestClient, db: Session):
    # Frost stress check
    w = HistoricalWindowMetrics(
        window_hours=168,
        window_days=7,
        temp_avg_c=9.0,
        temp_min_c=2.5,
        temp_max_c=16.0,
        temp_diurnal_range_c=13.5,
        humidity_avg_pct=65.0,
        humidity_min_pct=45.0,
        humidity_max_pct=85.0,
        high_humidity_hours=4,
        saturation_humidity_hours=0,
        rainfall_total_mm=0.0,
        rainy_days_count=0,
        consecutive_rainy_days=0,
        rainfall_frequency=0.0,
        wind_speed_avg_kmh=6.0,
        wind_gust_max_kmh=10.0,
        cloud_cover_avg_pct=20.0,
        soil_moisture_avg_pct=24.0,
        growing_degree_days=30.0,
    )
    prof = HistoricalWeatherProfile(
        latitude=18.52,
        longitude=73.85,
        location_name="Pune",
        resolved_at="2026-12-09T12:00:00Z",
        window_24h=w,
        window_3d=w,
        window_7d=w,
        window_14d=w,
    )
    stresses = weather_crop_health_risk_engine._compute_environmental_stresses("tomato", prof, None)
    assert stresses.frost_stress_index >= 0.65

    # Crop monitoring timeline endpoint
    farmer = User(
        name="Timeline Farmer",
        email="timeline_farmer@example.com",
        mobile_number="9822222222",
        password_hash=get_password_hash("StrongPass!123"),
        preferred_language="en",
        role=UserRole.FARMER,
        is_active=True,
        is_verified=True,
    )
    db.add(farmer)
    db.commit()
    db.refresh(farmer)

    farm = Farm(user_id=farmer.id, name="Monitor Farm", area=2.0, soil_type="Loamy", irrigation="Drip")
    db.add(farm)
    db.flush()
    cycle = CropCycle(farm_id=farm.id, crop="tomato", growth_stage="vegetative", status="active")
    db.add(cycle)
    db.flush()
    for i, trend in enumerate(["not_evaluated", "improving"]):
        db.add(
            Diagnosis(
                user_id=farmer.id,
                crop_cycle_id=cycle.id,
                image_path=f"uploads/tl_{i}.jpg",
                image_filename=f"tl_{i}.jpg",
                image_hash=str(i + 7) * 64,
                crop_name="tomato",
                disease_name_en="Early_blight",
                confidence=0.80,
                severity=DiagnosisSeverity.MILD,
                status=DiagnosisStatus.COMPLETED,
                health_trend=trend,
            )
        )
    db.commit()

    login = client.post("/api/v1/auth/login", json={"email": "timeline_farmer@example.com", "password": "StrongPass!123"})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    tl_res = client.get(f"/api/v1/crops/{cycle.id}/monitoring-timeline", headers=headers)
    assert tl_res.status_code == 200
    tl_data = tl_res.json()
    assert tl_data["observation_count"] == 2
    assert tl_data["trend_summary"] == "improving"
    assert "unrelated or inconsistently framed" in tl_data["comparison_validity_note"]
