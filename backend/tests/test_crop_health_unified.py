"""
PikVaidya AI — Unified Multi-Crop Health Prediction Automated Test Suite
=======================================================================
Validates the unified multi-crop interface, automated foliar crop routing,
epidemiological pathogen coverage across all 3 crops (Sugarcane, Tomato, Onion),
calibrated Bayesian evidence fusion, non-override constraints, and REST API contracts.
"""

import io
import os
import pytest
from PIL import Image
from fastapi.testclient import TestClient

from app.main import app
from app.services.model_service import model_service
from app.services.crop_detector import crop_detector
from app.services.weather.crop_health_risk import weather_crop_health_risk_engine
from app.schemas.multimodal import (
    AgriculturalContextInput,
    HistoricalWeatherProfile,
    HistoricalWindowMetrics,
    CropGrowthStage,
    SoilType,
    IrrigationMethod,
)


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def dummy_leaf_image_bytes():
    """Generates a textured synthetic green foliar test image passing quality & OOD gates."""
    import numpy as np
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
    img = Image.fromarray(arr)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


@pytest.fixture
def mock_weather_profile():
    """Generates a standard 14-day weather profile for testing."""
    def _make_window(hours, temp, rain, rh):
        return HistoricalWindowMetrics(
            window_hours=hours,
            temp_avg_c=temp,
            temp_max_c=temp + 4.0,
            temp_min_c=temp - 4.0,
            temp_diurnal_range_c=8.0,
            humidity_avg_pct=rh,
            humidity_min_pct=rh - 20.0,
            humidity_max_pct=min(100.0, rh + 10.0),
            high_humidity_hours=40 if rh >= 75 else 10,
            saturation_humidity_hours=20 if rh >= 85 else 2,
            rainfall_total_mm=rain,
            rainy_days_count=3 if rain > 10 else 0,
            consecutive_rainy_days=2 if rain > 10 else 0,
            rainfall_frequency=0.4 if rain > 10 else 0.0,
            wind_speed_avg_kmh=12.0,
            wind_gust_max_kmh=20.0,
            cloud_cover_avg_pct=60.0,
            soil_moisture_avg_pct=28.0,
            soil_moisture_trend="STABLE",
            soil_temp_avg_c=temp - 1.0,
            growing_degree_days=110.0,
        )

    return HistoricalWeatherProfile(
        latitude=18.52,
        longitude=73.85,
        location_name="Pune",
        resolved_at="2026-11-09T12:00:00Z",
        data_source="test-provider",
        data_completeness_pct=100.0,
        window_24h=_make_window(24, 26.0, 0.0, 72.0),
        window_3d=_make_window(72, 25.5, 12.0, 78.0),
        window_7d=_make_window(168, 25.0, 35.0, 80.0),
        window_14d=_make_window(336, 26.0, 55.0, 76.0),
    )


def test_crop_registry_completeness():
    """Verifies that all three target crops are properly registered in ModelServingService."""
    assert "sugarcane" in model_service.CROP_REGISTRY
    assert "tomato" in model_service.CROP_REGISTRY
    assert "onion" in model_service.CROP_REGISTRY


def test_epidemiological_coverage_sugarcane(mock_weather_profile):
    """Verifies all 5 sugarcane disease classes have active epidemiological models."""
    context = AgriculturalContextInput(crop_name="sugarcane")
    risk_summary = weather_crop_health_risk_engine.evaluate_weather_risk(
        crop_name="sugarcane", profile=mock_weather_profile, context=context
    )
    profile_ids = {d.disease_id for d in risk_summary.disease_conduciveness_profile}
    
    assert "RedRot" in profile_ids
    assert "Rust" in profile_ids
    assert "Mosaic" in profile_ids
    assert "Yellow" in profile_ids
    assert "Healthy" in profile_ids


def test_epidemiological_coverage_tomato(mock_weather_profile):
    """Verifies all 10 tomato disease classes have active epidemiological models."""
    context = AgriculturalContextInput(crop_name="tomato")
    risk_summary = weather_crop_health_risk_engine.evaluate_weather_risk(
        crop_name="tomato", profile=mock_weather_profile, context=context
    )
    profile_ids = {d.disease_id for d in risk_summary.disease_conduciveness_profile}
    
    expected_classes = {
        "Early_blight", "Late_blight", "Bacterial_spot", "Yellow_Leaf_Curl_Virus",
        "Septoria_leaf_spot", "Leaf_Mold", "Spider_mites", "Target_Spot",
        "Mosaic_virus", "Healthy"
    }
    for cls in expected_classes:
        assert cls in profile_ids, f"Missing epidemiological model for tomato class '{cls}'"


def test_epidemiological_coverage_onion(mock_weather_profile):
    """Verifies all 4 onion disease classes have active epidemiological models."""
    context = AgriculturalContextInput(crop_name="onion")
    risk_summary = weather_crop_health_risk_engine.evaluate_weather_risk(
        crop_name="onion", profile=mock_weather_profile, context=context
    )
    profile_ids = {d.disease_id for d in risk_summary.disease_conduciveness_profile}
    
    assert "Purple_blotch" in profile_ids
    assert "Stemphylium_blight" in profile_ids
    assert "Iris_yellow_virus" in profile_ids
    assert "Healthy" in profile_ids


def test_unified_api_predict_explicit_crop(client, dummy_leaf_image_bytes):
    """Tests POST /api/crop-health/predict with explicitly selected crop."""
    files = {"file": ("test_leaf.jpg", dummy_leaf_image_bytes, "image/jpeg")}
    data = {
        "crop_type": "onion",
        "latitude": 19.99,
        "longitude": 73.78,
        "district": "Nashik",
        "growth_stage": "bulb_development",
    }
    res = client.post("/api/crop-health/predict", files=files, data=data)
    assert res.status_code == 200, res.text
    
    json_data = res.json()
    assert json_data["crop_type"] == "onion"
    assert json_data["crop_detection_method"] == "explicit_user_selection"
    assert "predicted_disease" in json_data
    assert "model_confidence" in json_data
    assert "weather_summary" in json_data
    assert "environmental_risk" in json_data
    assert "combined_assessment" in json_data
    assert "advisory_recommendations" in json_data
    assert "timestamp" in json_data
    assert "data_source" in json_data


def test_unified_api_predict_auto_crop(client, dummy_leaf_image_bytes):
    """Tests POST /api/crop-health/predict with auto crop identification."""
    files = {"file": ("test_leaf.jpg", dummy_leaf_image_bytes, "image/jpeg")}
    data = {
        "crop_type": "auto",
        "latitude": 18.52,
        "longitude": 73.85,
        "district": "Pune",
    }
    res = client.post("/api/crop-health/predict", files=files, data=data)
    assert res.status_code == 200, res.text
    
    json_data = res.json()
    assert json_data["crop_type"] in ("sugarcane", "tomato", "onion", "soybean")
    assert json_data["crop_detection_method"] == "auto_detected_classifier"
    assert "predicted_disease" in json_data
    assert json_data["model_confidence"] > 0.0


def test_versioned_crop_health_endpoint_alias(client, dummy_leaf_image_bytes):
    """Tests POST /api/v1/crop-health/predict route alias."""
    files = {"file": ("test_leaf.jpg", dummy_leaf_image_bytes, "image/jpeg")}
    data = {"crop_type": "tomato"}
    res = client.post("/api/v1/crop-health/predict", files=files, data=data)
    assert res.status_code == 200, res.text
    assert res.json()["crop_type"] == "tomato"


def test_unified_api_rejects_blurry_and_dark_images_422(client, dummy_leaf_image_bytes):
    """Verifies Step 2 quality gate rejects blurry and dark images with HTTP 422 + rejection_category."""
    from PIL import ImageFilter

    # 1. Blurry
    sharp = Image.open(io.BytesIO(dummy_leaf_image_bytes))
    blurry = sharp.filter(ImageFilter.GaussianBlur(radius=4))
    b_buf = io.BytesIO()
    blurry.save(b_buf, format="JPEG")
    res_blur = client.post(
        "/api/crop-health/predict",
        files={"file": ("blur.jpg", b_buf.getvalue(), "image/jpeg")},
        data={"crop_type": "sugarcane"},
    )
    assert res_blur.status_code == 422
    assert res_blur.json()["detail"]["rejection_category"] == "blurry"

    # 2. Dark
    dark = Image.new("RGB", (256, 256), color=(5, 10, 5))
    d_buf = io.BytesIO()
    dark.save(d_buf, format="JPEG")
    res_dark = client.post(
        "/api/crop-health/predict",
        files={"file": ("dark.jpg", d_buf.getvalue(), "image/jpeg")},
        data={"crop_type": "sugarcane"},
    )
    assert res_dark.status_code == 422
    assert res_dark.json()["detail"]["rejection_category"] == "dark"


def test_unified_api_rejects_ood_auto_crop_and_unsupported_crop(client, dummy_leaf_image_bytes, monkeypatch):
    """Verifies OOD auto-crop rejection (422) and explicit unsupported crop rejection (400)."""
    # 1. Explicit unsupported crop
    res_unsup = client.post(
        "/api/crop-health/predict",
        files={"file": ("cotton.jpg", dummy_leaf_image_bytes, "image/jpeg")},
        data={"crop_type": "cotton"},
    )
    assert res_unsup.status_code == 400
    assert "sugarcane" in res_unsup.json()["detail"].lower()

    # 2. OOD auto-crop rejection (mock high entropy / OOD detector result)
    monkeypatch.setattr(
        crop_detector,
        "identify_crop_with_ood",
        lambda *args, **kwargs: {
            "crop": "unknown",
            "is_supported": False,
            "is_ood": True,
            "confidence": 0.38,
            "normalized_entropy": 0.96,
            "margin": 0.04,
            "scores": {"sugarcane": 0.38, "tomato": 0.34, "onion": 0.28},
            "reason": "confidence 38.00% < threshold 55%",
        },
    )
    res_ood = client.post(
        "/api/crop-health/predict",
        files={"file": ("weed.jpg", dummy_leaf_image_bytes, "image/jpeg")},
        data={"crop_type": "auto"},
    )
    assert res_ood.status_code == 422
    assert res_ood.json()["detail"]["rejection_category"] == "ood_crop"


def test_unified_api_uncertainty_gate_and_honest_severity(client, dummy_leaf_image_bytes, monkeypatch):
    """Verifies < 0.50 uncertainty gate suppresses raw disease name & chemicals, and no unvalidated %."""
    monkeypatch.setattr(
        model_service,
        "predict",
        lambda *args, **kwargs: {
            "crop": "sugarcane",
            "predicted_class": "RedRot",
            "confidence": 0.35,
            "class_scores": {"RedRot": 0.35, "Rust": 0.25, "Mosaic": 0.20, "Yellow": 0.12, "Healthy": 0.08},
            "model_version": "EfficientNet-B0-v1.0",
            "explanation_status": "available",
            "heatmap_path": None,
            "normalized_entropy": 0.94,
            "top1_top2_margin": 0.10,
            "is_low_confidence": True,
            "is_uncertain_margin": True,
            "is_ood": True,
        },
    )
    res = client.post(
        "/api/crop-health/predict",
        files={"file": ("ambig.jpg", dummy_leaf_image_bytes, "image/jpeg")},
        data={"crop_type": "sugarcane", "generate_gradcam": "false"},
    )
    assert res.status_code == 200
    payload = res.json()
    assert payload["predicted_disease"] == "Uncertain Foliar Symptoms"
    assert payload["advisory_recommendations"]["advisory_status"] == "UNCERTAIN_PREDICTION"
    assert payload["advisory_recommendations"]["chemical_suppressed"] is True
    assert payload["image_prediction"]["foliar_severity"] == "UNAVAILABLE"
    assert payload["image_prediction"]["affected_area_percentage"] is None

