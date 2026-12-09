from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import get_password_hash
from app.models.crop_cycle import CropCycle
from app.models.diagnosis import Diagnosis, DiagnosisSeverity, DiagnosisStatus
from app.models.expert_review import ExpertReview, ReviewStatus
from app.models.farm import Farm
from app.models.user import User, UserRole
from app.services.weather.locations import resolve_location


def test_india_regions_crops_languages_schemes_and_market_honesty(client: TestClient):
    states_res = client.get("/api/v1/regions/states")
    assert states_res.status_code == 200
    state_names = {s["name"] for s in states_res.json()["states"]}
    assert {"Maharashtra", "Karnataka", "Madhya Pradesh", "Punjab", "Gujarat", "Uttar Pradesh"}.issubset(state_names)

    ka_dist = client.get("/api/v1/regions/districts", params={"state": "Karnataka"})
    assert ka_dist.status_code == 200
    assert any(d["id"] == "belagavi" and d["state"] == "Karnataka" for d in ka_dist.json()["districts"])

    pb_weather = client.get("/api/v1/weather/locations", params={"state": "Punjab"})
    assert pb_weather.status_code == 200
    assert any(d["id"] == "ludhiana" for d in pb_weather.json()["districts"])

    _, _, resolved = resolve_location("Belagavi")
    assert "Karnataka" in resolved

    crops_res = client.get("/api/v1/regions/crops")
    assert crops_res.status_code == 200
    crops_map = {c["crop"]: c for c in crops_res.json()["crops"]}
    assert crops_map["sugarcane"]["status"] == "verified_active"
    assert crops_map["rice"]["status"] == "planned_pending_dataset_and_validation"
    assert crops_map["wheat"]["status"] == "planned_pending_dataset_and_validation"

    lang_res = client.get("/api/v1/regions/languages")
    assert lang_res.status_code == 200
    active_codes = {l["code"] for l in lang_res.json()["active_languages"]}
    planned_codes = {l["code"] for l in lang_res.json()["planned_languages"]}
    assert active_codes == {"mr", "hi", "en"}
    assert {"gu", "pa", "kn", "ta", "te"}.issubset(planned_codes)

    sch_res = client.get("/api/v1/regions/schemes", params={"state": "Punjab"})
    assert sch_res.status_code == 200
    assert "agri.punjab.gov.in" in sch_res.json()["state_agri_portal"]
    assert "does not process scheme applications or guarantee" in sch_res.json()["disclaimer"]

    mkt_res = client.get("/api/v1/regions/market-prices", params={"state": "Maharashtra", "crop": "onion"})
    assert mkt_res.status_code == 200
    assert mkt_res.json()["data_type"] == "reference_estimate_not_live_mandi"
    assert mkt_res.json()["live_mandi_api_connected"] is False


def test_multistate_farm_and_surveillance_state_isolation(client: TestClient, db: Session):
    farmer = User(
        name="Karnataka Farmer",
        email="ka_farmer@example.com",
        mobile_number="9811111111",
        password_hash=get_password_hash("StrongPass!123"),
        preferred_language="en",
        role=UserRole.FARMER,
        is_active=True,
        is_verified=True,
    )
    db.add(farmer)
    db.commit()
    db.refresh(farmer)

    login = client.post("/api/v1/auth/login", json={"email": "ka_farmer@example.com", "password": "StrongPass!123"})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    farm_res = client.post(
        "/api/v1/farms",
        headers=headers,
        json={
            "name": "Belagavi Cane Plot",
            "area": 3.0,
            "soil_type": "Black Cotton",
            "irrigation": "Drip",
            "village": "Gokak",
            "taluka": "Gokak",
            "district": "Belagavi",
            "state": "Karnataka",
            "location_consent": True,
        },
    )
    assert farm_res.status_code == 201
    farm_id = farm_res.json()["id"]
    assert farm_res.json()["state"] == "Karnataka"

    cycle = CropCycle(farm_id=farm_id, crop="sugarcane", growth_stage="vegetative", status="active")
    db.add(cycle)
    db.flush()
    diag = Diagnosis(
        user_id=farmer.id,
        crop_cycle_id=cycle.id,
        image_path="uploads/ka_sample.jpg",
        image_filename="ka_sample.jpg",
        image_hash="c" * 64,
        crop_name="sugarcane",
        disease_name_en="RedRot",
        confidence=0.89,
        severity=DiagnosisSeverity.MODERATE,
        status=DiagnosisStatus.COMPLETED,
        verification_tier="expert_reviewed",
    )
    db.add(diag)
    db.flush()
    db.add(
        ExpertReview(
            diagnosis_id=diag.id,
            farmer_id=farmer.id,
            expert_id=farmer.id,
            original_disease_en="RedRot",
            original_confidence=0.89,
            status=ReviewStatus.CONFIRMED,
            is_agreement=True,
        )
    )
    db.commit()

    ka_surv = client.get("/api/v1/risk/surveillance", params={"state": "Karnataka", "min_farmers": 1})
    assert ka_surv.status_code == 200
    assert any(r["state"] == "Karnataka" and r["district"] == "Belagavi" for r in ka_surv.json()["records"])

    mh_surv = client.get("/api/v1/risk/surveillance", params={"state": "Maharashtra", "district": "Belagavi", "min_farmers": 1})
    assert mh_surv.status_code == 200
    assert len(mh_surv.json()["records"]) == 0
