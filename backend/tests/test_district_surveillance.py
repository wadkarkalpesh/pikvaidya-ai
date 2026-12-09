from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import get_password_hash
from app.models.crop_cycle import CropCycle
from app.models.diagnosis import Diagnosis, DiagnosisSeverity, DiagnosisStatus
from app.models.expert_review import ExpertReview, ReviewStatus
from app.models.farm import Farm
from app.models.surveillance_alert import SurveillanceAlert, AlertStatus
from app.models.user import User, UserRole
from app.services.rag.orchestrator import llm_orchestrator
from app.services.surveillance_service import surveillance_service


def _mk_user(db: Session, email: str, mobile: str, role: UserRole) -> User:
    u = db.query(User).filter(User.email == email).first()
    if not u:
        u = User(
            name=f"Secret {email}",
            email=email,
            mobile_number=mobile,
            password_hash=get_password_hash("StrongPass!123"),
            preferred_language="mr",
            role=role,
            is_active=True,
            is_verified=True,
        )
        db.add(u)
        db.commit()
        db.refresh(u)
    return u


def _auth_header(client: TestClient, email: str):
    res = client.post("/api/v1/auth/login", json={"email": email, "password": "StrongPass!123"})
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_surveillance_kanonymity_4tier_alerts_and_rbac(client: TestClient, db: Session):
    admin = _mk_user(db, "surv_admin@example.com", "9800000001", UserRole.ADMIN)
    farmer_only = _mk_user(db, "surv_f0@example.com", "9800000002", UserRole.FARMER)
    f1 = _mk_user(db, "surv_f1@example.com", "9800000003", UserRole.FARMER)
    f2 = _mk_user(db, "surv_f2@example.com", "9800000004", UserRole.FARMER)
    f3 = _mk_user(db, "surv_f3@example.com", "9800000005", UserRole.FARMER)

    admin_h = _auth_header(client, admin.email)
    farmer_h = _auth_header(client, farmer_only.email)

    # Unauthorized / Farmer access to admin surveillance must be blocked (401/403)
    assert client.get("/api/v1/admin/surveillance").status_code == 401
    assert client.get("/api/v1/admin/surveillance", headers=farmer_h).status_code == 403
    assert client.post("/api/v1/admin/alerts/evaluate", headers=farmer_h).status_code == 403

    # Seed 3 distinct farmers in Kolhapur (2 in VillageA, 1 in VillageB)
    # 1 suspected (low conf), 1 ai_predicted, 2 expert_reviewed, 1 laboratory_confirmed
    farmers_meta = [
        (f1, "VillageA", 0.45, "suspected", False, False),
        (f2, "VillageA", 0.80, "ai_predicted", False, False),
        (f3, "VillageB", 0.88, "expert_reviewed", True, False),
    ]
    for idx, (u, village, conf, tier, is_exp, is_lab) in enumerate(farmers_meta):
        farm = Farm(
            user_id=u.id,
            name=f"Farm {idx}",
            area=2.0,
            soil_type="Black Cotton",
            irrigation="Drip",
            village=village,
            taluka="Karvir",
            district="Kolhapur",
            location_consent=True,
            latitude=16.705 + idx * 0.01,
            longitude=74.243,
        )
        db.add(farm)
        db.flush()
        cycle = CropCycle(farm_id=farm.id, crop="sugarcane", growth_stage="vegetative", status="active")
        db.add(cycle)
        db.flush()
        diag = Diagnosis(
            user_id=u.id,
            crop_cycle_id=cycle.id,
            image_path=f"uploads/s_{idx}.jpg",
            image_filename=f"s_{idx}.jpg",
            image_hash=str(idx) * 64,
            crop_name="sugarcane",
            disease_name_en="RedRot",
            confidence=conf,
            severity=DiagnosisSeverity.MODERATE,
            status=DiagnosisStatus.COMPLETED,
            verification_tier=tier,
            lab_confirmed=is_lab,
        )
        db.add(diag)
        db.flush()
        if is_exp:
            db.add(
                ExpertReview(
                    diagnosis_id=diag.id,
                    farmer_id=u.id,
                    expert_id=admin.id,
                    original_disease_en="RedRot",
                    original_confidence=conf,
                    status=ReviewStatus.CONFIRMED,
                    is_agreement=True,
                )
            )

    # Add 2 more confirmed cases (1 expert_reviewed, 1 laboratory_confirmed) on f1 & f2 -> total 3 confirmed
    for j, (u, is_lab) in enumerate([(f1, False), (f2, True)]):
        c = db.query(CropCycle).join(Farm).filter(Farm.user_id == u.id).first()
        d_extra = Diagnosis(
            user_id=u.id,
            crop_cycle_id=c.id,
            image_path=f"uploads/sx_{j}.jpg",
            image_filename=f"sx_{j}.jpg",
            image_hash=str(j + 5) * 64,
            crop_name="sugarcane",
            disease_name_en="RedRot",
            confidence=0.92,
            severity=DiagnosisSeverity.SEVERE,
            status=DiagnosisStatus.COMPLETED,
            verification_tier="laboratory_confirmed" if is_lab else "expert_reviewed",
            lab_confirmed=is_lab,
        )
        db.add(d_extra)
        db.flush()
        db.add(
            ExpertReview(
                diagnosis_id=d_extra.id,
                farmer_id=u.id,
                expert_id=admin.id,
                original_disease_en="RedRot",
                original_confidence=0.92,
                status=ReviewStatus.CONFIRMED,
                is_agreement=True,
            )
        )
    db.commit()

    # 1. Village granularity with min_farmers=3 MUST suppress small-area buckets (< 3 farmers)
    vill_res = client.get(
        "/api/v1/risk/surveillance",
        params={"district": "Kolhapur", "granularity": "village", "min_farmers": 3},
    )
    assert vill_res.status_code == 200
    assert vill_res.json()["privacy_suppressed_buckets"] >= 1
    assert len(vill_res.json()["records"]) == 0

    # 2. District granularity aggregates all 3 distinct farmers & separates all 4 tiers
    dist_res = client.get(
        "/api/v1/admin/surveillance",
        headers=admin_h,
        params={"district": "Kolhapur", "granularity": "district", "min_farmers": 3},
    )
    assert dist_res.status_code == 200
    sdata = dist_res.json()
    assert "Secret surv_f1" not in str(sdata)
    assert "9800000003" not in str(sdata)
    assert sdata["verification_totals"]["suspected"] >= 1
    assert sdata["verification_totals"]["ai_predicted"] >= 1
    assert sdata["verification_totals"]["expert_reviewed"] >= 2
    assert sdata["verification_totals"]["laboratory_confirmed"] >= 1
    rec = next(r for r in sdata["records"] if r["district"] == "Kolhapur" and r["disease"] == "RedRot")
    assert rec["confirmed_cases"] >= 3
    assert rec["trend_direction"] == "RISING"

    # 3. Alert evaluation, duplicate suppression, approval, conversational tool, expiry, false alert
    ev1 = client.post("/api/v1/admin/alerts/evaluate", headers=admin_h, params={"district": "Kolhapur"})
    assert ev1.status_code == 200
    assert ev1.json()["created_count"] >= 1
    alert_id = ev1.json()["created_alert_ids"][0]

    # Second evaluate must suppress duplicate
    ev2 = client.post("/api/v1/admin/alerts/evaluate", headers=admin_h, params={"district": "Kolhapur"})
    assert ev2.status_code == 200
    assert ev2.json()["created_count"] == 0
    assert ev2.json()["suppressed_duplicates"] >= 1

    # Approve alert -> appears on /risk/surveillance and conversational surveillance tool
    app_res = client.post(f"/api/v1/admin/alerts/{alert_id}/approve", headers=admin_h)
    assert app_res.status_code == 200
    assert app_res.json()["status"] == "ACTIVE"

    pub_res = client.get("/api/v1/risk/surveillance", params={"district": "Kolhapur"})
    assert pub_res.status_code == 200
    assert any(a["id"] == alert_id for a in pub_res.json()["active_alerts"])

    conv_payload, conv_trace = llm_orchestrator.execute_district_surveillance_tool("Kolhapur", "sugarcane", db)
    assert conv_payload["confirmed_cases"] >= 3
    assert len(conv_payload["active_alerts"]) >= 1
    assert conv_trace.tool_name == "district_surveillance_tool"

    # False alert dismissal & rate tracking
    dis_res = client.post(
        f"/api/v1/admin/alerts/{alert_id}/dismiss",
        headers=admin_h,
        json={"reason": "Simulated test dismissal"},
    )
    assert dis_res.status_code == 200
    assert dis_res.json()["status"] == "DISMISSED_FALSE_ALERT"

    # Expiry lifecycle
    alert_obj = db.query(SurveillanceAlert).filter(SurveillanceAlert.id == alert_id).first()
    alert_obj.status = AlertStatus.ACTIVE
    alert_obj.expires_at = datetime.now(timezone.utc) - timedelta(hours=1)
    db.commit()
    expired = surveillance_service.expire_stale_alerts(db)
    assert expired >= 1
    db.refresh(alert_obj)
    assert alert_obj.status == AlertStatus.EXPIRED


def test_weather_risk_metadata_fields(client: TestClient):
    res = client.post(
        "/api/v1/risk/environmental",
        json={"crop": "soybean", "district": "pune", "growth_stage": "flowering", "soil_type": "Black Cotton"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["risk_category"] == "weather_conduciveness_not_diagnosis"
    assert data["geographic_scope"]["name"]
    assert data["time_period"] == "14d_historical_plus_forecast"
    assert isinstance(data["supporting_evidence"], list)
    assert "data_completeness_pct" in data["data_freshness"]
    assert data["uncertainty"]["is_weather_only_not_diagnosis"] is True
    assert len(data["recommended_precautions"]) >= 1
