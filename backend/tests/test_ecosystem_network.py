import hashlib
import hmac
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import get_password_hash
from app.models.crop_cycle import CropCycle
from app.models.diagnosis import Diagnosis, DiagnosisSeverity, DiagnosisStatus
from app.models.farm import Farm
from app.models.user import User, UserRole
from app.services.partner_gateway import partner_gateway
from app.services.rag.orchestrator import llm_orchestrator


def _mk_user(db: Session, email: str, mobile: str, role: UserRole) -> User:
    u = db.query(User).filter(User.email == email).first()
    if not u:
        u = User(
            name=f"Eco {role.value}",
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


def test_directories_and_consent_gated_lab_referrals(client: TestClient, db: Session):
    farmer = _mk_user(db, "eco_farmer@example.com", "9833333331", UserRole.FARMER)
    expert = _mk_user(db, "eco_expert@example.com", "9833333332", UserRole.EXPERT)
    admin = _mk_user(db, "eco_admin@example.com", "9833333333", UserRole.ADMIN)

    fh = _auth(client, farmer.email)
    eh = _auth(client, expert.email)
    ah = _auth(client, admin.email)

    inst_res = client.get("/api/v1/ecosystem/institutions", params={"state": "Maharashtra", "crop": "onion"})
    assert inst_res.status_code == 200
    assert inst_res.json()["total"] >= 1
    assert inst_res.json()["institutions"][0]["partnership_status"] == "public_reference_directory_no_formal_mou"

    lab_res = client.get("/api/v1/ecosystem/laboratories", params={"state": "Maharashtra"})
    assert lab_res.status_code == 200
    assert lab_res.json()["total"] >= 1

    srv_res = client.get("/api/v1/ecosystem/services")
    assert srv_res.status_code == 200
    assert srv_res.json()["total"] >= 1

    # Seed Farm + CropCycle + Diagnosis
    farm = Farm(user_id=farmer.id, name="Eco Farm", area=2.0, soil_type="Black Cotton", irrigation="Drip")
    db.add(farm)
    db.flush()
    cycle = CropCycle(farm_id=farm.id, crop="onion", growth_stage="vegetative", status="active")
    db.add(cycle)
    db.flush()
    diag = Diagnosis(
        user_id=farmer.id,
        crop_cycle_id=cycle.id,
        image_path="uploads/eco.jpg",
        image_filename="eco.jpg",
        image_hash="e" * 64,
        crop_name="onion",
        disease_name_en="Onion___purple_blotch",
        confidence=0.72,
        severity=DiagnosisSeverity.MODERATE,
        status=DiagnosisStatus.COMPLETED,
    )
    db.add(diag)
    db.commit()
    db.refresh(diag)

    # Without farmer_share_consent -> 400
    bad_ref = client.post(
        "/api/v1/ecosystem/referrals",
        headers=fh,
        json={
            "referral_type": "disease_sample",
            "lab_id": "lab_kolhapur_pathology",
            "crop": "onion",
            "diagnosis_id": diag.id,
            "farmer_share_consent": False,
        },
    )
    assert bad_ref.status_code == 400

    # With farmer_share_consent=True -> 201
    ok_ref = client.post(
        "/api/v1/ecosystem/referrals",
        headers=fh,
        json={
            "referral_type": "disease_sample",
            "lab_id": "lab_kolhapur_pathology",
            "crop": "onion",
            "district": "Kolhapur",
            "diagnosis_id": diag.id,
            "farmer_share_consent": True,
        },
    )
    assert ok_ref.status_code == 201
    ref_id = ok_ref.json()["id"]

    # Farmer cannot verify lab result (403)
    assert client.patch(
        f"/api/v1/ecosystem/referrals/{ref_id}/verify",
        headers=fh,
        json={"status": "LAB_CONFIRMED", "lab_result_summary": "Confirmed"},
    ).status_code == 403

    # Expert verifies as LAB_CONFIRMED -> updates Diagnosis.lab_confirmed & verification_tier
    ver_res = client.patch(
        f"/api/v1/ecosystem/referrals/{ref_id}/verify",
        headers=eh,
        json={"status": "LAB_CONFIRMED", "lab_result_summary": "Alternaria porri confirmed via microscopy"},
    )
    assert ver_res.status_code == 200
    db.refresh(diag)
    assert diag.lab_confirmed is True
    assert diag.verification_tier == "laboratory_confirmed"

    # Knowledge contribution approval gating
    sub_res = client.post(
        "/api/v1/ecosystem/knowledge/submit",
        headers=eh,
        json={
            "title": "Onion Purple Blotch Field Guide",
            "crop": "onion",
            "state": "Maharashtra",
            "content": "Drain excess water and remove infected leaves.",
            "source_name": "ICAR-DOGR Pune",
        },
    )
    assert sub_res.status_code == 201
    kc_id = sub_res.json()["id"]

    # Pending submission must NOT appear in approved knowledge
    assert all(i["id"] != kc_id for i in client.get("/api/v1/ecosystem/knowledge").json()["items"])

    # Admin approves -> now appears
    assert client.post(f"/api/v1/ecosystem/knowledge/{kc_id}/approve", headers=ah).status_code == 200
    assert any(i["id"] == kc_id for i in client.get("/api/v1/ecosystem/knowledge").json()["items"])


@pytest.mark.anyio
async def test_partner_webhook_hmac_outage_and_conversational_tool(client: TestClient):
    status_res = client.get("/api/v1/ecosystem/partners/status")
    assert status_res.status_code == 200
    assert status_res.json()["providers"]["open_meteo_weather"]["connected"] is True

    body = b'{"event":"lab_report_ready","ref":"PV-123"}'
    bad_wh = client.post("/api/v1/ecosystem/partners/webhook", content=body, headers={"X-PikVaidya-Signature": "bad"})
    assert bad_wh.status_code == 401

    sig = hmac.new(settings.SECRET_KEY.encode("utf-8"), body, hashlib.sha256).hexdigest()
    ok_wh = client.post("/api/v1/ecosystem/partners/webhook", content=body, headers={"X-PikVaidya-Signature": f"sha256={sig}"})
    assert ok_wh.status_code == 200
    assert ok_wh.json()["accepted"] is True

    # Partner outage resilience (unreachable local port)
    outage = await partner_gateway.safe_post_json("http://127.0.0.1:59999/unavailable", {"ping": 1}, timeout_seconds=0.5, retries=0)
    assert outage["ok"] is False
    assert outage["fallback_applied"] is True

    # Conversational ecosystem tool
    eco_res, eco_trace = llm_orchestrator.execute_ecosystem_directory_tool("Maharashtra", "Pune", "onion")
    assert eco_trace.tool_name == "ecosystem_directory_tool"
    assert len(eco_res["laboratories"]) >= 1
    assert "never shared" in eco_res["consent_notice"]
