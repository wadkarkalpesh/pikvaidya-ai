"""
PikVaidya AI — Automated Tests: Field Validation, Model Lifecycle & Outbreaks
============================================================================
Covers candidate checkpoint validation, model version activation & rollback,
field-validation summary (PENDING_FIELD_COLLECTION -> FIELD_EVALUATION_ACTIVE),
privacy-preserving district outbreak intelligence (>= 3 expert-confirmed cases),
and Soybean environmental risk support.
"""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import get_password_hash
from app.models.crop_cycle import CropCycle
from app.models.diagnosis import Diagnosis, DiagnosisSeverity, DiagnosisStatus
from app.models.expert_review import ExpertReview, ReviewStatus
from app.models.farm import Farm
from app.models.user import User, UserRole


def _tech_headers(client: TestClient, db: Session) -> dict:
    tech = User(
        name="Lifecycle Eng",
        email="lifecycle.tech@example.com",
        password_hash=get_password_hash("StrongPass123"),
        role=UserRole.AI_ENGINEER,
        is_active=True,
        is_verified=True,
    )
    db.add(tech)
    db.commit()
    tok = client.post(
        "/api/v1/auth/login",
        json={"email": "lifecycle.tech@example.com", "password": "StrongPass123"},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def test_model_version_activation_validation_and_rollback(client: TestClient, db: Session):
    headers = _tech_headers(client, db)

    # Missing candidate checkpoint is rejected cleanly
    bad = client.post(
        "/api/v1/technical/models/sugarcane/activate-version",
        params={"checkpoint_path": "models/nonexistent.pth", "version_tag": "v9.9"},
        headers=headers,
    )
    assert bad.status_code == 404

    # Valid candidate checkpoint activates after forward-pass sanity check
    ok = client.post(
        "/api/v1/technical/models/sugarcane/activate-version",
        params={
            "checkpoint_path": "models/sugarcane/efficientnet_b0/best_model.pth",
            "version_tag": "v1.1-candidate",
        },
        headers=headers,
    )
    assert ok.status_code == 200
    assert ok.json()["active_version"] == "v1.1-candidate"
    assert len(ok.json()["history"]) >= 2

    # Rollback restores v1.0
    rb = client.post("/api/v1/technical/models/sugarcane/rollback", headers=headers)
    assert rb.status_code == 200
    assert rb.json()["active_version"] == "v1.0"


def test_district_outbreak_intelligence_privacy_and_confirmed_threshold(
    client: TestClient, db: Session
):
    headers = _tech_headers(client, db)
    fv_before = client.get("/api/v1/technical/field-validation/summary", headers=headers)
    assert fv_before.status_code == 200
    assert fv_before.json()["field_validation_status"] == "PENDING_FIELD_COLLECTION"

    farmer = User(
        name="Secret Farmer Name",
        email="secret.farmer@example.com",
        password_hash=get_password_hash("FarmerPass123"),
        role=UserRole.FARMER,
        is_active=True,
        is_verified=True,
    )
    db.add(farmer)
    db.commit()
    db.refresh(farmer)

    farm = Farm(
        user_id=farmer.id,
        name="Private Farm",
        area=2.0,
        soil_type="Black Cotton",
        irrigation="Drip",
        latitude=16.705,
        longitude=74.2433,
    )
    db.add(farm)
    db.commit()
    db.refresh(farm)

    cycle = CropCycle(farm_id=farm.id, crop="soybean", status="active")
    db.add(cycle)
    db.commit()
    db.refresh(cycle)

    # 2 unverified diagnoses -> must NOT trigger outbreak alert
    for i in range(2):
        d = Diagnosis(
            user_id=farmer.id,
            crop_cycle_id=cycle.id,
            image_path=f"uploads/d_{i}.jpg",
            image_filename=f"d_{i}.jpg",
            image_hash=str(i) * 64,
            crop_name="soybean",
            disease_name_en="Caterpillar",
            confidence=0.88,
            severity=DiagnosisSeverity.MODERATE,
            status=DiagnosisStatus.COMPLETED,
        )
        db.add(d)
    db.commit()

    out_unverified = client.get("/api/v1/risk/outbreaks", params={"crop": "soybean"}).json()
    assert len(out_unverified["districts"]) >= 1
    assert all(d["outbreak_alert"] is False for d in out_unverified["districts"])
    assert "Secret Farmer Name" not in str(out_unverified)
    assert "16.705" not in str(out_unverified)

    # 3 expert-confirmed cases -> triggers outbreak_alert=True
    for j in range(3):
        d = Diagnosis(
            user_id=farmer.id,
            crop_cycle_id=cycle.id,
            image_path=f"uploads/c_{j}.jpg",
            image_filename=f"c_{j}.jpg",
            image_hash=str(j + 3) * 64,
            crop_name="soybean",
            disease_name_en="Caterpillar",
            confidence=0.91,
            severity=DiagnosisSeverity.MODERATE,
            status=DiagnosisStatus.COMPLETED,
        )
        db.add(d)
        db.flush()
        db.add(
            ExpertReview(
                diagnosis_id=d.id,
                farmer_id=farmer.id,
                expert_id=farmer.id,
                original_disease_en="Caterpillar",
                original_confidence=0.91,
                status=ReviewStatus.CONFIRMED,
                is_agreement=True,
            )
        )
    db.commit()

    out_confirmed = client.get("/api/v1/risk/outbreaks", params={"crop": "soybean"}).json()
    assert any(d["outbreak_alert"] is True and d["confirmed_cases"] >= 3 for d in out_confirmed["districts"])

    fv_after = client.get("/api/v1/technical/field-validation/summary", headers=headers)
    assert fv_after.json()["field_validation_status"] == "FIELD_EVALUATION_ACTIVE"
