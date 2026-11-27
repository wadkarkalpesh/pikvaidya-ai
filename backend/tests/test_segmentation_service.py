import io
import pytest
from PIL import Image
import numpy as np
from fastapi.testclient import TestClient

from app.models.diagnosis import DiagnosisSeverity
from app.services.segmentation_service import segmentation_service
from app.core.rate_limit import SlidingWindowRateLimiter


def test_validate_foliar_quality_valid_foliage():
    # Create green foliar image (ForestGreen)
    img = Image.new("RGB", (100, 100), color=(34, 139, 34))
    is_valid, cov, msg = segmentation_service.validate_foliar_quality(img)
    assert is_valid is True
    assert cov > 0.5
    assert "Valid foliar vegetation" in msg


def test_validate_foliar_quality_non_leaf_rejection():
    # Pure white
    white_img = Image.new("RGB", (100, 100), color=(255, 255, 255))
    is_valid, cov, msg = segmentation_service.validate_foliar_quality(white_img)
    assert is_valid is False
    assert cov < 0.05
    assert "below the minimum required threshold" in msg

    # Pure blue (e.g. sky / vehicle)
    blue_img = Image.new("RGB", (100, 100), color=(0, 0, 255))
    is_valid, cov, msg = segmentation_service.validate_foliar_quality(blue_img)
    assert is_valid is False
    assert cov < 0.05


def test_estimate_foliar_severity_healthy():
    img = Image.new("RGB", (100, 100), color=(34, 139, 34))
    sev, area = segmentation_service.estimate_foliar_severity(img, "Healthy")
    assert sev == DiagnosisSeverity.HEALTHY
    assert area == 0.0


def test_estimate_foliar_severity_diseased():
    # Create an image with green background and reddish necrotic lesion
    arr = np.zeros((100, 100, 3), dtype=np.uint8)
    # 70% foliage (green)
    arr[:, :, 0] = 50
    arr[:, :, 1] = 160
    arr[:, :, 2] = 40
    # 30% necrotic lesion (reddish-brown)
    arr[0:30, 0:100, 0] = 180
    arr[0:30, 0:100, 1] = 40
    arr[0:30, 0:100, 2] = 30

    img = Image.fromarray(arr)
    sev, area = segmentation_service.estimate_foliar_severity(img, "RedRot", crop="sugarcane")
    assert sev in [DiagnosisSeverity.MODERATE, DiagnosisSeverity.SEVERE]
    assert area is not None
    assert area > 10.0


def test_estimate_foliar_severity_tomato_healthy():
    img = Image.new("RGB", (100, 100), color=(34, 139, 34))
    sev, area = segmentation_service.estimate_foliar_severity(img, "Tomato___healthy", crop="tomato")
    assert sev == DiagnosisSeverity.HEALTHY
    assert area == 0.0


def test_estimate_foliar_severity_tomato_diseases():
    # Synthetic leaf image with 30% necrotic/chlorotic lesion
    arr = np.zeros((100, 100, 3), dtype=np.uint8)
    # Healthy green tissue
    arr[:, :, 0] = 45
    arr[:, :, 1] = 150
    arr[:, :, 2] = 40
    # 30% dark necrotic lesion
    arr[0:30, 0:100, 0] = 30
    arr[0:30, 0:100, 1] = 25
    arr[0:30, 0:100, 2] = 20

    img = Image.fromarray(arr)
    for disease_class in ["Tomato___Early_blight", "Tomato___Late_blight", "Tomato___Bacterial_spot"]:
        sev, area = segmentation_service.estimate_foliar_severity(img, disease_class, crop="tomato")
        assert sev in [DiagnosisSeverity.MODERATE, DiagnosisSeverity.SEVERE]
        assert area is not None
        assert area >= 10.0


def test_rate_limiter_throttling():
    limiter = SlidingWindowRateLimiter(max_requests=3, window_seconds=60)
    client_ip = "192.168.1.100"

    assert limiter.is_allowed(client_ip) is True
    assert limiter.is_allowed(client_ip) is True
    assert limiter.is_allowed(client_ip) is True
    # 4th request within window must be rejected
    assert limiter.is_allowed(client_ip) is False


def test_predict_endpoint_rejects_non_leaf_image(client: TestClient):
    # Uploading a textured non-leaf blue/red image (224x224) should trigger HTTP 400 foliar rejection
    rng = np.random.RandomState(7)
    arr = rng.randint(50, 200, (224, 224, 3), dtype=np.uint8)
    arr[..., 1] = rng.randint(10, 40, (224, 224))  # suppress green channel
    non_leaf_img = Image.fromarray(arr)
    buf = io.BytesIO()
    non_leaf_img.save(buf, format="JPEG", quality=92)
    non_leaf_bytes = buf.getvalue()

    files = {"file": ("non_leaf.jpg", non_leaf_bytes, "image/jpeg")}
    response = client.post("/api/v1/diagnose/predict", files=files, data={"crop": "sugarcane"})
    assert response.status_code == 400
    assert "below the minimum required threshold" in response.json()["detail"]


def test_validate_image_quality_structured_metrics():
    """Verifies structured quality metrics and rejection categories."""
    # 1. Blurry image (Gaussian blur on textured leaf)
    from PIL import ImageFilter
    x = np.linspace(0, 1, 256)
    y = np.linspace(0, 1, 256)
    xx, yy = np.meshgrid(x, y)
    wave = 0.5 + 0.5 * np.sin(yy * 40.0) * np.cos(xx * 20.0)
    arr = np.zeros((256, 256, 3), dtype=np.uint8)
    arr[..., 0] = (30 + 25 * wave).astype(np.uint8)
    arr[..., 1] = (120 + 55 * wave).astype(np.uint8)
    arr[..., 2] = (25 + 20 * wave).astype(np.uint8)
    arr[124:132, 10:246] = [145, 195, 85]
    for offset in range(20, 240, 24):
        arr[40:124, offset:offset + 2] = [140, 185, 80]
        arr[132:216, offset:offset + 2] = [140, 185, 80]
    sharp_leaf = Image.fromarray(arr)
    ok, _, metrics = segmentation_service.validate_image_quality(sharp_leaf)
    assert ok is True
    assert metrics["rejection_category"] == "ok"
    assert metrics["exg_ratio"] > 0.04
    assert metrics["edge_density"] > 0.0

    blurry_leaf = sharp_leaf.filter(ImageFilter.GaussianBlur(radius=4))
    ok_b, _, metrics_b = segmentation_service.validate_image_quality(blurry_leaf)
    assert ok_b is False
    assert metrics_b["rejection_category"] == "blurry"


def test_predict_endpoint_returns_foliar_segmentation_details(
    client: TestClient, sample_jpeg_bytes: bytes
):
    files = {"file": ("leaf.jpg", sample_jpeg_bytes, "image/jpeg")}
    response = client.post(
        "/api/v1/diagnose/predict",
        files=files,
        data={"crop": "sugarcane", "generate_gradcam": "false"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert "foliar_segmentation" in payload["details"]
    foliar_data = payload["details"]["foliar_segmentation"]
    assert "foliar_coverage_ratio" in foliar_data
    assert "empirical_affected_area_percentage" in foliar_data
    assert "empirical_severity" in foliar_data
    assert "severity_estimation_status" in foliar_data
    # Unvalidated disease severity percentages must never be fabricated
    if "healthy" not in payload["predicted_class"].lower():
        assert foliar_data["empirical_affected_area_percentage"] is None
        assert foliar_data["empirical_severity"] == "UNAVAILABLE"
        assert foliar_data["severity_estimation_status"] == "UNVALIDATED_NO_SEGMENTATION_MASKS"

