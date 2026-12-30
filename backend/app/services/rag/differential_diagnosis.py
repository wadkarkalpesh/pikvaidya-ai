"""
PikVaidya AI — Phase 2 Differential Diagnosis & Phase 3 Targeted Questioning Engine
===================================================================================
Combines image model top-k predictions with farmer-described symptoms, growth stage,
soil report findings, water/irrigation context, pest indicators, and weather stress
to produce a structured differential shortlist without ever conflating an unconfirmed
AI prediction with an expert-confirmed diagnosis.
"""

from typing import Any, Dict, List, Optional


class DifferentialDiagnosisEngine:
    """Builds a ranked differential shortlist and selects at most one targeted question."""

    NUTRIENT_SYMPTOM_TOKENS = (
        "yellow", "yellowing", "chlorosis", "pale", "stunted", "पिवळी", "पिवळे",
        "पिवळसर", "पीला", "पीली", "पीलापन", "खत", "खाद", "deficiency", "कमतरता", "कमी",
    )
    WATER_STRESS_TOKENS = (
        "wilt", "wilting", "dry", "curling", "droop", "waterlog", "flood", "soggy",
        "कोमेज", "वाळ", "सुक", "पाणी साच", "मुरझा", "सूख", "पानी भर", "सिंचन",
    )
    PEST_TOKENS = (
        "hole", "chew", "caterpillar", "mite", "thrips", "whitefly", "aphid", "borer",
        "web", "insect", "bug", "अळी", "कीड", "फुलकिडे", "पांढरी माशी", "कोळी",
        "इल्ली", "सुंडी", "कीट", "छेद", "मकड़ी", "सफेद मक्खी",
    )

    @classmethod
    def build_differential_shortlist(
        cls,
        crop: Optional[str],
        diag_result: Optional[Dict[str, Any]] = None,
        message_text: str = "",
        growth_stage: Optional[str] = None,
        weather_result: Optional[Dict[str, Any]] = None,
        soil_result: Optional[Dict[str, Any]] = None,
        irrigation_result: Optional[Dict[str, Any]] = None,
        surveillance_result: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Generates up to 4 differential cause candidates across biotic diseases,
        pests, nutrient deficiencies, water stress, and environmental stress.
        """
        candidates: List[Dict[str, Any]] = []
        msg_l = (message_text or "").lower()
        crop_label = (crop or "crop").capitalize()

        # 1. Biotic / Pest vision model top-k candidates (never labeled confirmed)
        if isinstance(diag_result, dict) and not diag_result.get("error"):
            top_cands = diag_result.get("top_candidates") or []
            if not top_cands and isinstance(diag_result.get("top_predictions"), dict):
                sorted_scores = sorted(
                    diag_result["top_predictions"].items(),
                    key=lambda kv: float(kv[1]),
                    reverse=True,
                )[:3]
                top_cands = [
                    {"disease": k, "probability_pct": round(float(v) * 100.0, 1)}
                    for k, v in sorted_scores
                ]

            is_uncertain = bool(diag_result.get("is_uncertain") or diag_result.get("confidence", 0.0) < 0.75)
            for idx, cand in enumerate(top_cands[:2]):
                d_name = str(cand.get("disease") or "").strip()
                if not d_name:
                    continue
                prob = float(cand.get("probability_pct") or 0.0)
                if d_name.lower().endswith("healthy") and prob < 40.0 and idx > 0:
                    continue
                is_pest_cls = any(p in d_name.lower() for p in ("mite", "caterpillar", "diabrotica", "beetle"))
                candidates.append({
                    "cause_name": d_name,
                    "category": "pest" if is_pest_cls else "biotic_disease",
                    "likelihood": "possible" if (idx == 0 and not is_uncertain) else "differential_possibility",
                    "confidence_pct": prob,
                    "verification_status": "model_prediction_unconfirmed",
                    "evidence_basis": f"Visual leaf screening ({prob:.1f}% model score; not lab/expert confirmed)",
                    "distinguishing_check": (
                        "Check leaf underside and stems in daylight for spots, fungal powder, or tiny insects."
                    ),
                })

        # 2. Nutrient deficiency differential (soil test or yellowing symptoms)
        low_nutrients: List[str] = []
        if isinstance(soil_result, dict) and not soil_result.get("error"):
            for ev in soil_result.get("parameter_evaluations") or []:
                if ev.get("is_measured") and str(ev.get("status") or "").upper() in ("LOW", "DEFICIENT"):
                    low_nutrients.append(str(ev.get("parameter") or "Nutrient"))

        if low_nutrients or any(tok in msg_l for tok in cls.NUTRIENT_SYMPTOM_TOKENS):
            nut_detail = ", ".join(low_nutrients[:3]) if low_nutrients else "Nitrogen / Iron / Zinc"
            candidates.append({
                "cause_name": f"Nutrient deficiency ({nut_detail})",
                "category": "nutrient_deficiency",
                "likelihood": "possible" if low_nutrients else "differential_possibility",
                "confidence_pct": None,
                "verification_status": "supporting_context" if low_nutrients else "symptom_clue_unconfirmed",
                "evidence_basis": (
                    f"Measured low soil status ({nut_detail})"
                    if low_nutrients
                    else f"Yellowing/pale leaf pattern on {crop_label} can mimic disease when N, Fe, or Zn is low."
                ),
                "distinguishing_check": (
                    "Check if yellowing is uniform across whole leaves/older leaves (nutrient) vs. distinct spots/lesions (disease)."
                ),
            })

        # 3. Water stress or excess water differential
        has_water_cue = any(tok in msg_l for tok in cls.WATER_STRESS_TOKENS)
        high_rh = isinstance(weather_result, dict) and float(weather_result.get("relative_humidity_pct") or 0.0) >= 82.0
        high_temp = isinstance(weather_result, dict) and float(weather_result.get("temperature_c") or 0.0) >= 36.0
        if has_water_cue or high_temp or (isinstance(irrigation_result, dict) and irrigation_result.get("risk_flag")):
            candidates.append({
                "cause_name": "Water stress or root-zone moisture imbalance",
                "category": "water_stress",
                "likelihood": "differential_possibility",
                "confidence_pct": None,
                "verification_status": "supporting_context",
                "evidence_basis": (
                    f"High temperature ({weather_result.get('temperature_c')}°C) / moisture cues"
                    if high_temp
                    else "Wilting, leaf curl, or soggy root zone can look like foliar disease."
                ),
                "distinguishing_check": (
                    "Feel soil 5–8 cm deep near roots to check if it is overly dry or waterlogged."
                ),
            })

        # 4. Pest damage differential (if not already covered by vision pest class)
        if any(tok in msg_l for tok in cls.PEST_TOKENS) and not any(c["category"] == "pest" for c in candidates):
            candidates.append({
                "cause_name": "Insect / mite feeding or sap-sucking pest damage",
                "category": "pest",
                "likelihood": "differential_possibility",
                "confidence_pct": None,
                "verification_status": "symptom_clue_unconfirmed",
                "evidence_basis": "Chewing holes, curling, webbing, or stippling described in farmer query.",
                "distinguishing_check": (
                    "Inspect the underside of curled or spotted leaves with a hand lens or phone zoom for tiny mites, thrips, or larvae."
                ),
            })

        # 5. Environmental / weather stress differential
        if (high_rh or high_temp) and len(candidates) < 4:
            candidates.append({
                "cause_name": "Weather-driven stress or high-humidity fungal risk",
                "category": "environmental",
                "likelihood": "supporting_evidence",
                "confidence_pct": None,
                "verification_status": "supporting_context",
                "evidence_basis": (
                    f"Local weather: {weather_result.get('temperature_c')}°C, {weather_result.get('relative_humidity_pct')}% RH "
                    "(weather supports risk assessment only, not disease confirmation)."
                ),
                "distinguishing_check": (
                    "Check whether symptoms worsened right after rain, heavy dew, or a heatwave."
                ),
            })

        # Add district surveillance note to top candidate if active alerts exist
        if isinstance(surveillance_result, dict) and surveillance_result.get("active_alerts") and candidates:
            candidates[0]["district_context"] = (
                f"Active expert-confirmed alert in {surveillance_result.get('district', 'your district')}."
            )

        return candidates[:4]

    @classmethod
    def select_targeted_question(
        cls,
        lang: str,
        resolved_crop: Optional[str],
        growth_stage: Optional[str],
        irrigation_method: Optional[str],
        message_text: str,
        sprayed_chemicals: Optional[List[str]] = None,
        applied_fertilizers: Optional[List[str]] = None,
        diag_result: Optional[Dict[str, Any]] = None,
        history_text: str = "",
    ) -> Optional[str]:
        """
        Phase 3: Returns at most ONE high-value differentiating question that is NOT
        already answered in the current message, farm profile, or conversation history.
        """
        l = lang if lang in ("en", "mr", "hi") else "en"
        combined = f"{message_text or ''} {history_text or ''}".lower()

        # 1. Crop unknown
        if not resolved_crop:
            return {
                "en": "Which crop are you growing (Sugarcane, Tomato, Onion, or Soybean)?",
                "mr": "तुम्ही कोणते पीक घेत आहात (ऊस, टोमॅटो, कांदा की सोयाबीन)?",
                "hi": "आप कौन सी फसल उगा रहे हैं (गन्ना, टमाटर, प्याज या सोयाबीन)?",
            }[l]

        # Only ask diagnostic follow-ups when there is an image or a disease/symptom query
        is_uncertain_img = bool(
            isinstance(diag_result, dict)
            and not diag_result.get("is_healthy")
            and (diag_result.get("is_uncertain") or diag_result.get("is_provisional") or diag_result.get("confidence", 1.0) < 0.75)
        )
        has_symptom_context = is_uncertain_img or any(
            k in combined
            for k in (
                "spot", "blight", "rot", "rust", "yellow", "curl", "wilt", "disease", "pest",
                "डाग", "करपा", "तांबेरा", "पिवळ", "रोग", "कीड", "धब्बा", "झुलसा", "पीला", "रोग",
            )
        )
        if not has_symptom_context:
            return None

        # 2. Crop age / growth stage missing
        stage_known = bool(growth_stage) or any(
            k in combined for k in ("day", "days", "week", "month", "divas", "mahine", "दिवस", "महिने", "दिन", "महीने", "flowering", "seedling")
        )
        if not stage_known:
            return {
                "en": "How old is your crop (days or months after sowing/planting)?",
                "mr": "तुमचे पीक लागवड करून किती दिवस किंवा महिने झाले आहेत?",
                "hi": "आपकी फसल बोए हुए कितने दिन या महीने हो गए हैं?",
            }[l]

        # 3. Symptom onset / spread unknown
        spread_known = any(
            k in combined for k in ("spread", "yesterday", "today", "days ago", "started", "पसरत", "सुरू", "फैल", "शुरू", "plant", "acre", "झाड", "पौधे")
        )
        if not spread_known:
            return {
                "en": "When did you first notice these symptoms, and is the problem spreading to nearby plants?",
                "mr": "ही लक्षणे कधीपासून दिसत आहेत आणि आजूबाजूच्या झाडांवरही पसरत आहेत का?",
                "hi": "ये लक्षण कब से दिख रहे हैं और क्या यह पास के पौधों में भी फैल रहा है?",
            }[l]

        # 4. Recent spray / fertilizer unknown
        treatment_known = bool(sprayed_chemicals) or bool(applied_fertilizers) or any(
            k in combined for k in ("spray", "sprayed", "urea", "fertilizer", "फवार", "खत", "छिड़काव", "खाद", "dawa", "aushadh")
        )
        if not treatment_known:
            return {
                "en": "Have you recently applied any fertilizer or pesticide spray on this crop?",
                "mr": "तुम्ही अलीकडे या पिकावर कोणतेही खत किंवा कीटकनाशक/बुरशीनाशक फवारले आहे का?",
                "hi": "क्या आपने हाल ही में इस फसल पर कोई खाद या दवा का छिड़काव किया है?",
            }[l]

        # 5. Irrigation method unknown
        irrig_known = bool(irrigation_method) or any(
            k in combined for k in ("drip", "flood", "rain", "sprinkler", "ठिबक", "पाटपाणी", "पाऊस", "ड्रिप", "सिंचाई")
        )
        if not irrig_known:
            return {
                "en": "Which irrigation method do you use (drip, flood, or rainfed)?",
                "mr": "तुम्ही पिकाला पाणी कोणत्या पद्धतीने देता (ठिबक, पाटपाणी की पावसावर आधारित)?",
                "hi": "आप फसल की सिंचाई किस तरीके से करते हैं (ड्रिप, खुला पानी या बारिश आधारित)?",
            }[l]

        return None
