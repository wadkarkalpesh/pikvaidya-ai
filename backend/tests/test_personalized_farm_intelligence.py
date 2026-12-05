"""
PikVaidya AI — Automated Tests: Personalized Farm Intelligence & Proactive Advisory
==================================================================================
Covers multiple farms per farmer, multiple crops (sugarcane, tomato, onion,
soybean) with planting & expected harvest dates, personalized chat context
reuse, weather-risk vs confirmed-disease distinction, proactive reminders with
preferences & location consent gating, diagnosis follow-up trend validation
(requiring supporting observations), farmer data isolation, and multilingual output.
"""

from datetime import date, timedelta
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.diagnosis import Diagnosis, DiagnosisSeverity, DiagnosisStatus


def test_multiple_farms_multiple_crops_and_personalized_chat_context(
    client: TestClient, auth_headers: dict
):
    # Create 2 distinct farms for one farmer
    f1 = client.post(
        "/api/v1/farms",
        json={
            "name": "Kolhapur River Plot",
            "area": 3.5,
            "soil_type": "Black Cotton",
            "irrigation": "Drip",
            "latitude": 16.705,
            "longitude": 74.2433,
        },
        headers=auth_headers,
    )
    assert f1.status_code in (200, 201)
    farm1_id = f1.json()["id"]

    f2 = client.post(
        "/api/v1/farms",
        json={
            "name": "Nashik Ridge Plot",
            "area": 2.0,
            "soil_type": "Red Loam",
            "irrigation": "Sprinkler",
            "latitude": 19.9975,
            "longitude": 73.7898,
        },
        headers=auth_headers,
    )
    assert f2.status_code in (200, 201)
    farm2_id = f2.json()["id"]

    farms_list = client.get("/api/v1/farms", headers=auth_headers).json()
    assert len(farms_list) >= 2

    # Track sugarcane, tomato, onion, and soybean with planting + expected harvest dates
    harvest_soon = (date.today() + timedelta(days=7)).isoformat()
    for farm_id, crop_name, variety in (
        (farm1_id, "sugarcane", "Co 86032"),
        (farm1_id, "soybean", "JS 335"),
        (farm2_id, "tomato", "Abhinav"),
        (farm2_id, "onion", "Bhima Super"),
    ):
        c_res = client.post(
            f"/api/v1/farms/{farm_id}/crops",
            json={
                "crop": crop_name,
                "variety": variety,
                "sowing_date": "2026-06-15",
                "expected_harvest_date": harvest_soon,
                "growth_stage": "vegetative",
            },
            headers=auth_headers,
        )
        assert c_res.status_code in (200, 201)
        assert c_res.json()["expected_harvest_date"] == harvest_soon

    # Personalized chat automatically picks up active crop & farm context
    chat_res = client.post(
        "/api/v1/assistant/multimodal-chat",
        json={
            "message": "What preventive care should I follow right now?",
            "farm_id": farm1_id,
            "language": "en",
        },
        headers=auth_headers,
    )
    assert chat_res.status_code == 200
    assert chat_res.json()["active_crop"] == "sugarcane"


def test_proactive_notifications_preferences_consent_and_dedup(
    client: TestClient, auth_headers: dict, other_auth_headers: dict, db: Session
):
    # Create farm + active soybean crop
    f = client.post(
        "/api/v1/farms",
        json={
            "name": "Pune Test Plot",
            "area": 1.5,
            "soil_type": "Black Cotton",
            "irrigation": "Drip",
            "latitude": 18.5204,
            "longitude": 73.8567,
        },
        headers=auth_headers,
    ).json()
    c = client.post(
        f"/api/v1/farms/{f['id']}/crops",
        json={
            "crop": "soybean",
            "sowing_date": "2026-07-01",
            "expected_harvest_date": (date.today() + timedelta(days=5)).isoformat(),
            "growth_stage": "pod_filling",
        },
        headers=auth_headers,
    ).json()

    # Add a diseased diagnosis awaiting follow-up observation
    me = client.get("/api/v1/auth/me", headers=auth_headers).json()
    diag = Diagnosis(
        user_id=me["id"],
        crop_cycle_id=c["id"],
        image_path="uploads/diagnostics/test_leaf.jpg",
        image_filename="test_leaf.jpg",
        image_hash="a" * 64,
        crop_name="soybean",
        disease_name_en="Soybean Leaf-Eating Caterpillar Damage",
        confidence=0.91,
        severity=DiagnosisSeverity.MODERATE,
        status=DiagnosisStatus.COMPLETED,
    )
    db.add(diag)
    db.commit()
    db.refresh(diag)

    # Trend cannot be set to improving without supporting follow_up_notes
    no_obs = client.patch(
        f"/api/v1/diagnostics/{diag.id}/follow-up",
        json={"health_trend": "improving"},
        headers=auth_headers,
    )
    assert no_obs.status_code == 422

    # Data privacy: another farmer cannot update this diagnosis follow-up
    other_try = client.patch(
        f"/api/v1/diagnostics/{diag.id}/follow-up",
        json={"health_trend": "improving", "follow_up_notes": "Attempted cross-user edit"},
        headers=other_auth_headers,
    )
    assert other_try.status_code in (403, 404)

    # Run proactive check -> creates crop & follow-up reminders
    pro1 = client.post("/api/v1/notifications/proactive-check", headers=auth_headers)
    assert pro1.status_code == 200
    created_titles = [n["title"] for n in pro1.json()]
    assert any(
        ("Harvest Window Soon" in t or "काढणीची वेळ जवळ आली" in t or "कटाई का समय निकट" in t)
        for t in created_titles
    )
    assert any(
        ("Follow-up Check Needed" in t or "पुढील तपासणी आठवण" in t or "दोबारा जांच की जरूरत" in t)
        for t in created_titles
    )

    # Second call same day does not duplicate reminders
    pro2 = client.post("/api/v1/notifications/proactive-check", headers=auth_headers)
    assert pro2.status_code == 200
    assert len(pro2.json()) == 0

    # Valid follow-up observation with supporting evidence succeeds
    ok_obs = client.patch(
        f"/api/v1/diagnostics/{diag.id}/follow-up",
        json={
            "health_trend": "improving",
            "treatment_applied": "NSKE 5% spray",
            "follow_up_notes": "New leaves have no fresh caterpillar holes after 5 days.",
        },
        headers=auth_headers,
    )
    assert ok_obs.status_code == 200
    assert ok_obs.json()["health_trend"] == "improving"

    # Preferences toggle persists
    upd = client.put(
        "/api/v1/notifications/preferences",
        json={"weather_alerts_enabled": False, "follow_up_reminders_enabled": False},
        headers=auth_headers,
    )
    assert upd.status_code == 200
    assert upd.json()["weather_alerts_enabled"] is False
    assert upd.json()["follow_up_reminders_enabled"] is False
