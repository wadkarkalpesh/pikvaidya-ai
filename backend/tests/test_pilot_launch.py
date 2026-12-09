from pathlib import Path
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.user import User, UserRole
from app.models.farm import Farm
from app.models.crop_cycle import CropCycle
from app.models.diagnosis import Diagnosis, DiagnosisSeverity, DiagnosisStatus
from app.models.conversation import FarmerMemory
from app.models.farmer_feedback import FarmerFeedback, TreatmentOutcome
from app.models.expert_review import ExpertReview, ReviewStatus
from app.core.security import get_password_hash


def _create_user_and_login(client: TestClient, db: Session, email: str, role: UserRole, mobile: str):
    user = db.query(User).filter(User.email == email).first()
    if not user:
        user = User(
            name=f"Pilot {role.value}",
            email=email,
            mobile_number=mobile,
            password_hash=get_password_hash("StrongPass!123"),
            preferred_language="mr",
            role=role,
            is_active=True,
            is_verified=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    uid = user.id

    res = client.post("/api/v1/auth/login", json={"email": email, "password": "StrongPass!123"})
    assert res.status_code == 200
    token = res.json()["access_token"]
    return uid, {"Authorization": f"Bearer {token}"}


def test_farm_onboarding_consent_export_and_deletion(client: TestClient, db: Session, tmp_path):
    uid, headers = _create_user_and_login(client, db, "pilot_farmer_onboard@example.com", UserRole.FARMER, "9876543211")

    # Create farm without location_consent -> coordinates must NOT be saved
    r_no_consent = client.post(
        "/api/v1/farms",
        headers=headers,
        json={
            "name": "Baramati Plot 1",
            "area": 2.5,
            "soil_type": "Black Cotton",
            "irrigation": "Drip",
            "village": "Malegaon",
            "taluka": "Baramati",
            "district": "pune",
            "location_consent": False,
            "latitude": 18.15,
            "longitude": 74.57,
        },
    )
    assert r_no_consent.status_code == 201
    farm_no = r_no_consent.json()
    assert farm_no["village"] == "Malegaon"
    assert farm_no["taluka"] == "Baramati"
    assert farm_no["district"] == "pune"
    assert farm_no["location_consent"] is False
    assert farm_no["latitude"] is None
    assert farm_no["location_consent_at"] is None

    # Create farm with location_consent=True -> coordinates & timestamp saved
    r_yes = client.post(
        "/api/v1/farms",
        headers=headers,
        json={
            "name": "Baramati Plot 2",
            "area": 1.5,
            "soil_type": "Red Loam",
            "irrigation": "Sprinkler",
            "village": "Katewadi",
            "taluka": "Baramati",
            "district": "pune",
            "location_consent": True,
            "latitude": 18.16,
            "longitude": 74.58,
        },
    )
    assert r_yes.status_code == 201
    assert r_yes.json()["location_consent"] is True
    assert r_yes.json()["location_consent_at"] is not None
    assert r_yes.json()["latitude"] == 18.16

    # Add FarmerMemory + CropCycle + physical diagnosis file and test export + proactive-check + delete
    dummy_img = tmp_path / "leaf_test.jpg"
    dummy_img.write_bytes(b"fake-jpeg-bytes")

    cycle = CropCycle(farm_id=r_yes.json()["id"], crop="soybean", growth_stage="vegetative", status="active")
    db.add(cycle)
    db.flush()

    mem = FarmerMemory(
        user_id=uid,
        client_session_key=f"user-{uid}",
        district="pune",
        active_crop="soybean",
        consent_granted=True,
    )
    db.add(mem)
    diag = Diagnosis(
        user_id=uid,
        crop_cycle_id=cycle.id,
        image_path=str(dummy_img),
        image_filename="leaf_test.jpg",
        image_hash="a" * 64,
        crop_name="soybean",
        disease_name_en="Caterpillar",
        confidence=0.82,
        severity=DiagnosisSeverity.MODERATE,
        status=DiagnosisStatus.COMPLETED,
    )
    db.add(diag)
    db.commit()

    # Export must succeed without FarmerMemory.location_consent AttributeError
    exp_res = client.get("/api/v1/auth/me/export", headers=headers)
    assert exp_res.status_code == 200
    exp_data = exp_res.json()
    assert len(exp_data["farmer_memories"]) >= 1
    assert exp_data["farmer_memories"][0]["consent_granted"] is True

    # Proactive check must succeed without AttributeError/TypeError
    pro_res = client.post("/api/v1/notifications/proactive-check", headers=headers)
    assert pro_res.status_code == 200

    # Account deletion must remove user and unlink physical image file
    del_res = client.delete("/api/v1/auth/me", headers=headers)
    assert del_res.status_code == 200
    assert del_res.json()["deleted"] is True
    assert not dummy_img.exists()


def test_soybean_weather_risk_and_admin_pilot_analytics(client: TestClient, db: Session):
    farmer_id, farmer_headers = _create_user_and_login(client, db, "pilot_soy_farmer@example.com", UserRole.FARMER, "9876543212")
    _, admin_headers = _create_user_and_login(client, db, "pilot_admin@example.com", UserRole.ADMIN, "9876543213")

    # Soybean environmental risk must return soybean-specific pest/disease keys
    env_res = client.post(
        "/api/v1/risk/environmental",
        json={"crop": "soybean", "district": "pune"},
    )
    assert env_res.status_code == 200
    diseases = {d["disease"] for d in env_res.json().get("epidemiological_conduciveness", [])}
    assert any("Caterpillar" in name for name in diseases)
    assert not any("Red Rot" in name for name in diseases)

    # Seed feedback + diagnosis + expert review and test /admin/feedback & /admin/pilot-analytics
    farm = Farm(
        user_id=farmer_id,
        name="Latur Soybean Farm",
        area=4.0,
        soil_type="Black Cotton",
        irrigation="Rainfed",
        village="Ausa",
        taluka="Ausa",
        district="Latur",
        location_consent=True,
    )
    db.add(farm)
    db.flush()
    cycle = CropCycle(farm_id=farm.id, crop="soybean", growth_stage="flowering", status="active")
    db.add(cycle)
    db.flush()
    diag = Diagnosis(
        user_id=farmer_id,
        crop_cycle_id=cycle.id,
        image_path="uploads/soy_sample.jpg",
        image_filename="soy_sample.jpg",
        image_hash="b" * 64,
        crop_name="soybean",
        disease_name_en="Caterpillar",
        confidence=0.58,
        severity=DiagnosisSeverity.MODERATE,
        status=DiagnosisStatus.COMPLETED,
    )
    db.add(diag)
    db.flush()
    db.add(
        FarmerFeedback(
            user_id=farmer_id,
            diagnosis_id=diag.id,
            crop_name="soybean",
            rating=5,
            treatment_outcome=TreatmentOutcome.IMPROVED,
            feedback_text="Clear Marathi guidance",
        )
    )
    db.add(
        ExpertReview(
            diagnosis_id=diag.id,
            farmer_id=farmer_id,
            expert_id=farmer_id,
            original_disease_en="Caterpillar",
            original_confidence=0.58,
            status=ReviewStatus.CONFIRMED,
            is_agreement=True,
        )
    )
    db.commit()

    fb_res = client.get("/api/v1/admin/feedback", headers=admin_headers)
    assert fb_res.status_code == 200
    assert fb_res.json()["items"][0]["notes"] == "Clear Marathi guidance"

    pilot_res = client.get("/api/v1/admin/pilot-analytics", headers=admin_headers)
    assert pilot_res.status_code == 200
    pdata = pilot_res.json()
    assert pdata["registered_farmers"] >= 1
    assert pdata["active_farms"] >= 1
    assert pdata["expert_reviews"]["confirmed"] >= 1
    assert any(d["district"] == "Latur" and d["confirmed_cases"] >= 1 for d in pdata["district_trends"])
    assert "pilot_soy_farmer@example.com" not in str(pdata)
    crops_map = {c["crop"]: c for c in pdata["supported_crops"]}
    assert crops_map["soybean"]["requires_manual_selection"] is True
    assert crops_map["sugarcane"]["auto_detect_supported"] is True
