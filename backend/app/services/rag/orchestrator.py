"""PikVaidya AI — Multimodal Conversational AI & Multi-Tool Agent Orchestrator.
=============================================================================
Orchestrates multimodal farmer inputs (Text, Image, PDF, Voice) across 7 tools:
  1. Image Validation, OOD Crop Gate & Disease Screening (`crop_diagnosis_tool`)
  2. Microclimate, In-Situ IoT & Spray Window Risk (`weather_risk_tool`)
  3. Soil Health Card & Nutrient Intelligence (`soil_analysis_tool`)
  4. Grounded Agricultural RAG & A-K CIBRC Prescriptions (`rag_knowledge_tool`)
  5. Crop Production & Yield Range Intelligence (`yield_estimation_tool`)
  6. Farm Cost, Break-Even & Profitability Intelligence (`farm_economics_tool`)
  7. KVK / Agricultural Officer Expert Referral (`expert_referral_tool`)

Supports DB-backed persistent conversation threads, consent-gated FarmerMemory,
user corrections, concise clarifications, optional grounded LLM synthesis, and
incremental SSE streaming.
"""

import io
import os
import re
import json
import time
import base64
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import AsyncGenerator, Dict, List, Optional, Any, Tuple
import httpx
from PIL import Image
from starlette.datastructures import UploadFile
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.services.rag.assistant import rag_assistant, ChatSession, ChatMessage, _UNSET
from app.services.rag.grounding import (
    AgriculturalGroundingEngine,
    STATUTORY_DISCLAIMER_EN,
    STATUTORY_DISCLAIMER_MR,
    STATUTORY_DISCLAIMER_HI,
)
from app.services.rag.farmer_formatter import (
    format_farmer_disease_guidance,
    format_urea_fertilizer_guidance,
    localize_crop_name,
)
from app.services.rag.agronomy_advisor import (
    build_practical_agronomy_reply,
    detect_agronomy_intent,
)
from app.services.rag.indexer import rag_indexer
from app.services.rag.fact_checker import AgriculturalFactChecker
from app.services.rag.differential_diagnosis import DifferentialDiagnosisEngine
from app.services.rag.web_researcher import (
    LiveAgriculturalWebResearcher,
    live_web_researcher,
)
from app.services.crop_detector import crop_detector
from app.services.segmentation_service import segmentation_service
from app.services.diagnostic_service import diagnostic_service
from app.services.weather_service import weather_service
from app.services.weather.locations import MAHARASHTRA_DISTRICTS, resolve_location
from app.services.recommendation_engine import recommendation_engine
from app.services.soil_service import soil_service
from app.services.yield_service import yield_service
from app.services.economics_service import economics_service
from app.models.crop_cycle import CropCycle
from app.models.diagnosis import Diagnosis
from app.models.farm import Farm
from app.models.farm_economics import ExpenseCategory
from app.models.soil_report import SoilReport
from app.models.user import User
from app.schemas.advisory import AdvisoryGenerateRequest
from app.schemas.assistant import (
    MultimodalChatRequest,
    MultimodalChatResponse,
    ToolExecutionTrace,
)
from app.schemas.soil import SoilAnalysisRequest
from app.schemas.yield_economics import (
    InlineExpenseItem,
    ProfitabilityRequest,
    YieldEstimateRequest,
)

logger = logging.getLogger(__name__)

SUPPORTED_CROPS = ("sugarcane", "tomato", "onion", "soybean")

CROP_ALIASES: Dict[str, str] = {
    "sugarcane": "sugarcane",
    "cane": "sugarcane",
    "usa": "sugarcane",
    "usachi": "sugarcane",
    "usavar": "sugarcane",
    "ganne": "sugarcane",
    "ganna": "sugarcane",
    "ऊस": "sugarcane",
    "उस": "sugarcane",
    "उसा": "sugarcane",
    "उसावर": "sugarcane",
    "ऊसाची": "sugarcane",
    "गन्ना": "sugarcane",
    "गन्ने": "sugarcane",
    "tomato": "tomato",
    "tomatoes": "tomato",
    "tamatar": "tomato",
    "tamaatar": "tomato",
    "टोमॅटो": "tomato",
    "टमाटर": "tomato",
    "onion": "onion",
    "onions": "onion",
    "kanda": "onion",
    "kandyachi": "onion",
    "pyaj": "onion",
    "pyaaz": "onion",
    "कांदा": "onion",
    "कांदे": "onion",
    "कांद्या": "onion",
    "प्याज": "onion",
    "soybean": "soybean",
    "soya": "soybean",
    "soyabean": "soybean",
    "soyabin": "soybean",
    "सोयाबीन": "soybean",
}

UNSUPPORTED_CROP_ALIASES: Dict[str, str] = {
    "cotton": "cotton",
    "कापूस": "cotton",
    "कपास": "cotton",
    "wheat": "wheat",
    "गहू": "wheat",
    "गेहूं": "wheat",
    "rice": "rice",
    "paddy": "paddy",
    "भात": "rice",
    "धान": "paddy",
    "maize": "maize",
    "corn": "corn",
    "मका": "maize",
    "मक्का": "maize",
    "grape": "grapes",
    "grapes": "grapes",
    "द्राक्षे": "grapes",
    "अंगूर": "grapes",
    "pomegranate": "pomegranate",
    "डाळिंब": "pomegranate",
    "अनार": "pomegranate",
    "banana": "banana",
    "केळी": "banana",
    "केला": "banana",
    "chilli": "chilli",
    "chili": "chilli",
    "मिरची": "chilli",
    "मिर्च": "chilli",
    "potato": "potato",
    "बटाटा": "potato",
    "आलू": "potato",
    "gram": "gram",
    "chickpea": "chickpea",
    "tur": "pigeonpea",
    "turmeric": "turmeric",
    "ginger": "ginger",
    "groundnut": "groundnut",
    "bajra": "bajra",
    "jowar": "jowar",
}

VARIETY_PATTERNS: List[Tuple[re.Pattern, str]] = [
    (re.compile(r"\bco[\s\-]?86032\b", re.IGNORECASE), "Co 86032"),
    (re.compile(r"\bcom?[\s\-]?0265\b", re.IGNORECASE), "CoM 0265"),
    (re.compile(r"\bms[\s\-]?10001\b", re.IGNORECASE), "MS 10001"),
    (re.compile(r"\bvsi[\s\-]?08005\b", re.IGNORECASE), "VSI 08005"),
    (re.compile(r"\babhinav\b", re.IGNORECASE), "Abhinav"),
    (re.compile(r"\barka\s+rakshak\b", re.IGNORECASE), "Arka Rakshak"),
    (re.compile(r"\bsaaho\b", re.IGNORECASE), "Saaho"),
    (re.compile(r"\bbhima\s+super\b", re.IGNORECASE), "Bhima Super"),
    (re.compile(r"\bbhima\s+kiran\b", re.IGNORECASE), "Bhima Kiran"),
    (re.compile(r"\bbhima\s+shakti\b", re.IGNORECASE), "Bhima Shakti"),
    (re.compile(r"\bn[\-\s]?53\b", re.IGNORECASE), "N-53"),
]

GROWTH_STAGE_PATTERNS: List[Tuple[re.Pattern, str]] = [
    (re.compile(r"\b(?:germination|planting|transplanting|seedling)\b|उगवण|लागवड|अंकुरण|रोपाई", re.IGNORECASE), "germination"),
    (re.compile(r"\b(?:tillering|formative)\b|फुटवा|फुटवे|कल्ले", re.IGNORECASE), "tillering"),
    (re.compile(r"\bgrand\s*growth\b|जोमदार\s*वाढ|तीव्र\s*बढ़वार", re.IGNORECASE), "grand_growth"),
    (re.compile(r"\bvegetative\b|शाकीय\s*वाढ|वानस्पतिक", re.IGNORECASE), "vegetative"),
    (re.compile(r"\b(?:flowering|blossom)\b|फुलोरा|फूल", re.IGNORECASE), "flowering"),
    (re.compile(r"\bfruiting\b|फळधारणा|फल", re.IGNORECASE), "fruiting"),
    (re.compile(r"\bbulking\b|कांदा\s*पोसणे", re.IGNORECASE), "bulking"),
    (re.compile(r"\b(?:maturity|ripening|harvesting)\b|पक्वता|तोडणी|परिपक्वता", re.IGNORECASE), "maturity"),
]

IRRIGATION_PATTERNS: List[Tuple[re.Pattern, str]] = [
    (re.compile(r"\bdrip\b|ठिबक|ड्रिप", re.IGNORECASE), "drip"),
    (re.compile(r"\bsprinkler\b|तुषार|स्प्रिंकलर", re.IGNORECASE), "sprinkler"),
    (re.compile(r"\bfurrow\b|सरी|नाली", re.IGNORECASE), "furrow"),
    (re.compile(r"\bflood\b|पाट\s*पाणी", re.IGNORECASE), "flood"),
    (re.compile(r"\brainfed\b|जिरायत|बारानी", re.IGNORECASE), "rainfed"),
]

DISTRICT_DEVANAGARI: Dict[str, str] = {
    "पुणे": "Pune",
    "कोल्हापूर": "Kolhapur",
    "नाशिक": "Nashik",
    "सातारा": "Satara",
    "सांगली": "Sangli",
    "सोलापूर": "Solapur",
    "अहमदनगर": "Ahmednagar",
    "नगर": "Ahmednagar",
    "जळगाव": "Jalgaon",
    "औरंगाबाद": "Aurangabad",
    "छत्रपती संभाजीनगर": "Aurangabad",
    "लातूर": "Latur",
    "नागपूर": "Nagpur",
    "अमरावती": "Amravati",
    "नांदेड": "Nanded",
    "परभणी": "Parbhani",
    "पुणे": "Pune",
    "नासिक": "Nashik",
    "कोल्हापुर": "Kolhapur",
}

DISEASE_HINT_PATTERNS: List[Tuple[re.Pattern, str]] = [
    (re.compile(r"red\s*rot|तांबडे\s*कूज|लाल\s*सड|लाल\s*सड़न", re.IGNORECASE), "RedRot"),
    (re.compile(r"\brust\b|तांबेरा|रतुआ", re.IGNORECASE), "Rust"),
    (re.compile(r"mosaic|मोझॅक|मोज़ेक", re.IGNORECASE), "Mosaic"),
    (re.compile(r"yellow\s*leaf|पिवळे\s*पान|पीली\s*पत्ती", re.IGNORECASE), "Yellow"),
    (re.compile(r"early\s*blight|लवकर\s*येणारा\s*करपा|अगेती\s*झुलसा", re.IGNORECASE), "Early_blight"),
    (re.compile(r"late\s*blight|उशिरा\s*येणारा\s*करपा|पछेती\s*झुलसा", re.IGNORECASE), "Late_blight"),
    (re.compile(r"bacterial\s*spot|जिवाणूजन्य\s*ठिपके", re.IGNORECASE), "Bacterial_spot"),
    (re.compile(r"purple\s*blotch|जांभळा\s*करपा|बैंगनी\s*धब्बा", re.IGNORECASE), "Purple_blotch"),
    (re.compile(r"stemphylium|स्टेमफिलियम", re.IGNORECASE), "Stemphylium_blight"),
    (re.compile(r"anthracnose|अँथ्रॅकनोज", re.IGNORECASE), "Anthracnose"),
]

SOIL_KEYWORDS = {
    "soil", "ph", "ec", "npk", "nitrogen", "phosphorus", "potassium", "organic carbon",
    "micronutrient", "zinc", "iron", "boron", "sulphur", "sulfur", "fertilizer",
    "fertiliser", "urea", "dap", "mop", "gypsum", "compost", "fym", "nutrient",
    "soil health card", "saline", "salinity", "माती", "जमीन", "जमिनीत", "खारवट", "खारवटपणा",
    "मृदा", "सामू", "खत", "युरिया", "नत्र", "स्फुरद",
    "पालाश", "जस्त", "सेंद्रिय", "मिट्टी", "खाद", "उर्वरक", "नाइट्रोजन", "फास्फोरस", "पोटाश",
}

WEATHER_KEYWORDS = {
    "weather", "spray", "rain", "temperature", "humidity", "wind", "forecast", "fog", "heat",
    "हवामान", "फवारणी", "पाऊस", "पावसात", "तापमान", "वारा", "धुके", "आर्द्रता", "आर्द्रतेमुळे",
    "मौसम", "छिड़काव", "बारिश", "नमी", "धूप", "गर्मी",
}

YIELD_KEYWORDS = {
    "yield", "production", "harvest", "tonnes", "tonne", "quintal", "schedule",
    "irrigation schedule", "how much produce", "expected output",
    "उत्पादन", "तोडणी", "वेळापत्रक", "टन", "उपज", "पैदावार", "कटाई", "अनुसूची",
}

ECONOMICS_KEYWORDS = {
    "cost", "expense", "expenses", "profit", "loss", "margin", "break-even",
    "breakeven", "budget", "revenue", "income", "price", "roi", "scenario",
    "profitability", "खर्च", "नफा", "तोटा", "बजेट", "उत्पन्न", "बाजारभाव",
    "लागत", "मुनाफा", "नुकसान", "बजट", "कमाई", "बिक्री",
}

EXPERT_KEYWORDS = {
    "expert", "kvk", "officer", "scientist", "agronomist", "doctor", "krishi vigyan",
    "तज्ज्ञ", "कृषी अधिकारी", "कृषी विज्ञान केंद्र", "सल्लागार", "विशेषज्ञ", "कृषि वैज्ञानिक",
}


def _infer_image_filename(img_raw: bytes, fallback_name: str) -> str:
    """Infers an accurate image filename extension from decoded image bytes."""
    format_ext_map = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}
    try:
        with Image.open(io.BytesIO(img_raw)) as img:
            fmt = (img.format or "").upper()
    except Exception:
        return fallback_name

    ext = format_ext_map.get(fmt)
    if not ext:
        return fallback_name

    stem = Path(fallback_name).stem or "foliar_scan"
    current_ext = Path(fallback_name).suffix.lower()
    if fmt == "JPEG" and current_ext in {".jpg", ".jpeg"}:
        return f"{stem}{current_ext}"
    return f"{stem}{ext}"


def _farmer_friendly_image_error(raw_error: str, lang: str) -> str:
    """Translates technical image validation/decoding errors into simple farmer-friendly language."""
    msg = (raw_error or "").lower()
    norm_lang = lang if lang in ("mr", "hi", "en") else "en"

    if any(k in msg for k in ("resolution", "dimension", "too low", "exceed maximum")):
        return {
            "mr": "फोटो खूप छोटा किंवा अस्पष्ट आहे.",
            "hi": "फोटो बहुत छोटी या धुंधली है।",
            "en": "The photo is too small or unclear.",
        }[norm_lang]

    if any(k in msg for k in ("blur", "focus", "sharpness")):
        return {
            "mr": "फोटो धूसर (ब्लर) आहे.",
            "hi": "फोटो धुंधली है।",
            "en": "The photo is blurry.",
        }[norm_lang]

    if any(k in msg for k in ("dark", "underexpos")):
        return {
            "mr": "फोटोमध्ये खूप अंधार आहे.",
            "hi": "फोटो में बहुत अंधेरा है।",
            "en": "The photo is too dark.",
        }[norm_lang]

    if any(k in msg for k in ("bright", "glare", "overexpos", "flash", "washed out")):
        return {
            "mr": "फोटोवर खूप चमक किंवा कडक ऊन पडले आहे.",
            "hi": "फोटो पर बहुत ज्यादा चमक या तेज धूप है।",
            "en": "There is too much glare or sunlight on the photo.",
        }[norm_lang]

    if any(k in msg for k in ("foliage", "coverage", "foliar coverage")):
        return {
            "mr": "या फोटोमध्ये पिकाचे पान स्पष्ट दिसत नाही (फोटोत कदाचित बाटली, पिशवी किंवा इतर काहीतरी असावे).",
            "hi": "इस फोटो में फसल की पत्ती साफ नहीं दिख रही है (शायद फोटो में बोतल, थैला या कोई और चीज है)।",
            "en": "We could not clearly see a crop leaf in this photo (it may show something else like a bottle, bag, or background).",
        }[norm_lang]

    if any(k in msg for k in ("unsupported crop", "ood", "out-of-distribution", "ambiguous crop")):
        return {
            "mr": "या फोटोतील पीक ऊस, टोमॅटो किंवा कांदा म्हणून निश्चित ओळखता आले नाही.",
            "hi": "इस फोटो में फसल की पहचान गन्ना, टमाटर या प्याज के रूप में नहीं हो सकी।",
            "en": "We could not match this leaf photo to Sugarcane, Tomato, or Onion.",
        }[norm_lang]

    if any(k in msg for k in ("format", "header", "decode", "cannot identify", "invalid image")):
        return {
            "mr": "ही फाइल सामान्य फोटोसारखी उघडता आली नाही (कृपया JPG किंवा PNG फोटो वापरा).",
            "hi": "यह फाइल सामान्य फोटो की तरह नहीं खुल सकी (कृपया JPG या PNG फोटो भेजें)।",
            "en": "This file could not be opened as a normal photo (please use JPG or PNG).",
        }[norm_lang]

    return {
        "mr": "हा फोटो नीट तपासता आला नाही.",
        "hi": "इस फोटो की ठीक से जांच नहीं हो सकी।",
        "en": "This photo could not be checked clearly.",
    }[norm_lang]


def _chunk_markdown_tokens(text: str, words_per_chunk: int = 3) -> List[str]:
    """Splits markdown text into incremental chunks while preserving exact whitespace and \\n\\n blocks."""
    if not text:
        return []
    pieces = re.findall(r"\n+|[^\s\n]+[ \t]*|[ \t]+", text)
    chunks: List[str] = []
    buf: List[str] = []
    word_count = 0
    for p in pieces:
        if "\n" in p:
            if buf:
                chunks.append("".join(buf))
                buf = []
                word_count = 0
            chunks.append(p)
        else:
            buf.append(p)
            if p.strip():
                word_count += 1
            if word_count >= words_per_chunk:
                chunks.append("".join(buf))
                buf = []
                word_count = 0
    if buf:
        chunks.append("".join(buf))
    return chunks


class LLMToolOrchestrator:
    """Autonomous multi-tool conversational orchestrator for multimodal agricultural inquiries."""

    def __init__(self):
        self.supported_crops = list(SUPPORTED_CROPS)

    # ------------------------------------------------------------------
    # Crop, Correction & Context Extraction Helpers
    # ------------------------------------------------------------------
    def _detect_crop_and_corrections(
        self,
        message: str,
        explicit_crop: Optional[str],
        session: ChatSession,
        memory_dict: Optional[Dict[str, Any]],
        db_crop_cycle: Optional[CropCycle],
    ) -> Dict[str, Any]:
        """Resolves target crop, explicit unsupported crop, crop corrections, and applied treatments."""
        msg_lower = (message or "").lower()
        found_supported: List[str] = []
        found_unsupported: List[str] = []

        for alias, canonical in CROP_ALIASES.items():
            if re.search(rf"(?<!\w){re.escape(alias)}(?!\w)", msg_lower):
                if canonical not in found_supported:
                    found_supported.append(canonical)
        for alias, label in UNSUPPORTED_CROP_ALIASES.items():
            if re.search(rf"(?<!\w){re.escape(alias)}(?!\w)", msg_lower):
                if label not in found_unsupported:
                    found_unsupported.append(label)

        correction_markers = (
            "no,", "no ", "not ", "actually", "instead", "wrong crop", "change crop",
            "my crop is", "this is ", "it is ", "it's ",
            "नहीं", "मेरी फसल", "यह ", "नाही", "माझे पीक", "हे ",
        )
        is_correction_phrase = any(m in msg_lower for m in correction_markers)

        # Check explicit crop correction ("not sugarcane, it's tomato" or "no, this is cotton")
        negated_crops = set()
        for alias, canonical in CROP_ALIASES.items():
            if re.search(rf"(?:not|नहीं|नाही)\s+{re.escape(alias)}|{re.escape(alias)}\s+(?:नहीं|नाही)", msg_lower):
                negated_crops.add(canonical)

        corrected_crop: Optional[str] = None
        corrected_unsupported: Optional[str] = None
        if is_correction_phrase:
            non_negated_sup = [c for c in found_supported if c not in negated_crops]
            if non_negated_sup:
                corrected_crop = non_negated_sup[-1]
            elif found_unsupported:
                corrected_unsupported = found_unsupported[-1]

        # Check "already sprayed / applied ..." treatment history
        treatment_note: Optional[str] = None
        sprayed_chemicals: List[str] = []
        applied_fertilizers: List[str] = []
        spray_match = re.search(
            r"(?:already|have|i)\s+(?:sprayed|used|applied)\s+([a-zA-Z0-9\s\-%]+?)(?:[.,;]|$|\s+(?:on|for|yesterday|today|last))",
            msg_lower,
        )
        if not spray_match:
            spray_match = re.search(
                r"(?:आधीच|पहले\s*ही)\s+([^\s.,;]+(?:\s+[^\s.,;]+)?)\s+(?:फवारले|फवारणी|छिड़काव|टाकले|डाला)",
                message or "",
            )
        if spray_match:
            item_name = spray_match.group(1).strip()
            if item_name:
                treatment_note = item_name
                if any(f in item_name.lower() for f in ("urea", "dap", "mop", "npk", "potash", "युरिया", "खत", "खाद")):
                    applied_fertilizers.append(item_name)
                else:
                    sprayed_chemicals.append(item_name)

        # Final crop resolution priority
        raw_exp = (explicit_crop or "").strip().lower()
        unsupported_crop: Optional[str] = None
        resolved_crop: Optional[str] = None
        explicit_crop_was_given = raw_exp not in ("", "auto", "unknown", "detect", "none")

        if corrected_crop:
            resolved_crop = corrected_crop
        elif corrected_unsupported:
            unsupported_crop = corrected_unsupported
        elif explicit_crop_was_given:
            mapped_exp = CROP_ALIASES.get(raw_exp, raw_exp)
            if mapped_exp in self.supported_crops:
                resolved_crop = mapped_exp
            else:
                unsupported_crop = UNSUPPORTED_CROP_ALIASES.get(raw_exp, raw_exp)
        elif found_supported:
            resolved_crop = found_supported[-1]
        elif found_unsupported:
            unsupported_crop = found_unsupported[-1]
        elif session.active_crop in self.supported_crops:
            resolved_crop = session.active_crop
        elif memory_dict and memory_dict.get("active_crop") in self.supported_crops:
            resolved_crop = memory_dict["active_crop"]
        elif db_crop_cycle and (db_crop_cycle.crop or "").lower().strip() in self.supported_crops:
            resolved_crop = db_crop_cycle.crop.lower().strip()

        return {
            "resolved_crop": resolved_crop,
            "unsupported_crop": unsupported_crop,
            "is_crop_correction": bool(corrected_crop or corrected_unsupported),
            "corrected_from": session.active_crop if (corrected_crop or corrected_unsupported) else None,
            "treatment_note": treatment_note,
            "sprayed_chemicals": sprayed_chemicals,
            "applied_fertilizers": applied_fertilizers,
            "explicit_crop_for_tool": (
                unsupported_crop
                if unsupported_crop
                else (resolved_crop if (explicit_crop_was_given or corrected_crop or found_supported) else "auto")
            ),
        }

    def _extract_memory_updates(
        self,
        message: str,
        request: MultimodalChatRequest,
        resolved_crop: Optional[str],
        crop_info: Dict[str, Any],
        soil_parsed: Optional[Dict[str, Any]],
        diag_result: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Extracts farmer/farm attributes from request + message for consent-gated memory."""
        updates: Dict[str, Any] = {}
        msg = message or ""
        msg_lower = msg.lower()

        if resolved_crop in self.supported_crops:
            updates["active_crop"] = resolved_crop

        # District / location
        if request.district:
            updates["district"] = request.district.strip()
            updates["farmer_location"] = request.district.strip()
        else:
            for d_name in MAHARASHTRA_DISTRICTS:
                if re.search(rf"\b{re.escape(d_name)}\b", msg_lower):
                    canonical = d_name.capitalize()
                    updates["district"] = canonical
                    updates["farmer_location"] = canonical
                    break
            if "district" not in updates:
                for dev_d, en_d in DISTRICT_DEVANAGARI.items():
                    if dev_d in msg:
                        updates["district"] = en_d
                        updates["farmer_location"] = en_d
                        break

        # Farm size (acres)
        if request.farm_area_acres and request.farm_area_acres > 0:
            updates["farm_size_acres"] = float(request.farm_area_acres)
        else:
            acre_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:acres?|एकर|एकड़)", msg_lower)
            if acre_match:
                updates["farm_size_acres"] = float(acre_match.group(1))

        # Variety
        for pat, var_name in VARIETY_PATTERNS:
            if pat.search(msg):
                updates["crop_variety"] = var_name
                break

        # Growth stage
        for pat, stg in GROWTH_STAGE_PATTERNS:
            if pat.search(msg):
                updates["growth_stage"] = stg
                break

        # Soil type
        if soil_parsed and soil_parsed.get("soil_type"):
            updates["soil_type"] = soil_parsed["soil_type"]
        else:
            for pat, s_type in soil_service.SOIL_TYPE_PATTERNS:
                if pat.search(msg):
                    updates["soil_type"] = s_type
                    break

        # Irrigation system
        for pat, irr in IRRIGATION_PATTERNS:
            if pat.search(msg):
                updates["irrigation_system"] = irr
                break

        # Budget constraints
        budget_match = re.search(r"budget\s*(?:is|of|:)?\s*(?:rs\.?|inr|₹)?\s*(\d[\d,]*)", msg_lower)
        if budget_match:
            updates["budget_constraints"] = f"INR {budget_match.group(1)}"
        elif any(k in msg_lower for k in ("low budget", "limited budget", "tight budget", "कमी खर्च", "कम बजट")):
            updates["budget_constraints"] = "low_budget"

        # Treatments & diseases
        if crop_info.get("sprayed_chemicals"):
            updates["pesticide_history"] = crop_info["sprayed_chemicals"]
        if crop_info.get("applied_fertilizers"):
            updates["fertilizer_history"] = crop_info["applied_fertilizers"]
        if diag_result and not diag_result.get("is_uncertain") and diag_result.get("disease_name_en"):
            updates["previous_disease_observations"] = [
                f"{diag_result.get('crop')}: {diag_result.get('disease_name_en')}"
            ]

        return updates

    def _parse_inline_expenses_from_text(self, message: str) -> List[InlineExpenseItem]:
        """Parses farmer-entered inline expense figures mentioned naturally in chat text."""
        msg = message or ""
        patterns: List[Tuple[re.Pattern, ExpenseCategory]] = [
            (re.compile(r"(?:land\s*prep(?:aration)?|ploughing|नांगरणी)\s*(?:cost|is|:|-|rs\.?|inr|₹)?\s*(\d+(?:\.\d+)?)", re.I), ExpenseCategory.LAND_PREPARATION),
            (re.compile(r"(?:seeds?|setts?|planting|बियाणे|बेणे|बीज)\s*(?:cost|is|:|-|rs\.?|inr|₹)?\s*(\d+(?:\.\d+)?)", re.I), ExpenseCategory.SEEDS_PLANTING_MATERIALS),
            (re.compile(r"(?:fertilizer|fertiliser|urea|dap|खत|उर्वरक)\s*(?:cost|is|:|-|rs\.?|inr|₹)?\s*(\d+(?:\.\d+)?)", re.I), ExpenseCategory.FERTILIZERS),
            (re.compile(r"(?:pesticide|fungicide|spray|crop\s*protection|औषध|फवारणी|दवा)\s*(?:cost|is|:|-|rs\.?|inr|₹)?\s*(\d+(?:\.\d+)?)", re.I), ExpenseCategory.CROP_PROTECTION),
            (re.compile(r"(?:irrigation|water|सिंचन|पाणी)\s*(?:cost|is|:|-|rs\.?|inr|₹)?\s*(\d+(?:\.\d+)?)", re.I), ExpenseCategory.IRRIGATION),
            (re.compile(r"(?:electricity|diesel|fuel|वीज|डिझेल)\s*(?:cost|is|:|-|rs\.?|inr|₹)?\s*(\d+(?:\.\d+)?)", re.I), ExpenseCategory.ELECTRICITY_FUEL),
            (re.compile(r"(?:labour|labor|workers?|मजुरी|मजदूरी)\s*(?:cost|is|:|-|rs\.?|inr|₹)?\s*(\d+(?:\.\d+)?)", re.I), ExpenseCategory.LABOUR),
            (re.compile(r"(?:machinery|tractor|ट्रॅक्टर)\s*(?:cost|is|:|-|rs\.?|inr|₹)?\s*(\d+(?:\.\d+)?)", re.I), ExpenseCategory.MACHINERY),
            (re.compile(r"(?:harvesting|तोडणी|कटाई)\s*(?:cost|is|:|-|rs\.?|inr|₹)?\s*(\d+(?:\.\d+)?)", re.I), ExpenseCategory.HARVESTING),
            (re.compile(r"(?:transport(?:ation)?|वाहतूक)\s*(?:cost|is|:|-|rs\.?|inr|₹)?\s*(\d+(?:\.\d+)?)", re.I), ExpenseCategory.TRANSPORTATION),
            (re.compile(r"(?:storage|साठवणूक)\s*(?:cost|is|:|-|rs\.?|inr|₹)?\s*(\d+(?:\.\d+)?)", re.I), ExpenseCategory.STORAGE),
        ]
        items: List[InlineExpenseItem] = []
        for pat, cat in patterns:
            m = pat.search(msg)
            if m:
                try:
                    amt = float(m.group(1))
                    if amt >= 0:
                        items.append(InlineExpenseItem(category=cat, amount_inr=amt, source_type="farmer_entered"))
                except ValueError:
                    continue
        return items

    @staticmethod
    def _normalize_expense_category(raw_cat: Optional[str]) -> ExpenseCategory:
        cleaned = (raw_cat or "other_costs").strip().lower().replace(" ", "_").replace("-", "_")
        for cat in ExpenseCategory:
            if cat.value == cleaned:
                return cat
        alias_map = {
            "seed": ExpenseCategory.SEEDS_PLANTING_MATERIALS,
            "seeds": ExpenseCategory.SEEDS_PLANTING_MATERIALS,
            "fertilizer": ExpenseCategory.FERTILIZERS,
            "pesticide": ExpenseCategory.CROP_PROTECTION,
            "pesticides": ExpenseCategory.CROP_PROTECTION,
            "spray": ExpenseCategory.CROP_PROTECTION,
            "labor": ExpenseCategory.LABOUR,
            "electricity": ExpenseCategory.ELECTRICITY_FUEL,
            "fuel": ExpenseCategory.ELECTRICITY_FUEL,
            "transport": ExpenseCategory.TRANSPORTATION,
            "harvest": ExpenseCategory.HARVESTING,
        }
        return alias_map.get(cleaned, ExpenseCategory.OTHER_COSTS)

    # ------------------------------------------------------------------
    # Tool 1: Image Quality, OOD Crop Gate & Disease Screening
    # ------------------------------------------------------------------
    async def execute_crop_diagnosis_tool(
        self,
        image_bytes: bytes,
        crop: Optional[str] = "auto",
        filename: str = "foliar_scan.jpg",
    ) -> Tuple[Dict[str, Any], ToolExecutionTrace]:
        """Tool 1: Validates image quality, runs OOD crop gate, and executes calibrated disease screening."""
        start_t = time.perf_counter()
        try:
            pil_img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
            is_valid, failure_reason, quality_metrics = segmentation_service.validate_image_quality(pil_img)
            if not is_valid:
                duration_ms = (time.perf_counter() - start_t) * 1000.0
                trace = ToolExecutionTrace(
                    tool_name="crop_diagnosis_tool",
                    status="FAILED",
                    summary=f"Quality check rejected image: {failure_reason}",
                    latency_ms=round(duration_ms, 2),
                )
                return {
                    "error": failure_reason,
                    "quality": quality_metrics,
                    "rejection_category": quality_metrics.get("rejection_category", "quality"),
                }, trace

            raw_crop = (crop or "auto").lower().strip()
            if raw_crop in ("", "auto", "unknown", "detect", "none"):
                ood_res = crop_detector.identify_crop_with_ood(image_bytes)
                if ood_res.get("is_ood") or not ood_res.get("is_supported"):
                    duration_ms = (time.perf_counter() - start_t) * 1000.0
                    reason = ood_res.get("reason", "Out-of-distribution or ambiguous crop leaf.")
                    trace = ToolExecutionTrace(
                        tool_name="crop_diagnosis_tool",
                        status="FAILED",
                        summary=f"OOD crop gate rejected image: {reason}",
                        latency_ms=round(duration_ms, 2),
                    )
                    return {
                        "error": f"OOD crop rejected: {reason}",
                        "rejection_category": "ood_crop",
                        "crop_detection": ood_res,
                    }, trace
                target_crop = ood_res["crop"]
            elif raw_crop in self.supported_crops:
                target_crop = raw_crop
            else:
                duration_ms = (time.perf_counter() - start_t) * 1000.0
                err = f"Unsupported crop '{raw_crop}'. PikVaidya AI currently supports Sugarcane, Tomato, and Onion only."
                trace = ToolExecutionTrace(
                    tool_name="crop_diagnosis_tool",
                    status="FAILED",
                    summary=err,
                    latency_ms=round(duration_ms, 2),
                )
                return {
                    "error": err,
                    "rejection_category": "unsupported_crop",
                    "unsupported_crop": raw_crop,
                }, trace

            upload_file = UploadFile(filename=filename, file=io.BytesIO(image_bytes))
            pred = await diagnostic_service.run_standalone_prediction(
                file=upload_file,
                crop=target_crop,
                generate_gradcam=True,
            )
            duration_ms = (time.perf_counter() - start_t) * 1000.0

            advisory_status = pred.advisory_status
            is_uncertain = (advisory_status == "UNCERTAIN_PREDICTION") or (pred.confidence < 0.50)
            is_provisional = (not is_uncertain) and (pred.confidence < 0.75)

            if is_uncertain:
                disease_en = "Uncertain Foliar Symptoms"
                disease_mr = "अस्पष्ट पानांवरील लक्षणे"
                severity = "UNAVAILABLE"
                affected_pct = None
            else:
                disease_en = pred.predicted_class
                disease_mr = pred.details.get("disease_name_mr", disease_en) if pred.details else disease_en
                severity = pred.details.get("severity", "UNAVAILABLE") if pred.details else "UNAVAILABLE"
                affected_pct = pred.details.get("affected_area_percentage") if pred.details else None

            sorted_scores = sorted(
                (pred.class_scores or {}).items(),
                key=lambda kv: float(kv[1]),
                reverse=True,
            )
            top_candidates = [
                {"disease": k, "probability_pct": round(float(v) * 100, 1)}
                for k, v in sorted_scores[:3]
            ]

            result = {
                "crop": pred.crop,
                "disease_name_en": disease_en,
                "disease_name_mr": disease_mr,
                "raw_predicted_class": pred.predicted_class,
                "confidence": pred.confidence,
                "model_version": pred.model_version,
                "advisory_status": advisory_status,
                "is_uncertain": is_uncertain,
                "is_provisional": is_provisional,
                "severity": severity,
                "affected_area_percentage": affected_pct,
                "severity_estimation_status": (
                    pred.details.get("severity_estimation_status", "UNVALIDATED_NO_SEGMENTATION_MASKS")
                    if pred.details
                    else "UNVALIDATED_NO_SEGMENTATION_MASKS"
                ),
                "is_healthy": (not is_uncertain) and ("healthy" in pred.predicted_class.lower()),
                "heatmap_url": pred.heatmap_path,
                "gradcam_disclaimer": "Highlights image regions the AI focused on; not a lesion map or severity measurement.",
                "top_predictions": pred.class_scores,
                "top_candidates": top_candidates,
                "prediction_type": "ai_screening_prediction",
                "is_expert_confirmed": False,
            }
            trace = ToolExecutionTrace(
                tool_name="crop_diagnosis_tool",
                status="SUCCESS",
                summary=(
                    f"Uncertain screening ({round(pred.confidence * 100, 1)}% confidence < 50% safety gate)"
                    if is_uncertain
                    else f"AI Screening: {disease_en} ({disease_mr}) with {round(pred.confidence * 100, 1)}% confidence"
                ),
                latency_ms=round(duration_ms, 2),
            )
            return result, trace
        except Exception as exc:
            duration_ms = (time.perf_counter() - start_t) * 1000.0
            err_msg = str(getattr(exc, "detail", None) or exc)
            logger.error("Crop diagnosis tool error: %s", err_msg)
            trace = ToolExecutionTrace(
                tool_name="crop_diagnosis_tool",
                status="FAILED",
                summary=f"Inference error: {err_msg}",
                latency_ms=round(duration_ms, 2),
            )
            return {"error": err_msg}, trace

    # ------------------------------------------------------------------
    # Tool 2: Microclimate, In-Situ IoT & Spray Window Risk
    # ------------------------------------------------------------------
    def execute_ecosystem_directory_tool(
        self,
        state: Optional[str],
        district: Optional[str],
        crop: Optional[str],
    ) -> Tuple[Dict[str, Any], ToolExecutionTrace]:
        """Retrieves reference labs, ICAR/SAU/KVK institutions, schemes, and market benchmarks."""
        t0 = time.perf_counter()
        from app.services.ecosystem_directory import query_institutions, query_laboratories, AGRI_SERVICE_DIRECTORY
        from app.services.regional_registry import get_state_profile, CENTRAL_GOVERNMENT_SCHEMES
        eff_state = state or "Maharashtra"
        labs = query_laboratories(state=eff_state, district=district) or query_laboratories(state=eff_state)
        insts = query_institutions(state=eff_state, crop=crop if crop and crop != "auto" else None) or query_institutions(state=eff_state)
        profile = get_state_profile(eff_state)
        payload = {
            "state": profile["name"],
            "district": district,
            "laboratories": labs[:3],
            "institutions": insts[:3],
            "services": AGRI_SERVICE_DIRECTORY[:3],
            "schemes": CENTRAL_GOVERNMENT_SCHEMES[:2],
            "state_agri_portal": profile["state_agri_portal"],
            "consent_notice": "Your personal farm details are never shared with external labs or institutions without your explicit permission.",
        }
        latency = round((time.perf_counter() - t0) * 1000.0, 2)
        trace = ToolExecutionTrace(
            tool_name="ecosystem_directory_tool",
            status="success",
            latency_ms=latency,
            summary=f"{profile['name']}: {len(labs)} labs, {len(insts)} institutions",
        )
        return payload, trace

    def execute_irrigation_tool(
        self,
        crop: Optional[str],
        growth_stage: Optional[str],
        soil_type: Optional[str],
        irrigation_method: Optional[str],
        weather_result: Optional[Dict[str, Any]],
        lang: str,
    ) -> Tuple[Dict[str, Any], ToolExecutionTrace]:
        """Provides explainable, data-guarded irrigation necessity & timing."""
        t0 = time.perf_counter()
        from app.services.irrigation_service import irrigation_service
        w = weather_result or {}
        res = irrigation_service.recommend_irrigation(
            crop=crop or "sugarcane",
            growth_stage=growth_stage,
            soil_type=soil_type,
            irrigation_method=irrigation_method,
            soil_moisture_pct=w.get("soil_moisture_pct"),
            rainfall_last_7d_mm=w.get("rainfall_7d_mm"),
            forecast_rain_48h_mm=w.get("rain_48h_mm"),
            temp_max_c=w.get("temperature_c"),
            language=lang,
        )
        latency = round((time.perf_counter() - t0) * 1000.0, 2)
        trace = ToolExecutionTrace(
            tool_name="irrigation_intelligence_tool",
            status="success",
            latency_ms=latency,
            summary=f"Necessity: {res['irrigation_necessity']}",
        )
        return res, trace

    def execute_district_surveillance_tool(
        self,
        district: Optional[str],
        crop: Optional[str],
        db: Session,
    ) -> Tuple[Dict[str, Any], ToolExecutionTrace]:
        """Retrieves k-anonymized district surveillance & active approved alerts without PII."""
        t0 = time.perf_counter()
        from app.services.surveillance_service import surveillance_service
        eff_dist = (district or "pune").strip().title()
        agg = surveillance_service.aggregate_surveillance(
            db,
            district=eff_dist,
            crop=crop if crop and crop != "auto" else None,
            days=30,
            min_farmers=3,
            granularity="district",
        )
        alerts = surveillance_service.get_alerts_summary(
            db,
            district=eff_dist,
            crop=crop if crop and crop != "auto" else None,
            active_only=True,
        )
        confirmed_total = sum(r["confirmed_cases"] for r in agg["records"])
        suspected_total = sum(r["suspected_cases"] + r["ai_predicted_cases"] for r in agg["records"])
        payload = {
            "district": eff_dist,
            "crop": crop,
            "confirmed_cases": confirmed_total,
            "suspected_cases": suspected_total,
            "active_alerts": alerts["alerts"],
            "records": agg["records"][:5],
            "data_freshness": agg["data_freshness"],
            "coverage_notice": agg["coverage_notice"],
            "source": "PikVaidya District Surveillance Engine (Expert-Verified & K-Anonymized)",
        }
        latency = round((time.perf_counter() - t0) * 1000.0, 2)
        trace = ToolExecutionTrace(
            tool_name="district_surveillance_tool",
            status="success",
            latency_ms=latency,
            summary=f"{eff_dist}: {confirmed_total} confirmed, {suspected_total} suspected, {len(alerts['alerts'])} active alerts",
        )
        return payload, trace

    async def execute_weather_risk_tool(
        self,
        crop: Optional[str],
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
        district: Optional[str] = None,
        disease_name: Optional[str] = None,
        farm_id: Optional[int] = None,
        db: Optional[Session] = None,
        authorized_farm: Optional[Farm] = None,
    ) -> Tuple[Dict[str, Any], ToolExecutionTrace]:
        """Tool 2: Evaluates farm GPS/district or authorized in-situ IoT telemetry and spray safety."""
        start_t = time.perf_counter()
        try:
            insitu_telemetry = None
            resolved_farm = authorized_farm
            effective_farm_id = resolved_farm.id if resolved_farm is not None else farm_id

            if db and effective_farm_id:
                try:
                    from app.services.iot_service import iot_service
                    insitu_telemetry = iot_service.get_latest_farm_telemetry(db, effective_farm_id)
                    if insitu_telemetry:
                        r_ts = insitu_telemetry.timestamp
                        if r_ts.tzinfo is None:
                            r_ts = r_ts.replace(tzinfo=timezone.utc)
                        if (datetime.now(timezone.utc) - r_ts).total_seconds() > 7200:
                            insitu_telemetry = None
                except Exception as iot_err:
                    logger.debug("Could not query in-situ IoT telemetry: %s", iot_err)

            lat, lon, loc_name = 16.7050, 74.2433, "Kolhapur, Maharashtra"
            if latitude is not None and longitude is not None:
                lat, lon = latitude, longitude
                loc_name = f"Coordinates ({round(lat, 3)}, {round(lon, 3)})"
            elif resolved_farm is not None and resolved_farm.latitude is not None and resolved_farm.longitude is not None:
                lat, lon = resolved_farm.latitude, resolved_farm.longitude
                loc_name = resolved_farm.name or f"Farm #{resolved_farm.id}"
            elif district:
                lat, lon, loc_name = resolve_location(location_query=district)

            w_data = await weather_service.get_current_weather(lat, lon)
            s_assess = weather_service.assess_spray_suitability(w_data)

            temp_eval = insitu_telemetry.ambient_temperature_c if insitu_telemetry else w_data.temperature_c
            rh_eval = insitu_telemetry.ambient_humidity_pct if insitu_telemetry else w_data.relative_humidity_pct
            wind_eval = insitu_telemetry.wind_speed_2m_kmh if insitu_telemetry else w_data.wind_speed_kmh
            spray_safe = insitu_telemetry.spray_window_safe if insitu_telemetry else s_assess.is_safe_to_spray

            is_conducive = (rh_eval > 75.0) and (20.0 <= temp_eval <= 32.0)
            if insitu_telemetry and (insitu_telemetry.leaf_wetness_active or insitu_telemetry.leaf_wetness_minutes >= 15):
                is_conducive = True

            risk_tier = "CRITICAL" if (is_conducive and not spray_safe) else ("HIGH" if is_conducive else ("MODERATE" if rh_eval > 60.0 else "LOW"))
            cond_score = 0.92 if (insitu_telemetry and insitu_telemetry.leaf_wetness_active) else (0.88 if is_conducive else (0.55 if rh_eval > 60.0 else 0.25))

            spray_rec = "Optimal spray conditions"
            if hasattr(s_assess, "advisory_recommendation") and isinstance(s_assess.advisory_recommendation, dict):
                spray_rec = s_assess.advisory_recommendation.get("en", spray_rec)
            elif hasattr(s_assess, "summary") and isinstance(s_assess.summary, dict):
                spray_rec = s_assess.summary.get("en", spray_rec)

            is_stale = bool(getattr(w_data, "is_stale_or_unavailable", False)) and (insitu_telemetry is None)
            limitation_notice = getattr(w_data, "limitation_notice", None) if is_stale else None

            duration_ms = (time.perf_counter() - start_t) * 1000.0
            last_updated_str = (
                insitu_telemetry.timestamp.strftime("%Y-%m-%d %H:%M UTC")
                if insitu_telemetry and getattr(insitu_telemetry, "timestamp", None)
                else (getattr(w_data, "timestamp", None) or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))
            )
            result = {
                "location": f"Farm #{effective_farm_id} In-Situ IoT" if insitu_telemetry else loc_name,
                "temperature_c": temp_eval,
                "relative_humidity_pct": rh_eval,
                "wind_speed_kmh": wind_eval,
                "is_safe_to_spray": spray_safe,
                "spray_recommendation": spray_rec,
                "conduciveness_score": cond_score,
                "risk_tier": risk_tier,
                "is_insitu_iot": insitu_telemetry is not None,
                "leaf_wetness_minutes": insitu_telemetry.leaf_wetness_minutes if insitu_telemetry else None,
                "soil_moisture_pct": insitu_telemetry.soil_moisture_10cm_pct if insitu_telemetry else None,
                "is_stale_or_unavailable": is_stale,
                "limitation_notice": limitation_notice,
                "last_updated": last_updated_str,
            }

            summary_msg = (
                f"In-Situ IoT Node ({insitu_telemetry.device_id}): {temp_eval}°C, {rh_eval}% RH, Leaf Wetness: {insitu_telemetry.leaf_wetness_minutes}m. Spray: {'SAFE' if spray_safe else 'HOLD'}"
                if insitu_telemetry else
                f"Microclimate evaluated: {w_data.temperature_c}°C, {w_data.relative_humidity_pct}% RH. Spray status: {'SAFE' if s_assess.is_safe_to_spray else 'HOLD'}"
                + (" (stale/fallback)" if is_stale else "")
            )
            trace = ToolExecutionTrace(
                tool_name="weather_risk_tool",
                status="SUCCESS",
                summary=summary_msg,
                latency_ms=round(duration_ms, 2),
            )
            return result, trace
        except Exception as exc:
            duration_ms = (time.perf_counter() - start_t) * 1000.0
            logger.error("Weather risk tool error: %s", exc)
            trace = ToolExecutionTrace(
                tool_name="weather_risk_tool",
                status="FAILED",
                summary=f"Weather retrieval error: {str(exc)}",
                latency_ms=round(duration_ms, 2),
            )
            return {"error": str(exc)}, trace

    # ------------------------------------------------------------------
    # Tool 3: Soil & Nutrient Intelligence
    # ------------------------------------------------------------------
    def execute_soil_analysis_tool(
        self,
        crop: str,
        growth_stage: Optional[str] = None,
        soil_type: Optional[str] = None,
        district: Optional[str] = None,
        soil_data: Optional[Dict[str, Any]] = None,
        pdf_text: Optional[str] = None,
        pdf_filename: Optional[str] = None,
        message_text: Optional[str] = None,
        db: Optional[Session] = None,
        user_id: Optional[int] = None,
        farm_id: Optional[int] = None,
    ) -> Tuple[Dict[str, Any], ToolExecutionTrace]:
        """Tool 3: Evaluates Soil Health Card PDF / structured / DB soil parameters with strict non-fabrication."""
        start_t = time.perf_counter()
        try:
            merged: Dict[str, Any] = {}
            source_type = "farmer_reported"
            raw_text = None

            if pdf_text:
                parsed_pdf = soil_service.parse_soil_report_text(pdf_text)
                for k, v in parsed_pdf.items():
                    if v is not None:
                        merged[k] = v
                source_type = "measured_lab_report"
                raw_text = pdf_text

            if message_text:
                parsed_msg = soil_service.parse_soil_report_text(message_text)
                for k, v in parsed_msg.items():
                    if v is not None and k not in merged:
                        merged[k] = v

            if isinstance(soil_data, dict):
                for k, v in soil_data.items():
                    if v is not None:
                        merged[k] = v
                if soil_data.get("source_type"):
                    source_type = str(soil_data["source_type"])

            # Recall latest saved SoilReport if authenticated user provided no new measurements
            recalled_report_id: Optional[int] = None
            has_new_measurements = any(
                merged.get(k) is not None
                for k in (
                    "ph", "ec_ds_m", "organic_carbon_pct", "nitrogen_kg_ha",
                    "phosphorus_kg_ha", "potassium_kg_ha", "zinc_ppm", "iron_ppm",
                    "boron_ppm", "sulphur_ppm", "manganese_ppm", "copper_ppm", "soil_moisture_pct",
                )
            )
            if not has_new_measurements and db is not None and user_id is not None:
                try:
                    q = db.query(SoilReport).filter(SoilReport.user_id == user_id)
                    if farm_id is not None:
                        q = q.filter(SoilReport.farm_id == farm_id)
                    latest = q.order_by(SoilReport.created_at.desc(), SoilReport.id.desc()).first()
                    if latest:
                        recalled_report_id = latest.id
                        source_type = latest.source_type
                        for k in (
                            "ph", "ec_ds_m", "organic_carbon_pct", "nitrogen_kg_ha",
                            "phosphorus_kg_ha", "potassium_kg_ha", "zinc_ppm", "iron_ppm",
                            "boron_ppm", "sulphur_ppm", "manganese_ppm", "copper_ppm", "soil_moisture_pct",
                        ):
                            val = getattr(latest, k, None)
                            if val is not None:
                                merged[k] = val
                        if latest.soil_type and not soil_type:
                            soil_type = latest.soil_type
                except SQLAlchemyError as db_err:
                    logger.debug("Could not query latest SoilReport: %s", db_err)

            req = SoilAnalysisRequest(
                farm_id=farm_id,
                crop_name=crop if crop in self.supported_crops else "sugarcane",
                growth_stage=growth_stage,
                soil_type=soil_type or merged.get("soil_type"),
                district=district,
                ph=merged.get("ph"),
                ec_ds_m=merged.get("ec_ds_m"),
                organic_carbon_pct=merged.get("organic_carbon_pct"),
                nitrogen_kg_ha=merged.get("nitrogen_kg_ha"),
                phosphorus_kg_ha=merged.get("phosphorus_kg_ha"),
                potassium_kg_ha=merged.get("potassium_kg_ha"),
                zinc_ppm=merged.get("zinc_ppm"),
                iron_ppm=merged.get("iron_ppm"),
                boron_ppm=merged.get("boron_ppm"),
                sulphur_ppm=merged.get("sulphur_ppm"),
                manganese_ppm=merged.get("manganese_ppm"),
                copper_ppm=merged.get("copper_ppm"),
                soil_moisture_pct=merged.get("soil_moisture_pct"),
                source_type=source_type,
                save_report=bool(has_new_measurements and db is not None),
            )
            analysis = soil_service.analyze_soil(
                request=req,
                db=db if req.save_report else None,
                user_id=user_id,
                raw_report_filename=pdf_filename,
                raw_extracted_text=raw_text,
            )
            if recalled_report_id and analysis.report_id is None:
                analysis.report_id = recalled_report_id

            result = analysis.model_dump(mode="json")
            duration_ms = (time.perf_counter() - start_t) * 1000.0
            trace = ToolExecutionTrace(
                tool_name="soil_analysis_tool",
                status="SUCCESS",
                summary=(
                    f"Analyzed {len(analysis.measured_parameters)} measured soil parameter(s) "
                    f"({len(analysis.unmeasured_parameters)} marked NOT_MEASURED)"
                ),
                latency_ms=round(duration_ms, 2),
            )
            return result, trace
        except Exception as exc:
            duration_ms = (time.perf_counter() - start_t) * 1000.0
            logger.error("Soil analysis tool error: %s", exc)
            trace = ToolExecutionTrace(
                tool_name="soil_analysis_tool",
                status="FAILED",
                summary=f"Soil analysis error: {str(exc)}",
                latency_ms=round(duration_ms, 2),
            )
            return {"error": str(exc)}, trace

    # ------------------------------------------------------------------
    # Tool 4: Agricultural RAG & A-K CIBRC Prescriptions
    # ------------------------------------------------------------------
    async def execute_rag_knowledge_tool(
        self,
        query: str,
        crop: Optional[str],
        language: str,
        diagnostic_context: Optional[Dict[str, Any]] = None,
        weather_context: Optional[Dict[str, Any]] = None,
        growth_stage: Optional[str] = None,
        db: Optional[Session] = None,
    ) -> Tuple[Dict[str, Any], ToolExecutionTrace]:
        """Tool 4: Retrieves verified ICAR/CIBRC chunks and integrates A-K advisory when disease is active."""
        start_t = time.perf_counter()
        try:
            crop_filter = crop if crop in self.supported_crops else None
            # Strip diagnostic_context if uncertain (<0.50) so RAG doesn't treat uncertain raw label as fact
            effective_diag_ctx = (
                None
                if (diagnostic_context and diagnostic_context.get("is_uncertain"))
                else diagnostic_context
            )

            results = rag_indexer.search(
                query=query,
                crop_filter=crop_filter,
                language_filter=language,
                diagnostic_context=effective_diag_ctx,
                weather_context=weather_context,
                top_k=4,
            )
            grounded = AgriculturalGroundingEngine.synthesize_response(
                query=query,
                retrieval_results=results,
                language=language,
                diagnostic_context=effective_diag_ctx,
                weather_context=weather_context,
            )

            advisory_payload: Optional[Dict[str, Any]] = None
            disease_for_adv = None
            conf_for_adv = 0.85
            if effective_diag_ctx and effective_diag_ctx.get("disease_name_en"):
                disease_for_adv = effective_diag_ctx.get("raw_predicted_class") or effective_diag_ctx.get("disease_name_en")
                conf_for_adv = float(effective_diag_ctx.get("confidence") or 0.85)
            elif crop_filter:
                for pat, d_key in DISEASE_HINT_PATTERNS:
                    if pat.search(query):
                        disease_for_adv = d_key
                        break

            if crop_filter and disease_for_adv:
                try:
                    adv_req = AdvisoryGenerateRequest(
                        crop_name=crop_filter,
                        predicted_disease=disease_for_adv,
                        confidence=conf_for_adv,
                        severity=(effective_diag_ctx or {}).get("severity", "UNAVAILABLE"),
                        temperature=(weather_context or {}).get("temperature_c"),
                        humidity=(weather_context or {}).get("relative_humidity_pct"),
                        crop_stage=growth_stage or "grand_growth",
                        preferred_language=language,
                    )
                    adv_res = await recommendation_engine.generate_advisory(adv_req, db=db)
                    advisory_payload = adv_res.model_dump(mode="json")
                except Exception as adv_err:
                    logger.debug("A-K advisory attachment skipped: %s", adv_err)

            sources = list(grounded.retrieved_sources)
            if advisory_payload:
                for ref in advisory_payload.get("reference_sources", []):
                    if isinstance(ref, dict) and ref not in sources:
                        sources.append({
                            "source_name": str(ref.get("source_name", "ICAR/CIBRC")),
                            "organization": str(ref.get("organization", "ICAR/CIBRC")),
                            "citation": str(ref.get("citation", "CIBRC Approved Package")),
                        })

            duration_ms = (time.perf_counter() - start_t) * 1000.0
            result = {
                "answer": grounded.answer,
                "key_recommendations": grounded.key_recommendations,
                "sources": sources,
                "is_grounded": grounded.is_grounded,
                "statutory_disclaimer": grounded.statutory_disclaimer,
                "advisory_ak": advisory_payload,
                "context_used": grounded.context_used,
            }
            trace = ToolExecutionTrace(
                tool_name="rag_knowledge_tool",
                status="SUCCESS",
                summary=f"Retrieved {len(sources)} authoritative citations from ICAR/CIBRC/MPKV knowledge base",
                latency_ms=round(duration_ms, 2),
            )
            return result, trace
        except Exception as exc:
            duration_ms = (time.perf_counter() - start_t) * 1000.0
            logger.error("RAG knowledge tool error: %s", exc)
            trace = ToolExecutionTrace(
                tool_name="rag_knowledge_tool",
                status="FAILED",
                summary=f"Retrieval error: {str(exc)}",
                latency_ms=round(duration_ms, 2),
            )
            return {"error": str(exc)}, trace

    # ------------------------------------------------------------------
    # Tool 5: Crop Production & Yield Intelligence
    # ------------------------------------------------------------------
    def execute_yield_tool(
        self,
        crop: str,
        area_acres: float = 1.0,
        variety: Optional[str] = None,
        growth_stage: Optional[str] = None,
        soil_type: Optional[str] = None,
        irrigation_method: Optional[str] = None,
        diag_result: Optional[Dict[str, Any]] = None,
        weather_result: Optional[Dict[str, Any]] = None,
        language: str = "en",
    ) -> Tuple[Dict[str, Any], ToolExecutionTrace]:
        """Tool 5: Estimates transparent min/expected/max yield ranges and stage-wise schedules."""
        start_t = time.perf_counter()
        try:
            disease_present = bool(
                diag_result
                and not diag_result.get("is_healthy")
                and not diag_result.get("is_uncertain")
                and diag_result.get("disease_name_en")
            )
            risk_tier = (weather_result or {}).get("risk_tier", "low").lower()
            if risk_tier == "critical":
                risk_tier = "high"

            req = YieldEstimateRequest(
                crop_name=crop,
                area_acres=max(0.1, float(area_acres or 1.0)),
                variety=variety,
                growth_stage=growth_stage,
                soil_type=soil_type,
                irrigation_method=irrigation_method or "drip",
                disease_present=disease_present,
                disease_severity=(diag_result or {}).get("severity"),
                disease_name=(diag_result or {}).get("disease_name_en"),
                disease_risk=risk_tier if risk_tier in ("none", "low", "moderate", "high") else "low",
                preferred_language=language,
            )
            res = yield_service.estimate_yield(req)
            duration_ms = (time.perf_counter() - start_t) * 1000.0
            trace = ToolExecutionTrace(
                tool_name="yield_estimation_tool",
                status="SUCCESS",
                summary=(
                    f"Estimated {crop} yield range {res.expected_yield_min}-{res.expected_yield_max} "
                    f"{res.yield_unit} (expected {res.expected_yield_expected})"
                ),
                latency_ms=round(duration_ms, 2),
            )
            return res.model_dump(mode="json"), trace
        except Exception as exc:
            duration_ms = (time.perf_counter() - start_t) * 1000.0
            logger.error("Yield tool error: %s", exc)
            trace = ToolExecutionTrace(
                tool_name="yield_estimation_tool",
                status="FAILED",
                summary=f"Yield estimation error: {str(exc)}",
                latency_ms=round(duration_ms, 2),
            )
            return {"error": str(exc)}, trace

    # ------------------------------------------------------------------
    # Tool 6: Farm Cost & Profitability Intelligence
    # ------------------------------------------------------------------
    def execute_economics_tool(
        self,
        crop: str,
        area_acres: float = 1.0,
        request_expenses: Optional[List[Dict[str, Any]]] = None,
        message_text: Optional[str] = None,
        sale_price_per_unit: Optional[float] = None,
        variety: Optional[str] = None,
        soil_type: Optional[str] = None,
        irrigation_method: Optional[str] = None,
        diag_result: Optional[Dict[str, Any]] = None,
        language: str = "en",
        user_id: Optional[int] = None,
        farm_id: Optional[int] = None,
        db: Optional[Session] = None,
    ) -> Tuple[Dict[str, Any], ToolExecutionTrace]:
        """Tool 6: Computes cost breakdown, break-even price, net profit, and scenario comparison."""
        start_t = time.perf_counter()
        try:
            inline_items: List[InlineExpenseItem] = []
            if request_expenses:
                for raw in request_expenses:
                    if not isinstance(raw, dict):
                        continue
                    amt = raw.get("amount_inr", raw.get("amount"))
                    if amt is None:
                        continue
                    cat = self._normalize_expense_category(raw.get("category"))
                    inline_items.append(
                        InlineExpenseItem(
                            category=cat,
                            amount_inr=max(0.0, float(amt)),
                            quantity_note=raw.get("quantity_note") or raw.get("note"),
                            source_type="farmer_entered",
                        )
                    )
            inline_items.extend(self._parse_inline_expenses_from_text(message_text or ""))

            # Also extract optional selling price from message if not explicitly supplied
            resolved_price = sale_price_per_unit
            if resolved_price is None and message_text:
                price_match = re.search(
                    r"(?:sell(?:ing)?\s*price|price|rate|भाव|दर)\s*(?:is|of|:|-|rs\.?|inr|₹)?\s*(\d+(?:\.\d+)?)\s*(?:/\s*tonne|per\s*tonne|rs/?tonne)?",
                    message_text.lower(),
                )
                if price_match:
                    p_val = float(price_match.group(1))
                    if p_val > 0:
                        resolved_price = p_val

            disease_present = bool(
                diag_result
                and not diag_result.get("is_healthy")
                and not diag_result.get("is_uncertain")
            )
            req = ProfitabilityRequest(
                crop_name=crop,
                area_acres=max(0.1, float(area_acres or 1.0)),
                farm_id=farm_id,
                include_saved_expenses=bool(db is not None and user_id is not None),
                inline_expenses=inline_items,
                use_reference_cost_if_empty=True,
                selling_price_per_tonne_inr=resolved_price,
                irrigation_method=irrigation_method or "drip",
                soil_type=soil_type,
                variety=variety,
                disease_present=disease_present,
                disease_severity=(diag_result or {}).get("severity"),
                preferred_language=language,
            )
            res = economics_service.analyze_profitability(request=req, user_id=user_id, db=db)
            duration_ms = (time.perf_counter() - start_t) * 1000.0
            trace = ToolExecutionTrace(
                tool_name="farm_economics_tool",
                status="SUCCESS",
                summary=(
                    f"Cost: INR {res.total_production_cost.value:,.0f} ({res.total_production_cost.source_type}), "
                    f"Break-even: INR {res.break_even_selling_price.value:,.0f}/tonne, "
                    f"Est. Net Profit: INR {res.net_profit.value:,.0f}"
                ),
                latency_ms=round(duration_ms, 2),
            )
            return res.model_dump(mode="json"), trace
        except Exception as exc:
            duration_ms = (time.perf_counter() - start_t) * 1000.0
            logger.error("Economics tool error: %s", exc)
            trace = ToolExecutionTrace(
                tool_name="farm_economics_tool",
                status="FAILED",
                summary=f"Economics analysis error: {str(exc)}",
                latency_ms=round(duration_ms, 2),
            )
            return {"error": str(exc)}, trace

    # ------------------------------------------------------------------
    # Tool 7: Expert / KVK Referral Hint
    # ------------------------------------------------------------------
    def execute_expert_referral_tool(
        self,
        lang: str,
        reason: str,
        district: Optional[str] = None,
    ) -> Tuple[Dict[str, Any], ToolExecutionTrace]:
        """Tool 7: Emits structured KVK / Taluka Agricultural Officer consultation guidance."""
        start_t = time.perf_counter()
        loc_hint = f" ({district})" if district else ""
        msg_map = {
            "en": (
                f"Please consult your nearest Krishi Vigyan Kendra (KVK){loc_hint} or Taluka Agriculture Officer "
                "with fresh leaf samples for physical confirmation before purchasing or spraying chemicals. "
                "If you ran an authenticated scan, you can also request an in-app Expert Review."
            ),
            "mr": (
                f"कृपया रासायनिक औषधे खरेदी किंवा फवारणी करण्यापूर्वी आपल्या जवळच्या कृषी विज्ञान केंद्रातील (KVK){loc_hint} "
                "तज्ज्ञांकडून किंवा तालुका कृषी अधिकाऱ्यांकडून प्रत्यक्ष पानांची खात्री करून घ्या."
            ),
            "hi": (
                f"कृपया कोई भी रासायनिक दवा खरीदने या छिड़कने से पहले अपने नजदीकी कृषि विज्ञान केंद्र (KVK){loc_hint} "
                "या कृषि अधिकारी से पत्तियों की प्रत्यक्ष जांच कराएं।"
            ),
        }
        duration_ms = (time.perf_counter() - start_t) * 1000.0
        trace = ToolExecutionTrace(
            tool_name="expert_referral_tool",
            status="SUCCESS",
            summary=f"Provided KVK / agricultural officer referral guidance ({reason})",
            latency_ms=round(duration_ms, 2),
        )
        return {"guidance": msg_map.get(lang, msg_map["en"]), "reason": reason}, trace

    # ------------------------------------------------------------------
    # Document Analysis Tool (PDF)
    # ------------------------------------------------------------------
    def execute_document_analysis_tool(
        self,
        pdf_bytes: bytes,
        filename: str = "document.pdf",
    ) -> Tuple[Dict[str, Any], ToolExecutionTrace]:
        """Parses uploaded PDF bulletin, Soil Health Card, or extension advisory."""
        start_t = time.perf_counter()
        try:
            import pypdf
            reader = pypdf.PdfReader(io.BytesIO(pdf_bytes))
            text_pages = [page.extract_text() or "" for page in reader.pages]
            full_text = "\n".join(text_pages).strip()
            summary = full_text[:400] + ("..." if len(full_text) > 400 else "")

            lower_t = full_text.lower()
            soil_markers = ("soil", "ph", "ec", "nitrogen", "phosphorus", "potassium", "organic carbon", "zinc", "boron", "माती", "मृदा")
            is_soil_doc = any(m in lower_t for m in soil_markers) or ("soil" in filename.lower())

            duration_ms = (time.perf_counter() - start_t) * 1000.0
            trace = ToolExecutionTrace(
                tool_name="document_analysis_tool",
                status="SUCCESS",
                summary=f"Extracted {len(reader.pages)} pages ({len(full_text)} characters) from {filename}",
                latency_ms=round(duration_ms, 2),
            )
            return {
                "num_pages": len(reader.pages),
                "text": full_text,
                "summary": summary,
                "is_soil_document": is_soil_doc,
            }, trace
        except Exception as exc:
            duration_ms = (time.perf_counter() - start_t) * 1000.0
            logger.error("Document analysis tool error: %s", exc)
            trace = ToolExecutionTrace(
                tool_name="document_analysis_tool",
                status="FAILED",
                summary=f"PDF extraction error: {str(exc)}",
                latency_ms=round(duration_ms, 2),
            )
            return {"error": str(exc)}, trace

    # ------------------------------------------------------------------
    # Clarification Logic
    # ------------------------------------------------------------------
    def _determine_clarification(
        self,
        message: str,
        lang: str,
        resolved_crop: Optional[str],
        unsupported_crop: Optional[str],
        has_images: bool,
        needs_soil: bool,
        soil_result: Optional[Dict[str, Any]],
        needs_economics: bool,
        needs_yield: bool,
        memory_dict: Optional[Dict[str, Any]],
        growth_stage: Optional[str],
        farm_area_acres: Optional[float],
    ) -> Optional[str]:
        """Asks a concise clarification question when essential context is missing and not stored."""
        if unsupported_crop or has_images:
            return None

        msg_lower = (message or "").lower()
        mem = memory_dict or {}

        if needs_soil:
            has_stage = bool(growth_stage or mem.get("growth_stage"))
            measured_cnt = len((soil_result or {}).get("measured_parameters") or [])
            crop_lbl = localize_crop_name(resolved_crop, lang) if resolved_crop else None
            if not crop_lbl:
                return {
                    "en": "Which crop (Sugarcane, Tomato, Onion, or Soybean) and growth stage is this fertilizer advice for, and do you have Soil Health Card values (pH, N, P, K)?",
                    "mr": "ही खताची माहिती कोणत्या पिकासाठी (ऊस, टोमॅटो, कांदा किंवा सोयाबीन) व कोणत्या वाढीच्या अवस्थेसाठी हवी आहे, आणि तुमच्याकडे माती परीक्षण (pH, N, P, K) आकडे आहेत का?",
                    "hi": "यह खाद सलाह किस फसल (गन्ना, टमाटर, प्याज या सोयाबीन) और अवस्था के लिए चाहिए, और क्या आपके पास मृदा स्वास्थ्य कार्ड (pH, N, P, K) के मान हैं?",
                }[lang]
            if not has_stage and measured_cnt == 0:
                return {
                    "en": f"To tailor the {crop_lbl} fertilizer dose, what is your current crop growth stage, and can you share any Soil Health Card numbers (pH, N, P, K)?",
                    "mr": f"{crop_lbl} साठी अचूक खतमात्रा सांगण्यासाठी सध्या पिकाची वाढीची अवस्था कोणती आहे आणि माती परीक्षणातील (pH, N, P, K) मूल्ये सांगाल का?",
                    "hi": f"{crop_lbl} के लिए सटीक खाद मात्रा हेतु कृपया फसल की वर्तमान अवस्था बताएं और यदि मृदा कार्ड (pH, N, P, K) हो तो मान साझा करें।",
                }[lang]
            if not has_stage:
                return {
                    "en": f"What is the current growth stage of your {crop_lbl} crop so I can narrow down the exact stage dose?",
                    "mr": f"अचूक अवस्थानिहाय खतमात्रेसाठी तुमच्या {crop_lbl} पिकाची सध्याची वाढीची अवस्था कोणती आहे?",
                    "hi": f"सटीक चरण-वार खुराक के लिए कृपया अपनी {crop_lbl} फसल की वर्तमान बढ़वार अवस्था बताएं।",
                }[lang]
            if measured_cnt == 0:
                return {
                    "en": "Do you have a Soil Health Card report (pH, Organic Carbon, N, P, K)? Sharing those values helps avoid over- or under-fertilizing.",
                    "mr": "तुमच्याकडे माती परीक्षण अहवाल (pH, सेंद्रिय कर्ब, N, P, K) आहे का? ते आकडे दिल्यास अचूक खत प्रमाण ठरवता येईल.",
                    "hi": "क्या आपके पास मृदा परीक्षण रिपोर्ट (pH, कार्बन, N, P, K) है? इन मानों से सटीक उर्वरक मात्रा तय की जा सकती है।",
                }[lang]

        if (needs_economics or needs_yield) and not farm_area_acres and not mem.get("farm_size_acres"):
            return {
                "en": "Figures above are shown per 1 acre. How many acres is your plot, and what selling price or actual expenses would you like me to calculate with?",
                "mr": "वरील आकडे १ एकरसाठी आहेत. तुमचे क्षेत्र किती एकर आहे आणि तुमचा प्रत्यक्ष खर्च किंवा अपेक्षित बाजारभाव किती आहे?",
                "hi": "ऊपर दिए गए आंकड़े 1 एकड़ के लिए हैं। कृपया बताएं कि आपका रकबा कितने एकड़ है और आपका वास्तविक खर्च या संभावित मंडी भाव क्या है?",
            }[lang]

        if not resolved_crop and len((message or "").split()) <= 6 and any(
            w in msg_lower for w in ("help", "sick", "problem", "issue", "disease", "मदत", "रोग", "समस्या", "बीमारी")
        ):
            return {
                "en": "Which crop are you growing (Sugarcane, Tomato, Onion, or Soybean), which part is affected (leaves, stem, or roots), how many days ago did it start, or can you upload a clear daylight leaf photo?",
                "mr": "तुमचे पीक कोणते आहे (ऊस, टोमॅटो, कांदा किंवा सोयाबीन), पिकाचा कोणता भाग खराब झाला आहे (पाने, खोड की मुळे), हा त्रास किती दिवसांपासून आहे, किंवा दिवसाच्या प्रकाशात स्पष्ट फोटो पाठवाल का?",
                "hi": "आपकी फसल कौन सी है (गन्ना, टमाटर, प्याज या सोयाबीन), पौधे का कौन सा हिस्सा प्रभावित है (पत्ती, तना या जड़), यह समस्या कितने दिनों से है, या क्या आप दिन की रोशनी में साफ फोटो भेज सकते हैं?",
            }[lang]

        if resolved_crop and any(
            w in msg_lower for w in ("problem", "sick", "issue", "dying", "damaged", "त्रास", "समस्या", "खराब", "दिक्कत")
        ) and not any(
            w in msg_lower for w in ("leaf", "leaves", "stem", "root", "spot", "yellow", "red", "rot", "rust", "blight", "worm", "caterpillar", "पान", "पाने", "खोड", "डाग", "पिवळे", "पत्ती", "तना", "धब्बे", "पीला", "कीड़ा")
        ):
            loc_hint = mem.get("district")
            loc_q = {
                "en": "" if loc_hint else " and which district is your farm in",
                "mr": "" if loc_hint else " आणि तुमचे शेत कोणत्या जिल्ह्यात आहे",
                "hi": "" if loc_hint else " और आपका खेत किस जिले में है",
            }[lang]
            return {
                "en": f"To guide you better on your {resolved_crop}, which plant part shows damage (leaves, stem, or roots), what does it look like, how many days ago did you notice it{loc_q}?",
                "mr": f"तुमच्या {resolved_crop} पिकासाठी अचूक मदत करण्यासाठी, नेमके काय दिसते आहे (पानांवर डाग, कीड, खोड किंवा मुळे), हा त्रास किती दिवसांपासून सुरू झाला{loc_q}?",
                "hi": f"आपकी {resolved_crop} फसल के लिए सही सलाह देने हेतु, पौधे के किस भाग में असर है (पत्ती, तना या जड़), लक्षण कैसे दिखते हैं और यह कितने दिनों से है{loc_q}?",
            }[lang]

        return None

    # ------------------------------------------------------------------
    # Optional External Grounded LLM Hook
    # ------------------------------------------------------------------
    async def _synthesize_with_optional_llm(
        self,
        message: str,
        lang: str,
        tool_bundle: Dict[str, Any],
        history_summary: Optional[str] = None,
    ) -> Optional[str]:
        """Calls optional external LLM (OpenAI / Gemini / Ollama) with strict grounding rules; returns None on fallback."""
        openai_key = os.getenv("OPENAI_API_KEY") or getattr(settings, "OPENAI_API_KEY", None)
        gemini_key = os.getenv("GEMINI_API_KEY") or getattr(settings, "GEMINI_API_KEY", None)
        ollama_url = os.getenv("OLLAMA_BASE_URL") or getattr(settings, "OLLAMA_BASE_URL", None)

        if not (openai_key or gemini_key or ollama_url):
            return None

        lang_name = {"mr": "Marathi (मराठी)", "hi": "Hindi (हिंदी)", "en": "Simple English"}.get(lang, "Simple English")
        system_prompt = (
            "You are PikVaidya AI, a friendly, knowledgeable local agricultural assistant speaking directly to Indian farmers "
            f"(Sugarcane, Tomato, Onion, Soybean). Respond ONLY in simple, everyday {lang_name}. "
            "COMMUNICATION & SAFETY RULES:\n"
            "1. Use short sentences and everyday farming words. NEVER use academic jargon, research-paper language, Latin pathogen names, raw percentages, JSON, or technical logs.\n"
            "2. For crop disease or crop-problem questions, organize the answer into these 7 simple sections (omit any section that is not relevant):\n"
            "   1. What Problem Is Visible? | 2. What May Be Causing It? | 3. How Serious Does It Appear? | "
            "4. What Should You Do Now? (immediate & cultural steps) | "
            "5. What Treatment Options Are Supported by Evidence? (biological + verified chemical label details) | "
            "6. What Precautions Are Necessary? | 7. What Should You Check Next?\n"
            "3. ONLY cite facts, verified product names, dosages, PHI/REI days, soil values, yield ranges, and numbers present in TOOL_CONTEXT.\n"
            "4. NEVER invent product names, dosages, mixtures, or chemical instructions. If a suitable chemical treatment cannot be verified, say clearly: "
            "'We cannot verify a suitable chemical treatment right now. Please contact your local agricultural officer before applying any chemical.' (in the farmer's language).\n"
            "5. Urea is a fertilizer (for plant growth), NOT a disease treatment. Recommend Urea only when a nutrient requirement is established.\n"
            "6. If an image is unclear or uncertain, explain it is a possible diagnosis (not confirmed) and ask for a clearer daylight photo. Ask at most ONE simple question if more info is needed.\n"
            "7. Do not ask for farm, crop, location, weather, or soil info that is already provided in TOOL_CONTEXT."
        )
        hist_block = f"\nRECENT CONVERSATION:\n{history_summary}\n" if history_summary else ""
        user_prompt = (
            f"FARMER MESSAGE: {message}\n{hist_block}\n"
            f"TOOL_CONTEXT:\n{json.dumps(tool_bundle, ensure_ascii=False, default=str)[:7000]}"
        )

        try:
            async with httpx.AsyncClient(timeout=12.0) as client:
                if openai_key:
                    model = os.getenv("OPENAI_MODEL") or getattr(settings, "OPENAI_MODEL", "gpt-4o-mini")
                    resp = await client.post(
                        "https://api.openai.com/v1/chat/completions",
                        headers={"Authorization": f"Bearer {openai_key}"},
                        json={
                            "model": model,
                            "temperature": 0.1,
                            "messages": [
                                {"role": "system", "content": system_prompt},
                                {"role": "user", "content": user_prompt},
                            ],
                        },
                    )
                    if resp.status_code == 200:
                        content = resp.json()["choices"][0]["message"]["content"]
                        if content and content.strip():
                            return content.strip()
                elif gemini_key:
                    model = os.getenv("GEMINI_MODEL") or getattr(settings, "GEMINI_MODEL", "gemini-2.0-flash")
                    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}"
                    resp = await client.post(
                        url,
                        json={
                            "contents": [{"parts": [{"text": f"{system_prompt}\n\n{user_prompt}"}]}],
                            "generationConfig": {"temperature": 0.1},
                        },
                    )
                    if resp.status_code == 200:
                        candidates = resp.json().get("candidates", [])
                        if candidates:
                            parts = candidates[0].get("content", {}).get("parts", [])
                            text = "".join(p.get("text", "") for p in parts).strip()
                            if text:
                                return text
                elif ollama_url:
                    model = os.getenv("OLLAMA_MODEL") or getattr(settings, "OLLAMA_MODEL", "llama3.1")
                    resp = await client.post(
                        f"{ollama_url.rstrip('/')}/api/chat",
                        json={
                            "model": model,
                            "stream": False,
                            "messages": [
                                {"role": "system", "content": system_prompt},
                                {"role": "user", "content": user_prompt},
                            ],
                        },
                    )
                    if resp.status_code == 200:
                        text = resp.json().get("message", {}).get("content", "").strip()
                        if text:
                            return text
        except Exception as llm_err:
            logger.warning("External LLM synthesis unavailable, using deterministic synthesizer: %s", llm_err)

        return None

    # ------------------------------------------------------------------
    # Deterministic Grounded Synthesizer
    # ------------------------------------------------------------------
    def _synthesize_deterministic_reply(
        self,
        lang: str,
        crop_info: Dict[str, Any],
        resolved_crop: Optional[str],
        diag_result: Optional[Dict[str, Any]],
        diag_errors: List[str],
        rag_data: Optional[Dict[str, Any]],
        soil_result: Optional[Dict[str, Any]],
        yield_result: Optional[Dict[str, Any]],
        economics_result: Optional[Dict[str, Any]],
        weather_result: Optional[Dict[str, Any]],
        surveillance_result: Optional[Dict[str, Any]],
        irrigation_result: Optional[Dict[str, Any]],
        ecosystem_result: Optional[Dict[str, Any]],
        weather_limitation: Optional[str],
        expert_result: Optional[Dict[str, Any]],
        clarification_needed: Optional[str],
        crop_stage: Optional[str] = None,
        include_urea_note: bool = False,
        has_nutrient_deficiency: bool = False,
        agronomy_reply: Optional[str] = None,
        differential_candidates: Optional[List[Dict[str, Any]]] = None,
        web_research_result: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Synthesizes clean, structured, evidence-grounded markdown reply from verified tool outputs."""
        sections: List[str] = []

        # 0. Crop or Treatment Correction Acknowledgment
        if crop_info.get("is_crop_correction"):
            if crop_info.get("unsupported_crop"):
                uc = crop_info["unsupported_crop"]
                sections.append({
                    "mr": f"📝 नोंद घेतलेली आहे: तुमचे पीक **{uc}** आहे. परंतु सध्या आमची मदत प्रणाली फक्त **ऊस, टोमॅटो, कांदा आणि सोयाबीन** पिकांसाठीच उपलब्ध आहे.",
                    "hi": f"📝 नोट कर लिया गया है: आपकी फसल **{uc}** है। हालांकि अभी हमारी मदद प्रणाली केवल **गन्ना, टमाटर, प्याज और सोयाबीन** के लिए उपलब्ध है।",
                    "en": f"📝 Noted: your crop is **{uc}**. Right now PikVaidya AI only supports **Sugarcane, Tomato, Onion, and Soybean**.",
                }[lang])
            elif resolved_crop:
                crop_lbl = localize_crop_name(resolved_crop, lang)
                sections.append({
                    "mr": f"📝 समजले — आता **{crop_lbl}** पिकाप्रमाणे माहिती देत आहे.",
                    "hi": f"📝 समझ गया — अब **{crop_lbl}** फसल के अनुसार जानकारी दे रहा हूँ।",
                    "en": f"📝 Got it — I am now answering for **{crop_lbl}**.",
                }[lang])
        elif crop_info.get("unsupported_crop") and not diag_errors:
            uc = crop_info["unsupported_crop"]
            sections.append({
                "mr": f"⚠️ सध्या PikVaidya AI फक्त **ऊस, टोमॅटो, कांदा आणि सोयाबीन** या पिकांसाठी सल्ला देऊ शकते (**{uc}** साठी नाही). अचूक मार्गदर्शनासाठी कृपया स्थानिक कृषी अधिकाऱ्यांशी संपर्क साधा.",
                "hi": f"⚠️ वर्तमान में PikVaidya AI केवल **गन्ना, टमाटर, प्याज और सोयाबीन** के लिए सलाह दे सकता है (**{uc}** के लिए नहीं)। सही सलाह के लिए कृपया स्थानीय कृषि अधिकारी से संपर्क करें।",
                "en": f"⚠️ PikVaidya AI currently supports **Sugarcane, Tomato, Onion, and Soybean** only (not **{uc}**). Please contact your local agricultural officer for guidance on {uc}.",
            }[lang])

        if crop_info.get("treatment_note"):
            tn = crop_info["treatment_note"]
            sections.append({
                "mr": f"🧴 नोंदवलेली फवारणी/खत: **{tn}**. समान गटातील औषधांची वारंवार फवारणी टाळा आणि काढणीपूर्वीचा कालावधी (PHI) पाळा.",
                "hi": f"🧴 दर्ज उपचार/खाद: **{tn}**। एक ही समूह की दवा का बार-बार छिड़काव न करें और कटाई पूर्व प्रतीक्षा अवधि (PHI) का पालन करें।",
                "en": f"🧴 Recorded treatment/input: **{tn}**. Avoid repeating the same fungicide/insecticide group consecutively and observe the label Pre-Harvest Interval (PHI).",
            }[lang])

        # 1 & 2. Practical 5-Section Agronomy or 8-Section Disease Screening Guidance
        has_valid_diag = bool(diag_result and not diag_result.get("error"))
        has_rag_disease = bool(rag_data and rag_data.get("answer") and not crop_info.get("unsupported_crop"))
        if agronomy_reply and not has_valid_diag:
            sections.append(agronomy_reply)
        elif has_valid_diag or (has_rag_disease and isinstance(rag_data.get("advisory_ak"), dict)):
            d_name = None
            if has_valid_diag:
                d_name = (
                    diag_result.get("disease_name_mr")
                    if lang == "mr"
                    else diag_result.get("disease_name_en")
                ) or diag_result.get("predicted_class") or resolved_crop or "Crop Issue"
            else:
                raw_dn = (rag_data.get("advisory_ak") or {}).get("disease_name")
                if isinstance(raw_dn, dict):
                    raw_dn = raw_dn.get(lang) or raw_dn.get("en")
                d_name = raw_dn or resolved_crop or "Crop Disease"
            rag_summary = rag_data.get("answer") if has_rag_disease else None
            src_list = (rag_data or {}).get("sources") or []
            src_label = None
            if src_list and isinstance(src_list[0], dict):
                src_label = src_list[0].get("organization") or src_list[0].get("source_name")
            sections.append(
                format_farmer_disease_guidance(
                    lang=lang,
                    disease_name=str(d_name),
                    diag_result=diag_result if has_valid_diag else None,
                    advisory_ak=(rag_data or {}).get("advisory_ak"),
                    weather_result=weather_result,
                    rag_summary=rag_summary,
                    source_label=src_label,
                    crop_name=resolved_crop,
                    crop_stage=crop_stage,
                    include_urea_note=include_urea_note,
                    has_nutrient_deficiency=has_nutrient_deficiency,
                    differential_candidates=differential_candidates,
                )
            )
        elif has_rag_disease:
            ans_txt = str(rag_data["answer"])
            is_disease_or_chem_ans = any(
                k in ans_txt.lower()
                for k in ("disease:", "symptoms:", "causes:", "रोग", "लक्षणे", "बुरशी", "कीड", "अळी")
            )
            farmer_asked_disease = any(
                k in (crop_info.get("raw_message") or "").lower()
                for k in (
                    "disease", "spot", "spots", "blight", "rot", "rust", "yellow", "yellowing",
                    "curl", "mosaic", "pest", "caterpillar", "mite", "thrips", "fungicide", "medicine",
                    "रोग", "करपा", "तांबेरा", "कुजवा", "डाग", "पिवळी", "अळी", "कीड", "औषध",
                    "झुलसा", "सड़न", "धब्बा", "पीले", "कीट", "इल्ली", "दवा",
                )
            )
            if is_disease_or_chem_ans and resolved_crop and farmer_asked_disease:
                inferred_dname = None
                chunks = (rag_data or {}).get("chunks") or []
                if chunks and isinstance(chunks[0], dict):
                    inferred_dname = chunks[0].get("disease_name")
                sections.append(
                    format_farmer_disease_guidance(
                        lang=lang,
                        disease_name=inferred_dname or {"en": "Leaf spot or disease", "mr": "पानांवरील रोग किंवा डाग", "hi": "पत्तों का रोग या धब्बा"}[lang],
                        diag_result=None,
                        advisory_ak=None,
                        weather_result=weather_result,
                        rag_summary=ans_txt,
                        crop_name=resolved_crop,
                        crop_stage=crop_stage,
                        include_urea_note=include_urea_note,
                        has_nutrient_deficiency=has_nutrient_deficiency,
                    )
                )
            elif not (weather_result and not farmer_asked_disease):
                sections.append(ans_txt)
                if include_urea_note:
                    sections.append(
                        format_urea_fertilizer_guidance(
                            lang=lang,
                            crop_name=resolved_crop,
                            has_nutrient_deficiency=has_nutrient_deficiency,
                        )
                    )
        elif include_urea_note:
            sections.append(
                format_urea_fertilizer_guidance(
                    lang=lang,
                    crop_name=resolved_crop,
                    has_nutrient_deficiency=has_nutrient_deficiency,
                )
            )

        if diag_result is None and diag_errors:
            friendly_errors = [_farmer_friendly_image_error(err, lang) for err in diag_errors]
            err_summary = " ".join(dict.fromkeys(friendly_errors))
            sections.append({
                "mr": (
                    f"⚠️ **फोटो तपासता आला नाही:** {err_summary}\n"
                    "कृपया लक्षात घ्या: फोटो तपासणी फक्त **ऊस, टोमॅटो, कांदा आणि सोयाबीन** पिकांच्या पानांसाठीच काम करते "
                    "(औषधाच्या बाटल्या, खतांच्या पिशव्या किंवा इतर वस्तूंसाठी नाही).\n"
                    "तुम्ही दिवसाच्या चांगल्या प्रकाशात पानाचा जवळून आणि स्पष्ट फोटो पाठवू शकता, "
                    "किंवा औषधाचे/खताचे नाव इथे चॅटमध्ये टाइप करून माहिती विचारू शकता."
                ),
                "hi": (
                    f"⚠️ **फोटो की जांच नहीं हो सकी:** {err_summary}\n"
                    "कृपया ध्यान दें: फोटो जांच केवल **गन्ना, टमाटर, प्याज और सोयाबीन** की पत्तियों के लिए काम करती है "
                    "(दवा की बोतल, खाद के बैग या अन्य चीजों के लिए नहीं)।\n"
                    "आप दिन की अच्छी रोशनी में पत्ती की साफ और नजदीकी फोटो भेज सकते हैं, "
                    "या दवा/उर्वरक का नाम चैट में लिखकर सवाल पूछ सकते हैं।"
                ),
                "en": (
                    f"⚠️ **Could Not Check This Photo:** {err_summary}\n"
                    "Please note: Photo checking only works for **Sugarcane, Tomato, Onion, and Soybean** crop leaves "
                    "(not medicine/fertilizer bottles or other objects).\n"
                    "You can upload a clear close-up photo of the leaf in daylight, "
                    "or simply type the medicine/product name in chat to ask your question."
                ),
            }[lang])

        # 3. Soil & Nutrient Intelligence
        if soil_result and not soil_result.get("error"):
            measured = soil_result.get("measured_parameters") or []
            unmeasured = soil_result.get("unmeasured_parameters") or []
            summary_txt = (soil_result.get("overall_soil_health_summary") or {}).get(lang) or (soil_result.get("overall_soil_health_summary") or {}).get("en", "")
            stage_rec = soil_result.get("stage_recommendations") or {}
            guidance_list = (stage_rec.get("nutrient_guidance") or {}).get(lang) or (stage_rec.get("nutrient_guidance") or {}).get("en") or []
            honesty_txt = (soil_result.get("data_honesty_notice") or {}).get(lang) or (soil_result.get("data_honesty_notice") or {}).get("en", "")

            eval_bullets = []
            status_labels = {
                "en": {"LOW": "low", "OPTIMAL": "good", "HIGH": "high", "DEFICIENT": "low", "EXCESS": "high"},
                "mr": {"LOW": "कमी", "OPTIMAL": "योग्य", "HIGH": "जास्त", "DEFICIENT": "कमी", "EXCESS": "जास्त"},
                "hi": {"LOW": "कम", "OPTIMAL": "ठीक", "HIGH": "ज्यादा", "DEFICIENT": "कम", "EXCESS": "ज्यादा"},
            }.get(lang, {})
            for ev in soil_result.get("parameter_evaluations") or []:
                if ev.get("is_measured"):
                    lbl = (ev.get("label") or {}).get(lang) or ev.get("parameter")
                    raw_st = str(ev.get("status") or "").upper()
                    st_lbl = status_labels.get(raw_st, "")
                    st_part = f" — {st_lbl}" if st_lbl else ""
                    eval_bullets.append(f"- **{lbl}:** {ev.get('value')} {ev.get('unit')}{st_part}")

            soil_header = {
                "mr": "🧪 **माती व खत माहिती:**",
                "hi": "🧪 **मिट्टी और खाद की जानकारी:**",
                "en": "🧪 **Soil & Fertilizer Guidance:**",
            }[lang]
            soil_lines = [soil_header, summary_txt]
            if eval_bullets:
                soil_lines.extend(eval_bullets[:6])
            if guidance_list:
                soil_lines.append(f"- **{stage_rec.get('recommended_npk_ratio', 'NPK')}**")
                for g in guidance_list[:3]:
                    soil_lines.append(f"- {g}")
            if unmeasured:
                not_tested_msg = {
                    "mr": f"- *तपासणी न झालेले घटक ({len(unmeasured)}):* हे घटक माती अहवालात दिलेले नाहीत, त्यामुळे त्यांचा अंदाज लावलेला नाही.",
                    "hi": f"- *बिना जांच वाले तत्व ({len(unmeasured)}):* ये तत्व मिट्टी रिपोर्ट में नहीं दिए गए हैं, इसलिए इनका अनुमान नहीं लगाया गया।",
                    "en": f"- *Not tested yet ({len(unmeasured)} items):* These were not in your soil report, so we have not guessed them.",
                }[lang]
                soil_lines.append(not_tested_msg)
            if honesty_txt and "NOT_MEASURED" not in honesty_txt:
                soil_lines.append(f"- {honesty_txt}")
            sections.append("\n".join(line for line in soil_lines if line))

        # 4. Crop Production & Yield Intelligence
        if yield_result and not yield_result.get("error"):
            y_hdr = {
                "mr": "🌾 **उत्पादन अंदाज व वेळापत्रक:**",
                "hi": "🌾 **उपज अनुमान एवं देखभाल समय-सारणी:**",
                "en": "🌾 **Expected Yield & Crop Care:**",
            }[lang]
            range_lbl = {"mr": "अंदाजे उत्पादन", "hi": "अनुमानित उपज", "en": "Expected Range"}[lang]
            exp_lbl = {"mr": "सरासरी", "hi": "औसत", "en": "around"}[lang]
            tot_lbl = {"mr": "एकूण", "hi": "कुल", "en": "total for"}[lang]
            acre_lbl = {"mr": "एकर", "hi": "एकड़", "en": "acre(s)"}[lang]
            y_range = (
                f"{yield_result.get('expected_yield_min')}–{yield_result.get('expected_yield_max')} "
                f"{yield_result.get('yield_unit')} ({exp_lbl} {yield_result.get('expected_yield_expected')}; "
                f"{tot_lbl} {yield_result.get('area_acres')} {acre_lbl}: "
                f"{yield_result.get('total_expected_yield_min')}–{yield_result.get('total_expected_yield_max')} tonnes)"
            )
            stage_g = (yield_result.get("growth_stage_guidance") or {}).get(lang) or (yield_result.get("growth_stage_guidance") or {}).get("en", "")
            uncert = (yield_result.get("uncertainty_notes") or {}).get(lang) or (yield_result.get("uncertainty_notes") or {}).get("en", "")
            disc = (yield_result.get("non_guarantee_disclaimer") or {}).get(lang) or (yield_result.get("non_guarantee_disclaimer") or {}).get("en", "")
            sections.append("\n".join(p for p in (y_hdr, f"- **{range_lbl}:** {y_range}", f"- {stage_g}", f"- {uncert}", f"- *{disc}*") if p))

        # 5. Farm Cost & Profitability Intelligence
        if economics_result and not economics_result.get("error"):
            e_hdr = {
                "mr": "💰 **खर्च व नफा हिशोब:**",
                "hi": "💰 **खर्च और लाभ का हिसाब:**",
                "en": "💰 **Farm Cost & Profit Summary:**",
            }[lang]
            src_map = {
                "en": {"farmer_entered": "your entry", "market_reference": "market rate", "model_estimated": "estimated"},
                "mr": {"farmer_entered": "तुमची नोंद", "market_reference": "बाजारभाव", "model_estimated": "अंदाजित"},
                "hi": {"farmer_entered": "आपका दर्ज", "market_reference": "बाजार भाव", "model_estimated": "अनुमानित"},
            }[lang]
            t_cost = economics_result.get("total_production_cost") or {}
            s_qty = economics_result.get("sale_quantity") or {}
            s_price = economics_result.get("selling_price") or {}
            g_rev = economics_result.get("gross_revenue") or {}
            n_prof = economics_result.get("net_profit") or {}
            be_price = economics_result.get("break_even_selling_price") or {}
            scenarios = economics_result.get("scenario_comparisons") or []

            lbls = {
                "en": ("Total Cost", "Expected Sale", "Selling Price", "Gross Income", "Net Profit", "Minimum Price to Avoid Loss"),
                "mr": ("एकूण खर्च", "अंदाजे विक्री", "विक्री दर", "एकूण उत्पन्न", "निव्वळ नफा", "तोटा न होण्यासाठी किमान दर"),
                "hi": ("कुल खर्च", "अनुमानित बिक्री", "बिक्री भाव", "कुल आमदनी", "शुद्ध लाभ", "नुकसान से बचने का न्यूनतम भाव"),
            }[lang]
            e_lines = [
                e_hdr,
                f"- **{lbls[0]}:** ₹{t_cost.get('value', 0):,.0f} ({src_map.get(t_cost.get('source_type'), '')})",
                f"- **{lbls[1]}:** {s_qty.get('value', 0)} tonnes ({src_map.get(s_qty.get('source_type'), '')})",
                f"- **{lbls[2]}:** ₹{s_price.get('value', 0):,.0f}/tonne ({src_map.get(s_price.get('source_type'), '')})",
                f"- **{lbls[3]}:** ₹{g_rev.get('value', 0):,.0f} | **{lbls[4]}:** ₹{n_prof.get('value', 0):,.0f}",
                f"- **{lbls[5]}:** ₹{be_price.get('value', 0):,.0f}/tonne",
            ]
            for sc in scenarios[1:3]:
                lbl = (sc.get("label") or {}).get(lang) or sc.get("scenario_name")
                e_lines.append(
                    f"- **{lbl}:** ₹{sc.get('total_cost_inr', 0):,.0f} -> ₹{sc.get('net_profit_inr', 0):,.0f}"
                )
            e_disc = (economics_result.get("non_guarantee_disclaimer") or {}).get(lang) or (economics_result.get("non_guarantee_disclaimer") or {}).get("en", "")
            if e_disc:
                e_lines.append(f"- *{e_disc}*")
            sections.append("\n".join(e_lines))

        # 6. Weather & Spray Safety Advisory
        if weather_result and not weather_result.get("error"):
            is_safe = weather_result.get("is_safe_to_spray", False)
            w_updated = weather_result.get("last_updated") or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
            if lang == "mr":
                spray_status = "✅ फवारणीसाठी योग्य" if is_safe else "❌ फवारणी टाळा (प्रतिकूल हवामान)"
                weather_note = (
                    f"🌦️ **हवामान व फवारणी सल्ला ({weather_result.get('location')}):** {spray_status} | "
                    f"तापमान: {weather_result.get('temperature_c')}°C, आर्द्रता: {weather_result.get('relative_humidity_pct')}%\n"
                    f"- *शेवटचे अपडेट:* {w_updated} | *टीप: हवामानामुळे रोगाचा धोका वाढू शकतो, पण केवळ हवामानावरून कोणताही रोग निश्चित सांगता येत नाही.*"
                )
            elif lang == "hi":
                spray_status = "✅ छिड़काव के लिए सुरक्षित" if is_safe else "❌ छिड़काव टालें (प्रतिकूल मौसम)"
                weather_note = (
                    f"🌦️ **मौसम एवं छिड़काव सलाह ({weather_result.get('location')}):** {spray_status} | "
                    f"तापमान: {weather_result.get('temperature_c')}°C, नमी: {weather_result.get('relative_humidity_pct')}%\n"
                    f"- *अंतिम अपडेट:* {w_updated} | *नोट: मौसम फसल में रोग का जोखिम बढ़ा सकता है, लेकिन केवल मौसम से रोग की पुष्टि नहीं की जा सकती।*"
                )
            else:
                spray_status = "✅ Safe to Spray" if is_safe else "❌ Avoid Spraying (Adverse Weather)"
                weather_note = (
                    f"🌦️ **Weather & Spray Advice ({weather_result.get('location')}):** {spray_status} | "
                    f"Temp: {weather_result.get('temperature_c')}°C, RH: {weather_result.get('relative_humidity_pct')}%\n"
                    f"- *Last updated:* {w_updated} | *Note: Weather affects crop disease risk, but weather alone cannot confirm a disease.*"
                )
            if weather_limitation:
                weather_note += f"\n- ⚠️ {weather_limitation}"
            sections.append(weather_note)

        # 6b. District Surveillance & Confirmed vs. Suspected Warnings
        if surveillance_result:
            s_dist = surveillance_result.get("district", "District")
            s_conf = surveillance_result.get("confirmed_cases", 0)
            s_susp = surveillance_result.get("suspected_cases", 0)
            s_alerts = surveillance_result.get("active_alerts") or []
            if lang == "mr":
                s_lines = [
                    f"🗺️ **जिल्हा पीक-आरोग्य स्थिती ({s_dist}):** तज्ज्ञ-पडताळणी झालेली प्रकरणे: **{s_conf}** | संशयित / AI प्रकरणे: **{s_susp}**.",
                ]
                if s_alerts:
                    for al in s_alerts[:2]:
                        s_lines.append(f"- 🚨 **सक्रिय इशारा ({al['crop']} - {al['disease_name']}):** {al['confirmed_cases_count']} निश्चित प्रकरणे.")
                else:
                    s_lines.append("- सध्या जिल्ह्यात कोणताही तज्ज्ञ-मंजूर रोगराईचा इशारा सक्रिय नाही.")
                s_lines.append("- *टीप: अहवाल नसणे म्हणजे परिसर पूर्णपणे रोगमुक्त आहे असे नाही.* (स्रोत: PikVaidya District Surveillance)")
                sections.append("\n".join(s_lines))
            elif lang == "hi":
                s_lines = [
                    f"🗺️ **जिला फसल-स्वास्थ्य स्थिति ({s_dist}):** विशेषज्ञ-पुष्ट मामले: **{s_conf}** | संदिग्ध / AI मामले: **{s_susp}**.",
                ]
                if s_alerts:
                    for al in s_alerts[:2]:
                        s_lines.append(f"- 🚨 **सक्रिय चेतावनी ({al['crop']} - {al['disease_name']}):** {al['confirmed_cases_count']} पुष्ट मामले।")
                else:
                    s_lines.append("- अभी जिले में कोई विशेषज्ञ-स्वीकृत रोग प्रकोप चेतावनी सक्रिय नहीं है।")
                s_lines.append("- *नोट: रिपोर्ट न होने का अर्थ यह नहीं है कि क्षेत्र पूरी तरह रोगमुक्त है।* (स्रोत: PikVaidya District Surveillance)")
                sections.append("\n".join(s_lines))
            else:
                s_lines = [
                    f"🗺️ **District Surveillance ({s_dist}):** Expert-Confirmed cases: **{s_conf}** | Suspected / AI-predicted cases: **{s_susp}**.",
                ]
                if s_alerts:
                    for al in s_alerts[:2]:
                        s_lines.append(f"- 🚨 **Active Approved Alert ({al['crop']} - {al['disease_name']}):** {al['confirmed_cases_count']} confirmed cases.")
                else:
                    s_lines.append("- No expert-approved district outbreak alerts are currently active.")
                s_lines.append(f"- *{surveillance_result.get('coverage_notice')}* (Source: PikVaidya District Surveillance)")
                sections.append("\n".join(s_lines))

        # 6c. Precision Irrigation Intelligence
        if irrigation_result:
            irr_nec_raw = str(irrigation_result.get("irrigation_necessity", "")).upper()
            irr_nec_map = {
                "en": {"IMMEDIATE": "Water today", "SOON_48H": "Water within 2 days", "ADEQUATE": "Enough moisture", "HOLD": "Wait before watering"},
                "mr": {"IMMEDIATE": "आजच पाणी द्या", "SOON_48H": "२ दिवसांत पाणी द्या", "ADEQUATE": "पुरेसा ओलावा आहे", "HOLD": "सध्या पाणी थांबवा"},
                "hi": {"IMMEDIATE": "आज सिंचाई करें", "SOON_48H": "2 दिन के अंदर सिंचाई करें", "ADEQUATE": "पर्याप्त नमी है", "HOLD": "अभी सिंचाई रोकें"},
            }[lang]
            irr_nec = irr_nec_map.get(irr_nec_raw, irr_nec_raw.replace("_", " ").lower())
            irr_timing = irrigation_result.get("suggested_timing", "")
            irr_mm = irrigation_result.get("estimated_water_requirement_mm")
            irr_unc = (irrigation_result.get("explainability") or {}).get("uncertainty", {}).get("note", "")
            if lang == "mr":
                irr_line = f"💧 **पाणी देण्याचा सल्ला ({irr_nec}):** {irr_timing}"
                if irr_mm is not None:
                    irr_line += f" (~{irr_mm} मिमी)"
            elif lang == "hi":
                irr_line = f"💧 **सिंचाई सलाह ({irr_nec}):** {irr_timing}"
                if irr_mm is not None:
                    irr_line += f" (~{irr_mm} मिमी)"
            else:
                irr_line = f"💧 **Watering Advice ({irr_nec}):** {irr_timing}"
                if irr_mm is not None:
                    irr_line += f" (~{irr_mm} mm)"
            if irr_unc:
                irr_line += f"\n- *{irr_unc}*"
            sections.append(irr_line)

        # 6d. Ecosystem Directory (Labs, KVKs, Government Services)
        if ecosystem_result:
            labs = ecosystem_result.get("laboratories") or []
            insts = ecosystem_result.get("institutions") or []
            lab_names = ", ".join(l["name"] for l in labs[:2]) or "Soil Health Card Portal"
            inst_names = ", ".join(i["name"] for i in insts[:2]) or "ICAR / KVK"
            if lang == "mr":
                sections.append(
                    f"🏛️ **कृषी सेवा व प्रयोगशाळा संदर्भ ({ecosystem_result.get('state')}):**\n"
                    f"- **प्रयोगशाळा:** {lab_names}\n"
                    f"- **संस्था / KVK:** {inst_names}\n"
                    f"- *टीप: तुमच्या परवानगीशिवाय कोणतीही वैयक्तिक माहिती बाहेर पाठवली जात नाही.*"
                )
            elif lang == "hi":
                sections.append(
                    f"🏛️ **कृषि सेवा और प्रयोगशाला संदर्भ ({ecosystem_result.get('state')}):**\n"
                    f"- **प्रयोगशाला:** {lab_names}\n"
                    f"- **संस्थान / KVK:** {inst_names}\n"
                    f"- *नोट: आपकी अनुमति के बिना कोई भी व्यक्तिगत जानकारी साझा नहीं की जाती।*"
                )
            else:
                sections.append(
                    f"🏛️ **Agricultural Ecosystem Directory ({ecosystem_result.get('state')}):**\n"
                    f"- **Laboratories:** {lab_names}\n"
                    f"- **Institutions / KVK:** {inst_names}\n"
                    f"- *{ecosystem_result.get('consent_notice')}*"
                )

        # 6e. Live Verified Internet Research (when local KB lacked coverage or query is time-sensitive)
        if web_research_result:
            v_sources = web_research_result.get("verified_sources") or []
            g_sources = web_research_result.get("general_sources") or []
            fetched_at = web_research_result.get("fetched_at", "")
            has_conflict = bool(web_research_result.get("has_conflict"))

            if v_sources:
                hdr_w = {
                    "mr": f"🌐 **अधिकृत ऑनलाइन कृषी संदर्भ** *(तपासलेले: {fetched_at})*:",
                    "hi": f"🌐 **आधिकारिक ऑनलाइन कृषि संदर्भ** *(जांच समय: {fetched_at})*:",
                    "en": f"🌐 **Verified Online Agricultural Evidence** *(Checked: {fetched_at})*:",
                }[lang]
                w_lines = [hdr_w]
                for src in v_sources[:3]:
                    w_lines.append(
                        f"- **{src.get('organization')}** — [{src.get('title')}]({src.get('url')}) "
                        f"({src.get('publication_date', 'Date not specified')}): {src.get('snippet', '')}"
                    )
                if has_conflict:
                    w_lines.append({
                        "mr": "- ⚠️ *टीप: विविध स्रोतांमध्ये प्रमाण किंवा आकड्यांमध्ये थोडा फरक आढळला आहे. कृपया स्थानिक कृषी अधिकाऱ्यांकडून खात्री करून घ्या.*",
                        "hi": "- ⚠️ *नोट: अलग-अलग स्रोतों में मात्रा या आंकड़ों में कुछ अंतर दिखा है। कृपया स्थानीय कृषि अधिकारी से पुष्टि करें।*",
                        "en": "- ⚠️ *Note: Retrieved sources show some variation in numbers. Please confirm the exact recommendation with your local agricultural officer.*",
                    }[lang])
                sections.append("\n".join(w_lines))
            elif g_sources:
                hdr_g = {
                    "mr": f"🌐 **सामान्य वेब माहिती (अधिकृत कृषी विद्यापीठ/ICAR पुष्टी नाही)** *(तपासलेले: {fetched_at})*:",
                    "hi": f"🌐 **सामान्य वेब जानकारी (आधिकारिक कृषि विश्वविद्यालय/ICAR पुष्टि नहीं)** *(जांच समय: {fetched_at})*:",
                    "en": f"🌐 **General Web Results (Not Official ICAR/University Confirmed)** *(Checked: {fetched_at})*:",
                }[lang]
                g_lines = [hdr_g]
                for src in g_sources[:2]:
                    g_lines.append(f"- [{src.get('title')}]({src.get('url')}): {src.get('snippet', '')}")
                sections.append("\n".join(g_lines))
            else:
                sections.append({
                    "mr": "🌐 **ऑनलाइन पडताळणी सूचना:** सध्या या प्रश्नासाठी अधिकृत कृषी संस्थेचा (ICAR/कृषी विद्यापीठ) ठोस पुरावा ऑनलाइन उपलब्ध झाला नाही. कृपया जवळच्या कृषी विज्ञान केंद्राशी (KVK) किंवा कृषी अधिकाऱ्यांशी संपर्क साधा.",
                    "hi": "🌐 **ऑनलाइन सत्यापन सूचना:** अभी इस प्रश्न के लिए किसी आधिकारिक कृषि संस्थान (ICAR/कृषि विश्वविद्यालय) का पक्का प्रमाण ऑनलाइन नहीं मिला। कृपया अपने नजदीकी KVK या कृषि अधिकारी से सलाह लें।",
                    "en": "🌐 **Online Verification Notice:** Could not verify sufficient official agricultural evidence (ICAR/University/Govt) online for this query right now. Please consult your nearest KVK or agricultural officer.",
                }[lang])

        # 7. Expert Referral Guidance
        if expert_result and expert_result.get("guidance"):
            exp_hdr = {
                "mr": "👨‍🌾 **कृषी तज्ज्ञ सल्ला:**",
                "hi": "👨‍🌾 **कृषि विशेषज्ञ सलाह:**",
                "en": "👨‍🌾 **Agricultural Officer / KVK Advice:**",
            }[lang]
            sections.append(f"{exp_hdr} {expert_result['guidance']}")

        # 8. Concise Clarification Question
        if clarification_needed:
            sections.append(f"❓ {clarification_needed}")

        return "\n\n".join(s for s in sections if s and s.strip())

    # ------------------------------------------------------------------
    # Unified Core Pipeline (Shared by orchestrate & orchestrate_stream)
    # ------------------------------------------------------------------
    async def _execute_pipeline(
        self,
        request: MultimodalChatRequest,
        db: Optional[Session] = None,
        current_user: Any = _UNSET,
    ) -> AsyncGenerator[Tuple[str, Any], None]:
        """Executes multimodal tools sequentially, yielding ('tool', dict) immediately and ('result', MultimodalChatResponse)."""
        auth_user: Optional[User] = None if current_user is _UNSET else current_user
        user_id = auth_user.id if auth_user is not None else None
        enforce_ownership = current_user is not _UNSET
        client_key = request.client_session_key

        session: ChatSession = rag_assistant.get_or_create_session(
            session_id=request.session_id,
            db=db,
            user_id=user_id,
            client_session_key=client_key,
        )
        memory_obj = rag_assistant.load_farmer_memory(db, user_id=user_id, client_session_key=client_key)
        memory_dict = rag_assistant.farmer_memory_to_dict(memory_obj)

        # Load authorized Farm / CropCycle / Diagnosis context
        authorized_farm: Optional[Farm] = None
        active_crop_cycle: Optional[CropCycle] = None
        bound_diag: Optional[Diagnosis] = None
        if db is not None:
            try:
                target_farm_id = request.farm_id or session.farm_id
                if target_farm_id is not None:
                    f_row = db.query(Farm).filter(Farm.id == target_farm_id).first()
                    if f_row and (not enforce_ownership or (auth_user is not None and f_row.user_id == auth_user.id)):
                        authorized_farm = f_row
                        session.farm_id = f_row.id
                elif auth_user is not None:
                    authorized_farm = db.query(Farm).filter(Farm.user_id == auth_user.id).first()
                if authorized_farm is not None:
                    active_crop_cycle = (
                        db.query(CropCycle)
                        .filter(CropCycle.farm_id == authorized_farm.id, CropCycle.status == "active")
                        .first()
                    )
                if request.diagnosis_id is not None:
                    d_row = db.query(Diagnosis).filter(Diagnosis.id == request.diagnosis_id).first()
                    if d_row and (not enforce_ownership or (auth_user is not None and d_row.user_id == auth_user.id)):
                        bound_diag = d_row
            except SQLAlchemyError as db_err:
                logger.debug("Farm/Diagnosis context query skipped: %s", db_err)

        # 1. Resolve text / voice transcript
        effective_message = (request.message or request.voice_transcript or "").strip()
        has_images = bool(request.image_base64 or getattr(request, "images_base64", None))
        if not effective_message and has_images:
            crop_label = (
                request.crop
                if (request.crop and request.crop.lower() not in ("", "auto"))
                else (session.active_crop or "crop")
            )
            effective_message = f"Please analyze this {crop_label} foliar leaf photo."
        elif not effective_message and request.pdf_base64:
            effective_message = "Please analyze this uploaded agricultural document."

        preferred_user_lang = getattr(auth_user, "preferred_language", None) if auth_user is not None else None
        detected_lang = rag_assistant.detect_language(
            effective_message,
            fallback_lang=request.language or session.language or preferred_user_lang or "en",
        )
        session.language = detected_lang

        # 2. Resolve crop, corrections, and treatments
        crop_info = self._detect_crop_and_corrections(
            message=effective_message,
            explicit_crop=request.crop,
            session=session,
            memory_dict=memory_dict,
            db_crop_cycle=active_crop_cycle,
        )
        resolved_crop = crop_info["resolved_crop"]
        unsupported_crop = crop_info["unsupported_crop"]
        if crop_info["is_crop_correction"] and resolved_crop != session.active_crop and not has_images:
            session.active_disease = None
        if resolved_crop in self.supported_crops:
            session.active_crop = resolved_crop
        elif unsupported_crop:
            session.active_crop = unsupported_crop

        if bound_diag is not None:
            session.active_disease = bound_diag.disease_name_en
            if not resolved_crop and bound_diag.crop_name and bound_diag.crop_name.lower() in self.supported_crops:
                resolved_crop = bound_diag.crop_name.lower()
                session.active_crop = resolved_crop

        tools_invoked: List[ToolExecutionTrace] = []
        diag_result: Optional[Dict[str, Any]] = None
        diag_results: List[Dict[str, Any]] = []
        diag_errors: List[str] = []
        weather_result: Optional[Dict[str, Any]] = None
        surveillance_result: Optional[Dict[str, Any]] = None
        irrigation_result: Optional[Dict[str, Any]] = None
        ecosystem_result: Optional[Dict[str, Any]] = None
        soil_result: Optional[Dict[str, Any]] = None
        yield_result: Optional[Dict[str, Any]] = None
        economics_result: Optional[Dict[str, Any]] = None
        expert_result: Optional[Dict[str, Any]] = None
        weather_limitation: Optional[str] = None

        # ------------------------------------------------------------------
        # Modality Branch 1: PDF Document Ingestion
        # ------------------------------------------------------------------
        doc_context = ""
        pdf_text: Optional[str] = None
        is_soil_pdf = False
        if request.pdf_base64:
            try:
                pdf_payload = request.pdf_base64.strip()
                if pdf_payload.startswith("data:") and "," in pdf_payload:
                    pdf_payload = pdf_payload.split(",", 1)[1]
                pdf_raw = base64.b64decode(pdf_payload)
                doc_data, doc_trace = self.execute_document_analysis_tool(
                    pdf_bytes=pdf_raw, filename=request.pdf_filename or "uploaded.pdf"
                )
                tools_invoked.append(doc_trace)
                yield ("tool", doc_trace.model_dump())
                if "text" in doc_data:
                    pdf_text = doc_data["text"]
                    is_soil_pdf = bool(doc_data.get("is_soil_document"))
                    doc_context = f"\n[Extracted Document Context]: {pdf_text[:1200]}\n"
            except Exception as e:
                logger.warning("Could not decode PDF base64: %s", e)

        # ------------------------------------------------------------------
        # Modality Branch 2: Image Foliar Diagnosis (Tool 1)
        # ------------------------------------------------------------------
        all_images: List[Tuple[str, str]] = []
        seen_images = set()
        if request.image_base64:
            norm_b64 = request.image_base64.strip()
            if norm_b64:
                seen_images.add(norm_b64)
                all_images.append((norm_b64, request.image_filename or "foliar_scan.jpg"))
        if getattr(request, "images_base64", None):
            for img_b64 in request.images_base64:
                if not img_b64:
                    continue
                norm_b64 = img_b64.strip()
                if not norm_b64 or norm_b64 in seen_images:
                    continue
                seen_images.add(norm_b64)
                fname = (
                    request.image_filename
                    if (not all_images and request.image_filename)
                    else f"foliar_scan_{len(all_images) + 1}.jpg"
                )
                all_images.append((norm_b64, fname))

        for img_b64, fname in all_images:
            try:
                raw_payload = img_b64.split(",", 1)[1] if img_b64.startswith("data:") and "," in img_b64 else img_b64
                img_raw = base64.b64decode(raw_payload)
                resolved_fname = _infer_image_filename(img_raw, fname)
                diag_data, diag_trace = await self.execute_crop_diagnosis_tool(
                    image_bytes=img_raw,
                    crop=crop_info["explicit_crop_for_tool"],
                    filename=resolved_fname,
                )
                tools_invoked.append(diag_trace)
                yield ("tool", diag_trace.model_dump())
                if "disease_name_en" in diag_data:
                    diag_results.append(diag_data)
                    if not diag_result or diag_data.get("confidence", 0) > diag_result.get("confidence", 0):
                        diag_result = diag_data
                        if not diag_data.get("is_uncertain"):
                            session.active_disease = diag_data["disease_name_en"]
                        if diag_data.get("crop") in self.supported_crops:
                            resolved_crop = diag_data["crop"]
                            session.active_crop = resolved_crop
                elif diag_data.get("error"):
                    diag_errors.append(str(diag_data["error"]))
            except Exception as e:
                logger.warning("Could not decode image base64: %s", e)
                err_detail = f"Invalid image upload ({fname}): {e}"
                diag_errors.append(err_detail)
                err_trace = ToolExecutionTrace(
                    tool_name="crop_diagnosis_tool",
                    status="FAILED",
                    summary=err_detail,
                    latency_ms=0.0,
                )
                tools_invoked.append(err_trace)
                yield ("tool", err_trace.model_dump())

        if diag_result is None and bound_diag is not None:
            diag_result = {
                "crop": bound_diag.crop_name.lower() if bound_diag.crop_name else resolved_crop,
                "disease_name_en": bound_diag.disease_name_en,
                "disease_name_mr": bound_diag.disease_name_mr or bound_diag.disease_name_en,
                "confidence": bound_diag.confidence or 0.85,
                "severity": bound_diag.severity.value if bound_diag.severity else "UNAVAILABLE",
                "is_healthy": "healthy" in (bound_diag.disease_name_en or "").lower(),
                "is_uncertain": bool((bound_diag.confidence or 0.85) < 0.50),
                "is_provisional": bool(0.50 <= (bound_diag.confidence or 0.85) < 0.75),
            }

        # Extract context & resolve agronomic metadata (growth stage, soil type, irrigation, area)
        soil_parsed = soil_service.parse_soil_report_text(pdf_text) if pdf_text else None
        extracted_mem = self._extract_memory_updates(
            message=effective_message,
            request=request,
            resolved_crop=resolved_crop,
            crop_info=crop_info,
            soil_parsed=soil_parsed,
            diag_result=diag_result,
        )
        mem_d = memory_dict or {}
        eff_district = (
            extracted_mem.get("district")
            or mem_d.get("district")
            or session.district
            or getattr(authorized_farm, "district", None)
        )
        eff_stage = extracted_mem.get("growth_stage") or mem_d.get("growth_stage") or (active_crop_cycle.growth_stage if active_crop_cycle else None)
        eff_soil_type = extracted_mem.get("soil_type") or mem_d.get("soil_type") or (authorized_farm.soil_type if authorized_farm else None)
        eff_irrigation = extracted_mem.get("irrigation_system") or mem_d.get("irrigation_system") or (authorized_farm.irrigation if authorized_farm else None)
        eff_variety = extracted_mem.get("crop_variety") or mem_d.get("crop_variety") or (active_crop_cycle.variety if active_crop_cycle else None)
        eff_area = request.farm_area_acres or extracted_mem.get("farm_size_acres") or mem_d.get("farm_size_acres") or (authorized_farm.area if authorized_farm else None)

        msg_lower = effective_message.lower()
        msg_tokens = set(re.findall(r"[\w\u0900-\u097F]+", msg_lower))

        # ------------------------------------------------------------------
        # Tool 2: Weather & Microclimate Risk Tool
        # ------------------------------------------------------------------
        needs_weather = bool(
            len(all_images) > 0
            or (msg_tokens & WEATHER_KEYWORDS)
            or any(kw in msg_lower for kw in WEATHER_KEYWORDS)
            or authorized_farm is not None
            or request.latitude is not None
            or request.district is not None
        )
        if needs_weather and not unsupported_crop:
            lat = request.latitude if request.latitude is not None else session.latitude
            lon = request.longitude if request.longitude is not None else session.longitude
            w_data, w_trace = await self.execute_weather_risk_tool(
                crop=resolved_crop,
                latitude=lat,
                longitude=lon,
                district=eff_district,
                disease_name=session.active_disease,
                farm_id=authorized_farm.id if authorized_farm is not None else None,
                db=db,
                authorized_farm=authorized_farm,
            )
            tools_invoked.append(w_trace)
            yield ("tool", w_trace.model_dump())
            if "temperature_c" in w_data:
                weather_result = w_data
                if w_data.get("is_stale_or_unavailable") and w_data.get("limitation_notice"):
                    notice = w_data["limitation_notice"]
                    weather_limitation = notice.get(detected_lang) or notice.get("en")

        # ------------------------------------------------------------------
        # Tool 2b: District Surveillance & Early Warning Tool
        # ------------------------------------------------------------------
        SURVEILLANCE_KEYWORDS = (
            "warning", "outbreak", "nearby", "similar", "surveillance", "alert", "district",
            "रोगराई", "इशारा", "जिल्ह्यात", "जिल्हा", "शेजारी", "चेतावनी", "जिले", "प्रकोप", "आसपास"
        )
        if any(kw in msg_lower for kw in SURVEILLANCE_KEYWORDS):
            surv_data, surv_trace = self.execute_district_surveillance_tool(
                district=eff_district,
                crop=resolved_crop,
                db=db,
            )
            tools_invoked.append(surv_trace)
            yield ("tool", surv_trace.model_dump())
            surveillance_result = surv_data

        # ------------------------------------------------------------------
        # Tool 2c: Precision Irrigation Intelligence Tool
        # ------------------------------------------------------------------
        IRRIGATION_KEYWORDS = (
            "irrigate", "irrigation", "water", "moisture",
            "पाणी", "सिंचन", "ओलावा", "सिंचाई", "पानी", "नमी"
        )
        if any(kw in msg_lower for kw in IRRIGATION_KEYWORDS) and not unsupported_crop:
            irr_data, irr_trace = self.execute_irrigation_tool(
                crop=resolved_crop,
                growth_stage=eff_stage,
                soil_type=eff_soil_type,
                irrigation_method=eff_irrigation,
                weather_result=weather_result,
                lang=detected_lang,
            )
            tools_invoked.append(irr_trace)
            yield ("tool", irr_trace.model_dump())
            irrigation_result = irr_data

        # ------------------------------------------------------------------
        # Tool 2d: Ecosystem Directory Tool (Labs, KVKs, Schemes, Mandi)
        # ------------------------------------------------------------------
        ECOSYSTEM_KEYWORDS = (
            "laboratory", "lab", "kvk", "scheme", "subsidy", "insurance", "mandi", "market price",
            "प्रयोगशाळा", "योजना", "बाजारभाव", "मंडी", "प्रयोगशाला", "बीमा"
        )
        if any(kw in msg_lower for kw in ECOSYSTEM_KEYWORDS):
            eco_data, eco_trace = self.execute_ecosystem_directory_tool(
                state=getattr(authorized_farm, "state", None) or "Maharashtra",
                district=eff_district,
                crop=resolved_crop,
            )
            tools_invoked.append(eco_trace)
            yield ("tool", eco_trace.model_dump())
            ecosystem_result = eco_data

        # ------------------------------------------------------------------
        # Tool 3: Soil & Nutrient Intelligence Tool
        # ------------------------------------------------------------------
        has_saved_soil = False
        if db is not None and not unsupported_crop and (authorized_farm is not None or user_id is not None):
            try:
                q_soil = db.query(SoilReport)
                if authorized_farm is not None:
                    q_soil = q_soil.filter(SoilReport.farm_id == authorized_farm.id)
                elif user_id is not None:
                    q_soil = q_soil.filter(SoilReport.user_id == user_id)
                has_saved_soil = q_soil.first() is not None
            except SQLAlchemyError:
                has_saved_soil = False

        needs_soil = bool(
            request.soil_data
            or is_soil_pdf
            or (msg_tokens & SOIL_KEYWORDS)
            or "soil health card" in msg_lower
            or "organic carbon" in msg_lower
            or (has_saved_soil and (has_images or resolved_crop is not None))
        )
        if needs_soil and not unsupported_crop:
            soil_data_res, soil_trace = self.execute_soil_analysis_tool(
                crop=resolved_crop or "sugarcane",
                growth_stage=eff_stage,
                soil_type=eff_soil_type,
                district=eff_district,
                soil_data=request.soil_data,
                pdf_text=pdf_text if is_soil_pdf else None,
                pdf_filename=request.pdf_filename,
                message_text=effective_message,
                db=db,
                user_id=user_id,
                farm_id=authorized_farm.id if authorized_farm is not None else None,
            )
            tools_invoked.append(soil_trace)
            yield ("tool", soil_trace.model_dump())
            if "measured_parameters" in soil_data_res:
                soil_result = soil_data_res

        # ------------------------------------------------------------------
        # Tool 4: Agricultural RAG Knowledge & A-K Prescriptions
        # ------------------------------------------------------------------
        normalized_query = rag_assistant.normalize_query_for_rag(effective_message)
        agronomy_intent = detect_agronomy_intent(normalized_query) if not has_images else None
        agronomy_reply = (
            build_practical_agronomy_reply(
                lang=detected_lang,
                crop=resolved_crop,
                intent=agronomy_intent,
                has_soil_report=bool(soil_result and not soil_result.get("error")),
                has_crop_stage=bool(eff_stage),
                has_irrigation_info=bool(eff_irrigation),
            )
            if agronomy_intent and not unsupported_crop
            else None
        )

        rag_data: Optional[Dict[str, Any]] = None
        if not unsupported_crop:
            expanded_q = rag_assistant._expand_query_with_history(
                normalized_query, session, memory_dict=memory_dict
            )
            rag_query = f"{expanded_q} {doc_context}".strip()
            rag_data, rag_trace = await self.execute_rag_knowledge_tool(
                query=rag_query,
                crop=resolved_crop,
                language=detected_lang,
                diagnostic_context=diag_result,
                weather_context=weather_result,
                growth_stage=eff_stage,
                db=db,
            )
            tools_invoked.append(rag_trace)
            yield ("tool", rag_trace.model_dump())

        # ------------------------------------------------------------------
        # Tool 4b: Live Verified Internet Research (only when KB gap / time-sensitive)
        # ------------------------------------------------------------------
        web_research_result: Optional[Dict[str, Any]] = None
        should_search, search_reason, is_time_sensitive = LiveAgriculturalWebResearcher.should_trigger_research(
            query=normalized_query,
            rag_data=rag_data,
            agronomy_reply=agronomy_reply,
            unsupported_crop=unsupported_crop,
        )
        if should_search and (is_time_sensitive or not (has_images and diag_result and not diag_result.get("is_uncertain"))):
            w_start = time.perf_counter()
            web_research_result = await live_web_researcher.research(
                query=normalized_query,
                lang=detected_lang,
                crop=resolved_crop or unsupported_crop,
                district=eff_district,
                is_time_sensitive=is_time_sensitive,
            )
            w_ms = (time.perf_counter() - w_start) * 1000.0
            v_cnt = len(web_research_result.get("verified_sources") or [])
            w_trace = ToolExecutionTrace(
                tool_name="live_web_research_tool",
                status="SUCCESS" if not web_research_result.get("search_error") else "DEGRADED",
                summary=f"Live research ({search_reason}): {v_cnt} authoritative source(s) verified",
                latency_ms=round(w_ms, 2),
            )
            tools_invoked.append(w_trace)
            yield ("tool", w_trace.model_dump())

        # ------------------------------------------------------------------
        # Tool 5: Crop Production & Yield Intelligence
        # ------------------------------------------------------------------
        needs_yield = bool(any(kw in msg_lower for kw in YIELD_KEYWORDS))
        if needs_yield and resolved_crop in self.supported_crops:
            y_res, y_trace = self.execute_yield_tool(
                crop=resolved_crop,
                area_acres=eff_area or 1.0,
                variety=eff_variety,
                growth_stage=eff_stage,
                soil_type=eff_soil_type,
                irrigation_method=eff_irrigation,
                diag_result=diag_result,
                weather_result=weather_result,
                language=detected_lang,
            )
            tools_invoked.append(y_trace)
            yield ("tool", y_trace.model_dump())
            if "expected_yield_expected" in y_res:
                yield_result = y_res

        # ------------------------------------------------------------------
        # Tool 6: Farm Cost & Profitability Intelligence
        # ------------------------------------------------------------------
        needs_economics = bool(
            request.expenses
            or request.sale_price_per_unit is not None
            or any(kw in msg_lower for kw in ECONOMICS_KEYWORDS)
        )
        if needs_economics and resolved_crop in self.supported_crops:
            e_res, e_trace = self.execute_economics_tool(
                crop=resolved_crop,
                area_acres=eff_area or 1.0,
                request_expenses=request.expenses,
                message_text=effective_message,
                sale_price_per_unit=request.sale_price_per_unit,
                variety=eff_variety,
                soil_type=eff_soil_type,
                irrigation_method=eff_irrigation,
                diag_result=diag_result,
                language=detected_lang,
                user_id=user_id,
                farm_id=authorized_farm.id if authorized_farm is not None else None,
                db=db,
            )
            tools_invoked.append(e_trace)
            yield ("tool", e_trace.model_dump())
            if "total_production_cost" in e_res:
                economics_result = e_res

        # ------------------------------------------------------------------
        # Tool 7: Expert Referral Hint
        # ------------------------------------------------------------------
        low_conf_diag = bool(diag_result and (diag_result.get("is_uncertain") or diag_result.get("confidence", 1.0) < 0.50))
        asks_expert = bool(any(kw in msg_lower for kw in EXPERT_KEYWORDS))
        if low_conf_diag or asks_expert:
            exp_res, exp_trace = self.execute_expert_referral_tool(
                lang=detected_lang,
                reason="low_confidence_below_50" if low_conf_diag else "farmer_requested_expert",
                district=eff_district,
            )
            tools_invoked.append(exp_trace)
            yield ("tool", exp_trace.model_dump())
            expert_result = exp_res

        # ------------------------------------------------------------------
        # Clarifications & Response Synthesis (Optional LLM -> Deterministic)
        # ------------------------------------------------------------------
        clarification_needed = self._determine_clarification(
            message=effective_message,
            lang=detected_lang,
            resolved_crop=resolved_crop,
            unsupported_crop=unsupported_crop,
            has_images=has_images,
            needs_soil=needs_soil,
            soil_result=soil_result,
            needs_economics=needs_economics,
            needs_yield=needs_yield,
            memory_dict=memory_dict,
            growth_stage=eff_stage,
            farm_area_acres=eff_area,
        )

        include_urea_note = any(
            kw in msg_lower for kw in ("urea", "युरिया", "यूरिया", "fertilizer", "खत", "खाद", "उर्वरक")
        )
        has_nutrient_deficiency = False
        if isinstance(soil_result, dict):
            for ev in soil_result.get("parameter_evaluations") or []:
                if ev.get("is_measured") and str(ev.get("status") or "").upper() in ("LOW", "DEFICIENT"):
                    if str(ev.get("parameter") or "").lower() in ("nitrogen", "n", "available_nitrogen"):
                        has_nutrient_deficiency = True
                        break

        differential_shortlist = DifferentialDiagnosisEngine.build_differential_shortlist(
            crop=resolved_crop,
            diag_result=diag_result,
            message_text=effective_message,
            growth_stage=eff_stage,
            weather_result=weather_result,
            soil_result=soil_result,
            irrigation_result=irrigation_result,
            surveillance_result=surveillance_result,
        )

        # Agricultural Fact-Checking Engine verification
        fact_report = AgriculturalFactChecker.verify_response_evidence(
            crop=resolved_crop,
            advisory_ak=(rag_data or {}).get("advisory_ak") if isinstance(rag_data, dict) else None,
            agronomy_intent=agronomy_intent,
            soil_result=soil_result,
            yield_result=yield_result,
            economics_result=economics_result,
        )
        if isinstance(rag_data, dict):
            if not fact_report.chemical_label_verified and isinstance(rag_data.get("advisory_ak"), dict):
                rag_data["advisory_ak"]["is_chemical_permitted"] = False
                rag_data["advisory_ak"]["chemical_prescriptions"] = []
            existing_sources = [
                s for s in (rag_data.get("sources") or [])
                if not isinstance(s, dict) or AgriculturalFactChecker.is_trusted_source(s)
            ]
            for ts in fact_report.trusted_sources:
                if ts not in existing_sources:
                    existing_sources.append(ts)
            rag_data["sources"] = existing_sources

        recent_history_summary = "\n".join(
            f"{m.role}: {m.content[:220]}" for m in session.history[-4:]
        ) if session.history else None

        if not clarification_needed and (diag_result or differential_shortlist):
            clarification_needed = DifferentialDiagnosisEngine.select_targeted_question(
                lang=detected_lang,
                resolved_crop=resolved_crop,
                growth_stage=eff_stage,
                irrigation_method=eff_irrigation,
                message_text=effective_message,
                sprayed_chemicals=crop_info.get("sprayed_chemicals"),
                applied_fertilizers=crop_info.get("applied_fertilizers"),
                diag_result=diag_result,
                history_text=recent_history_summary or "",
            )

        tool_bundle = {
            "crop_info": crop_info,
            "crop_stage": eff_stage,
            "farm_district": eff_district,
            "agronomy_intent": agronomy_intent,
            "agronomy_reply": agronomy_reply,
            "differential_diagnosis": differential_shortlist,
            "web_research": web_research_result,
            "diagnostic_result": diag_result,
            "diag_errors": diag_errors,
            "weather_result": weather_result,
            "surveillance_result": surveillance_result,
            "irrigation_result": irrigation_result,
            "ecosystem_result": ecosystem_result,
            "weather_limitation": weather_limitation,
            "soil_result": soil_result,
            "yield_result": yield_result,
            "economics_result": economics_result,
            "rag_knowledge": rag_data,
            "expert_result": expert_result,
            "clarification_needed": clarification_needed,
            "include_urea_note": include_urea_note,
            "has_nutrient_deficiency": has_nutrient_deficiency,
        }
        llm_reply = await self._synthesize_with_optional_llm(
            message=effective_message,
            lang=detected_lang,
            tool_bundle=tool_bundle,
            history_summary=recent_history_summary,
        )
        crop_info["raw_message"] = effective_message
        synthesized_reply = llm_reply or self._synthesize_deterministic_reply(
            lang=detected_lang,
            crop_info=crop_info,
            resolved_crop=resolved_crop,
            diag_result=diag_result,
            diag_errors=diag_errors,
            rag_data=rag_data,
            soil_result=soil_result,
            yield_result=yield_result,
            economics_result=economics_result,
            weather_result=weather_result,
            surveillance_result=surveillance_result,
            irrigation_result=irrigation_result,
            ecosystem_result=ecosystem_result,
            weather_limitation=weather_limitation,
            expert_result=expert_result,
            clarification_needed=clarification_needed,
            crop_stage=eff_stage,
            include_urea_note=include_urea_note,
            has_nutrient_deficiency=has_nutrient_deficiency,
            agronomy_reply=agronomy_reply,
            differential_candidates=differential_shortlist,
            web_research_result=web_research_result,
        )

        # Update Consent-Gated FarmerMemory & DB Thread
        updated_mem = rag_assistant.update_farmer_memory(
            db=db,
            user_id=user_id,
            client_session_key=client_key,
            updates=extracted_mem,
            save_memory=request.save_memory,
        )
        farmer_memory_payload = rag_assistant.farmer_memory_to_dict(updated_mem)

        session.history.append(ChatMessage(role="user", content=effective_message, language=detected_lang))
        session.history.append(ChatMessage(role="assistant", content=synthesized_reply, language=detected_lang))
        if len(session.history) > 20:
            session.history = session.history[-20:]

        attachments = []
        if has_images:
            attachments.append({"type": "image", "count": len(all_images), "filename": request.image_filename})
        if request.pdf_base64:
            attachments.append({"type": "pdf", "filename": request.pdf_filename or "uploaded.pdf"})
        if request.voice_transcript:
            attachments.append({"type": "voice"})

        sources_list = (rag_data or {}).get("sources", [])
        if web_research_result and web_research_result.get("verified_sources"):
            for ws in web_research_result["verified_sources"]:
                sources_list.append({
                    "source_name": ws.get("title"),
                    "organization": ws.get("organization"),
                    "url": ws.get("url"),
                    "publication_date": ws.get("publication_date"),
                    "reliability_tier": ws.get("reliability_tier"),
                })
        if soil_result and soil_result.get("citations"):
            for c in soil_result["citations"]:
                if c not in sources_list:
                    sources_list.append(c)

        rag_assistant.persist_turn(
            db=db,
            session=session,
            user_msg=effective_message,
            assistant_msg=synthesized_reply,
            language=detected_lang,
            user_attachments=attachments or None,
            tools_json=[t.model_dump() for t in tools_invoked],
            sources_json=sources_list,
            structured_data_json={
                "diagnostic_result": diag_result,
                "differential_diagnosis": differential_shortlist,
                "web_research_result": web_research_result,
                "weather_result": weather_result,
                "surveillance_result": surveillance_result,
                "irrigation_result": irrigation_result,
                "ecosystem_result": ecosystem_result,
                "soil_result": soil_result,
                "yield_result": yield_result,
                "economics_result": economics_result,
                "clarification_needed": clarification_needed,
                "weather_limitation": weather_limitation,
            },
            edit_message_id=request.edit_message_id,
        )

        disclaimer = (
            (rag_data or {}).get("statutory_disclaimer")
            or (
                STATUTORY_DISCLAIMER_MR
                if detected_lang == "mr"
                else (STATUTORY_DISCLAIMER_HI if detected_lang == "hi" else STATUTORY_DISCLAIMER_EN)
            )
        )

        response = MultimodalChatResponse(
            session_id=session.session_id,
            query=effective_message,
            language=detected_lang,
            reply=synthesized_reply,
            answer=synthesized_reply,
            tools_invoked=tools_invoked,
            diagnostic_result=diag_result,
            diagnostic_results=diag_results,
            weather_result=weather_result,
            surveillance_result=surveillance_result,
            irrigation_result=irrigation_result,
            ecosystem_result=ecosystem_result,
            soil_result=soil_result,
            yield_result=yield_result,
            economics_result=economics_result,
            clarification_needed=clarification_needed,
            farmer_memory=farmer_memory_payload,
            weather_limitation=weather_limitation,
            sources=sources_list,
            retrieved_sources=sources_list,
            key_recommendations=(rag_data or {}).get("key_recommendations", []),
            is_grounded=(rag_data or {}).get("is_grounded", True) if not unsupported_crop else False,
            statutory_disclaimer=disclaimer,
            active_crop=session.active_crop,
            active_disease=session.active_disease,
        )
        yield ("result", response)

    async def orchestrate(
        self,
        request: MultimodalChatRequest,
        db: Optional[Session] = None,
        current_user: Any = _UNSET,
    ) -> MultimodalChatResponse:
        """Runs the unified multi-tool pipeline and returns the complete MultimodalChatResponse."""
        final_response: Optional[MultimodalChatResponse] = None
        async for ev_type, payload in self._execute_pipeline(request=request, db=db, current_user=current_user):
            if ev_type == "result":
                final_response = payload
        if final_response is None:
            raise RuntimeError("Orchestrator pipeline did not produce a response.")
        return final_response

    async def orchestrate_stream(
        self,
        request: MultimodalChatRequest,
        db: Optional[Session] = None,
        current_user: Any = _UNSET,
    ) -> AsyncGenerator[Tuple[str, Dict[str, Any]], None]:
        """Streams incremental ('tool', ...), markdown-preserving ('token', ...), and final ('done', ...) events."""
        final_response: Optional[MultimodalChatResponse] = None
        async for ev_type, payload in self._execute_pipeline(request=request, db=db, current_user=current_user):
            if ev_type == "tool":
                yield ("tool", payload)
            elif ev_type == "result":
                final_response = payload

        if final_response is None:
            return

        for chunk in _chunk_markdown_tokens(final_response.reply):
            yield ("token", {"token": chunk})

        yield ("done", final_response.model_dump(mode="json"))


llm_orchestrator = LLMToolOrchestrator()
