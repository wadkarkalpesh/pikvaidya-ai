"""
PikVaidya AI — Realistic Farmer End-to-End Scenarios
===================================================
Tests sugarcane, tomato, onion, and soybean image diagnosis, Marathi voice
interaction, verified medicine + organic treatment guidance, guided
conversations (skipping already-saved farm profile info), and conversation
history (create, resume, rename, delete).
"""

import base64
import io
import numpy as np
from PIL import Image
from fastapi.testclient import TestClient


def _make_textured_leaf_b64() -> str:
    rng = np.random.RandomState(42)
    arr = rng.randint(40, 180, (250, 250, 3), dtype=np.uint8)
    arr[..., 1] = np.clip(arr[..., 1] + 50, 0, 255)
    img = Image.fromarray(arr)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92)
    return base64.b64encode(buf.getvalue()).decode("utf-8")


def test_four_crop_image_diagnosis_and_seven_section_guidance(client: TestClient):
    img_b64 = _make_textured_leaf_b64()
    for crop in ("sugarcane", "tomato", "onion", "soybean"):
        res = client.post(
            "/api/v1/assistant/multimodal-chat",
            json={
                "message": f"Check my {crop} leaf for disease and suggest medicine and organic care",
                "crop": crop,
                "image_base64": img_b64,
                "language": "en",
            },
        )
        assert res.status_code == 200
        data = res.json()
        assert data["active_crop"] == crop
        assert data["diagnostic_result"] is not None
        assert "1. What Problem Is Visible?" in data["reply"]
        assert "3. How Serious Does It Appear?" in data["reply"]
        assert "4. What Should You Do Now?" in data["reply"]
        assert "7. What Should You Check Next?" in data["reply"]


def test_marathi_voice_interaction_and_organic_medicine_guidance(client: TestClient):
    res = client.post(
        "/api/v1/assistant/multimodal-chat",
        json={
            "message": "उसावर लाल सड रोग आला आहे का? त्यावर कोणते औषध आणि सेंद्रिय उपाय करावेत?",
            "crop": "sugarcane",
            "language": "mr",
            "is_voice_input": True,
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["language"] == "mr"
    assert "१. कोणती समस्या दिसत आहे?" in data["reply"]
    assert "४. आता काय करावे?" in data["reply"]
    assert "माहितीचा स्रोत:" in data["reply"]


def test_guided_conversation_skips_saved_farm_location(client: TestClient):
    client_key = "guided-farmer-001"
    mem_res = client.put(
        f"/api/v1/assistant/memory?client_key={client_key}",
        json={
            "farmer_name": "Ramesh",
            "district": "kolhapur",
            "active_crop": "soybean",
            "sowing_date": "2026-06-20",
            "irrigation_system": "Drip",
            "memory_consent": True,
            "client_session_key": client_key,
        },
    )
    assert mem_res.status_code == 200

    res = client.post(
        "/api/v1/assistant/multimodal-chat",
        json={
            "message": "My soybean crop has a problem, what should I do?",
            "language": "en",
            "client_session_key": client_key,
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["active_crop"] == "soybean"
    assert data["clarification_needed"] is not None
    # Already saved district in FarmerMemory, so clarification must not re-ask for district
    assert "which district" not in data["clarification_needed"].lower()


def test_conversation_history_resume_rename_and_delete(client: TestClient, auth_headers: dict):
    r1 = client.post(
        "/api/v1/assistant/multimodal-chat",
        json={"message": "Tomato early blight organic control?", "crop": "tomato", "language": "en"},
        headers=auth_headers,
    )
    assert r1.status_code == 200
    sid = r1.json()["session_id"]

    # Rename conversation
    rename = client.patch(
        f"/api/v1/assistant/threads/{sid}",
        json={"title": "Tomato Plot A - Early Blight"},
        headers=auth_headers,
    )
    assert rename.status_code == 200
    assert rename.json()["title"] == "Tomato Plot A - Early Blight"

    # Resume conversation
    detail = client.get(f"/api/v1/assistant/threads/{sid}", headers=auth_headers)
    assert detail.status_code == 200
    assert detail.json()["title"] == "Tomato Plot A - Early Blight"
    assert len(detail.json()["messages"]) == 2

    # Delete conversation
    deleted = client.delete(f"/api/v1/assistant/threads/{sid}", headers=auth_headers)
    assert deleted.status_code == 200
    assert client.get(f"/api/v1/assistant/threads/{sid}", headers=auth_headers).status_code == 404
