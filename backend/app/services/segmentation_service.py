"""PikVaidya AI — Foliar Lesion Segmentation & Foliage Quality Validator
=====================================================================
Provides empirical computer-vision-based foliar analysis using color-space
decomposition (HSV and Excess Green Index ExG) in pure NumPy/PIL.

Capabilities:
1. Out-of-Distribution (OOD) Foliage Quality Verification:
   Ensures uploaded imagery represents legitimate crop foliage, rejecting
   blank images, non-plant objects, and invalid files early.

2. Foliar Lesion Segmentation & Severity Quantification:
   Calculates actual necrosis/chlorosis surface area percentage relative
   to total foliage area, replacing hardcoded heuristics with empirical measurements.
   Supports both Sugarcane (5 classes) and Tomato (10 classes) pathology domains.
"""

import logging
from typing import Tuple, Optional, Dict, Any
from PIL import Image
import numpy as np

from app.models.diagnosis import DiagnosisSeverity

logger = logging.getLogger(__name__)


class FoliarSegmentationService:
    """Performs empirical vegetation validation, quality gating, and foliar analysis."""

    # Minimum percentage of total image pixels that must match foliage signature
    MIN_FOLIAGE_THRESHOLD: float = 0.08  # 8%
    MIN_EXG_THRESHOLD: float = 0.04  # 4% Excess Green Index pixels
    MIN_CENTER_FOLIAGE_THRESHOLD: float = 0.05  # 5% foliar presence in central 50% crop
    MIN_RESOLUTION_PX: int = 150
    MAX_RESOLUTION_PX: int = 6000
    BLUR_VARIANCE_THRESHOLD: float = 65.0  # Laplacian variance threshold
    MIN_ENTROPY_BITS: float = 1.5  # Rejects solid-color / blank / degenerate images
    BLOCKINESS_RATIO_THRESHOLD: float = 4.0  # Rejects severely quantized 8x8 JPEG block artifacts
    MAX_ANALYSIS_SIDE_PX: int = 512

    def _resize_preserving_aspect(self, gray_img: Image.Image) -> Image.Image:
        """Proportionally downscales oversized images without distorting aspect ratio or upscaling."""
        w, h = gray_img.size
        max_side = max(w, h)
        if max_side <= self.MAX_ANALYSIS_SIDE_PX:
            return gray_img
        scale = self.MAX_ANALYSIS_SIDE_PX / float(max_side)
        new_w = max(3, int(round(w * scale)))
        new_h = max(3, int(round(h * scale)))
        return gray_img.resize((new_w, new_h), Image.Resampling.LANCZOS)

    def _compute_laplacian_and_edges(self, image: Image.Image) -> Tuple[float, float]:
        """Computes 2D discrete Laplacian variance and edge density preserving aspect ratio."""
        gray_img = self._resize_preserving_aspect(image.convert("L"))
        gray = np.array(gray_img, dtype=float)
        if gray.shape[0] < 3 or gray.shape[1] < 3:
            return 0.0, 0.0

        # 3x3 Discrete Laplacian kernel [[0, 1, 0], [1, -4, 1], [0, 1, 0]]
        laplacian = (
            gray[:-2, 1:-1] + gray[2:, 1:-1] + gray[1:-1, :-2] + gray[1:-1, 2:]
            - 4.0 * gray[1:-1, 1:-1]
        )
        blur_var = float(np.var(laplacian))
        edge_density = float(np.mean(np.abs(laplacian) > 15.0))
        return blur_var, edge_density

    def evaluate_blur_score(self, image: Image.Image) -> float:
        """Calculates sharpness using 2D discrete Laplacian variance in pure NumPy.

        A lower variance indicates a lack of high-frequency edges (blurry/out-of-focus image).
        """
        blur_var, _ = self._compute_laplacian_and_edges(image)
        return blur_var

    def evaluate_lighting(self, image: Image.Image) -> Tuple[bool, float, str]:
        """Evaluates whether image lighting is sufficient for diagnostic pathology.

        Returns:
            Tuple of (is_acceptable, mean_brightness, description)
        """
        gray = np.array(image.convert("L"), dtype=float)
        mean_brightness = float(np.mean(gray) / 255.0)
        underexposed_ratio = float(np.mean(gray < 30.0))
        overexposed_ratio = float(np.mean(gray > 230.0))

        if mean_brightness < 0.14 or underexposed_ratio > 0.72:
            return (
                False,
                mean_brightness,
                "Severe underexposure: The photo is too dark to resolve pathological symptoms. Please take the photo in well-lit natural daylight.",
            )
        if mean_brightness > 0.89 or overexposed_ratio > 0.65:
            return (
                False,
                mean_brightness,
                "Severe overexposure: The photo is washed out by direct flash or glare. Please avoid direct sunlight reflections.",
            )

        return True, mean_brightness, "Lighting is acceptable."

    def evaluate_compression_and_entropy(self, image: Image.Image) -> Tuple[bool, float, float, str]:
        """Detects uniform/solid-color blank images and severe 8x8 JPEG blockiness artifacts.

        Returns:
            Tuple of (is_acceptable, entropy_bits, block_ratio, description)
        """
        gray = np.array(image.convert("L"), dtype=float)
        hist, _ = np.histogram(gray.astype(np.uint8), bins=256, range=(0, 256))
        total = float(np.sum(hist))
        if total <= 0:
            return False, 0.0, 0.0, "Image is empty or unreadable."

        probs = hist[hist > 0] / total
        entropy = float(-np.sum(probs * np.log2(probs)))

        if entropy < self.MIN_ENTROPY_BITS:
            return (
                False,
                entropy,
                0.0,
                f"Image rejected: Uniform, blank, or severely degenerate image (entropy {entropy:.2f} < {self.MIN_ENTROPY_BITS}). Please upload a real crop leaf photograph.",
            )

        # Measure 8x8 JPEG block boundary discontinuities vs interior pixel gradients
        block_ratio = 1.0
        h_px, w_px = gray.shape
        if h_px >= 24 and w_px >= 24:
            dh = np.abs(gray[:, 1:] - gray[:, :-1])
            dv = np.abs(gray[1:, :] - gray[:-1, :])
            b_h = float(np.mean(dh[:, 7::8])) if dh.shape[1] > 8 else 0.0
            i_h = float(np.mean(np.delete(dh, slice(7, None, 8), axis=1))) if dh.shape[1] > 8 else 0.0
            b_v = float(np.mean(dv[7::8, :])) if dv.shape[0] > 8 else 0.0
            i_v = float(np.mean(np.delete(dv, slice(7, None, 8), axis=0))) if dv.shape[0] > 8 else 0.0

            ratio_h = (b_h / max(i_h, 1e-3)) if b_h > 3.0 else 1.0
            ratio_v = (b_v / max(i_v, 1e-3)) if b_v > 3.0 else 1.0
            block_ratio = max(ratio_h, ratio_v)

            if block_ratio > self.BLOCKINESS_RATIO_THRESHOLD:
                return (
                    False,
                    entropy,
                    block_ratio,
                    f"Image rejected: Excessive JPEG compression blockiness detected (artifact ratio {block_ratio:.2f}). Please upload a higher-quality photo.",
                )

        return True, entropy, block_ratio, "Image compression and tonal entropy are acceptable."

    def _compute_foliar_metrics(self, image: Image.Image) -> Dict[str, float]:
        """Computes HSV green/yellow-green coverage, Excess Green Index (ExG), and center crop coverage."""
        rgb_img = image.convert("RGB")
        arr = np.array(rgb_img, dtype=float) / 255.0
        r, g, b = arr[..., 0], arr[..., 1], arr[..., 2]
        exg = 2.0 * g - r - b

        hsv_img = rgb_img.convert("HSV")
        hsv_arr = np.array(hsv_img, dtype=float)
        # PIL HSV: H in [0, 255] (corresponds to 0-360 deg), S in [0, 255], V in [0, 255]
        h = hsv_arr[..., 0]
        s = hsv_arr[..., 1] / 255.0
        v = hsv_arr[..., 2] / 255.0

        # Foliar vegetation signature: HSV yellowish-green to deep green band
        hsv_mask = (s > 0.12) & (v > 0.12) & (h > 12) & (h < 125)
        exg_mask = (exg > 0.03) & (v > 0.10)

        hsv_coverage = float(np.mean(hsv_mask))
        exg_ratio = float(np.mean(exg_mask))

        # Check central 50% region for obstructed/background-dominated photos
        hh, ww = hsv_mask.shape
        y0, y1 = max(0, hh // 4), min(hh, (3 * hh) // 4)
        x0, x1 = max(0, ww // 4), min(ww, (3 * ww) // 4)
        center_mask = hsv_mask[y0:y1, x0:x1]
        center_coverage = float(np.mean(center_mask)) if center_mask.size > 0 else hsv_coverage

        return {
            "foliage_coverage": hsv_coverage,
            "exg_ratio": exg_ratio,
            "center_coverage": center_coverage,
        }

    def validate_image_quality(self, image: Image.Image) -> Tuple[bool, str, dict]:
        """Performs comprehensive responsible AI image quality assessment.

        Evaluates:
        1. Dimension / Resolution boundaries
        2. Lighting / Luminance distribution (avoiding severe underexposure/glare)
        3. Compression / Entropy integrity (rejecting solid-color or heavily blocked JPEGs)
        4. Blurriness / Camera focus via aspect-preserving Laplacian edge variance
        5. Foliar vegetation presence via HSV band + Excess Green Index (ExG) + center check

        Returns:
            Tuple of (is_valid, message, metrics_dict)
        """
        width, height = image.size
        metrics: Dict[str, Any] = {
            "width": width,
            "height": height,
            "blur_variance": 0.0,
            "mean_brightness": 0.0,
            "foliage_coverage": 0.0,
            "exg_ratio": 0.0,
            "edge_density": 0.0,
            "entropy": 0.0,
            "rejection_category": "ok",
        }

        # 1. Dimension validation
        if width < self.MIN_RESOLUTION_PX or height < self.MIN_RESOLUTION_PX:
            metrics["rejection_category"] = "low_res"
            msg = (
                f"Image resolution too low ({width}x{height}px). Minimum required is "
                f"{self.MIN_RESOLUTION_PX}x{self.MIN_RESOLUTION_PX}px to discern foliar micro-lesions."
            )
            return False, msg, metrics
        if width > self.MAX_RESOLUTION_PX or height > self.MAX_RESOLUTION_PX:
            metrics["rejection_category"] = "low_res"
            msg = f"Image dimensions ({width}x{height}px) exceed maximum allowed {self.MAX_RESOLUTION_PX}px."
            return False, msg, metrics

        # 2. Lighting validation
        is_light_ok, brightness, light_msg = self.evaluate_lighting(image)
        metrics["mean_brightness"] = round(brightness, 3)
        if not is_light_ok:
            metrics["rejection_category"] = "dark" if "underexposure" in light_msg.lower() else "bright"
            return False, light_msg, metrics

        # 3. Compression / Uniformity / Entropy validation
        is_comp_ok, entropy, _, comp_msg = self.evaluate_compression_and_entropy(image)
        metrics["entropy"] = round(entropy, 3)
        if not is_comp_ok:
            metrics["rejection_category"] = "compressed"
            return False, comp_msg, metrics

        # 4. Sharpness / Blur validation
        blur_score, edge_density = self._compute_laplacian_and_edges(image)
        metrics["blur_variance"] = round(blur_score, 2)
        metrics["edge_density"] = round(edge_density, 4)
        if blur_score < self.BLUR_VARIANCE_THRESHOLD:
            metrics["rejection_category"] = "blurry"
            msg = (
                f"Image rejected: Photo appears blurry or out of focus (sharpness score {blur_score:.1f} < "
                f"threshold {self.BLUR_VARIANCE_THRESHOLD}). Please retake a clear, steady close-up photo of the crop leaf."
            )
            return False, msg, metrics

        # 5. Foliar vegetation presence validation (HSV + ExG + center presence)
        foliar_metrics = self._compute_foliar_metrics(image)
        metrics["foliage_coverage"] = round(foliar_metrics["foliage_coverage"], 3)
        metrics["exg_ratio"] = round(foliar_metrics["exg_ratio"], 3)

        is_foliar, coverage, foliar_msg = self.validate_foliar_quality(image, foliar_metrics=foliar_metrics)
        metrics["foliage_coverage"] = round(coverage, 3)
        if not is_foliar:
            metrics["rejection_category"] = "non_leaf"
            return False, foliar_msg, metrics

        return True, "Image passes all agricultural quality and foliar presence criteria.", metrics

    def validate_foliar_quality(
        self,
        image: Image.Image,
        foliar_metrics: Optional[Dict[str, float]] = None,
    ) -> Tuple[bool, float, str]:
        """Validates that the uploaded image contains legitimate foliar vegetation.

        Uses both HSV color-space bounds and Excess Green Index (ExG = 2G - R - B)
        plus central-region plant presence to reject non-leaf or obstructed photos.

        Returns:
            Tuple of (is_valid, foliage_coverage_ratio, message)
        """
        foliar = foliar_metrics if foliar_metrics is not None else self._compute_foliar_metrics(image)
        coverage_ratio = foliar["foliage_coverage"]
        exg_ratio = foliar["exg_ratio"]
        center_coverage = foliar["center_coverage"]

        if coverage_ratio < self.MIN_FOLIAGE_THRESHOLD or exg_ratio < self.MIN_EXG_THRESHOLD:
            msg = (
                f"Image rejected: Foliar coverage ({coverage_ratio:.1%}, ExG {exg_ratio:.1%}) is below the minimum required "
                f"threshold ({self.MIN_FOLIAGE_THRESHOLD:.0%}). Please upload a clear photo centered on crop foliage."
            )
            return False, coverage_ratio, msg

        if center_coverage < self.MIN_CENTER_FOLIAGE_THRESHOLD:
            msg = (
                f"Image rejected: Center region foliar coverage ({center_coverage:.1%}) is below the minimum required "
                f"threshold ({self.MIN_CENTER_FOLIAGE_THRESHOLD:.0%}) due to excessive background or obstruction. "
                f"Please center the crop leaf in the frame."
            )
            return False, coverage_ratio, msg

        return True, coverage_ratio, "Valid foliar vegetation confirmed."

    def get_honest_severity(self, predicted_class: str) -> Tuple[DiagnosisSeverity, Optional[float], str]:
        """Returns clinically honest severity without fabricating unvalidated area percentages.

        Healthy foliage baseline is 0.0% / HEALTHY; diseased or uncertain predictions return
        UNAVAILABLE / None because pixel-level lesion segmentation masks have not been
        validated against ground-truth field annotations.
        """
        norm_class = (predicted_class or "").strip().lower()
        if "healthy" in norm_class:
            return DiagnosisSeverity.HEALTHY, 0.0, "HEALTHY_BASELINE"
        return DiagnosisSeverity.UNAVAILABLE, None, "UNVALIDATED_NO_SEGMENTATION_MASKS"

    def estimate_foliar_severity(
        self,
        image: Image.Image,
        predicted_class: str,
        crop: Optional[str] = None,
    ) -> Tuple[DiagnosisSeverity, Optional[float]]:
        """Legacy color-heuristic prototype for foliar lesion area estimation.

        NOTE: Unvalidated against ground-truth pixel segmentation masks; kept for
        unit-test backwards compatibility only. Production diagnostic endpoints must
        use ``get_honest_severity()`` and report ``UNAVAILABLE`` / ``None`` for
        diseased classes until a validated segmentation dataset is available.

        Args:
            image: PIL Image of the crop leaf.
            predicted_class: Classification label (Sugarcane, Tomato, or Onion class).
            crop: Optional crop identifier ('sugarcane', 'tomato', 'onion').

        Returns:
            Tuple of (DiagnosisSeverity, affected_area_percentage).
        """
        norm_class = predicted_class.strip().lower()
        if "healthy" in norm_class:
            return DiagnosisSeverity.HEALTHY, 0.0

        rgb_img = image.convert("RGB")
        arr = np.array(rgb_img, dtype=float) / 255.0
        r, g, b = arr[..., 0], arr[..., 1], arr[..., 2]
        exg = 2 * g - r - b

        hsv_img = rgb_img.convert("HSV")
        hsv_arr = np.array(hsv_img, dtype=float)
        h = hsv_arr[..., 0]
        s = hsv_arr[..., 1] / 255.0
        v = hsv_arr[..., 2] / 255.0

        # Segment total leaf blade (both healthy green tissue and necrotic lesions)
        # Excludes non-foliar neutral background
        leaf_mask = (s > 0.08) & (v > 0.08)
        total_leaf_pixels = int(np.sum(leaf_mask))

        if total_leaf_pixels == 0:
            return DiagnosisSeverity.UNAVAILABLE, None

        # ----------------------------------------------------------------------
        # Target Pathological Lesion Segmentation
        # ----------------------------------------------------------------------
        # Sugarcane: Red Rot
        if "redrot" in norm_class or "red_rot" in norm_class:
            lesion_mask = leaf_mask & (
                ((r > g * 1.05) & (s > 0.15)) | ((h < 26) & (s > 0.20)) | ((v < 0.25) & (s > 0.20))
            )
        # Sugarcane: Rust
        elif "rust" in norm_class:
            lesion_mask = leaf_mask & (
                ((h < 35) & (s > 0.25) & (r > g)) | ((r > g * 1.08) & (s > 0.20))
            )
        # Sugarcane: Yellow Leaf Disease / Mosaic
        elif norm_class in ("yellow", "mosaic") or ("sugarcane" in (crop or "").lower() and "yellow" in norm_class):
            lesion_mask = leaf_mask & (
                ((h >= 24) & (h <= 48) & (exg < 0.08)) | ((exg < -0.02) & (s > 0.15))
            )
        # Tomato: Bacterial Spot
        elif "bacterial" in norm_class:
            # Dark brown to black circular lesions often with chlorotic halos
            lesion_mask = leaf_mask & (
                ((v < 0.30) & (s > 0.15)) | ((r > g * 1.05) & (v < 0.40)) | ((h >= 24) & (h <= 48) & (exg < 0.05))
            )
        # Tomato: Early Blight / Target Spot
        elif "early_blight" in norm_class or "target_spot" in norm_class:
            # Concentric dark rings with chlorosis
            lesion_mask = leaf_mask & (
                ((h < 32) & (s > 0.18) & (r > g)) | ((exg < 0.04) & (h < 46))
            )
        # Tomato: Late Blight
        elif "late_blight" in norm_class:
            # Water-soaked rapidly expanding dark necrotic patches
            lesion_mask = leaf_mask & (
                ((v < 0.35) & (s > 0.10)) | ((r > g * 1.02) & (v < 0.45))
            )
        # Tomato: Septoria Leaf Spot
        elif "septoria" in norm_class:
            # Small spots with dark borders and grey/tan centers
            lesion_mask = leaf_mask & (
                ((s < 0.18) & (v > 0.30) & (v < 0.70)) | ((v < 0.28) & (s > 0.10))
            )
        # Tomato: Leaf Mold
        elif "leaf_mold" in norm_class:
            # Pale yellow chlorotic spots and olive velvety patches
            lesion_mask = leaf_mask & (
                ((h >= 26) & (h <= 55) & (exg < 0.06)) | ((v < 0.38) & (s < 0.35))
            )
        # Tomato: Spider Mites
        elif "spider_mites" in norm_class:
            # Yellow stippling, chlorosis, and bronzing
            lesion_mask = leaf_mask & (
                ((exg < 0.03) & (h < 50) & (s > 0.12)) | ((h >= 20) & (h <= 45) & (r > g * 0.95))
            )
        # Tomato: Yellow Leaf Curl Virus
        elif "curl" in norm_class or "yellow_leaf_curl" in norm_class:
            # Intense upward curling and chlorosis of margins
            lesion_mask = leaf_mask & (
                ((h >= 22) & (h <= 52) & (exg < 0.06)) | ((exg < -0.01) & (s > 0.12))
            )
        # Tomato / Generic Mosaic Virus
        elif "mosaic" in norm_class:
            # Light green to yellow mottling
            lesion_mask = leaf_mask & (
                ((exg < 0.05) & (h < 50)) | ((h >= 25) & (h <= 48) & (exg < 0.08))
            )
        # Onion: Purple Blotch
        elif "purple_blotch" in norm_class or "blotch" in norm_class:
            lesion_mask = leaf_mask & (
                ((h < 30) & (s > 0.15) & (r > g)) | ((exg < 0.04) & (h < 45))
            )
        # Onion: Stemphylium Leaf Blight
        elif "stemphylium" in norm_class or "stemphylium_blight" in norm_class:
            lesion_mask = leaf_mask & (
                ((v < 0.35) & (s > 0.10)) | ((h >= 24) & (h <= 48) & (exg < 0.06))
            )
        # Onion: Iris Yellow Spot Virus
        elif "iris_yellow" in norm_class or "iris" in norm_class:
            lesion_mask = leaf_mask & (
                ((h >= 22) & (h <= 52) & (exg < 0.06)) | ((exg < -0.01) & (s > 0.10))
            )
        else:
            # Universal necrotic mask fallback
            lesion_mask = leaf_mask & ((r > g * 1.05) | (h < 26) | (v < 0.28))

        lesion_pixels = int(np.sum(lesion_mask))
        raw_percentage = (lesion_pixels / total_leaf_pixels) * 100.0

        # Constrain to plausible biological limits [1.0%, 95.0%] for confirmed diseases
        affected_area = float(np.clip(raw_percentage, 1.0, 95.0))
        affected_area = round(affected_area, 2)

        # Standard agronomic economic injury mapping:
        # Mild: < 10%
        # Moderate: 10% - 25%
        # Severe: > 25%
        if affected_area < 10.0:
            severity = DiagnosisSeverity.MILD
        elif affected_area < 25.0:
            severity = DiagnosisSeverity.MODERATE
        else:
            severity = DiagnosisSeverity.SEVERE

        logger.info(
            f"Foliar segmentation: {predicted_class} (crop={crop}) -> {affected_area}% affected foliage -> {severity.value}"
        )
        return severity, affected_area


segmentation_service = FoliarSegmentationService()
