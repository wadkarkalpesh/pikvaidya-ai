import io
import math
import os
import sys
import uuid
import logging
from pathlib import Path
from typing import Dict, Any, Optional, Tuple, Union

import torch
import torch.nn as nn
from PIL import Image
import torchvision.transforms as T
import numpy as np

from app.core.config import settings

logger = logging.getLogger(__name__)

# Standard ImageNet normalization parameters (exact match to training)
IMAGENET_MEAN = [0.485, 0.456, 0.406]
IMAGENET_STD = [0.229, 0.224, 0.225]


class ModelNotLoadedError(Exception):
    """Raised when an inference request is made but model is not loaded."""
    pass


class UnsupportedCropError(Exception):
    """Raised when an unsupported crop is requested."""
    pass


class InferenceError(Exception):
    """Raised when model forward pass or explanation generation fails."""
    pass


class ModelServingService:
    """Manages multi-crop ML model lifecycle, dynamic loading, image preprocessing,
    forward pass inference with temperature calibration, and Grad-CAM explainability.
    """

    CROP_REGISTRY: Dict[str, Dict[str, Any]] = {
        "sugarcane": {
            "checkpoint": "models/sugarcane/efficientnet_b0/best_model.pth",
            "onnx": "models/sugarcane/efficientnet_b0/model.onnx",
            "onnx_int8": "models/sugarcane/efficientnet_b0/model_int8.onnx",
            "arch": "efficientnet_b0",
            # Verified via models/sugarcane/efficientnet_b0/calibration_metrics.json (ECE=0.0512)
            "temperature": 0.8006,
            "calibration_verified": True,
            "display_name": "Sugarcane Pathology (EfficientNet-B0)"
        },
        "tomato": {
            "checkpoint": "models/tomato/mobilenet_v3/best_model.pth",
            "onnx": "models/tomato/mobilenet_v3/model.onnx",
            "onnx_int8": "models/tomato/mobilenet_v3/model_int8.onnx",
            "arch": "mobilenet_v3",
            # Verified via models/tomato/mobilenet_v3/calibration_metrics.json (ECE=0.0530)
            "temperature": 0.8350,
            "calibration_verified": True,
            "display_name": "Tomato Pathology (MobileNetV3-Large)"
        },
        "onion": {
            "checkpoint": "models/onion/mobilenet_v3/best_model.pth",
            "onnx": "models/onion/mobilenet_v3/model.onnx",
            "onnx_int8": "models/onion/mobilenet_v3/model_int8.onnx",
            "arch": "mobilenet_v3",
            # Loaded from checkpoint["temperature"] = 1.3046599626541138
            "temperature": 1.3047,
            "calibration_verified": True,
            "display_name": "Onion Pathology (MobileNetV3-Large)"
        },
        "soybean": {
            "checkpoint": "models/soybean/mobilenet_v3/best_model.pth",
            "onnx": "models/soybean/mobilenet_v3/model.onnx",
            "onnx_int8": "models/soybean/mobilenet_v3/model_int8.onnx",
            "arch": "mobilenet_v3",
            "temperature": 0.8178,
            "calibration_verified": True,
            "display_name": "Soybean Pest & Leaf Pathology (MobileNetV3-Large)"
        }
    }

    def __init__(self):
        # Multi-crop cache: maps crop_name -> model metadata dict
        self.crop_models: Dict[str, Dict[str, Any]] = {}
        self.onnx_sessions: Dict[str, Any] = {}
        self.onnx_session_modes: Dict[str, bool] = {}
        self.device: torch.device = torch.device("cpu")
        self.version_history: Dict[str, List[Dict[str, Any]]] = {
            crop_k: [
                {
                    "version_tag": "v1.0",
                    "checkpoint": cfg["checkpoint"],
                    "status": "active",
                }
            ]
            for crop_k, cfg in self.CROP_REGISTRY.items()
        }

        # Backwards-compatibility aliases pointing to primary (sugarcane) model
        self.model: Optional[nn.Module] = None
        self.class_to_idx: Dict[str, int] = {}
        self.idx_to_class: Dict[str, str] = {}
        self.model_name: str = "EfficientNet-B0"
        self.model_version: str = "EfficientNet-B0-v1.0"
        self.target_conv_layer: Optional[nn.Module] = None
        self.is_loaded: bool = False

        self.transform = T.Compose([
            T.Resize((224, 224)),
            T.ToTensor(),
            T.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD),
        ])

    def _resolve_project_root(self) -> Path:
        """Finds the root directory of the project where ML models/ resides."""
        cwd = Path.cwd()
        if (cwd / "models" / "sugarcane").exists():
            return cwd
        current = Path(__file__).resolve()
        for parent in current.parents:
            if (parent / "models" / "sugarcane").exists():
                return parent
        return cwd

    def _build_architecture(self, arch_type: str = "efficientnet_b0", num_classes: int = 5) -> nn.Module:
        """Constructs torchvision architecture configured identically to training."""
        from torchvision import models

        arch = arch_type.lower().replace("-", "_")
        if "mobilenet" in arch:
            model = models.mobilenet_v3_large(weights=None)
            in_features = model.classifier[0].in_features
            model.classifier = nn.Sequential(
                nn.Linear(in_features, 256),
                nn.Hardswish(),
                nn.Dropout(p=0.2),
                nn.Linear(256, num_classes)
            )
            model.target_conv_layer = model.features[-1]
            model.arch_name = "MobileNetV3-Large"
        else:
            model = models.efficientnet_b0(weights=None)
            in_features = model.classifier[1].in_features
            model.classifier = nn.Sequential(
                nn.Dropout(p=0.3, inplace=True),
                nn.Linear(in_features, num_classes)
            )
            model.target_conv_layer = model.features[-1]
            model.arch_name = "EfficientNet-B0"

        return model

    def load_model(
        self,
        checkpoint_path: Optional[Union[str, Path]] = None,
        device: Optional[str] = None,
        force_reload: bool = False,
        crop: str = "sugarcane",
    ) -> None:
        """Loads model weights for requested crop and reuses across requests."""
        normalized_crop = crop.strip().lower()
        if normalized_crop not in self.CROP_REGISTRY and checkpoint_path is None:
            raise UnsupportedCropError(f"Unsupported crop for model loading: '{crop}'.")

        if normalized_crop in self.crop_models and not force_reload and checkpoint_path is None:
            logger.info(f"Model for '{normalized_crop}' already loaded. Reusing cached instance.")
            return

        if device:
            self.device = torch.device(device)
        else:
            self.device = torch.device("cpu")

        root = self._resolve_project_root()
        if checkpoint_path is None:
            rel_ckpt = self.CROP_REGISTRY[normalized_crop]["checkpoint"]
            resolved_ckpt = root / rel_ckpt
        else:
            resolved_ckpt = Path(checkpoint_path)
            if not resolved_ckpt.is_absolute():
                resolved_ckpt = root / resolved_ckpt

        if not resolved_ckpt.exists():
            if normalized_crop == "sugarcane":
                self.is_loaded = False
            raise FileNotFoundError(
                f"Model checkpoint not found at: {resolved_ckpt.resolve()}"
            )

        logger.info(f"Loading '{normalized_crop}' checkpoint from: {resolved_ckpt.resolve()} on {self.device}")
        checkpoint = torch.load(resolved_ckpt, map_location=self.device)

        # Extract class mapping
        class_map_file = resolved_ckpt.parent / "class_mapping.json"
        if "idx_to_class" in checkpoint:
            idx_to_class = {str(k): str(v) for k, v in checkpoint["idx_to_class"].items()}
            class_to_idx = {str(k): int(v) for k, v in checkpoint["class_to_idx"].items()}
        elif "classes" in checkpoint and isinstance(checkpoint["classes"], (list, tuple)):
            idx_to_class = {str(i): str(name) for i, name in enumerate(checkpoint["classes"])}
            class_to_idx = {str(name): i for i, name in enumerate(checkpoint["classes"])}
        elif class_map_file.exists():
            import json
            raw_map = json.loads(class_map_file.read_text(encoding="utf-8"))
            if "idx_to_class" in raw_map:
                idx_to_class = {str(k): str(v) for k, v in raw_map["idx_to_class"].items()}
                class_to_idx = {str(v): int(k) for k, v in idx_to_class.items()}
            else:
                idx_to_class = {str(k): str(v) for k, v in raw_map.items()}
                class_to_idx = {str(v): int(k) for k, v in raw_map.items()}
        else:
            idx_to_class = {"0": "Healthy", "1": "Mosaic", "2": "RedRot", "3": "Rust", "4": "Yellow"}
            class_to_idx = {v: int(k) for k, v in idx_to_class.items()}

        num_classes = len(idx_to_class)
        registry_arch = self.CROP_REGISTRY.get(normalized_crop, {}).get("arch", "efficientnet_b0")
        default_name = "MobileNetV3-Large" if registry_arch == "mobilenet_v3" else "EfficientNet-B0"
        model_name = checkpoint.get("model_name") or checkpoint.get("architecture") or default_name

        # Determine architecture type from checkpoint or registry
        arch_type = (
            "mobilenet_v3"
            if ("mobilenet" in model_name.lower() or registry_arch == "mobilenet_v3")
            else "efficientnet_b0"
        )
        model = self._build_architecture(arch_type=arch_type, num_classes=num_classes)
        model.load_state_dict(checkpoint["state_dict"])
        model.to(self.device)
        model.eval()

        temp = checkpoint.get("temperature", self.CROP_REGISTRY.get(normalized_crop, {}).get("temperature", 1.0))
        crop_entry = {
            "model": model,
            "target_conv_layer": model.target_conv_layer,
            "idx_to_class": idx_to_class,
            "class_to_idx": class_to_idx,
            "model_name": model_name,
            "model_version": f"{model_name}-v1.0",
            "temperature": temp,
            "num_classes": num_classes,
        }
        self.crop_models[normalized_crop] = crop_entry

        # Populate legacy single-model attributes if sugarcane or primary
        if normalized_crop == "sugarcane" or not self.is_loaded:
            self.model = model
            self.idx_to_class = idx_to_class
            self.class_to_idx = class_to_idx
            self.model_name = model_name
            self.model_version = crop_entry["model_version"]
            self.target_conv_layer = model.target_conv_layer
            self.is_loaded = True

        logger.info(f"Successfully registered model for '{normalized_crop}' ({num_classes} classes, T*={temp}).")

    def preprocess_image(self, image: Union[Image.Image, bytes]) -> Tuple[torch.Tensor, Image.Image]:
        """Validates and preprocesses image into tensor matching training pipeline."""
        if isinstance(image, bytes):
            try:
                pil_img = Image.open(io.BytesIO(image)).convert("RGB")
            except Exception as e:
                raise ValueError(f"Invalid image content: {e}")
        elif isinstance(image, Image.Image):
            pil_img = image.convert("RGB")
        else:
            raise TypeError("Image must be PIL.Image or bytes.")

        tensor = self.transform(pil_img)
        return tensor, pil_img

    def _generate_gradcam_heatmap(
        self,
        model: nn.Module,
        target_layer: nn.Module,
        img_tensor: torch.Tensor,
        orig_img: Image.Image,
        target_class: int,
        save_path: Optional[Path] = None,
    ) -> np.ndarray:
        """Computes Grad-CAM activation heatmap with safe hook registration and removal."""
        gradients = []
        activations = []

        def forward_hook(module, input, output):
            activations.append(output)

        def backward_hook(module, grad_input, grad_output):
            gradients.append(grad_output[0])

        f_handle = target_layer.register_forward_hook(forward_hook)
        b_handle = target_layer.register_full_backward_hook(backward_hook)

        try:
            model.zero_grad()
            inp = img_tensor.unsqueeze(0).to(self.device).requires_grad_(True)
            output = model(inp)
            score = output[0, target_class]
            score.backward()

            if not gradients or not activations:
                raise RuntimeError("Grad-CAM hooks failed to capture activations/gradients.")

            grad = gradients[0].detach()
            act = activations[0].detach()

            weights = torch.mean(grad, dim=(2, 3), keepdim=True)
            cam = torch.sum(weights * act, dim=1, keepdim=True)
            cam = torch.clamp(cam, min=0)
            cam = cam.squeeze().cpu().numpy()

            cam_min, cam_max = cam.min(), cam.max()
            if cam_max > cam_min:
                cam = (cam - cam_min) / (cam_max - cam_min)
            else:
                cam = np.zeros_like(cam)

            # Blend with original image
            if save_path:
                save_path.parent.mkdir(parents=True, exist_ok=True)
                orig_w, orig_h = orig_img.size
                mask_img = Image.fromarray((cam * 255).astype(np.uint8)).resize(
                    (orig_w, orig_h), Image.Resampling.BILINEAR
                )
                mask_arr = np.array(mask_img, dtype=float) / 255.0

                r = np.clip(1.5 - np.abs(2.0 * mask_arr - 1.0), 0.0, 1.0)
                g = np.clip(1.5 - np.abs(2.0 * mask_arr - 0.5), 0.0, 1.0)
                b = np.clip(1.5 - np.abs(2.0 * mask_arr - 0.0), 0.0, 1.0)
                heatmap = np.stack([r, g, b], axis=-1) * 255.0

                orig_arr = np.array(orig_img, dtype=float)
                blended = 0.5 * orig_arr + 0.5 * heatmap
                blended = np.clip(blended, 0, 255).astype(np.uint8)
                Image.fromarray(blended).save(save_path, format="JPEG", quality=90)

            return cam
        finally:
            f_handle.remove()
            b_handle.remove()

    def _compute_uncertainty_metrics(self, probs_array: np.ndarray) -> Dict[str, Any]:
        """Computes entropy, margin, and OOD uncertainty flags from calibrated probabilities."""
        num_classes = len(probs_array)
        safe_probs = np.clip(probs_array, 1e-12, 1.0)
        entropy = float(-np.sum(safe_probs * np.log(safe_probs)))
        denom = math.log(num_classes) if num_classes > 1 else 1.0
        normalized_entropy = round(float(entropy / denom), 4)

        sorted_probs = np.sort(probs_array)[::-1]
        top1 = float(sorted_probs[0]) if num_classes > 0 else 0.0
        top2 = float(sorted_probs[1]) if num_classes > 1 else 0.0
        top1_top2_margin = round(top1 - top2, 4)

        is_low_confidence = bool(top1 < 0.50)
        is_uncertain_margin = bool(top1_top2_margin < 0.15)
        is_ood = bool(normalized_entropy > 0.85 and top1 < 0.50)

        return {
            "normalized_entropy": normalized_entropy,
            "top1_top2_margin": top1_top2_margin,
            "is_low_confidence": is_low_confidence,
            "is_uncertain_margin": is_uncertain_margin,
            "is_ood": is_ood,
        }

    def predict(
        self,
        image: Union[Image.Image, bytes],
        crop: Optional[str] = "sugarcane",
        generate_gradcam: bool = False,
        save_heatmap: bool = True,
        use_onnx: bool = False,
    ) -> Dict[str, Any]:
        """Runs end-to-end inference on the input image using crop-specific registered model.
        Supports automatic crop identification with OOD gating if crop is 'auto', 'unknown', or None.
        """
        detection_method = "explicit_user_selection"
        detected_conf = None
        crop_scores = None

        raw_crop = str(crop or "auto").strip().lower()
        if raw_crop in ("auto", "unknown", "detect", "", "none"):
            from app.services.crop_detector import crop_detector
            ood_res = crop_detector.identify_crop_with_ood(image)
            if ood_res["is_ood"] or not ood_res["is_supported"]:
                raise UnsupportedCropError(
                    f"Auto crop identification rejected ambiguous/OOD input: {ood_res['reason']}"
                )
            normalized_crop = ood_res["crop"]
            detected_conf = ood_res["confidence"]
            crop_scores = ood_res["scores"]
            detection_method = "auto_detected_classifier"
            logger.info(f"Auto-detected crop '{normalized_crop}' with confidence {detected_conf:.4f}")
        else:
            normalized_crop = raw_crop

        # Validate crop support
        if normalized_crop not in self.CROP_REGISTRY:
            supported_crops = ", ".join(self.CROP_REGISTRY.keys())
            raise UnsupportedCropError(
                f"Model currently only serves {supported_crops} crop pathology. Received: '{crop}'."
            )

        # Lazy-load crop model if not loaded
        if not self.is_loaded or normalized_crop not in self.crop_models:
            try:
                self.load_model(crop=normalized_crop)
            except Exception as e:
                raise ModelNotLoadedError(f"Model service for crop '{normalized_crop}' is unavailable: {e}")

        crop_entry = self.crop_models[normalized_crop]
        tensor, orig_img = self.preprocess_image(image)

        # Model forward pass with temperature scaling (ONNX or PyTorch)
        try:
            ort_session = None
            if use_onnx and not generate_gradcam:
                try:
                    ort_session = self.get_onnx_session(normalized_crop, use_int8=False)
                except FileNotFoundError:
                    ort_session = None
            if ort_session is not None:
                input_name = ort_session.get_inputs()[0].name
                ort_inputs = {input_name: tensor.unsqueeze(0).numpy()}
                raw_logits = ort_session.run(None, ort_inputs)[0]
                logits = torch.from_numpy(raw_logits)
            else:
                with torch.no_grad():
                    inp = tensor.unsqueeze(0).to(self.device)
                    logits = crop_entry["model"](inp)
            temp = crop_entry.get("temperature", 1.0)
            calibrated_logits = logits / max(temp, 1e-4)
            probs = torch.softmax(calibrated_logits, dim=1).squeeze(0)
        except Exception as e:
            raise InferenceError(f"Model forward pass execution failed: {e}")

        pred_idx = int(torch.argmax(probs).item())
        predicted_class = crop_entry["idx_to_class"].get(str(pred_idx), f"Class_{pred_idx}")
        confidence = float(probs[pred_idx].item())

        probs_np = probs.detach().cpu().numpy()
        uncertainty = self._compute_uncertainty_metrics(probs_np)

        class_scores = {
            crop_entry["idx_to_class"].get(str(i), f"Class_{i}"): round(float(probs[i].item()), 4)
            for i in range(len(probs))
        }

        # Explainability Grad-CAM handling
        explanation_status = "available"
        heatmap_rel_path = None

        if generate_gradcam:
            try:
                heatmap_dir = Path(settings.UPLOAD_DIR) / "heatmaps"
                heatmap_filename = f"cam_{uuid.uuid4().hex[:12]}_{predicted_class.lower()}.jpg"
                save_dest = (heatmap_dir / heatmap_filename) if save_heatmap else None

                self._generate_gradcam_heatmap(
                    model=crop_entry["model"],
                    target_layer=crop_entry["target_conv_layer"],
                    img_tensor=tensor,
                    orig_img=orig_img,
                    target_class=pred_idx,
                    save_path=save_dest,
                )
                explanation_status = "generated"
                if save_dest:
                    heatmap_rel_path = str(save_dest).replace("\\", "/")
            except Exception as cam_err:
                logger.warning(f"Grad-CAM generation warning: {cam_err}")
                explanation_status = f"failed: {str(cam_err)}"

        return {
            "crop": normalized_crop,
            "crop_detection_method": detection_method,
            "crop_detection_confidence": detected_conf,
            "crop_detection_scores": crop_scores,
            "predicted_class": predicted_class,
            "confidence": round(confidence, 4),
            "class_scores": class_scores,
            "model_version": crop_entry["model_version"],
            "explanation_status": explanation_status,
            "heatmap_path": heatmap_rel_path,
            **uncertainty,
        }

    def get_onnx_session(self, crop: str = "sugarcane", use_int8: bool = False):
        """Retrieves or initializes an ONNX Runtime inference session (FP32 or INT8)."""
        import onnxruntime as ort

        normalized_crop = crop.strip().lower()
        if normalized_crop not in self.CROP_REGISTRY:
            raise UnsupportedCropError(f"Unsupported crop for ONNX inference: '{crop}'.")

        cache_key = f"{normalized_crop}_{'int8' if use_int8 else 'fp32'}"
        if cache_key in self.onnx_sessions:
            return self.onnx_sessions[cache_key]

        root = self._resolve_project_root()
        reg = self.CROP_REGISTRY[normalized_crop]
        target_key = "onnx_int8" if use_int8 else "onnx"
        rel_path = reg.get(target_key)
        full_path = root / rel_path if rel_path else None
        actual_is_int8 = use_int8

        if not full_path or not full_path.exists():
            # Fallback to standard FP32 ONNX if INT8 not yet generated
            rel_path = reg.get("onnx")
            full_path = root / rel_path if rel_path else None
            actual_is_int8 = False

        if not full_path or not full_path.exists():
            raise FileNotFoundError(f"ONNX model file not found at: {full_path}")

        session = ort.InferenceSession(str(full_path), providers=["CPUExecutionProvider"])
        self.onnx_sessions[cache_key] = session
        self.onnx_session_modes[cache_key] = actual_is_int8
        return session

    def _get_onnx_metadata(self, normalized_crop: str) -> Dict[str, Any]:
        """Loads lightweight class_mapping + calibration metadata without loading PyTorch weights."""
        if normalized_crop in self.crop_models:
            return self.crop_models[normalized_crop]

        import json
        root = self._resolve_project_root()
        reg = self.CROP_REGISTRY[normalized_crop]
        ckpt_dir = (root / reg["checkpoint"]).parent
        mapping_path = ckpt_dir / "class_mapping.json"
        if not mapping_path.exists():
            mapping_path = ckpt_dir.parent / "class_mapping.json"

        if mapping_path.exists():
            mapping = json.loads(mapping_path.read_text(encoding="utf-8"))
            idx_to_class = {str(k): str(v) for k, v in mapping.get("idx_to_class", {}).items()}
            if idx_to_class:
                return {
                    "idx_to_class": idx_to_class,
                    "temperature": float(reg.get("temperature", 1.0)),
                    "model_version": reg.get("display_name", normalized_crop),
                }

        # Fallback only if class_mapping.json is missing on disk
        self.load_model(crop=normalized_crop)
        return self.crop_models[normalized_crop]

    def predict_onnx(
        self,
        image: Union[Image.Image, bytes],
        crop: str = "sugarcane",
        use_int8: bool = False,
    ) -> Dict[str, Any]:
        """Executes high-throughput forward pass using ONNX Runtime (FP32 or quantized INT8)."""
        normalized_crop = crop.strip().lower()
        if normalized_crop not in self.CROP_REGISTRY:
            raise UnsupportedCropError(f"Unsupported crop for ONNX inference: '{crop}'.")

        crop_entry = self._get_onnx_metadata(normalized_crop)
        tensor, _ = self.preprocess_image(image)
        inp_array = tensor.unsqueeze(0).numpy()

        cache_key = f"{normalized_crop}_{'int8' if use_int8 else 'fp32'}"
        session = self.get_onnx_session(crop=normalized_crop, use_int8=use_int8)
        actual_is_int8 = self.onnx_session_modes.get(cache_key, False)
        input_name = session.get_inputs()[0].name
        raw_logits = session.run(None, {input_name: inp_array})[0]

        temp = crop_entry.get("temperature", 1.0)
        calibrated_logits = raw_logits / max(temp, 1e-4)

        # Softmax calculation
        exp_logits = np.exp(calibrated_logits - np.max(calibrated_logits, axis=1, keepdims=True))
        probs = (exp_logits / np.sum(exp_logits, axis=1, keepdims=True))[0]

        pred_idx = int(np.argmax(probs))
        predicted_class = crop_entry["idx_to_class"].get(str(pred_idx), f"Class_{pred_idx}")
        confidence = float(probs[pred_idx])
        uncertainty = self._compute_uncertainty_metrics(probs)

        class_scores = {
            crop_entry["idx_to_class"].get(str(i), f"Class_{i}"): round(float(probs[i]), 4)
            for i in range(len(probs))
        }

        mode = "INT8" if actual_is_int8 else "FP32"
        return {
            "crop": normalized_crop,
            "predicted_class": predicted_class,
            "confidence": round(confidence, 4),
            "class_scores": class_scores,
            "model_version": f"{crop_entry['model_version']}-ONNX-{mode}",
            "inference_engine": f"onnxruntime-{mode.lower()}",
            **uncertainty,
        }

    def get_model_versions(self, crop: str) -> Dict[str, Any]:
        norm = crop.strip().lower()
        history = self.version_history.get(norm, [])
        active = next((v for v in reversed(history) if v.get("status") == "active"), history[-1] if history else None)
        return {
            "crop": norm,
            "active_version": active.get("version_tag") if active else "v1.0",
            "active_checkpoint": active.get("checkpoint") if active else self.CROP_REGISTRY.get(norm, {}).get("checkpoint"),
            "history": list(history),
        }

    def activate_model_version(self, crop: str, checkpoint_path: str, version_tag: str = "v1.1") -> Dict[str, Any]:
        norm = crop.strip().lower()
        if norm not in self.CROP_REGISTRY:
            raise UnsupportedCropError(f"Unsupported crop '{crop}'.")
        root = self._resolve_project_root()
        resolved = Path(checkpoint_path)
        if not resolved.is_absolute():
            resolved = root / resolved
        if not resolved.exists():
            raise FileNotFoundError(f"Candidate checkpoint not found: {resolved}")

        # Validate candidate checkpoint loads and runs a dummy forward pass before switching
        prev_ckpt = self.CROP_REGISTRY[norm]["checkpoint"]
        self.load_model(checkpoint_path=str(resolved), force_reload=True, crop=norm)
        dummy = torch.zeros(1, 3, 224, 224, device=self.device)
        with torch.no_grad():
            _ = self.crop_models[norm]["model"](dummy)

        self.CROP_REGISTRY[norm]["checkpoint"] = checkpoint_path
        self.crop_models[norm]["model_version"] = f"{self.crop_models[norm]['model_name']}-{version_tag}"
        self.onnx_sessions.pop(norm, None)

        hist = self.version_history.setdefault(norm, [{"version_tag": "v1.0", "checkpoint": prev_ckpt, "status": "active"}])
        for item in hist:
            item["status"] = "archived"
        hist.append({"version_tag": version_tag, "checkpoint": checkpoint_path, "status": "active"})
        return self.get_model_versions(norm)

    def rollback_model_version(self, crop: str) -> Dict[str, Any]:
        norm = crop.strip().lower()
        hist = self.version_history.get(norm, [])
        if len(hist) < 2:
            raise ValueError(f"No previous model version available to roll back for '{norm}'.")
        hist.pop()
        prev = hist[-1]
        prev["status"] = "active"
        self.CROP_REGISTRY[norm]["checkpoint"] = prev["checkpoint"]
        self.load_model(checkpoint_path=prev["checkpoint"], force_reload=True, crop=norm)
        self.crop_models[norm]["model_version"] = f"{self.crop_models[norm]['model_name']}-{prev['version_tag']}"
        self.onnx_sessions.pop(norm, None)
        return self.get_model_versions(norm)


# Global singleton instance
model_service = ModelServingService()
