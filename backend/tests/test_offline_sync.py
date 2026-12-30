"""
Comprehensive Unit & Integration Tests for Offline Sync Ingestion & Telemetry
=============================================================================
Verifies:
  1. Multi-crop health prediction endpoint with offline queued sync payload:
     - Accepts 'image' alias alongside 'file'.
     - Accepts 'crop_name' alias alongside 'crop_type'.
     - Accepts 'captured_at' offline timestamp and returns it in response.
     - Confirms 'is_offline_synced' flag is True when captured_at is provided.
  2. Offline sync without captured_at (standard live upload):
     - Confirms 'is_offline_synced' is False.
  3. Validation constraints preserved for corrupted/empty payloads.
"""

import io
import numpy as np
import pytest
from PIL import Image
from httpx import AsyncClient, ASGITransport
from app.main import app


def create_test_leaf_image(width=224, height=224, color=(40, 160, 40)):
    """Generates a textured green leaf image in memory passing 7-step quality checks."""
    x = np.linspace(0, 1, width)
    y = np.linspace(0, 1, height)
    xx, yy = np.meshgrid(x, y)
    wave = 0.5 + 0.5 * np.sin(yy * 40.0) * np.cos(xx * 20.0)
    arr = np.zeros((height, width, 3), dtype=np.uint8)
    arr[..., 0] = np.clip((color[0] - 10) + 25 * wave, 0, 255).astype(np.uint8)
    arr[..., 1] = np.clip((color[1] - 40) + 55 * wave, 0, 255).astype(np.uint8)
    arr[..., 2] = np.clip((color[2] - 15) + 20 * wave, 0, 255).astype(np.uint8)
    mid_y = height // 2
    arr[max(0, mid_y - 4):min(height, mid_y + 4), 10:max(12, width - 10)] = [145, 195, 85]
    for offset in range(20, max(21, width - 14), 24):
        arr[max(0, mid_y - 72):mid_y - 4, offset:offset + 2] = [140, 185, 80]
        arr[mid_y + 4:min(height, mid_y + 76), offset:offset + 2] = [140, 185, 80]
    buf = io.BytesIO()
    img = Image.fromarray(arr)
    img.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


@pytest.mark.anyio
async def test_offline_sync_with_captured_at_timestamp():
    transport = ASGITransport(app=app)
    img_bytes = create_test_leaf_image()

    offline_timestamp = "2026-11-09T18:30:00.000Z"

    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        files = {"image": ("field_offline_capture.jpg", img_bytes, "image/jpeg")}
        data = {
            "crop_name": "tomato",
            "district": "Pune",
            "captured_at": offline_timestamp
        }

        resp = await ac.post("/api/crop-health/predict", files=files, data=data)
        assert resp.status_code == 200
        result = resp.json()

        assert result["crop_type"] == "tomato"
        assert result["captured_at"] == offline_timestamp
        assert result["is_offline_synced"] is True
        assert "predicted_disease" in result
        assert "combined_assessment" in result
        assert "advisory_recommendations" in result


@pytest.mark.anyio
async def test_live_prediction_without_offline_timestamp():
    transport = ASGITransport(app=app)
    img_bytes = create_test_leaf_image()

    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        files = {"file": ("live_scan.jpg", img_bytes, "image/jpeg")}
        data = {
            "crop_type": "sugarcane",
            "district": "Kolhapur"
        }

        resp = await ac.post("/api/crop-health/predict", files=files, data=data)
        assert resp.status_code == 200
        result = resp.json()

        assert result["crop_type"] == "sugarcane"
        assert result["captured_at"] is None
        assert result["is_offline_synced"] is False


@pytest.mark.anyio
async def test_offline_sync_auto_crop_detection():
    transport = ASGITransport(app=app)
    img_bytes = create_test_leaf_image()

    offline_timestamp = "2026-11-09T19:15:00.000Z"

    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        files = {"image": ("unknown_crop_capture.jpg", img_bytes, "image/jpeg")}
        data = {
            "crop_name": "auto",
            "district": "Nashik",
            "captured_at": offline_timestamp
        }

        resp = await ac.post("/api/crop-health/predict", files=files, data=data)
        assert resp.status_code == 200
        result = resp.json()

        assert result["crop_type"] in ["sugarcane", "tomato", "onion", "soybean"]
        assert result["captured_at"] == offline_timestamp
        assert result["is_offline_synced"] is True


@pytest.mark.anyio
async def test_offline_sync_empty_file_rejected():
    transport = ASGITransport(app=app)

    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        files = {"image": ("corrupted.jpg", b"", "image/jpeg")}
        data = {"crop_name": "onion"}

        resp = await ac.post("/api/crop-health/predict", files=files, data=data)
        assert resp.status_code == 400
        assert "empty" in resp.json()["detail"].lower()


def test_sync_push_persists_diagnoses_and_deduplicates(client, auth_headers, test_user, test_crop, db):
    from app.models.diagnosis import Diagnosis
    from app.models.audit_log import AuditLog

    payload = {
        "client_timestamp": "2026-11-26T10:00:00Z",
        "device_id": "pwa-pixel-7",
        "diagnoses": [
            {
                "client_id": "offline-uuid-001",
                "crop": "Sugarcane",
                "disease_prediction": "RedRot",
                "confidence": 0.87,
                "notes": "Captured offline in field",
                "captured_at": "2026-11-26T09:55:00Z",
            }
        ],
    }

    res1 = client.post("/api/v1/sync/push", json=payload, headers=auth_headers)
    assert res1.status_code == 200
    body1 = res1.json()
    assert body1["status"] == "success"
    assert body1["synced_count"] == 1
    assert body1["conflicts"] == []

    # Verify DB persistence
    persisted = db.query(Diagnosis).filter(Diagnosis.user_id == test_user.id).all()
    assert len(persisted) == 1
    assert persisted[0].disease_name_en == "RedRot"
    assert "[offline_client_id:offline-uuid-001]" in persisted[0].notes

    # Verify AuditLog uses target_type / target_id properly
    audit = db.query(AuditLog).filter(AuditLog.action == "OFFLINE_SYNC_PUSH").first()
    assert audit is not None
    assert audit.target_type == "SYNC_BATCH"
    assert audit.target_id == "device_pwa-pixel-7"

    # Second push with same client_id must deduplicate cleanly
    res2 = client.post("/api/v1/sync/push", json=payload, headers=auth_headers)
    assert res2.status_code == 200
    body2 = res2.json()
    assert body2["synced_count"] == 0
    assert len(body2["conflicts"]) == 1
    assert body2["conflicts"][0]["resolution"] == "kept_existing"
    assert db.query(Diagnosis).filter(Diagnosis.user_id == test_user.id).count() == 1


def test_inactive_user_blocked_on_sync(client, auth_headers, test_user, db):
    test_user.is_active = False
    db.commit()

    assert client.get("/api/v1/sync/pull", headers=auth_headers).status_code == 403
    assert client.post(
        "/api/v1/sync/push",
        json={"client_timestamp": "2026-11-26T10:00:00Z", "diagnoses": []},
        headers=auth_headers,
    ).status_code == 403

