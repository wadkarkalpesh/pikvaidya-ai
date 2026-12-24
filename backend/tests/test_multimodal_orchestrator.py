"""PikVaidya AI — Multimodal Conversational AI & LLM Orchestrator Tests.

Validates the complete 5-layer architecture:
1. Input Modalities: Text, Image, PDF, Voice
2. Conversational AI Language Detection
3. LLM Orchestration & Tool Dispatch (AI Model Tools, Weather Tools, RAG Engine)
4. Context & Memory Layer
5. Database Layer Binding
"""

import io
import base64
import numpy as np
from PIL import Image
import pytest
from starlette.testclient import TestClient
from sqlalchemy.orm import Session


def test_multimodal_text_query(client: TestClient):
    """Verifies text input triggers conversational AI and RAG knowledge tool."""
    payload = {
        "message": "उसावरील तांबेरा रोगाची लक्षणे काय आहेत?",
        "crop": "sugarcane",
        "language": "mr"
    }
    res = client.post("/api/v1/assistant/multimodal-chat", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["session_id"] is not None
    assert data["language"] == "mr"
    assert len(data["reply"]) > 20
    assert any(t["tool_name"] == "rag_knowledge_tool" for t in data["tools_invoked"])


def test_multimodal_weather_tool_dispatch(client: TestClient):
    """Verifies meteorological keywords trigger the Weather Risk tool."""
    payload = {
        "message": "आज हवामान कसे आहे आणि फवारणी करावी का?",
        "crop": "sugarcane",
        "latitude": 16.7050,
        "longitude": 74.2433,
        "language": "mr"
    }
    res = client.post("/api/v1/assistant/multimodal-chat", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["weather_result"] is not None
    assert "temperature_c" in data["weather_result"]
    assert "is_safe_to_spray" in data["weather_result"]
    assert any(t["tool_name"] == "weather_risk_tool" for t in data["tools_invoked"])


def test_multimodal_voice_transcript(client: TestClient):
    """Verifies spoken voice transcript is processed by the conversational AI orchestrator."""
    payload = {
        "voice_transcript": "गन्ने में लाल सड़न रोग की रोकथाम कैसे करें?",
        "crop": "sugarcane",
        "language": "hi"
    }
    res = client.post("/api/v1/assistant/multimodal-chat", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["language"] == "hi"
    assert "रोकथाम" in data["reply"] or len(data["reply"]) > 20
    assert any(t["tool_name"] == "rag_knowledge_tool" for t in data["tools_invoked"])


def test_multimodal_image_diagnosis_tool(client: TestClient):
    """Verifies foliar image input triggers AI Model Tool (Crop Diagnosis) + Weather + RAG."""
    # Create valid textured leaf image
    rng = np.random.RandomState(42)
    arr = rng.randint(40, 180, (250, 250, 3), dtype=np.uint8)
    arr[..., 1] = np.clip(arr[..., 1] + 50, 0, 255)
    img = Image.fromarray(arr)
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    b64_img = base64.b64encode(buf.getvalue()).decode("utf-8")

    payload = {
        "message": "Check this foliar leaf symptom.",
        "image_base64": b64_img,
        "crop": "sugarcane",
        "latitude": 16.7050,
        "longitude": 74.2433
    }
    res = client.post("/api/v1/assistant/multimodal-chat", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["diagnostic_result"] is not None
    assert "disease_name_en" in data["diagnostic_result"]
    assert data["diagnostic_result"]["confidence"] > 0.0
    tool_names = [t["tool_name"] for t in data["tools_invoked"]]
    assert "crop_diagnosis_tool" in tool_names
    assert "weather_risk_tool" in tool_names
    assert "rag_knowledge_tool" in tool_names


def test_multimodal_pdf_document_tool(client: TestClient):
    """Verifies uploaded PDF document triggers the Document Analysis tool."""
    # Simple synthetic minimal PDF
    pdf_content = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R >>\nendobj\n4 0 obj\n<< /Length 55 >>\nstream\nBT /F1 12 Tf 72 712 Td (Soil Test Report: pH 7.2, Nitrogen Adequate) Tj ET\nendstream\nendobj\nxref\n0 5\n0000000000 65535 f \n0000000009 00000 n \n0000000058 00000 n \n0000000115 00000 n \n0000000216 00000 n \ntrailer\n<< /Size 5 /Root 1 0 R >>\nstartxref\n320\n%%EOF"
    b64_pdf = base64.b64encode(pdf_content).decode("utf-8")

    payload = {
        "message": "Please review this soil report.",
        "pdf_base64": b64_pdf,
        "pdf_filename": "soil_report.pdf",
        "crop": "sugarcane"
    }
    res = client.post("/api/v1/assistant/multimodal-chat", json=payload)
    assert res.status_code == 200
    data = res.json()
    doc_traces = [t for t in data["tools_invoked"] if t["tool_name"] == "document_analysis_tool"]
    assert len(doc_traces) == 1
    assert doc_traces[0]["status"] == "SUCCESS"


def _make_textured_leaf_b64(fmt: str = "PNG") -> str:
    rng = np.random.RandomState(42)
    arr = rng.randint(40, 180, (250, 250, 3), dtype=np.uint8)
    arr[..., 1] = np.clip(arr[..., 1] + 50, 0, 255)
    img = Image.fromarray(arr)
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return base64.b64encode(buf.getvalue()).decode("utf-8")


def test_multimodal_png_images_base64_and_deduplication(client: TestClient):
    """Verifies PNG images via images_base64 pass validation and duplicate image_base64 is analyzed once."""
    b64_png = _make_textured_leaf_b64("PNG")
    payload = {
        "message": "",
        "image_base64": b64_png,
        "images_base64": [b64_png],
        "crop": "auto",
        "latitude": 16.7050,
        "longitude": 74.2433,
    }
    res = client.post("/api/v1/assistant/multimodal-chat", json=payload)
    assert res.status_code == 200
    data = res.json()
    diag_traces = [t for t in data["tools_invoked"] if t["tool_name"] == "crop_diagnosis_tool"]
    assert len(diag_traces) == 1
    assert diag_traces[0]["status"] == "SUCCESS"
    assert len(data["diagnostic_results"]) == 1
    assert data["diagnostic_result"] is not None
    assert data["active_crop"] in {"sugarcane", "tomato", "onion"}


@pytest.mark.parametrize(
    ("lang", "expected_marker", "expected_reason"),
    [
        ("en", "Could Not Check This Photo", "too small or unclear"),
        ("mr", "फोटो तपासता आला नाही", "खूप छोटा किंवा अस्पष्ट"),
        ("hi", "फोटो की जांच नहीं हो सकी", "बहुत छोटी या धुंधली"),
    ],
)
def test_multimodal_rejected_image_localized_notice(
    client: TestClient, lang: str, expected_marker: str, expected_reason: str
):
    """Verifies failed/rejected image uploads include a localized farmer-friendly notice without technical jargon."""
    # Too small / low-resolution image triggers quality rejection
    small_img = Image.new("RGB", (40, 40), color=(120, 120, 120))
    buf = io.BytesIO()
    small_img.save(buf, format="PNG")
    b64_small = base64.b64encode(buf.getvalue()).decode("utf-8")

    payload = {
        "message": "Check this photo",
        "images_base64": [b64_small],
        "crop": "sugarcane",
        "language": lang,
    }
    res = client.post("/api/v1/assistant/multimodal-chat", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["diagnostic_result"] is None
    diag_traces = [t for t in data["tools_invoked"] if t["tool_name"] == "crop_diagnosis_tool"]
    assert len(diag_traces) == 1
    assert diag_traces[0]["status"] == "FAILED"
    assert "resolution" in diag_traces[0]["summary"].lower()
    assert expected_marker in data["reply"]
    assert expected_reason in data["reply"]
    assert "40x40" not in data["reply"]
    assert "HTTP 422" not in data["reply"]
    assert "Sugarcane, Tomato, Onion, and Soybean" in data["reply"] or "ऊस, टोमॅटो, कांदा आणि सोयाबीन" in data["reply"] or "गन्ना, टमाटर, प्याज और सोयाबीन" in data["reply"]


def test_farmer_friendly_image_error_helper():
    """Verifies technical rejection messages translate into plain farmer-friendly mr/hi/en text."""
    from app.services.rag.orchestrator import _farmer_friendly_image_error

    foliage_err = "Image rejected: Foliar coverage (0.0%) is below the minimum required threshold (5%)."
    assert "bottle, bag" in _farmer_friendly_image_error(foliage_err, "en")
    assert "0.0%" not in _farmer_friendly_image_error(foliage_err, "en")
    assert "बाटली" in _farmer_friendly_image_error(foliage_err, "mr")
    assert "बोतल" in _farmer_friendly_image_error(foliage_err, "hi")

    assert _farmer_friendly_image_error("Photo appears blurry", "en") == "The photo is blurry."
    assert _farmer_friendly_image_error("Severe underexposure: too dark", "en") == "The photo is too dark."
    assert "glare" in _farmer_friendly_image_error("Severe overexposure: glare", "en")
    assert "JPG or PNG" in _farmer_friendly_image_error("cannot identify image format", "en")


def test_db_conversation_persistence_threads_and_ownership(
    client: TestClient, auth_headers: dict, other_auth_headers: dict
):
    """Verifies DB-backed ConversationThread + ConversationMessage persistence, editing, and ownership isolation."""
    # 1. Authenticated two-turn conversation
    r1 = client.post(
        "/api/v1/assistant/multimodal-chat",
        json={"message": "What causes red rot in sugarcane?", "crop": "sugarcane", "language": "en"},
        headers=auth_headers,
    )
    assert r1.status_code == 200
    sid = r1.json()["session_id"]

    r2 = client.post(
        "/api/v1/assistant/multimodal-chat",
        json={"message": "What is the chemical treatment for it?", "session_id": sid, "language": "en"},
        headers=auth_headers,
    )
    assert r2.status_code == 200

    # 2. List threads & inspect ordered messages
    threads_res = client.get("/api/v1/assistant/threads", headers=auth_headers)
    assert threads_res.status_code == 200
    threads = threads_res.json()
    assert any(t["session_id"] == sid and t["message_count"] == 4 for t in threads)

    detail_res = client.get(f"/api/v1/assistant/threads/{sid}", headers=auth_headers)
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert len(detail["messages"]) == 4
    assert [m["role"] for m in detail["messages"]] == ["user", "assistant", "user", "assistant"]
    second_user_msg_id = detail["messages"][2]["id"]

    # 3. Cross-user isolation (403 on read, write, delete)
    assert client.get(f"/api/v1/assistant/threads/{sid}", headers=other_auth_headers).status_code == 403
    assert client.delete(f"/api/v1/assistant/threads/{sid}", headers=other_auth_headers).status_code == 403
    assert client.post(
        "/api/v1/assistant/multimodal-chat",
        json={"message": "Hijack attempt", "session_id": sid},
        headers=other_auth_headers,
    ).status_code == 403

    # 4. Edit / regenerate from second_user_msg_id
    r_edit = client.post(
        "/api/v1/assistant/multimodal-chat",
        json={
            "message": "What cultural practices prevent red rot?",
            "session_id": sid,
            "edit_message_id": second_user_msg_id,
            "language": "en",
        },
        headers=auth_headers,
    )
    assert r_edit.status_code == 200
    edited_detail = client.get(f"/api/v1/assistant/threads/{sid}", headers=auth_headers).json()
    assert len(edited_detail["messages"]) == 4
    assert "cultural" in edited_detail["messages"][2]["content"].lower()

    # 5. Delete thread
    del_res = client.delete(f"/api/v1/assistant/threads/{sid}", headers=auth_headers)
    assert del_res.status_code == 200
    assert client.get(f"/api/v1/assistant/threads/{sid}", headers=auth_headers).status_code == 404

    # 6. Anonymous thread via client_session_key
    anon_r = client.post(
        "/api/v1/assistant/multimodal-chat",
        json={
            "message": "Onion purple blotch symptoms?",
            "crop": "onion",
            "client_session_key": "anon-device-123",
            "language": "en",
        },
    )
    assert anon_r.status_code == 200
    anon_sid = anon_r.json()["session_id"]
    assert client.get("/api/v1/assistant/threads?client_key=anon-device-123").status_code == 200
    assert client.get(f"/api/v1/assistant/threads/{anon_sid}?client_key=wrong-key").status_code == 403
    assert client.get(f"/api/v1/assistant/threads/{anon_sid}?client_key=anon-device-123").status_code == 200


def test_consent_gated_farmer_memory(client: TestClient, auth_headers: dict):
    """Verifies automatic memory extraction, manual correction, consent gating, and memory wipe."""
    r1 = client.post(
        "/api/v1/assistant/multimodal-chat",
        json={
            "message": "My 3.5 acres sugarcane Co 86032 in Kolhapur has drip irrigation and is in tillering stage.",
            "language": "en",
        },
        headers=auth_headers,
    )
    assert r1.status_code == 200
    mem = r1.json()["farmer_memory"]
    assert mem is not None
    assert mem["active_crop"] == "sugarcane"
    assert mem["district"] == "Kolhapur"
    assert mem["farm_size_acres"] == 3.5
    assert mem["crop_variety"] == "Co 86032"
    assert mem["irrigation_system"] == "drip"
    assert mem["growth_stage"] == "tillering"

    # Update & disable consent
    put_res = client.put(
        "/api/v1/assistant/memory",
        json={"growth_stage": "grand_growth", "consent_granted": False},
        headers=auth_headers,
    )
    assert put_res.status_code == 200
    assert put_res.json()["growth_stage"] == "grand_growth"
    assert put_res.json()["consent_granted"] is False

    # Next turn must NOT overwrite district while consent_granted is False
    r2 = client.post(
        "/api/v1/assistant/multimodal-chat",
        json={"message": "Now checking tomato crop in Nashik with sprinkler irrigation.", "language": "en"},
        headers=auth_headers,
    )
    assert r2.status_code == 200
    mem_after = client.get("/api/v1/assistant/memory", headers=auth_headers).json()
    assert mem_after["district"] == "Kolhapur"
    assert mem_after["active_crop"] == "sugarcane"

    # Clear memory & re-enable consent
    wipe_res = client.put(
        "/api/v1/assistant/memory",
        json={"clear_memory": True, "consent_granted": True},
        headers=auth_headers,
    )
    assert wipe_res.status_code == 200
    assert wipe_res.json()["district"] is None
    assert wipe_res.json()["active_crop"] is None
    assert wipe_res.json()["consent_granted"] is True


def test_followups_corrections_unsupported_crop_and_clarification(client: TestClient, auth_headers: dict):
    """Verifies crop corrections, treatment history capture, unsupported crop rejection, and clarifications."""
    # Turn 1: Sugarcane
    r1 = client.post(
        "/api/v1/assistant/multimodal-chat",
        json={"message": "Sugarcane red rot symptoms?", "crop": "sugarcane", "language": "en"},
        headers=auth_headers,
    )
    assert r1.status_code == 200
    sid = r1.json()["session_id"]

    # Turn 2: Explicit crop correction + already sprayed chemical
    r2 = client.post(
        "/api/v1/assistant/multimodal-chat",
        json={
            "message": "No, this is tomato, not sugarcane. I already sprayed mancozeb yesterday.",
            "session_id": sid,
            "language": "en",
        },
        headers=auth_headers,
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["active_crop"] == "tomato"
    assert "tomato" in d2["reply"].lower()
    assert "mancozeb" in (d2["farmer_memory"] or {}).get("pesticide_history", [])

    # Explicit unsupported crop (cotton) must NEVER be forced to sugarcane
    b64_png = _make_textured_leaf_b64("PNG")
    r_unsup_img = client.post(
        "/api/v1/assistant/multimodal-chat",
        json={"message": "Check this cotton leaf", "crop": "cotton", "image_base64": b64_png, "language": "en"},
    )
    assert r_unsup_img.status_code == 200
    u_data = r_unsup_img.json()
    assert u_data["diagnostic_result"] is None
    assert u_data["active_crop"] != "sugarcane"
    diag_trace = next(t for t in u_data["tools_invoked"] if t["tool_name"] == "crop_diagnosis_tool")
    assert diag_trace["status"] == "FAILED"
    assert "Sugarcane, Tomato, Onion, and Soybean" in u_data["reply"]

    # Clarification when fertilizer asked without stage or soil values
    r_clar = client.post(
        "/api/v1/assistant/multimodal-chat",
        json={"message": "What fertilizer should I apply?", "crop": "onion", "language": "en"},
    )
    assert r_clar.status_code == 200
    assert r_clar.json()["clarification_needed"] is not None
    assert "stage" in r_clar.json()["clarification_needed"].lower()


def test_soil_pdf_and_soil_data_in_chat(client: TestClient, auth_headers: dict):
    """Verifies Soil Health Card PDF in chat runs soil_analysis_tool without fabricating missing params."""
    from reportlab.pdfgen import canvas

    pdf_buf = io.BytesIO()
    c = canvas.Canvas(pdf_buf)
    c.drawString(72, 740, "MAHARASHTRA SOIL HEALTH CARD")
    c.drawString(72, 715, "Soil pH: 8.4")
    c.drawString(72, 695, "Available Nitrogen (kg/ha): 210")
    c.drawString(72, 675, "Zinc (ppm): 0.4")
    c.save()
    b64_pdf = base64.b64encode(pdf_buf.getvalue()).decode("utf-8")

    res = client.post(
        "/api/v1/assistant/multimodal-chat",
        json={
            "message": "Analyze my soil health card for sugarcane.",
            "pdf_base64": b64_pdf,
            "pdf_filename": "shc.pdf",
            "crop": "sugarcane",
            "language": "en",
        },
        headers=auth_headers,
    )
    assert res.status_code == 200
    data = res.json()
    tool_names = [t["tool_name"] for t in data["tools_invoked"]]
    assert "document_analysis_tool" in tool_names
    assert "soil_analysis_tool" in tool_names
    soil = data["soil_result"]
    assert soil is not None
    assert "ph" in soil["measured_parameters"]
    assert "nitrogen_kg_ha" in soil["measured_parameters"]
    assert "zinc_ppm" in soil["measured_parameters"]
    assert "phosphorus_kg_ha" in soil["unmeasured_parameters"]
    assert "boron_ppm" in soil["unmeasured_parameters"]
    assert "Not tested yet" in data["reply"]
    assert "NOT_MEASURED" not in data["reply"]


def test_economics_and_yield_in_chat_with_provenance(client: TestClient, auth_headers: dict):
    """Verifies yield_estimation_tool and farm_economics_tool execute in chat with transparent provenance."""
    res = client.post(
        "/api/v1/assistant/multimodal-chat",
        json={
            "message": "What is my expected yield, total cost, break-even price, and profit?",
            "crop": "sugarcane",
            "farm_area_acres": 2.0,
            "sale_price_per_unit": 3200.0,
            "expenses": [
                {"category": "fertilizers", "amount_inr": 10000.0},
                {"category": "labour", "amount_inr": 20000.0},
            ],
            "language": "en",
        },
        headers=auth_headers,
    )
    assert res.status_code == 200
    data = res.json()
    tool_names = [t["tool_name"] for t in data["tools_invoked"]]
    assert "yield_estimation_tool" in tool_names
    assert "farm_economics_tool" in tool_names
    assert data["yield_result"] is not None
    assert data["yield_result"]["expected_yield_min"] < data["yield_result"]["expected_yield_max"]
    econ = data["economics_result"]
    assert econ is not None
    assert econ["total_production_cost"]["value"] == 30000.0
    assert econ["total_production_cost"]["source_type"] == "farmer_entered"
    assert econ["selling_price"]["value"] == 3200.0
    assert econ["selling_price"]["source_type"] == "farmer_entered"
    assert econ["sale_quantity"]["source_type"] == "model_estimated"


def test_incremental_sse_streaming_and_context_isolation(
    client: TestClient, test_farm, auth_headers: dict, other_auth_headers: dict
):
    """Verifies incremental SSE tool/token/done streaming with preserved markdown formatting and farm_id isolation."""
    # Cross-user farm_id must be rejected (403) and anonymous farm_id rejected (401)
    assert client.post(
        "/api/v1/assistant/multimodal-chat",
        json={"message": "Check spray weather", "farm_id": test_farm.id},
    ).status_code == 401
    assert client.post(
        "/api/v1/assistant/multimodal-chat",
        json={"message": "Check spray weather", "farm_id": test_farm.id},
        headers=other_auth_headers,
    ).status_code == 403

    # Real incremental SSE stream
    import json as _json

    with client.stream(
        "POST",
        "/api/v1/assistant/chat-stream",
        json={
            "message": "Check weather, yield and cost for my 2 acre sugarcane.",
            "crop": "sugarcane",
            "farm_id": test_farm.id,
            "farm_area_acres": 2.0,
            "language": "en",
        },
        headers=auth_headers,
    ) as resp:
        assert resp.status_code == 200
        raw_stream = resp.read().decode("utf-8")

    events = []
    for block in raw_stream.strip().split("\n\n"):
        ev_name = None
        ev_data = None
        for line in block.splitlines():
            if line.startswith("event: "):
                ev_name = line[7:].strip()
            elif line.startswith("data: "):
                ev_data = _json.loads(line[6:])
        if ev_name and ev_data is not None:
            events.append((ev_name, ev_data))

    tool_events = [d for n, d in events if n == "tool"]
    token_events = [d for n, d in events if n == "token"]
    done_events = [d for n, d in events if n == "done"]

    assert len(tool_events) >= 3
    assert len(token_events) >= 3
    assert len(done_events) == 1
    reconstructed = "".join(t["token"] for t in token_events)
    done_payload = done_events[0]
    assert reconstructed == done_payload["reply"]
    assert "\n\n" in reconstructed
    assert done_payload["yield_result"] is not None
    assert done_payload["economics_result"] is not None
    assert done_payload["weather_result"] is not None


def test_mounted_routes_stale_weather_and_low_conf_expert_hint(
    client: TestClient, auth_headers: dict, monkeypatch
):
    """Verifies soil/economics routes are mounted on main app, stale weather limitation, and <0.50 expert referral."""
    # 1. Mounted routes on main app
    soil_res = client.post(
        "/api/v1/soil/analyze",
        json={"crop_name": "tomato", "ph": 6.8, "save_report": False},
    )
    assert soil_res.status_code == 200
    yield_res = client.post(
        "/api/v1/yield/estimate",
        json={"crop_name": "onion", "area_acres": 1.5},
    )
    assert yield_res.status_code == 200

    # 2. Stale weather limitation honesty & < 0.50 confidence gating + expert referral
    from app.services.weather_service import weather_service, WeatherData
    from app.services.diagnostic_service import diagnostic_service
    from app.schemas.diagnosis import PredictResponse

    async def _stale_weather(*args, **kwargs):
        return WeatherData(
            temperature_c=28.0,
            relative_humidity_pct=65.0,
            wind_speed_kmh=8.0,
            precipitation_mm=0.0,
            precipitation_probability_6h=10.0,
            weather_condition="Offline Regional Baseline",
            is_live=False,
            is_stale_or_unavailable=True,
            limitation_notice={
                "en": "Live weather API was unreachable; offline baseline shown.",
                "mr": "थेट हवामान सेवा उपलब्ध नाही.",
                "hi": "लाइव मौसम सेवा उपलब्ध नहीं है।",
            },
        )

    async def _low_conf_pred(*args, **kwargs):
        return PredictResponse(
            crop="sugarcane",
            predicted_class="RedRot",
            confidence=0.41,
            class_scores={"RedRot": 0.41, "Rust": 0.32, "Healthy": 0.27},
            model_version="EfficientNet-B0-v1.0",
            explanation_status="available",
            heatmap_path=None,
            advisory_status="UNCERTAIN_PREDICTION",
            details={
                "disease_name_en": "RedRot",
                "disease_name_mr": "तांबडे कूज",
                "severity": "UNAVAILABLE",
                "affected_area_percentage": None,
                "severity_estimation_status": "UNVALIDATED_NO_SEGMENTATION_MASKS",
            },
        )

    monkeypatch.setattr(weather_service, "get_current_weather", _stale_weather)
    monkeypatch.setattr(diagnostic_service, "run_standalone_prediction", _low_conf_pred)

    b64_png = _make_textured_leaf_b64("PNG")
    res = client.post(
        "/api/v1/assistant/multimodal-chat",
        json={
            "message": "Check this leaf and weather",
            "crop": "sugarcane",
            "image_base64": b64_png,
            "latitude": 16.7050,
            "longitude": 74.2433,
            "language": "en",
        },
        headers=auth_headers,
    )
    assert res.status_code == 200
    data = res.json()
    assert data["weather_limitation"] is not None
    assert "unreachable" in data["weather_limitation"].lower()
    assert data["diagnostic_result"]["is_uncertain"] is True
    assert data["diagnostic_result"]["disease_name_en"] == "Uncertain Foliar Symptoms"
    assert data["diagnostic_result"]["affected_area_percentage"] is None
    assert any(t["tool_name"] == "expert_referral_tool" for t in data["tools_invoked"])


