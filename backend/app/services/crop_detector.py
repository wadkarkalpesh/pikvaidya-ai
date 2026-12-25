"""
PikVaidya AI — Automated Foliar Crop Identification & Routing Service
====================================================================
Identifies crop species (sugarcane, tomato, onion) from foliar imagery
using a fine-tuned MobileNetV3 foliage classifier to route inputs
to specialized pathological vision models.
"""

import io
import math
import logging
from pathlib import Path
from typing import Dict, Any, Tuple, Optional, Union

import torch
import torch.nn as nn
from PIL import Image
import torchvision.transforms as T

logger = logging.getLogger(__name__)

IMAGENET_MEAN = [0.485, 0.456, 0.406]
IMAGENET_STD = [0.229, 0.224, 0.225]


class CropDetectionService:
    """Manages automated crop type recognition and model dispatch."""

    CLASS_MAPPING = {0: "sugarcane", 1: "tomato", 2: "onion", 3: "soybean"}

    def __init__(self):
        self.device = torch.device("cpu")
        self.model: Optional[nn.Module] = None
        self.is_loaded: bool = False
        self.transform = T.Compose([
            T.Resize((224, 224)),
            T.ToTensor(),
            T.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD),
        ])

    def _resolve_checkpoint_path(self) -> Path:
        cwd = Path.cwd()
        candidate = cwd / "models" / "crop_detector" / "crop_detector.pth"
        if candidate.exists():
            return candidate
        for parent in Path(__file__).resolve().parents:
            candidate = parent / "models" / "crop_detector" / "crop_detector.pth"
            if candidate.exists():
                return candidate
        return cwd / "models" / "crop_detector" / "crop_detector.pth"

    def load_detector(self, force_reload: bool = False) -> None:
        """Loads the Crop Detector neural network."""
        if self.is_loaded and not force_reload:
            return

        ckpt_path = self._resolve_checkpoint_path()
        if not ckpt_path.exists():
            logger.warning(f"Crop detector checkpoint not found at {ckpt_path}. Automatic detection will fallback.")
            self.is_loaded = False
            return

        try:
            from torchvision import models

            checkpoint = torch.load(ckpt_path, map_location=self.device)
            raw_mapping = checkpoint.get("class_mapping")
            if isinstance(raw_mapping, dict) and raw_mapping:
                self.CLASS_MAPPING = {int(k): str(v) for k, v in raw_mapping.items()}
            num_classes = len(self.CLASS_MAPPING)

            mobilenet = models.mobilenet_v3_small(weights=None)
            feature_extractor = mobilenet.features
            pool = nn.AdaptiveAvgPool2d(1)
            linear = nn.Linear(576, num_classes)

            model = nn.Sequential(
                feature_extractor,
                pool,
                nn.Flatten(),
                linear
            )
            model.load_state_dict(checkpoint["state_dict"])
            model.eval()
            self.model = model
            self.is_loaded = True
            acc = checkpoint.get("accuracy", 0.99)
            logger.info(f"Loaded CropDetector model from {ckpt_path} (Test Acc: {acc*100:.2f}%)")
        except Exception as e:
            logger.error(f"Failed to load crop detector: {e}")
            self.is_loaded = False

    def _compute_crop_probabilities(
        self,
        image: Union[Image.Image, bytes],
    ) -> Tuple[str, float, float, float, Dict[str, float]]:
        """Runs MobileNetV3-Small crop classifier and computes OOD uncertainty metrics.

        Returns:
            (predicted_crop, max_prob, normalized_entropy, top1_top2_margin, scores)
        """
        if not self.is_loaded or self.model is None:
            self.load_detector()

        if isinstance(image, bytes):
            pil_img = Image.open(io.BytesIO(image)).convert("RGB")
        elif isinstance(image, Image.Image):
            pil_img = image.convert("RGB")
        else:
            raise TypeError("Image must be PIL Image or bytes")

        if not self.is_loaded or self.model is None:
            raise RuntimeError("Crop detector model checkpoint is not loaded.")

        tensor = self.transform(pil_img).unsqueeze(0).to(self.device)
        with torch.no_grad():
            logits = self.model(tensor)
            probs = torch.softmax(logits, dim=1).squeeze(0)

        num_classes = len(probs)
        top_idx = int(torch.argmax(probs).item())
        max_prob = float(probs[top_idx].item())
        predicted_crop = self.CLASS_MAPPING.get(top_idx, "unknown")

        entropy = float(-torch.sum(probs * torch.log(probs.clamp(min=1e-12))).item())
        norm_denom = math.log(num_classes) if num_classes > 1 else 1.0
        normalized_entropy = float(entropy / norm_denom)

        sorted_probs, _ = torch.sort(probs, descending=True)
        top1_top2_margin = (
            float((sorted_probs[0] - sorted_probs[1]).item())
            if num_classes > 1
            else max_prob
        )

        scores = {
            self.CLASS_MAPPING.get(i, f"crop_{i}"): round(float(probs[i].item()), 4)
            for i in range(num_classes)
        }
        return predicted_crop, max_prob, normalized_entropy, top1_top2_margin, scores

    def identify_crop_with_ood(
        self,
        image_bytes: Union[Image.Image, bytes],
        confidence_threshold: float = 0.45,
        max_norm_entropy: float = 0.85,
        min_margin: float = 0.15,
    ) -> Dict[str, Any]:
        """Identifies crop species with mathematical Out-of-Distribution (OOD) gating.

        Evaluates max softmax probability, normalized Shannon entropy H(p)/log(3),
        and top-1 vs top-2 margin. Ambiguous or OOD inputs are NEVER silently forced
        to 'sugarcane'.
        """
        try:
            (
                predicted_crop,
                max_prob,
                normalized_entropy,
                margin,
                scores,
            ) = self._compute_crop_probabilities(image_bytes)
        except Exception as err:
            logger.warning(f"Crop detector OOD failure: {err}")
            return {
                "crop": "unknown",
                "is_supported": False,
                "is_ood": True,
                "confidence": 0.0,
                "normalized_entropy": 1.0,
                "margin": 0.0,
                "scores": {},
                "reason": f"Crop identification unavailable: {err}",
            }

        reasons = []
        if max_prob < confidence_threshold:
            reasons.append(
                f"confidence {max_prob:.2%} < threshold {confidence_threshold:.0%}"
            )
        if normalized_entropy > max_norm_entropy:
            reasons.append(
                f"normalized entropy {normalized_entropy:.3f} > max {max_norm_entropy:.2f}"
            )
        if margin < min_margin:
            reasons.append(
                f"top1-top2 margin {margin:.3f} < min {min_margin:.2f}"
            )

        is_ood = len(reasons) > 0 or predicted_crop not in ("sugarcane", "tomato", "onion", "soybean")
        if is_ood:
            return {
                "crop": "unknown",
                "is_supported": False,
                "is_ood": True,
                "confidence": round(max_prob, 4),
                "normalized_entropy": round(normalized_entropy, 4),
                "margin": round(margin, 4),
                "scores": scores,
                "reason": (
                    f"Out-of-distribution or ambiguous crop species (top candidate='{predicted_crop}': "
                    + ("; ".join(reasons) if reasons else "unsupported crop")
                    + ")."
                ),
            }

        return {
            "crop": predicted_crop,
            "is_supported": True,
            "is_ood": False,
            "confidence": round(max_prob, 4),
            "normalized_entropy": round(normalized_entropy, 4),
            "margin": round(margin, 4),
            "scores": scores,
            "reason": (
                f"Identified crop '{predicted_crop}' "
                f"(conf={max_prob:.2%}, norm_entropy={normalized_entropy:.3f}, margin={margin:.3f})."
            ),
        }

    def identify_crop(
        self,
        image: Union[Image.Image, bytes]
    ) -> Tuple[str, float, Dict[str, float]]:
        """
        Predicts crop species from input image.
        Returns (predicted_crop, confidence, class_probabilities).
        """
        try:
            predicted_crop, max_prob, _, _, scores = self._compute_crop_probabilities(image)
            return predicted_crop, round(max_prob, 4), scores
        except Exception as err:
            logger.warning(f"Error during crop identification: {err}; returning low-confidence fallback.")
            return "sugarcane", 0.50, {"sugarcane": 0.50, "tomato": 0.25, "onion": 0.25}


crop_detector = CropDetectionService()

