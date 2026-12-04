"""
PikVaidya AI — Model Registry & Architecture Metadata API
=========================================================
Exposes transparent technical specifications for all deployed computer vision models,
including input dimensions, class vocabularies, quantization status, and benchmark metrics.
"""

from typing import Dict, Any, List, Optional
from fastapi import APIRouter, HTTPException, status
from app.services.model_service import model_service

router = APIRouter()

MODEL_CATALOG: Dict[str, Dict[str, Any]] = {
    "crop_gate": {
        "model_id": "crop_gate_mobilenetv3_small",
        "name": "Hierarchical Crop Classifier Gate",
        "crop": "universal",
        "architecture": "MobileNetV3-Small",
        "input_dimensions": [3, 224, 224],
        "normalization": {
            "mean": [0.485, 0.456, 0.406],
            "std": [0.229, 0.224, 0.225],
        },
        "num_classes": 3,
        "classes": ["sugarcane", "tomato", "onion"],
        "checkpoint_path": "models/crop_detector/crop_detector.pth",
        "quantized_onnx_path": None,
        "test_accuracy": 0.9967,
        "macro_f1": 0.9967,
        "test_samples": 300,
        "parameters": "0.93M",
        "calibration": "Uncalibrated Softmax with OOD entropy and margin gating",
        "status": "PRODUCTION_ACTIVE",
        "role": "Stage-1 hierarchical routing gate preventing inter-crop feature interference."
    },
    "sugarcane": {
        "model_id": "sugarcane_efficientnet_b0",
        "name": "Sugarcane Foliar Pathology Specialist",
        "crop": "sugarcane",
        "architecture": "EfficientNet-B0",
        "input_dimensions": [3, 224, 224],
        "normalization": {
            "mean": [0.485, 0.456, 0.406],
            "std": [0.229, 0.224, 0.225],
        },
        "num_classes": 5,
        "classes": ["Healthy", "Mosaic", "RedRot", "Rust", "Yellow"],
        "checkpoint_path": "models/sugarcane/efficientnet_b0/best_model.pth",
        "onnx_path": "models/sugarcane/efficientnet_b0/model.onnx",
        "quantized_onnx_path": "models/sugarcane/efficientnet_b0/model_int8.onnx",
        "test_accuracy": 0.9316,
        "macro_f1": 0.9286,
        "test_samples": 351,
        "quantized_size_mb": 15.81,
        "parameters": "4.43M",
        "status": "PRODUCTION_ACTIVE",
        "gradcam_target_layer": "features[-1]",
        "calibration": "Platt Softmax Temperature Scaling (T*=0.8006, post-ECE=0.0512)",
        "role": "Dedicated diagnostic specialist for Western Maharashtra sugarcane cash-crops."
    },
    "tomato": {
        "model_id": "tomato_mobilenetv3_large",
        "name": "Tomato Foliar Pathology Specialist",
        "crop": "tomato",
        "architecture": "MobileNetV3-Large",
        "input_dimensions": [3, 224, 224],
        "normalization": {
            "mean": [0.485, 0.456, 0.406],
            "std": [0.229, 0.224, 0.225],
        },
        "num_classes": 10,
        "classes": [
            "Bacterial_spot", "Early_blight", "Healthy", "Late_blight",
            "Leaf_Mold", "Mosaic_virus", "Septoria_leaf_spot",
            "Spider_mites", "Target_Spot", "Yellow_Leaf_Curl_Virus"
        ],
        "checkpoint_path": "models/tomato/mobilenet_v3/best_model.pth",
        "onnx_path": "models/tomato/mobilenet_v3/model.onnx",
        "quantized_onnx_path": "models/tomato/mobilenet_v3/model_int8.onnx",
        "test_accuracy": 0.6875,
        "macro_f1": 0.6694,
        "test_samples": 400,
        "quantized_size_mb": 11.86,
        "parameters": "3.38M",
        "status": "PRODUCTION_ACTIVE",
        "gradcam_target_layer": "features[-1]",
        "calibration": "Platt Softmax Temperature Scaling (T*=0.835, post-ECE=0.0530)",
        "role": "10-class diagnostic specialist for solanaceous tomato crops."
    },
    "onion": {
        "model_id": "onion_mobilenetv3_large",
        "name": "Onion Foliar Pathology Specialist",
        "crop": "onion",
        "architecture": "MobileNetV3-Large",
        "input_dimensions": [3, 224, 224],
        "normalization": {
            "mean": [0.485, 0.456, 0.406],
            "std": [0.229, 0.224, 0.225],
        },
        "num_classes": 4,
        "classes": [
            "Onion___healthy",
            "Onion___iris_yellow_virus",
            "Onion___purple_blotch",
            "Onion___stemphylium_blight",
        ],
        "checkpoint_path": "models/onion/mobilenet_v3/best_model.pth",
        "onnx_path": "models/onion/mobilenet_v3/model.onnx",
        "quantized_onnx_path": "models/onion/mobilenet_v3/model_int8.onnx",
        "test_accuracy": 0.9862,
        "macro_f1": 0.9885,
        "test_samples": 797,
        "quantized_size_mb": 11.86,
        "parameters": "3.37M",
        "status": "PRODUCTION_ACTIVE",
        "gradcam_target_layer": "features[-1]",
        "calibration": "Checkpoint Temperature Scaling (T*=1.3047; no standalone calibration_metrics.json)",
        "role": "Targeted pathology model for rabi and kharif onion cultivation."
    },
    "cotton": {
        "model_id": "cotton_model_phase2",
        "name": "Cotton Pathology Model (Planned)",
        "crop": "cotton",
        "status": "PLANNED_PHASE_2",
        "notes": "Dataset curation and multi-center field validation scheduled for Phase 2."
    },
    "soybean": {
        "model_id": "soybean_mobilenet_v3_v1",
        "name": "Soybean Pest & Leaf Pathology Model",
        "crop": "soybean",
        "architecture": "MobileNetV3-Large",
        "num_classes": 3,
        "classes": [
            "Caterpillar",
            "Diabrotica_speciosa",
            "Healthy"
        ],
        "checkpoint_path": "models/soybean/mobilenet_v3/best_model.pth",
        "onnx_path": "models/soybean/mobilenet_v3/model.onnx",
        "onnx_int8_path": "models/soybean/mobilenet_v3/model_int8.onnx",
        "test_accuracy": 0.9016,
        "macro_f1": 0.8819,
        "test_samples": 955,
        "status": "PRODUCTION_ACTIVE",
        "gradcam_target_layer": "features[-1]",
        "calibration": "Temperature Scaling (T*=0.8178; post-ECE=0.0630, down 40.62% from 0.1061)",
        "dataset": "Project-AgML/soybean_leaf_disease_classification_brazil (CC-BY-4.0, 6340 deduplicated images)",
        "role": "Targeted soybean pest-damage and healthy leaf classifier; Indian fungal foliar diseases and field trials planned for Phase 2."
    }
}


@router.get("", response_model=Dict[str, Any], summary="List all deployed crop disease models")
def list_models():
    """Returns detailed technical metadata for all active and planned neural network models."""
    active_crops = [k for k, v in MODEL_CATALOG.items() if v.get("status") == "PRODUCTION_ACTIVE"]
    return {
        "active_models_count": len(active_crops),
        "supported_crops": ["sugarcane", "tomato", "onion", "soybean"],
        "planned_crops": ["cotton"],
        "models": MODEL_CATALOG
    }


@router.get("/{crop}", response_model=Dict[str, Any], summary="Get metadata for a specific crop model")
def get_model_by_crop(crop: str):
    """Fetches architecture, class names, checkpoint path, and benchmark metrics for a specific crop."""
    norm_crop = crop.strip().lower()
    if norm_crop not in MODEL_CATALOG:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Model for crop '{crop}' not found. Supported crops: {list(MODEL_CATALOG.keys())}"
        )
    return MODEL_CATALOG[norm_crop]

