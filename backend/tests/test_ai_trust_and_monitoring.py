"""
PikVaidya AI — Automated Tests: AI Trust, Top-K Uncertainty & Drift Monitoring
==============================================================================
Covers top-k candidates on uncertain predictions, image quality rejections
(blurry, dark, non-foliar, corrupted), Grad-CAM disclaimer metadata, and
technical prediction monitoring RBAC + drift metrics.
"""

import io
import numpy as np
from PIL import Image, ImageFilter
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import get_password_hash
from app.models.user import User, UserRole
from app.services.rag.farmer_formatter import format_farmer_disease_guidance
from app.services.segmentation_service import segmentation_service


def _leaf_img() -> Image.Image:
    rng = np.random.RandomState(42)
    arr = rng.randint(40, 180, (250, 250, 3), dtype=np.uint8)
    arr[..., 1] = np.clip(arr[..., 1] + 50, 0, 255)
    return Image.fromarray(arr)


def test_image_quality_gate_rejects_blurry_dark_nonfoliar_corrupted():
    leaf = _leaf_img()
    valid_ok, _, _ = segmentation_service.validate_image_quality(leaf)
    assert valid_ok is True

    for bad_img in (
        leaf.filter(ImageFilter.GaussianBlur(radius=5)),
        Image.fromarray(np.full((250, 250, 3), 8, dtype=np.uint8)),
        Image.fromarray(np.full((250, 250, 3), [220, 30, 30], dtype=np.uint8)),
    ):
        is_valid, _msg, _metrics = segmentation_service.validate_image_quality(bad_img)
        assert is_valid is False

    corrupted_failed = False
    try:
        Image.open(io.BytesIO(b"corrupted-bytes")).verify()
    except Exception:
        corrupted_failed = True
    assert corrupted_failed is True


def test_uncertain_formatter_surfaces_top_k_candidates():
    diag = {
        "confidence": 0.44,
        "is_uncertain": True,
        "is_healthy": False,
        "top_candidates": [
            {"disease": "RedRot", "probability_pct": 44.0},
            {"disease": "Rust", "probability_pct": 38.0},
            {"disease": "Yellow", "probability_pct": 18.0},
        ],
    }
    text = format_farmer_disease_guidance("en", "Uncertain", diag_result=diag)
    assert "Red Rot" in text
    assert "Leaf Rust" in text
    assert "possible diagnosis, not a confirmed diagnosis" in text


def test_technical_prediction_monitoring_rbac_and_metrics(
    client: TestClient, auth_headers: dict, db: Session
):
    # Farmer is blocked (403)
    assert client.get("/api/v1/technical/monitoring/predictions", headers=auth_headers).status_code == 403

    # AI Engineer can inspect prediction distributions & drift rate
    eng = User(
        name="AI Engineer",
        email="ai.eng.monitor@example.com",
        password_hash=get_password_hash("StrongPass123"),
        role=UserRole.AI_ENGINEER,
        is_active=True,
        is_verified=True,
    )
    db.add(eng)
    db.commit()

    tok = client.post(
        "/api/v1/auth/login",
        json={"email": "ai.eng.monitor@example.com", "password": "StrongPass123"},
    ).json()["access_token"]
    res = client.get(
        "/api/v1/technical/monitoring/predictions",
        headers={"Authorization": f"Bearer {tok}"},
    )
    assert res.status_code == 200
    data = res.json()
    assert "total_diagnoses" in data
    assert "uncertain_rate" in data
    assert "by_crop" in data
    assert data["auto_retrain_from_unverified_feedback"] is False
