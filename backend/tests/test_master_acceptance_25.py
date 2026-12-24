"""
PikVaidya AI — Master Acceptance Test Suite (All 25 Section 16 Scenarios)
===========================================================================
End-to-end verification across real FastAPI TestClient, real SQLite DB,
real PyTorch vision models (CropDetector + Sugarcane/Tomato/Onion models),
real dataset images (`data/raw/sugarcane`, `data/raw/tomato`, `onion_dataset`),
real RAG indexer, soil, yield, economics, expert review, and security services.

Mocking & Synthetic Input Disclosure:
- Real models & real dataset images are used for Scenario 4 (supported crops)
  and real services/DB are used across all scenarios wherever available.
- Scenarios requiring forced failure/boundary states (blurry, dark, corrupted,
  human portrait, unrelated bottle/object, low confidence < 0.50, unmapped/OOD
  disease output, Open-Meteo timeout) are explicitly labeled in test names and
  docstrings with `[MOCKED: ...]` or `[SYNTHETIC_IMAGE: ...]`.
"""

import base64
import io
import json
from pathlib import Path
from typing import Dict, List
from unittest.mock import patch

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFilter
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.rate_limit import (
    SlidingWindowRateLimiter,
    auth_rate_limiter,
    chat_rate_limiter,
    inference_rate_limiter,
)
from app.core.security import create_access_token, get_password_hash
from app.models.conversation import ConversationMessage, ConversationThread, FarmerMemory
from app.models.crop_cycle import CropCycle
from app.models.diagnosis import Diagnosis, DiagnosisStatus
from app.models.expert_review import ExpertReview, ReviewStatus
from app.models.farm import Farm
from app.models.farm_economics import ALL_EXPENSE_CATEGORIES, ExpenseCategory
from app.models.farmer_feedback import FarmerFeedback, TreatmentOutcome
from app.models.notification import Notification
from app.models.user import User, UserRole
from app.services.model_service import model_service
from app.services.weather import weather_cache, weather_service


# ---------------------------------------------------------------------------
# Helpers & Fixtures
# ---------------------------------------------------------------------------

def _repo_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "backend").exists() and (parent / "data").exists():
            return parent
    return Path.cwd()


def _load_real_crop_image(crop: str) -> bytes:
    """Loads a real dataset image from repository data directories."""
    root = _repo_root()
    candidates = {
        "sugarcane": [
            root / "data" / "raw" / "sugarcane" / "Healthy" / "healthy (188).jpeg",
            root / "data" / "raw" / "sugarcane" / "Healthy" / "healthy (1).jpeg",
        ],
        "tomato": [
            root / "data" / "raw" / "tomato" / "Early_blight" / "0012b9d2-2130-4a06-a834-b1f3af34f57e___RS_Erly.B 8389.JPG",
            root / "data" / "raw" / "tomato" / "Early_blight" / "0034a551-9512-44e5-ba6c-827f85ecc688___RS_Erly.B 9432.JPG",
        ],
        "onion": [
            root / "onion_dataset" / "raw" / "cold_augmented" / "Onion___healthy" / "cold_aug_Onion___healthy_00000_31af144c.jpg",
            root / "onion_dataset" / "raw" / "cold_augmented" / "Onion___healthy" / "cold_aug_Onion___healthy_00002_b26df05d.jpg",
        ],
    }
    for path in candidates[crop]:
        if path.exists():
            return path.read_bytes()
    pytest.skip(f"Real dataset image for {crop} not found on disk.")


def _make_textured_leaf_bytes(width: int = 224, height: int = 224) -> bytes:
    """Creates a sharp synthetic green foliar leaf image with midrib and lateral veins."""
    x = np.linspace(0, 1, width)
    y = np.linspace(0, 1, height)
    xx, yy = np.meshgrid(x, y)
    wave = 0.5 + 0.5 * np.sin(yy * 40.0) * np.cos(xx * 20.0)
    arr = np.zeros((height, width, 3), dtype=np.uint8)
    arr[..., 0] = (30 + 25 * wave).astype(np.uint8)
    arr[..., 1] = (120 + 55 * wave).astype(np.uint8)
    arr[..., 2] = (25 + 20 * wave).astype(np.uint8)
    arr[108:116, 10:214] = [145, 195, 85]
    for offset in range(20, 210, 24):
        arr[36:108, offset:offset + 2] = [140, 185, 80]
        arr[116:188, offset:offset + 2] = [140, 185, 80]
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def _make_blurry_leaf_bytes() -> bytes:
    """[SYNTHETIC_IMAGE] Creates an out-of-focus Gaussian-blurred green leaf image."""
    raw = _make_textured_leaf_bytes(256, 256)
    img = Image.open(io.BytesIO(raw)).filter(ImageFilter.GaussianBlur(radius=9))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def _make_dark_image_bytes() -> bytes:
    """[SYNTHETIC_IMAGE] Creates a severely underexposed dark night-time image."""
    rng = np.random.RandomState(7)
    arr = rng.randint(2, 22, (224, 224, 3), dtype=np.uint8)
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def _make_synthetic_human_portrait_bytes() -> bytes:
    """[SYNTHETIC_IMAGE] Creates a sharp non-foliar human skin-tone portrait."""
    img = Image.new("RGB", (240, 240), (225, 220, 215))
    draw = ImageDraw.Draw(img)
    # Textured background lines for realistic sharpness/entropy without any green foliage
    for y in range(0, 240, 16):
        draw.line([(0, y), (240, y)], fill=(205, 198, 192), width=2)
    # Shirt / shoulders
    draw.rectangle([45, 175, 195, 240], fill=(45, 65, 115))
    # Hair
    draw.ellipse([65, 25, 175, 145], fill=(38, 28, 24))
    # Skin-tone face (R > G > B -> negative Excess Green Index)
    draw.ellipse([75, 48, 165, 168], fill=(215, 158, 126))
    # Facial features (eyes, nose, mouth) for high-frequency Laplacian edges
    draw.ellipse([95, 92, 110, 104], fill=(28, 22, 20))
    draw.ellipse([130, 92, 145, 104], fill=(28, 22, 20))
    draw.line([(120, 105), (120, 128)], fill=(175, 115, 90), width=3)
    draw.arc([102, 128, 138, 148], start=15, end=165, fill=(160, 75, 70), width=3)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def _make_synthetic_bottle_bytes() -> bytes:
    """[SYNTHETIC_IMAGE] Creates a sharp blue/grey non-leaf pesticide bottle silhouette."""
    img = Image.new("RGB", (240, 240), (215, 218, 222))
    draw = ImageDraw.Draw(img)
    for x in range(0, 240, 18):
        draw.line([(x, 0), (x, 240)], fill=(195, 198, 204), width=2)
    # Bottle cap & neck
    draw.rectangle([102, 24, 138, 48], fill=(180, 45, 45))
    draw.rectangle([106, 48, 134, 68], fill=(55, 95, 165))
    # Bottle body + label stripes
    draw.rounded_rectangle([75, 68, 165, 215], radius=14, fill=(40, 85, 155))
    draw.rectangle([82, 102, 158, 176], fill=(242, 242, 246))
    for y in range(114, 170, 14):
        draw.line([(92, y), (148, y)], fill=(35, 35, 45), width=4)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def _make_overexposed_image_bytes() -> bytes:
    """[SYNTHETIC_IMAGE: Overexposed washed-out glare] Creates a severely overexposed bright image."""
    rng = np.random.RandomState(11)
    arr = rng.randint(238, 256, (224, 224, 3), dtype=np.uint8)
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def _make_brown_fur_texture_bytes() -> bytes:
    """[SYNTHETIC_IMAGE: Non-leaf brown fur/object texture] Creates a sharp brown animal-fur-like texture."""
    rng = np.random.RandomState(23)
    h, w = 240, 240
    arr = np.zeros((h, w, 3), dtype=np.uint8)
    arr[..., 0] = 140
    arr[..., 1] = 88
    arr[..., 2] = 50
    for y in range(0, h, 3):
        shift = rng.randint(-30, 31)
        arr[y, :, 0] = np.clip(145 + shift, 55, 225)
        arr[y, :, 1] = np.clip(92 + int(shift * 0.7), 35, 165)
        arr[y, :, 2] = np.clip(52 + int(shift * 0.4), 20, 110)
    for x in range(0, w, 4):
        arr[::2, x, 0] = np.clip(arr[::2, x, 0].astype(int) - 35, 25, 225).astype(np.uint8)
        arr[::2, x, 1] = np.clip(arr[::2, x, 1].astype(int) - 25, 15, 165).astype(np.uint8)
        arr[::2, x, 2] = np.clip(arr[::2, x, 2].astype(int) - 15, 10, 110).astype(np.uint8)
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="JPEG", quality=92)
    return buf.getvalue()


@pytest.fixture(autouse=True)
def _reset_rate_limiters():
    """Prevents rate limiter accumulation across the full test suite."""
    chat_rate_limiter.records.clear()
    inference_rate_limiter.records.clear()
    auth_rate_limiter.records.clear()
    yield
    chat_rate_limiter.records.clear()
    inference_rate_limiter.records.clear()
    auth_rate_limiter.records.clear()


@pytest.fixture
def expert_user(db: Session) -> User:
    user = User(
        name="Dr. Kulkarni KVK",
        email="kvk.kulkarni@pikvaidya.ai",
        password_hash=get_password_hash("ExpertPass123"),
        preferred_language="mr",
        role=UserRole.EXPERT,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture
def expert_headers(expert_user: User) -> Dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(subject=expert_user.id)}"}


# ---------------------------------------------------------------------------
# Scenario 1: Marathi agricultural questions (multimodal-chat & chat-stream)
# ---------------------------------------------------------------------------
def test_01_marathi_agricultural_questions_and_streaming(client: TestClient):
    """Scenario 1: Real RAG + orchestrator answering Marathi questions via /multimodal-chat and /chat-stream."""
    payload = {
        "message": "उसावरील तांबेरा रोगाची लक्षणे आणि नियंत्रण उपाय सांगा",
        "crop": "sugarcane",
        "language": "mr",
    }
    res = client.post("/api/v1/assistant/multimodal-chat", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["language"] == "mr"
    assert data["active_crop"] == "sugarcane"
    assert data["is_grounded"] is True
    assert len(data["sources"]) >= 1
    assert any(t["tool_name"] == "rag_knowledge_tool" and t["status"] == "SUCCESS" for t in data["tools_invoked"])
    assert any("\u0900" <= ch <= "\u097F" for ch in data["reply"])
    assert "ICAR" in data["statutory_disclaimer"] or "CIBRC" in data["statutory_disclaimer"]

    # Verify incremental SSE streaming endpoint (/chat-stream)
    with client.stream("POST", "/api/v1/assistant/chat-stream", json=payload) as stream_resp:
        assert stream_resp.status_code == 200
        assert "text/event-stream" in stream_resp.headers.get("content-type", "")
        raw_sse = "".join(chunk for chunk in stream_resp.iter_text())

    assert "event: tool" in raw_sse
    assert "event: token" in raw_sse
    assert "event: done" in raw_sse

    done_payload = None
    for block in raw_sse.split("\n\n"):
        if block.startswith("event: done"):
            for line in block.splitlines():
                if line.startswith("data: "):
                    done_payload = json.loads(line[len("data: "):])
    assert done_payload is not None
    assert done_payload["language"] == "mr"
    assert done_payload["is_grounded"] is True


# ---------------------------------------------------------------------------
# Scenario 2: Hindi agricultural questions
# ---------------------------------------------------------------------------
def test_02_hindi_agricultural_questions(client: TestClient):
    """Scenario 2: Real RAG + orchestrator answering Hindi agricultural questions."""
    payload = {
        "message": "टमाटर में अगेती झुलसा रोग के लक्षण और नियंत्रण उपाय बताएं",
        "crop": "tomato",
        "language": "hi",
    }
    res = client.post("/api/v1/assistant/multimodal-chat", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["language"] == "hi"
    assert data["active_crop"] == "tomato"
    assert data["is_grounded"] is True
    assert len(data["sources"]) >= 1
    assert any("\u0900" <= ch <= "\u097F" for ch in data["reply"])
    assert "ICAR" in data["statutory_disclaimer"] or "CIBRC" in data["statutory_disclaimer"]


# ---------------------------------------------------------------------------
# Scenario 3: English agricultural questions
# ---------------------------------------------------------------------------
def test_03_english_agricultural_questions(client: TestClient):
    """Scenario 3: Real RAG + orchestrator answering English agricultural questions."""
    payload = {
        "message": "What are the symptoms and CIBRC management for purple blotch in onion?",
        "crop": "onion",
        "language": "en",
    }
    res = client.post("/api/v1/assistant/multimodal-chat", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["language"] == "en"
    assert data["active_crop"] == "onion"
    assert data["is_grounded"] is True
    assert len(data["sources"]) >= 1
    assert "onion" in data["reply"].lower() or "purple" in data["reply"].lower() or "blotch" in data["reply"].lower()
    assert "Insecticides Act, 1968" in data["statutory_disclaimer"]


# ---------------------------------------------------------------------------
# Scenario 4: Supported crop images (real dataset images for sugarcane/tomato/onion)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("crop", ["sugarcane", "tomato", "onion"])
def test_04_supported_crop_real_dataset_images(client: TestClient, crop: str):
    """Scenario 4: Real PyTorch CropDetector + crop pathology models on real dataset images."""
    img_bytes = _load_real_crop_image(crop)

    # 1. Unified endpoint with crop_type='auto' (real MobileNetV3 CropDetector routing)
    res = client.post(
        "/api/crop-health/predict",
        files={"file": (f"{crop}_real.jpg", img_bytes, "image/jpeg")},
        data={"crop_type": "auto", "district": "Pune", "generate_gradcam": "false"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["crop_type"] == crop
    assert body["crop_detection_method"] == "auto_detected_classifier"
    assert body["crop_detection_confidence"] > 0.55
    assert body["model_confidence"] > 0.50
    assert body["predicted_disease"]

    # 2. Multimodal chat endpoint with real image
    b64 = base64.b64encode(img_bytes).decode("utf-8")
    chat_res = client.post(
        "/api/v1/assistant/multimodal-chat",
        json={
            "message": "Please inspect this crop leaf photo.",
            "image_base64": b64,
            "image_filename": f"{crop}_real.jpg",
            "crop": crop,
            "language": "en",
        },
    )
    assert chat_res.status_code == 200
    chat_data = chat_res.json()
    assert chat_data["diagnostic_result"] is not None
    assert chat_data["diagnostic_result"]["crop"] == crop
    assert chat_data["diagnostic_result"]["confidence"] > 0.50


def test_04b_multiple_leaves_single_chat_turn(client: TestClient):
    """Scenario 4b: Multiple real leaf images in one chat turn via images_base64 -> diagnostic_results length == 2."""
    sugarcane_b64 = base64.b64encode(_load_real_crop_image("sugarcane")).decode("utf-8")
    tomato_b64 = base64.b64encode(_load_real_crop_image("tomato")).decode("utf-8")

    chat_res = client.post(
        "/api/v1/assistant/multimodal-chat",
        json={
            "message": "Please inspect both of these leaf photos.",
            "images_base64": [sugarcane_b64, tomato_b64],
            "crop": "auto",
            "language": "en",
        },
    )
    assert chat_res.status_code == 200
    cdata = chat_res.json()
    assert len(cdata["diagnostic_results"]) == 2
    assert cdata["diagnostic_result"] is not None
    detected_crops = {item["crop"] for item in cdata["diagnostic_results"]}
    assert detected_crops == {"sugarcane", "tomato"}


# ---------------------------------------------------------------------------
# Scenario 5: Blurry images (rejected with MR/HI/EN guidance, never classified)
# ---------------------------------------------------------------------------
def test_05_blurry_image_rejected_multilingual(client: TestClient):
    """Scenario 5 [SYNTHETIC_IMAGE: Gaussian-blurred leaf]: Rejected cleanly in MR/HI/EN without classification."""
    blurry_bytes = _make_blurry_leaf_bytes()

    # Unified predict endpoint rejects blurry photo before ML inference
    pred_res = client.post(
        "/api/crop-health/predict",
        files={"file": ("blurry.jpg", blurry_bytes, "image/jpeg")},
        data={"crop_type": "sugarcane"},
    )
    assert pred_res.status_code == 422
    detail = pred_res.json()["detail"]
    assert detail["rejection_category"] == "blurry"
    assert "blurry" in detail["message"].lower()

    b64 = base64.b64encode(blurry_bytes).decode("utf-8")
    expected_markers = {
        "mr": "धूसर",
        "hi": "धुंधली",
        "en": "blurry",
    }
    for lang, marker in expected_markers.items():
        chat_res = client.post(
            "/api/v1/assistant/multimodal-chat",
            json={
                "message": "तपासा" if lang == "mr" else ("जांच करें" if lang == "hi" else "Check leaf"),
                "image_base64": b64,
                "language": lang,
            },
        )
        assert chat_res.status_code == 200
        cdata = chat_res.json()
        assert cdata["diagnostic_result"] is None
        assert marker in cdata["reply"].lower()
        assert any(t["tool_name"] == "crop_diagnosis_tool" and t["status"] == "FAILED" for t in cdata["tools_invoked"])


# ---------------------------------------------------------------------------
# Scenario 6: Dark images (rejected cleanly)
# ---------------------------------------------------------------------------
def test_06_dark_image_rejected_cleanly(client: TestClient):
    """Scenario 6 [SYNTHETIC_IMAGE: Severely underexposed dark frame]: Rejected cleanly, never classified."""
    dark_bytes = _make_dark_image_bytes()

    pred_res = client.post(
        "/api/crop-health/predict",
        files={"file": ("dark.jpg", dark_bytes, "image/jpeg")},
        data={"crop_type": "tomato"},
    )
    assert pred_res.status_code == 422
    assert pred_res.json()["detail"]["rejection_category"] == "dark"

    b64 = base64.b64encode(dark_bytes).decode("utf-8")
    chat_res = client.post(
        "/api/v1/assistant/multimodal-chat",
        json={"message": "हा फोटो पहा", "image_base64": b64, "language": "mr"},
    )
    assert chat_res.status_code == 200
    cdata = chat_res.json()
    assert cdata["diagnostic_result"] is None
    assert "अंधार" in cdata["reply"]


def test_06b_overexposed_image_rejected_cleanly(client: TestClient):
    """Scenario 6b [SYNTHETIC_IMAGE: Overexposed washed-out glare]: Rejected cleanly with 'bright'."""
    bright_bytes = _make_overexposed_image_bytes()

    pred_res = client.post(
        "/api/crop-health/predict",
        files={"file": ("overexposed.jpg", bright_bytes, "image/jpeg")},
        data={"crop_type": "sugarcane"},
    )
    assert pred_res.status_code == 422
    assert pred_res.json()["detail"]["rejection_category"] == "bright"

    b64 = base64.b64encode(bright_bytes).decode("utf-8")
    chat_res = client.post(
        "/api/v1/assistant/multimodal-chat",
        json={"message": "Check this bright leaf photo", "image_base64": b64, "language": "en"},
    )
    assert chat_res.status_code == 200
    cdata = chat_res.json()
    assert cdata["diagnostic_result"] is None
    assert any(t["tool_name"] == "crop_diagnosis_tool" and t["status"] == "FAILED" for t in cdata["tools_invoked"])


# ---------------------------------------------------------------------------
# Scenario 7: Corrupted files (rejected with 400/localized error, never crashes)
# ---------------------------------------------------------------------------
def test_07_corrupted_files_rejected_without_crash(client: TestClient):
    """Scenario 7 [SYNTHETIC_IMAGE: Truncated JPEG & spoofed non-image bytes]: Clean 400 / localized error."""
    valid_bytes = _make_textured_leaf_bytes()
    truncated = valid_bytes[:120]

    # Truncated JPEG on /api/crop-health/predict
    r1 = client.post(
        "/api/crop-health/predict",
        files={"file": ("broken.jpg", truncated, "image/jpeg")},
        data={"crop_type": "sugarcane"},
    )
    assert r1.status_code == 400

    # Spoofed text bytes claiming JPEG
    r2 = client.post(
        "/api/crop-health/predict",
        files={"file": ("spoof.jpg", b"not-a-real-jpeg-file-content", "image/jpeg")},
        data={"crop_type": "sugarcane"},
    )
    assert r2.status_code == 400

    # Corrupted base64 in /multimodal-chat never returns 500
    r3 = client.post(
        "/api/v1/assistant/multimodal-chat",
        json={
            "message": "Check this file",
            "image_base64": base64.b64encode(b"corrupted-bytes-not-an-image").decode("utf-8"),
            "language": "en",
        },
    )
    assert r3.status_code == 200
    data = r3.json()
    assert data["diagnostic_result"] is None
    assert any(t["tool_name"] == "crop_diagnosis_tool" and t["status"] == "FAILED" for t in data["tools_invoked"])


# ---------------------------------------------------------------------------
# Scenario 8: Unsupported crops (cotton, wheat rejected explicitly, never forced to sugarcane)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("unsupported_crop", ["cotton", "wheat"])
def test_08_unsupported_crops_explicitly_rejected(client: TestClient, unsupported_crop: str):
    """Scenario 8: Unsupported crops ('cotton', 'wheat') rejected explicitly; never forced to sugarcane."""
    leaf_bytes = _make_textured_leaf_bytes()

    # 1. Unified endpoint explicitly rejects unsupported crop with 400
    res = client.post(
        "/api/crop-health/predict",
        files={"file": (f"{unsupported_crop}.jpg", leaf_bytes, "image/jpeg")},
        data={"crop_type": unsupported_crop},
    )
    assert res.status_code == 400
    detail = res.json()["detail"]
    assert "unsupported crop" in detail.lower()
    assert unsupported_crop in detail.lower()

    # 2. Conversational orchestrator explicitly states unsupported crop & never forces sugarcane
    chat_res = client.post(
        "/api/v1/assistant/multimodal-chat",
        json={
            "message": f"My {unsupported_crop} crop leaves are curling and turning yellow.",
            "crop": unsupported_crop,
            "language": "en",
        },
    )
    assert chat_res.status_code == 200
    cdata = chat_res.json()
    assert cdata["is_grounded"] is False
    assert cdata["active_crop"] == unsupported_crop
    assert unsupported_crop in cdata["reply"].lower()
    assert "sugarcane, tomato, onion, and soybean" in cdata["reply"].lower()


# ---------------------------------------------------------------------------
# Scenario 9: Human images (synthetic skin-tone portrait rejected, never classified)
# ---------------------------------------------------------------------------
def test_09_human_portrait_rejected_never_classified(client: TestClient):
    """Scenario 9 [SYNTHETIC_IMAGE: Human skin-tone portrait]: Rejected by foliar gate, never classified."""
    portrait_bytes = _make_synthetic_human_portrait_bytes()

    pred_res = client.post(
        "/api/crop-health/predict",
        files={"file": ("portrait.jpg", portrait_bytes, "image/jpeg")},
        data={"crop_type": "sugarcane"},
    )
    assert pred_res.status_code == 422
    assert pred_res.json()["detail"]["rejection_category"] == "non_leaf"

    b64 = base64.b64encode(portrait_bytes).decode("utf-8")
    chat_res = client.post(
        "/api/v1/assistant/multimodal-chat",
        json={"message": "Analyze this photo", "image_base64": b64, "language": "en"},
    )
    assert chat_res.status_code == 200
    cdata = chat_res.json()
    assert cdata["diagnostic_result"] is None
    assert "could not clearly see a crop leaf" in cdata["reply"].lower()


# ---------------------------------------------------------------------------
# Scenario 10: Unrelated images (synthetic blue/grey bottle rejected, never forced to disease)
# ---------------------------------------------------------------------------
def test_10_unrelated_bottle_image_rejected_never_forced(client: TestClient):
    """Scenario 10 [SYNTHETIC_IMAGE: Blue/grey pesticide bottle]: Rejected cleanly, never forced to disease."""
    bottle_bytes = _make_synthetic_bottle_bytes()

    pred_res = client.post(
        "/api/crop-health/predict",
        files={"file": ("bottle.jpg", bottle_bytes, "image/jpeg")},
        data={"crop_type": "auto"},
    )
    assert pred_res.status_code == 422
    assert pred_res.json()["detail"]["rejection_category"] == "non_leaf"

    b64 = base64.b64encode(bottle_bytes).decode("utf-8")
    chat_res = client.post(
        "/api/v1/assistant/multimodal-chat",
        json={"message": "ही बाटली तपासा", "image_base64": b64, "language": "mr"},
    )
    assert chat_res.status_code == 200
    cdata = chat_res.json()
    assert cdata["diagnostic_result"] is None
    assert "बाटली" in cdata["reply"]


def test_10b_brown_fur_texture_rejected_never_classified(client: TestClient):
    """Scenario 10b [SYNTHETIC_IMAGE: Non-leaf brown fur/object texture]: Rejected cleanly as non_leaf."""
    fur_bytes = _make_brown_fur_texture_bytes()

    pred_res = client.post(
        "/api/crop-health/predict",
        files={"file": ("brown_fur.jpg", fur_bytes, "image/jpeg")},
        data={"crop_type": "auto"},
    )
    assert pred_res.status_code == 422
    assert pred_res.json()["detail"]["rejection_category"] == "non_leaf"

    b64 = base64.b64encode(fur_bytes).decode("utf-8")
    chat_res = client.post(
        "/api/v1/assistant/multimodal-chat",
        json={"message": "Analyze this photo", "image_base64": b64, "language": "en"},
    )
    assert chat_res.status_code == 200
    cdata = chat_res.json()
    assert cdata["diagnostic_result"] is None
    assert any(t["tool_name"] == "crop_diagnosis_tool" and t["status"] == "FAILED" for t in cdata["tools_invoked"])


# ---------------------------------------------------------------------------
# Scenario 11: Unknown disease symptoms (OOD/high-entropy or unmapped class handled safely)
# ---------------------------------------------------------------------------
def test_11_unknown_disease_and_ood_handled_safely(client: TestClient, monkeypatch):
    """Scenario 11 [MOCKED: model_service.predict returning unmapped/OOD high-entropy]: Safe uncertain handling."""
    # 1. Unmapped disease through advisory engine -> never substitutes another disease
    adv_res = client.post(
        "/api/v1/advisory/generate",
        json={
            "crop_name": "sugarcane",
            "predicted_disease": "Unknown_Bizarre_Lesion_XYZ",
            "confidence": 0.88,
            "preferred_language": "en",
        },
    )
    assert adv_res.status_code == 200
    adv = adv_res.json()
    assert adv["is_disease_verified"] is False
    assert adv["is_chemical_permitted"] is False
    assert adv["chemical_prescriptions"] == []
    assert "unrecognized" in adv["chemical_suppression_reason"]["en"].lower()

    # 2. Mocked OOD/high-entropy output through /api/crop-health/predict
    def mock_ood_predict(*args, **kwargs):
        return {
            "crop": "sugarcane",
            "crop_detection_method": "explicit_user_selection",
            "crop_detection_confidence": None,
            "crop_detection_scores": None,
            "predicted_class": "Unknown_OOD_Class",
            "confidence": 0.42,
            "class_scores": {"Healthy": 0.21, "Mosaic": 0.20, "RedRot": 0.20, "Rust": 0.20, "Yellow": 0.19},
            "model_version": "EfficientNet-B0-v1.0",
            "explanation_status": "available",
            "heatmap_path": None,
            "normalized_entropy": 0.99,
            "top1_top2_margin": 0.01,
            "is_low_confidence": True,
            "is_uncertain_margin": True,
            "is_ood": True,
        }

    monkeypatch.setattr(model_service, "predict", mock_ood_predict)
    leaf_bytes = _make_textured_leaf_bytes()
    pred_res = client.post(
        "/api/crop-health/predict",
        files={"file": ("ood_leaf.jpg", leaf_bytes, "image/jpeg")},
        data={"crop_type": "sugarcane", "generate_gradcam": "false"},
    )
    assert pred_res.status_code == 200
    pdata = pred_res.json()
    assert pdata["predicted_disease"] == "Uncertain Foliar Symptoms"
    assert pdata["advisory_recommendations"]["advisory_status"] == "UNCERTAIN_PREDICTION"
    assert pdata["advisory_recommendations"]["chemical_suppressed"] is True
    assert pdata["image_prediction"]["foliar_severity"] == "UNAVAILABLE"


# ---------------------------------------------------------------------------
# Scenario 12: Low-confidence predictions (< 0.50)
# ---------------------------------------------------------------------------
def test_12_low_confidence_prediction_suppresses_chemicals(client: TestClient, monkeypatch):
    """Scenario 12 [MOCKED: model_service.predict < 0.50]: Suppresses chemicals & avoids raw confirmed diagnosis."""
    def mock_low_conf_predict(*args, **kwargs):
        return {
            "crop": "sugarcane",
            "crop_detection_method": "explicit_user_selection",
            "crop_detection_confidence": None,
            "crop_detection_scores": None,
            "predicted_class": "RedRot",
            "confidence": 0.38,
            "class_scores": {"RedRot": 0.38, "Rust": 0.31, "Healthy": 0.15, "Mosaic": 0.10, "Yellow": 0.06},
            "model_version": "EfficientNet-B0-v1.0",
            "explanation_status": "available",
            "heatmap_path": None,
            "normalized_entropy": 0.87,
            "top1_top2_margin": 0.07,
            "is_low_confidence": True,
            "is_uncertain_margin": True,
            "is_ood": False,
        }

    monkeypatch.setattr(model_service, "predict", mock_low_conf_predict)
    leaf_bytes = _make_textured_leaf_bytes()

    # 1. /api/crop-health/predict masks raw RedRot label and suppresses chemicals
    pred_res = client.post(
        "/api/crop-health/predict",
        files={"file": ("uncertain.jpg", leaf_bytes, "image/jpeg")},
        data={"crop_type": "sugarcane", "generate_gradcam": "false"},
    )
    assert pred_res.status_code == 200
    pdata = pred_res.json()
    assert pdata["predicted_disease"] == "Uncertain Foliar Symptoms"
    assert pdata["advisory_recommendations"]["advisory_status"] == "UNCERTAIN_PREDICTION"
    assert pdata["advisory_recommendations"]["chemical_suppressed"] is True

    # 2. /api/v1/assistant/multimodal-chat withholds chemicals and triggers KVK expert referral tool
    b64 = base64.b64encode(leaf_bytes).decode("utf-8")
    chat_res = client.post(
        "/api/v1/assistant/multimodal-chat",
        json={
            "message": "Check this leaf",
            "image_base64": b64,
            "crop": "sugarcane",
            "language": "en",
        },
    )
    assert chat_res.status_code == 200
    cdata = chat_res.json()
    assert cdata["diagnostic_result"]["is_uncertain"] is True
    assert cdata["diagnostic_result"]["disease_name_en"] == "Uncertain Foliar Symptoms"
    assert "we cannot verify a suitable chemical treatment right now" in cdata["reply"].lower()
    assert "carbendazim" not in cdata["reply"].lower()
    assert any(t["tool_name"] == "expert_referral_tool" for t in cdata["tools_invoked"])


def test_12b_high_confidence_vs_low_confidence_gating(client: TestClient, monkeypatch):
    """Scenario 12b [MOCKED: model_service.predict high >= 0.75 vs low < 0.50]: Verifies confidence gating contrast."""
    leaf_bytes = _make_textured_leaf_bytes()
    b64 = base64.b64encode(leaf_bytes).decode("utf-8")

    # 1. High confidence (>= 0.75) -> confirmed HIGH_CONFIDENCE screening, not uncertain, not provisional
    def mock_high_conf(*args, **kwargs):
        return {
            "crop": "sugarcane",
            "crop_detection_method": "explicit_user_selection",
            "crop_detection_confidence": None,
            "crop_detection_scores": None,
            "predicted_class": "Rust",
            "confidence": 0.89,
            "class_scores": {"Rust": 0.89, "Healthy": 0.05, "Mosaic": 0.03, "RedRot": 0.02, "Yellow": 0.01},
            "model_version": "EfficientNet-B0-v1.0",
            "explanation_status": "available",
            "heatmap_path": None,
            "normalized_entropy": 0.25,
            "top1_top2_margin": 0.84,
            "is_low_confidence": False,
            "is_uncertain_margin": False,
            "is_ood": False,
        }

    monkeypatch.setattr(model_service, "predict", mock_high_conf)
    hi_pred = client.post(
        "/api/crop-health/predict",
        files={"file": ("high_conf.jpg", leaf_bytes, "image/jpeg")},
        data={"crop_type": "sugarcane", "generate_gradcam": "false"},
    )
    assert hi_pred.status_code == 200
    hi_body = hi_pred.json()
    assert hi_body["predicted_disease"] == "Rust"
    assert hi_body["advisory_recommendations"]["advisory_status"] == "HIGH_CONFIDENCE"
    assert hi_body["advisory_recommendations"]["chemical_suppressed"] is False

    hi_chat = client.post(
        "/api/v1/assistant/multimodal-chat",
        json={"message": "Inspect leaf", "image_base64": b64, "crop": "sugarcane", "language": "en"},
    )
    assert hi_chat.status_code == 200
    hi_cdata = hi_chat.json()
    assert hi_cdata["diagnostic_result"]["confidence"] >= 0.75
    assert hi_cdata["diagnostic_result"]["is_uncertain"] is False
    assert hi_cdata["diagnostic_result"]["is_provisional"] is False

    # 2. Low confidence (< 0.50) -> UNCERTAIN_PREDICTION, chemicals suppressed
    def mock_low_conf(*args, **kwargs):
        return {
            "crop": "sugarcane",
            "crop_detection_method": "explicit_user_selection",
            "crop_detection_confidence": None,
            "crop_detection_scores": None,
            "predicted_class": "Rust",
            "confidence": 0.41,
            "class_scores": {"Rust": 0.41, "Healthy": 0.29, "Mosaic": 0.15, "RedRot": 0.10, "Yellow": 0.05},
            "model_version": "EfficientNet-B0-v1.0",
            "explanation_status": "available",
            "heatmap_path": None,
            "normalized_entropy": 0.86,
            "top1_top2_margin": 0.12,
            "is_low_confidence": True,
            "is_uncertain_margin": True,
            "is_ood": False,
        }

    monkeypatch.setattr(model_service, "predict", mock_low_conf)
    lo_pred = client.post(
        "/api/crop-health/predict",
        files={"file": ("low_conf.jpg", leaf_bytes, "image/jpeg")},
        data={"crop_type": "sugarcane", "generate_gradcam": "false"},
    )
    assert lo_pred.status_code == 200
    lo_body = lo_pred.json()
    assert lo_body["predicted_disease"] == "Uncertain Foliar Symptoms"
    assert lo_body["advisory_recommendations"]["advisory_status"] == "UNCERTAIN_PREDICTION"
    assert lo_body["advisory_recommendations"]["chemical_suppressed"] is True

    lo_chat = client.post(
        "/api/v1/assistant/multimodal-chat",
        json={"message": "Inspect leaf", "image_base64": b64, "crop": "sugarcane", "language": "en"},
    )
    assert lo_chat.status_code == 200
    lo_cdata = lo_chat.json()
    assert lo_cdata["diagnostic_result"]["confidence"] < 0.50
    assert lo_cdata["diagnostic_result"]["is_uncertain"] is True


# ---------------------------------------------------------------------------
# Scenario 13: Weather retrieval (stale-data honesty + real locations)
# ---------------------------------------------------------------------------
@pytest.mark.anyio
async def test_13_weather_retrieval_stale_honesty_and_locations(client: TestClient):
    """Scenario 13 [MOCKED: Open-Meteo timeout]: Stale-data limitation honesty, non-caching, plus real locations."""
    # Real Maharashtra district locations
    loc_res = client.get("/api/v1/weather/locations")
    assert loc_res.status_code == 200
    loc_data = loc_res.json()
    assert loc_data["total_districts"] >= 10

    await weather_cache.clear()
    with patch.object(
        weather_service.primary_provider,
        "fetch_current_and_forecast",
        side_effect=httpx.TimeoutException("Simulated Open-Meteo timeout"),
    ):
        w_res = client.get("/api/v1/weather/current?district=Pune")
        assert w_res.status_code == 200
        w_body = w_res.json()
        assert w_body["is_stale_or_unavailable"] is True
        assert w_body["current"]["is_live"] is False
        assert w_body["data_source"] == "fallback"
        assert set(w_body["limitation_notice"].keys()) >= {"en", "mr", "hi"}
        assert await weather_cache.get(18.5204, 73.8567, prefix="weather_comp") is None

        # Orchestrator exposes weather_limitation honestly in chat response
        chat_res = client.post(
            "/api/v1/assistant/multimodal-chat",
            json={
                "message": "आज पुण्यात हवामान आणि फवारणी स्थिती कशी आहे?",
                "crop": "sugarcane",
                "district": "Pune",
                "language": "mr",
            },
        )
        assert chat_res.status_code == 200
        cdata = chat_res.json()
        assert cdata["weather_result"]["is_stale_or_unavailable"] is True
        assert cdata["weather_limitation"] is not None
        assert "Open-Meteo" in cdata["weather_limitation"]


# ---------------------------------------------------------------------------
# Scenario 14: Soil report interpretation (measured vs unmeasured, ICAR/MPKV)
# ---------------------------------------------------------------------------
def test_14_soil_report_interpretation_no_fabrication(client: TestClient):
    """Scenario 14: Real soil_service distinguishes measured vs NOT_MEASURED against ICAR/MPKV standards."""
    soil_payload = {
        "crop_name": "sugarcane",
        "growth_stage": "tillering",
        "district": "Kolhapur",
        "soil_type": "Black Cotton",
        "ph": 8.3,
        "nitrogen_kg_ha": 180.0,
        "zinc_ppm": 0.35,
        "save_report": False,
    }
    res = client.post("/api/v1/soil/analyze", json=soil_payload)
    assert res.status_code == 200
    data = res.json()
    assert set(data["measured_parameters"]) == {"ph", "nitrogen_kg_ha", "zinc_ppm"}
    assert "phosphorus_kg_ha" in data["unmeasured_parameters"]
    assert "potassium_kg_ha" in data["unmeasured_parameters"]

    eval_map = {item["parameter"]: item for item in data["parameter_evaluations"]}
    assert eval_map["ph"]["is_measured"] is True
    assert eval_map["ph"]["value"] == 8.3
    assert eval_map["phosphorus_kg_ha"]["is_measured"] is False
    assert eval_map["phosphorus_kg_ha"]["value"] is None
    assert eval_map["phosphorus_kg_ha"]["status"] == "NOT_MEASURED"
    assert eval_map["phosphorus_kg_ha"]["provenance"] == "not_measured"
    assert any("ICAR" in c["source_name"] or "MPKV" in c["source_name"] for c in data["citations"])

    # Text Soil Health Card upload extraction
    card_text = b"Soil Health Card Report\npH: 7.1\nEC: 0.45 dS/m\nOrganic Carbon: 0.62%\nAvailable Nitrogen: 310 kg/ha\n"
    up_res = client.post(
        "/api/v1/soil/upload-report",
        files={"file": ("soil_card.txt", card_text, "text/plain")},
        data={"crop_name": "onion", "growth_stage": "bulking", "save_report": "false"},
    )
    assert up_res.status_code == 200
    up_data = up_res.json()
    assert "ph" in up_data["measured_parameters"]
    assert "boron_ppm" in up_data["unmeasured_parameters"]


# ---------------------------------------------------------------------------
# Scenario 15: RAG citations (authoritative ICAR/MPKV/CIBRC sources)
# ---------------------------------------------------------------------------
def test_15_rag_citations_and_out_of_domain_boundary(client: TestClient):
    """Scenario 15: Real RAG index returns authoritative ICAR/MPKV/CIBRC sources & refuses OOD."""
    chunks_res = client.get("/api/v1/assistant/chunks?crop=sugarcane&lang=en&limit=5")
    assert chunks_res.status_code == 200
    assert len(chunks_res.json()) >= 1

    q_res = client.post(
        "/api/v1/assistant/query",
        json={
            "message": "How do I manage Red Rot in sugarcane using CIBRC approved methods?",
            "crop": "sugarcane",
            "language": "en",
        },
    )
    assert q_res.status_code == 200
    q_data = q_res.json()
    assert q_data["is_grounded"] is True
    assert len(q_data["retrieved_sources"]) >= 1
    combined_src = " ".join(
        f"{s.get('source_name', '')} {s.get('organization', '')} {s.get('citation', '')}"
        for s in q_data["retrieved_sources"]
    )
    assert any(auth in combined_src.upper() for auth in ("ICAR", "CIBRC", "MPKV"))

    # Out-of-domain non-agricultural query must NOT fabricate citations
    ood_res = client.post(
        "/api/v1/assistant/multimodal-chat",
        json={
            "message": "What is the latest stock market valuation of Microsoft and Nvidia?",
            "language": "en",
        },
    )
    assert ood_res.status_code == 200
    ood_data = ood_res.json()
    assert ood_data["is_grounded"] is False
    assert ood_data["sources"] == []


# ---------------------------------------------------------------------------
# Scenario 16: Agricultural recommendations (A-K structured advice sections)
# ---------------------------------------------------------------------------
def test_16_structured_ak_agricultural_recommendations(client: TestClient):
    """Scenario 16: Real advisory endpoint produces all 11 A-K structured sections in en/mr/hi."""
    res = client.post(
        "/api/v1/advisory/generate",
        json={
            "crop_name": "tomato",
            "predicted_disease": "Early_blight",
            "confidence": 0.91,
            "severity": "UNAVAILABLE",
            "temperature": 26.0,
            "humidity": 65.0,
            "crop_stage": "flowering",
            "preferred_language": "mr",
        },
    )
    assert res.status_code == 200
    data = res.json()
    sections = data["advisory_sections"]
    expected_ak_keys = [
        "problem_explanation",
        "possible_causes",
        "immediate_precautions",
        "cultural_management",
        "preventive_management",
        "irrigation_considerations",
        "nutrient_management",
        "biological_management",
        "chemical_management",
        "monitoring_schedule",
        "expert_consultation_guidance",
    ]
    assert set(sections.keys()) == set(expected_ak_keys)
    for key in expected_ak_keys:
        for lang in ("en", "mr", "hi"):
            assert sections[key][lang].strip() != ""


# ---------------------------------------------------------------------------
# Scenario 17: Chemical safety verification & viral fungicide blocking
# ---------------------------------------------------------------------------
def test_17_chemical_safety_verification_and_viral_blocking(client: TestClient):
    """Scenario 17: Verifies full CIBRC label fields on fungal disease and blocks fungicides on viral disease."""
    # 1. Fungal disease high confidence -> complete verified CIBRC prescription
    fungal_res = client.post(
        "/api/v1/advisory/generate",
        json={
            "crop_name": "sugarcane",
            "predicted_disease": "Rust",
            "confidence": 0.90,
            "temperature": 27.0,
            "humidity": 60.0,
            "preferred_language": "en",
        },
    )
    assert fungal_res.status_code == 200
    f_data = fungal_res.json()
    assert f_data["is_chemical_permitted"] is True
    assert len(f_data["chemical_prescriptions"]) >= 1
    rx = f_data["chemical_prescriptions"][0]
    assert rx["product_label_verified"] is True
    assert "sugarcane" in rx["crop_registration"].lower()
    assert rx["active_ingredient"].strip() != ""
    assert rx["approved_dosage"].strip() != ""
    assert rx["application_method"].strip() != ""
    assert rx["re_entry_interval_rei"].strip() != ""
    assert rx["phi_days"] > 0
    assert "days" in rx["pre_harvest_interval_phi"].lower()
    for lang in ("en", "mr", "hi"):
        assert rx["ppe"][lang].strip() != ""
        assert rx["environmental_precautions"][lang].strip() != ""

    # 2. Viral disease (Tomato Mosaic Virus) -> no chemical cure / fungicides strictly blocked
    viral_res = client.post(
        "/api/v1/advisory/generate",
        json={
            "crop_name": "tomato",
            "predicted_disease": "Mosaic_virus",
            "confidence": 0.94,
            "temperature": 27.0,
            "humidity": 60.0,
            "preferred_language": "en",
        },
    )
    assert viral_res.status_code == 200
    v_data = viral_res.json()
    assert "viral" in v_data["pathogen_type"].lower() or "virus" in v_data["pathogen_type"].lower()
    for vrx in v_data["chemical_prescriptions"]:
        assert "fungicide" not in vrx["chemical_name"].lower()
        assert "vector" in vrx["target_disease_or_pest"].lower()
    if not v_data["chemical_prescriptions"]:
        assert v_data["is_chemical_permitted"] is False


# ---------------------------------------------------------------------------
# Scenario 18: Follow-up conversations & user correction
# ---------------------------------------------------------------------------
def test_18_followup_conversation_and_crop_correction(client: TestClient):
    """Scenario 18: Multi-turn follow-up context retention and explicit crop correction ('No, this is tomato')."""
    session_id = "test-master-followup-session-18"

    # Turn 1: Initial sugarcane rust inquiry
    r1 = client.post(
        "/api/v1/assistant/multimodal-chat",
        json={
            "session_id": session_id,
            "message": "My sugarcane leaves have orange rust pustules.",
            "crop": "sugarcane",
            "language": "en",
        },
    )
    assert r1.status_code == 200
    assert r1.json()["active_crop"] == "sugarcane"

    # Turn 2: Follow-up without repeating crop
    r2 = client.post(
        "/api/v1/assistant/multimodal-chat",
        json={
            "session_id": session_id,
            "message": "What is the approved dosage and PHI for this?",
            "language": "en",
        },
    )
    assert r2.status_code == 200
    assert r2.json()["active_crop"] == "sugarcane"

    # Turn 3: Explicit user correction to tomato
    r3 = client.post(
        "/api/v1/assistant/multimodal-chat",
        json={
            "session_id": session_id,
            "message": "No, this is tomato, not sugarcane. Tell me about early blight.",
            "language": "en",
        },
    )
    assert r3.status_code == 200
    d3 = r3.json()
    assert d3["active_crop"] == "tomato"
    assert "answering for **tomato**" in d3["reply"].lower()


# ---------------------------------------------------------------------------
# Scenario 19: Farmer memory (DB persistence, consent, recall, edit, clear)
# ---------------------------------------------------------------------------
def test_19_farmer_memory_and_threads_persistence(
    client: TestClient, auth_headers: Dict[str, str], test_user: User, db: Session
):
    """Scenario 19: Real DB persistence of ConversationThread, ConversationMessage, and consent-gated FarmerMemory."""
    session_id = "test-master-memory-session-19"
    chat_res = client.post(
        "/api/v1/assistant/multimodal-chat",
        headers=auth_headers,
        json={
            "session_id": session_id,
            "message": "My 4 acres Co 86032 sugarcane plot in Kolhapur has drip irrigation.",
            "language": "en",
            "save_memory": True,
        },
    )
    assert chat_res.status_code == 200

    # Verify DB rows exist directly
    thread = db.query(ConversationThread).filter(ConversationThread.session_id == session_id).first()
    assert thread is not None
    assert thread.user_id == test_user.id
    msgs = db.query(ConversationMessage).filter(ConversationMessage.thread_id == thread.id).all()
    assert len(msgs) == 2

    mem_row = db.query(FarmerMemory).filter(FarmerMemory.user_id == test_user.id).first()
    assert mem_row is not None
    assert mem_row.district == "Kolhapur"
    assert mem_row.farm_size_acres == 4.0
    assert mem_row.crop_variety == "Co 86032"
    assert mem_row.irrigation_system == "drip"

    # Recall via /threads and /memory endpoints
    threads_res = client.get("/api/v1/assistant/threads", headers=auth_headers)
    assert threads_res.status_code == 200
    assert any(t["session_id"] == session_id and t["message_count"] == 2 for t in threads_res.json())

    detail_res = client.get(f"/api/v1/assistant/threads/{session_id}", headers=auth_headers)
    assert detail_res.status_code == 200
    assert len(detail_res.json()["messages"]) == 2

    mem_res = client.get("/api/v1/assistant/memory", headers=auth_headers)
    assert mem_res.status_code == 200
    assert mem_res.json()["district"] == "Kolhapur"

    # Revoke consent -> subsequent chat must NOT overwrite memory
    rev_res = client.put(
        "/api/v1/assistant/memory",
        headers=auth_headers,
        json={"consent_granted": False},
    )
    assert rev_res.status_code == 200
    assert rev_res.json()["consent_granted"] is False

    client.post(
        "/api/v1/assistant/multimodal-chat",
        headers=auth_headers,
        json={
            "session_id": session_id,
            "message": "Now checking 9 acres in Nashik.",
            "save_memory": True,
        },
    )
    mem_after = client.get("/api/v1/assistant/memory", headers=auth_headers).json()
    assert mem_after["district"] == "Kolhapur"
    assert mem_after["farm_size_acres"] == 4.0

    # Clear memory
    clr_res = client.put("/api/v1/assistant/memory", headers=auth_headers, json={"clear_memory": True})
    assert clr_res.status_code == 200
    assert clr_res.json()["district"] is None
    assert clr_res.json()["farm_size_acres"] is None

    # Restore consent & district -> verify FarmerMemory.district fallback into weather tool on a fresh session
    client.put(
        "/api/v1/assistant/memory",
        headers=auth_headers,
        json={"consent_granted": True, "district": "Satara"},
    )
    fallback_res = client.post(
        "/api/v1/assistant/multimodal-chat",
        headers=auth_headers,
        json={
            "session_id": "test-master-memory-fallback-session-19",
            "message": "Should I spray fungicide today given the weather?",
            "crop": "sugarcane",
            "language": "en",
        },
    )
    assert fallback_res.status_code == 200
    fb_data = fallback_res.json()
    assert fb_data["weather_result"] is not None
    assert "satara" in fb_data["weather_result"]["location"].lower()

    # Delete authenticated FarmerMemory via DELETE /api/v1/assistant/memory
    del_res = client.delete("/api/v1/assistant/memory", headers=auth_headers)
    assert del_res.status_code == 200
    assert del_res.json() == {"deleted": True}
    assert db.query(FarmerMemory).filter(FarmerMemory.user_id == test_user.id).first() is None
    after_del = client.get("/api/v1/assistant/memory", headers=auth_headers)
    assert after_del.status_code == 200
    assert after_del.json()["district"] is None

    # Anonymous client_key DELETE /api/v1/assistant/memory flow
    anon_key = "anon-mem-delete-key-19"
    anon_put = client.put(
        f"/api/v1/assistant/memory?client_key={anon_key}",
        json={"district": "Nashik"},
    )
    assert anon_put.status_code == 200
    assert anon_put.json()["district"] == "Nashik"

    anon_del = client.delete(f"/api/v1/assistant/memory?client_key={anon_key}")
    assert anon_del.status_code == 200
    assert anon_del.json() == {"deleted": True}
    assert (
        db.query(FarmerMemory)
        .filter(FarmerMemory.client_session_key == anon_key, FarmerMemory.user_id.is_(None))
        .first()
        is None
    )


# ---------------------------------------------------------------------------
# Scenario 20: Yield estimation (ranges, assumptions, uncertainty, non-guarantee)
# ---------------------------------------------------------------------------
def test_20_yield_estimation_ranges_and_disclaimers(client: TestClient):
    """Scenario 20: Real yield service computes min/expected/max ranges, assumptions & non-guarantee disclaimer."""
    res = client.post(
        "/api/v1/yield/estimate",
        json={
            "crop_name": "sugarcane",
            "area_acres": 2.5,
            "variety": "Co 86032",
            "growth_stage": "grand_growth",
            "soil_type": "black_cotton",
            "irrigation_method": "drip",
            "disease_present": False,
            "preferred_language": "mr",
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["expected_yield_min"] < data["expected_yield_expected"] < data["expected_yield_max"]
    assert pytest.approx(data["total_expected_yield_expected"], rel=1e-2) == round(data["expected_yield_expected"] * 2.5, 2)
    assert len(data["assumptions"]) >= 2
    assert set(data["uncertainty_notes"].keys()) >= {"en", "mr", "hi"}
    assert set(data["non_guarantee_disclaimer"].keys()) >= {"en", "mr", "hi"}


# ---------------------------------------------------------------------------
# Scenario 21: Production expense calculation (all 12 categories, cost_per_acre, cost_per_unit)
# ---------------------------------------------------------------------------
def test_21_production_expense_calculation_12_categories(
    client: TestClient, auth_headers: Dict[str, str], test_farm: Farm, test_crop: CropCycle
):
    """Scenario 21: Real DB persistence across all 12 standardized categories & exact cost_per_acre / cost_per_unit."""
    assert len(ALL_EXPENSE_CATEGORIES) == 12
    amounts: Dict[str, float] = {
        cat.value: float((idx + 1) * 1000) for idx, cat in enumerate(ExpenseCategory)
    }
    expected_total = sum(amounts.values())  # 78,000 INR

    for cat_val, amt in amounts.items():
        r = client.post(
            "/api/v1/expenses",
            headers=auth_headers,
            json={
                "crop_name": "sugarcane",
                "category": cat_val,
                "amount_inr": amt,
                "farm_id": test_farm.id,
                "crop_cycle_id": test_crop.id,
            },
        )
        assert r.status_code == 201

    list_res = client.get(f"/api/v1/expenses?farm_id={test_farm.id}", headers=auth_headers)
    assert list_res.status_code == 200
    assert len(list_res.json()) == 12

    prof_res = client.post(
        "/api/v1/profitability/analyze",
        headers=auth_headers,
        json={
            "crop_name": "sugarcane",
            "area_acres": 2.0,
            "farm_id": test_farm.id,
            "crop_cycle_id": test_crop.id,
            "include_saved_expenses": True,
            "expected_yield_tonnes_per_acre": 39.0,
            "selling_price_per_tonne_inr": 3100.0,
        },
    )
    assert prof_res.status_code == 200
    pdata = prof_res.json()
    assert pdata["total_production_cost"]["value"] == expected_total
    assert pdata["total_production_cost"]["source_type"] == "farmer_entered"
    assert pdata["cost_per_acre"]["value"] == round(expected_total / 2.0, 2)
    # 2.0 acres * 39.0 tonnes/acre = 78.0 tonnes -> 78000 / 78 = 1000.0 INR/tonne
    assert pdata["cost_per_unit"]["value"] == 1000.0
    assert len(pdata["cost_breakdown_by_category"]) == 12


# ---------------------------------------------------------------------------
# Scenario 22: Profit and loss calculation (revenue, net profit, break-even, scenarios)
# ---------------------------------------------------------------------------
def test_22_profit_and_loss_breakeven_and_scenarios(
    client: TestClient, auth_headers: Dict[str, str]
):
    """Scenario 22: Exact gross revenue, net profit, loss case, break-even price, and scenario comparisons."""
    inline = [
        {"category": "seeds_planting_materials", "amount_inr": 20000.0},
        {"category": "fertilizers", "amount_inr": 15000.0},
        {"category": "labour", "amount_inr": 25000.0},
    ]  # total = 60,000 INR

    # Profit case: 1 acre * 30 t/acre = 30 t @ 3000/t -> revenue = 90,000, profit = +30,000, break-even = 2,000
    prof_res = client.post(
        "/api/v1/profitability/analyze",
        headers=auth_headers,
        json={
            "crop_name": "sugarcane",
            "area_acres": 1.0,
            "include_saved_expenses": False,
            "inline_expenses": inline,
            "expected_yield_tonnes_per_acre": 30.0,
            "selling_price_per_tonne_inr": 3000.0,
        },
    )
    assert prof_res.status_code == 200
    p = prof_res.json()
    assert p["gross_revenue"]["value"] == 90000.0
    assert p["net_profit"]["value"] == 30000.0
    assert p["break_even_selling_price"]["value"] == 2000.0
    assert len(p["yield_scenarios"]) == 3
    assert [s["tier"] for s in p["yield_scenarios"]] == ["conservative", "baseline", "optimistic"]
    assert len(p["scenario_comparisons"]) >= 2

    # Loss case: selling price 1500/t < break-even 2000/t -> revenue = 45,000, net loss = -15,000
    loss_res = client.post(
        "/api/v1/profitability/analyze",
        headers=auth_headers,
        json={
            "crop_name": "sugarcane",
            "area_acres": 1.0,
            "include_saved_expenses": False,
            "inline_expenses": inline,
            "expected_yield_tonnes_per_acre": 30.0,
            "selling_price_per_tonne_inr": 1500.0,
        },
    )
    assert loss_res.status_code == 200
    l_data = loss_res.json()
    assert l_data["gross_revenue"]["value"] == 45000.0
    assert l_data["net_profit"]["value"] == -15000.0


# ---------------------------------------------------------------------------
# Scenario 23: Voice interactions (MR/HI/EN voice_transcript + frontend STT/TTS helper check)
# ---------------------------------------------------------------------------
def test_23_voice_interactions_multilingual_and_frontend_stt_tts(
    client: TestClient, auth_headers: Dict[str, str], db: Session
):
    """Scenario 23: Real voice_transcript processing in MR/HI/EN + verifying frontend voiceAssistant.js exports."""
    cases = [
        ("mr", "उसावरील तांबडे कूज रोगाची लक्षणे काय आहेत?", "sugarcane"),
        ("hi", "प्याज में बैंगनी धब्बा रोग का नियंत्रण कैसे करें?", "onion"),
        ("en", "How to control early blight in tomato?", "tomato"),
    ]
    for idx, (lang, transcript, crop) in enumerate(cases):
        sid = f"test-voice-session-{idx}"
        res = client.post(
            "/api/v1/assistant/multimodal-chat",
            headers=auth_headers,
            json={
                "session_id": sid,
                "voice_transcript": transcript,
                "crop": crop,
                "language": lang,
            },
        )
        assert res.status_code == 200
        data = res.json()
        assert data["language"] == lang
        assert data["query"] == transcript
        assert len(data["reply"]) > 20

        thread = db.query(ConversationThread).filter(ConversationThread.session_id == sid).first()
        user_msg = (
            db.query(ConversationMessage)
            .filter(ConversationMessage.thread_id == thread.id, ConversationMessage.role == "user")
            .first()
        )
        assert user_msg is not None
        assert user_msg.attachments_json == [{"type": "voice"}]

    # Verify frontend voiceAssistant.js provides Indic STT & TTS exports for mr-IN, hi-IN, en-IN
    voice_js = _repo_root() / "frontend" / "src" / "utils" / "voiceAssistant.js"
    assert voice_js.exists()
    js_src = voice_js.read_text(encoding="utf-8")
    for symbol in (
        "export const getLangLocale",
        "export const isSpeechRecognitionSupported",
        "export class IndicSpeechRecognizer",
        "export const cleanTextForSpeech",
        "export const speakAgronomicText",
        "export const stopAgronomicSpeech",
        "export const isSpeaking",
        "'mr-IN'",
        "'hi-IN'",
        "'en-IN'",
    ):
        assert symbol in js_src


# ---------------------------------------------------------------------------
# Scenario 24: Expert referrals, feedback segregation, monitoring & approved dataset export
# ---------------------------------------------------------------------------
def test_24_expert_referrals_feedback_segregation_and_monitoring(
    client: TestClient,
    auth_headers: Dict[str, str],
    expert_headers: Dict[str, str],
    test_user: User,
    test_crop: CropCycle,
    db: Session,
):
    """Scenario 24: Expert review lifecycle, segregated FarmerFeedback, monitoring & approved dataset export."""
    diag = Diagnosis(
        user_id=test_user.id,
        crop_cycle_id=test_crop.id,
        image_path="diagnostics/2026-11/sample.jpg",
        image_filename="sample.jpg",
        image_hash="hash_master_24",
        crop_name="sugarcane",
        disease_name_en="RedRot",
        disease_name_mr="तांबडे कूज",
        pathogen_type="Fungal",
        confidence=0.68,
        status=DiagnosisStatus.COMPLETED,
    )
    db.add(diag)
    db.commit()
    db.refresh(diag)

    # 1. Farmer requests expert review
    req_res = client.post(
        "/api/v1/experts/request-review",
        headers=auth_headers,
        json={"diagnosis_id": diag.id, "farmer_notes": "Please verify red rot symptoms."},
    )
    assert req_res.status_code == 200
    review_id = req_res.json()["id"]
    assert req_res.json()["status"] == "PENDING"

    # 2. Farmer submits field outcome feedback (strictly unverified & segregated)
    fb_res = client.post(
        "/api/v1/experts/feedback",
        headers=auth_headers,
        json={
            "diagnosis_id": diag.id,
            "crop_name": "sugarcane",
            "rating": 5,
            "treatment_outcome": TreatmentOutcome.IMPROVED.value,
            "feedback_text": "Crop recovered after rogueing and drainage.",
        },
    )
    assert fb_res.status_code == 201
    assert fb_res.json()["is_verified_by_expert"] is False

    # Farmer cannot access expert-only endpoints
    assert client.get("/api/v1/experts/pending-reviews", headers=auth_headers).status_code == 403
    assert client.get("/api/v1/experts/monitoring", headers=auth_headers).status_code == 403
    assert client.get("/api/v1/experts/approved-dataset", headers=auth_headers).status_code == 403

    # 3. Expert views pending reviews and submits correction (immutable once finalized)
    pend_res = client.get("/api/v1/experts/pending-reviews", headers=expert_headers)
    assert pend_res.status_code == 200
    assert any(r["id"] == review_id for r in pend_res.json())

    sub_res = client.post(
        f"/api/v1/experts/reviews/{review_id}/submit",
        headers=expert_headers,
        json={
            "is_agreement": False,
            "corrected_disease_en": "Rust",
            "corrected_disease_mr": "तांबेरा",
            "pathogen_type": "Fungal",
            "expert_notes": "Pustules confirm common rust rather than red rot.",
        },
    )
    assert sub_res.status_code == 200
    assert sub_res.json()["status"] == "CORRECTED"

    # Immutability: second submission returns 409
    dup_res = client.post(
        f"/api/v1/experts/reviews/{review_id}/submit",
        headers=expert_headers,
        json={"is_agreement": True},
    )
    assert dup_res.status_code == 409

    # Notification dispatched to farmer
    notif = db.query(Notification).filter(Notification.user_id == test_user.id).first()
    assert notif is not None

    # 4. Monitoring & approved dataset export exclude unverified FarmerFeedback
    mon_res = client.get("/api/v1/experts/monitoring", headers=expert_headers)
    assert mon_res.status_code == 200
    mon = mon_res.json()
    assert mon["corrected_count"] == 1
    assert mon["farmer_feedback_segregation"]["unverified_feedback_count"] == 1
    assert mon["farmer_feedback_segregation"]["training_eligible"] is False

    exp_res = client.get("/api/v1/experts/approved-dataset", headers=expert_headers)
    assert exp_res.status_code == 200
    exp = exp_res.json()
    assert exp["excludes_unverified_farmer_feedback"] is True
    assert exp["total_approved_records"] == 1
    assert exp["records"][0]["approved_label"] == "Rust"


# ---------------------------------------------------------------------------
# Scenario 25: Security and data privacy
# ---------------------------------------------------------------------------
def test_25_security_and_data_privacy(
    client: TestClient,
    test_user: User,
    other_user: User,
    test_farm: Farm,
    test_crop: CropCycle,
    auth_headers: Dict[str, str],
    other_auth_headers: Dict[str, str],
    monkeypatch,
):
    """Scenario 25: Role forced to FARMER, rate-limit bypass disabled outside testing, IDOR blocked, EXIF stripped."""
    # 1. Public registration strictly forces FARMER even if ADMIN/EXPERT role is injected
    reg_res = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Privilege Escalation Probe",
            "email": "probe_farmer@example.com",
            "password": "StrongPassword123",
            "preferred_language": "mr",
            "role": "ADMIN",
        },
    )
    assert reg_res.status_code == 201
    assert reg_res.json()["role"] == "FARMER"

    # 2. X-Test-Bypass-Rate-Limit disabled outside 'testing' environment
    limiter = SlidingWindowRateLimiter(max_requests=1, window_seconds=60)
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")

    class _DummyClient:
        host = "10.0.0.99"

    class _DummyRequest:
        client = _DummyClient()
        headers = {"X-Test-Bypass-Rate-Limit": "1"}

    limiter.check(_DummyRequest())
    with pytest.raises(Exception) as exc_info:
        limiter.check(_DummyRequest())
    assert getattr(exc_info.value, "status_code", None) == 429

    # Restore testing environment
    monkeypatch.setattr(settings, "ENVIRONMENT", "testing")

    # 3. IDOR protection on farm_id, diagnosis_id, and conversation threads
    assert client.get(f"/api/v1/farms/{test_farm.id}", headers=other_auth_headers).status_code == 403

    # Upload an image with EXIF GPS/Camera tags as test_user -> verify EXIF stripped on disk
    leaf_bytes = _make_textured_leaf_bytes()
    with Image.open(io.BytesIO(leaf_bytes)) as src_img:
        exif = Image.Exif()
        exif[0x010F] = "SecretPhoneCorp"  # Make
        exif[0x0110] = "FieldCam-GPS-Pro"  # Model
        exif_buf = io.BytesIO()
        src_img.save(exif_buf, format="JPEG", quality=92, exif=exif.tobytes())
        exif_jpeg = exif_buf.getvalue()

    diag_res = client.post(
        f"/api/v1/crops/{test_crop.id}/diagnoses",
        headers=auth_headers,
        files={"file": ("gps_leaf.jpg", exif_jpeg, "image/jpeg")},
        data={"generate_gradcam": "false"},
    )
    assert diag_res.status_code == 201
    diag_data = diag_res.json()
    diag_id = diag_data["id"]

    # Verify saved upload file on disk has zero EXIF metadata
    saved_path = Path(settings.UPLOAD_DIR) / diag_data["image_path"]
    assert saved_path.exists()
    with Image.open(saved_path) as saved_img:
        assert len(saved_img.getexif()) == 0
        assert "exif" not in saved_img.info

    # IDOR: other_user blocked from accessing test_user's diagnosis, farm context, or thread
    assert client.get(f"/api/v1/diagnostics/{diag_id}", headers=other_auth_headers).status_code == 403
    assert client.post(
        "/api/v1/assistant/multimodal-chat",
        headers=other_auth_headers,
        json={"message": "Show farm info", "farm_id": test_farm.id},
    ).status_code == 403
    assert client.post(
        "/api/v1/assistant/multimodal-chat",
        headers=other_auth_headers,
        json={"message": "Show diag info", "diagnosis_id": diag_id},
    ).status_code == 403

    client.post(
        "/api/v1/assistant/multimodal-chat",
        headers=auth_headers,
        json={"session_id": "private-owner-thread-25", "message": "My sugarcane note"},
    )
    assert client.get("/api/v1/assistant/threads/private-owner-thread-25", headers=other_auth_headers).status_code == 403
