from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import get_password_hash
from app.models.crop_cycle import CropCycle
from app.models.diagnosis import Diagnosis, DiagnosisSeverity, DiagnosisStatus
from app.models.expert_review import ExpertReview, ReviewStatus
from app.models.farm import Farm
from app.models.user import User, UserRole


def _mk_user(db: Session, email: str, mobile: str, role: UserRole) -> User:
    u = db.query(User).filter(User.email == email).first()
    if not u:
        u = User(
            name=f"Global {role.value}",
            email=email,
            mobile_number=mobile,
            password_hash=get_password_hash("StrongPass!123"),
            preferred_language="en",
            role=role,
            is_active=True,
            is_verified=True,
        )
        db.add(u)
        db.commit()
        db.refresh(u)
    return u


def _auth(client: TestClient, email: str):
    r = client.post("/api/v1/auth/login", json={"email": email, "password": "StrongPass!123"})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_country_configs_admin_rbac_and_regulatory_guardrail(client: TestClient, db: Session):
    farmer = _mk_user(db, "gl_farmer@example.com", "9844444441", UserRole.FARMER)
    admin = _mk_user(db, "gl_admin@example.com", "9844444442", UserRole.ADMIN)
    fh = _auth(client, farmer.email)
    ah = _auth(client, admin.email)

    c_res = client.get("/api/v1/global/countries")
    assert c_res.status_code == 200
    codes = {c["country_code"] for c in c_res.json()["countries"]}
    assert {"IN", "KE", "BR", "ID", "US"}.issubset(codes)

    ke = client.get("/api/v1/global/countries/KE")
    assert ke.status_code == 200
    assert ke.json()["currency"] == "KES"
    assert ke.json()["pesticide_regulator"] == "PCPB (Pest Control Products Board, Kenya)"

    # Farmer cannot modify country config (403)
    assert client.put(
        "/api/v1/global/countries/TZ",
        headers=fh,
        json={"name": "Tanzania", "currency": "TZS"},
    ).status_code == 403

    # Admin can add/update country config
    up_res = client.put(
        "/api/v1/global/countries/TZ",
        headers=ah,
        json={"name": "Tanzania", "currency": "TZS", "area_unit": "hectares", "privacy_framework": "PDPA 2022"},
    )
    assert up_res.status_code == 200
    assert client.get("/api/v1/global/countries/TZ").json()["currency"] == "TZS"

    # Regulatory chemical guardrail: IN + sugarcane is authorized; KE + maize must be withheld
    reg_in = client.post("/api/v1/global/regulatory-check", json={"country_code": "IN", "crop": "sugarcane"})
    assert reg_in.status_code == 200
    assert reg_in.json()["authorized_chemical_advice_available"] is True

    reg_ke = client.post("/api/v1/global/regulatory-check", json={"country_code": "KE", "crop": "maize"})
    assert reg_ke.status_code == 200
    assert reg_ke.json()["authorized_chemical_advice_available"] is False
    assert "withheld" in reg_ke.json()["guidance"].lower()

    # Global crops & languages honesty checks
    gc = client.get("/api/v1/global/crops").json()
    assert all(c["cross_country_transfer_validated"] is False for c in gc["crops"])
    gl = client.get("/api/v1/global/languages").json()
    assert {l["code"] for l in gl["active_languages"]} == {"en", "mr", "hi"}

    # Currency conversion estimate
    fx = client.get("/api/v1/global/market-convert", params={"amount_inr": 1000, "target_currency": "USD"})
    assert fx.status_code == 200
    assert fx.json()["data_type"] == "static_reference_fx_estimate"


def test_international_farm_and_surveillance_country_isolation(client: TestClient, db: Session):
    farmer = _mk_user(db, "ke_farmer@example.com", "9844444443", UserRole.FARMER)
    fh = _auth(client, farmer.email)

    f_res = client.post(
        "/api/v1/farms",
        headers=fh,
        json={
            "name": "Nakuru Maize Plot",
            "area": 2.5,
            "soil_type": "Red Loam",
            "irrigation": "Rainfed",
            "district": "Nakuru",
            "state": "Rift Valley",
            "country": "KE",
            "location_consent": True,
        },
    )
    assert f_res.status_code == 201
    farm_id = f_res.json()["id"]
    assert f_res.json()["country"] == "KE"

    cycle = CropCycle(farm_id=farm_id, crop="maize", growth_stage="vegetative", status="active")
    db.add(cycle)
    db.flush()
    diag = Diagnosis(
        user_id=farmer.id,
        crop_cycle_id=cycle.id,
        image_path="uploads/ke_maize.jpg",
        image_filename="ke_maize.jpg",
        image_hash="f" * 64,
        crop_name="maize",
        disease_name_en="Maize_Leaf_Blight",
        confidence=0.81,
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
            original_disease_en="Maize_Leaf_Blight",
            original_confidence=0.81,
            status=ReviewStatus.CONFIRMED,
            is_agreement=True,
        )
    )
    db.commit()

    ke_surv = client.get("/api/v1/risk/surveillance", params={"country": "KE", "min_farmers": 1})
    assert ke_surv.status_code == 200
    assert any(r["country"] == "KE" and r["district"] == "Nakuru" for r in ke_surv.json()["records"])

    in_surv = client.get("/api/v1/risk/surveillance", params={"country": "IN", "district": "Nakuru", "min_farmers": 1})
    assert in_surv.status_code == 200
    assert len(in_surv.json()["records"]) == 0
