"""
PikVaidya AI — Precision Irrigation Intelligence Service
======================================================
Provides evidence-based irrigation necessity, timing, rainfall adjustments,
and guarded water-requirement estimates (never inventing precise volumes when
soil/farm inputs are missing).
"""

from typing import Any, Dict, List, Optional

CROP_STAGE_KC: Dict[str, Dict[str, float]] = {
    "sugarcane": {"germination": 0.45, "vegetative": 0.85, "grand_growth": 1.25, "flowering": 1.10, "maturity": 0.75},
    "tomato": {"germination": 0.50, "vegetative": 0.80, "flowering": 1.15, "fruiting": 1.10, "maturity": 0.80},
    "onion": {"germination": 0.50, "vegetative": 0.75, "bulb_development": 1.05, "flowering": 1.00, "maturity": 0.75},
    "soybean": {"germination": 0.45, "vegetative": 0.75, "flowering": 1.15, "fruiting": 1.05, "maturity": 0.55},
}

SOIL_HOLDING_FACTOR: Dict[str, float] = {
    "black_cotton": 1.15,
    "clay_loam": 1.10,
    "loamy": 1.00,
    "red_soil": 0.90,
    "sandy_loam": 0.80,
}


class IrrigationIntelligenceService:
    """Computes explainable, data-guarded irrigation advisories."""

    def recommend_irrigation(
        self,
        *,
        crop: str,
        growth_stage: Optional[str] = None,
        soil_type: Optional[str] = None,
        irrigation_method: Optional[str] = None,
        soil_moisture_pct: Optional[float] = None,
        rainfall_last_7d_mm: Optional[float] = None,
        forecast_rain_48h_mm: Optional[float] = None,
        temp_max_c: Optional[float] = None,
        language: str = "en",
    ) -> Dict[str, Any]:
        crop_key = (crop or "sugarcane").strip().lower()
        stage_key = (growth_stage or "").strip().lower().replace(" ", "_")
        soil_key = (soil_type or "").strip().lower().replace(" ", "_")
        method_key = (irrigation_method or "unknown").strip().lower()

        missing_info: List[str] = []
        if not stage_key:
            missing_info.append("crop growth_stage")
        if not soil_key or soil_key == "unknown":
            missing_info.append("soil_type")
        if soil_moisture_pct is None:
            missing_info.append("soil_moisture_pct")
        if rainfall_last_7d_mm is None and forecast_rain_48h_mm is None:
            missing_info.append("recent/forecast rainfall")

        data_used: List[str] = [f"crop={crop_key}"]
        if stage_key:
            data_used.append(f"growth_stage={stage_key}")
        if soil_key and soil_key != "unknown":
            data_used.append(f"soil_type={soil_key}")
        if method_key != "unknown":
            data_used.append(f"irrigation_method={method_key}")
        if soil_moisture_pct is not None:
            data_used.append(f"soil_moisture={soil_moisture_pct}%")
        if rainfall_last_7d_mm is not None:
            data_used.append(f"rain_7d={rainfall_last_7d_mm}mm")
        if forecast_rain_48h_mm is not None:
            data_used.append(f"forecast_48h={forecast_rain_48h_mm}mm")
        if temp_max_c is not None:
            data_used.append(f"temp_max={temp_max_c}C")

        # Guardrail: do not invent precise water volume without soil + stage context
        has_sufficient_for_volume = (
            crop_key in CROP_STAGE_KC
            and bool(stage_key)
            and (soil_moisture_pct is not None or (bool(soil_key) and soil_key != "unknown"))
        )

        kc = CROP_STAGE_KC.get(crop_key, {}).get(stage_key, 0.85)
        rain_recent = rainfall_last_7d_mm or 0.0
        rain_fc = forecast_rain_48h_mm or 0.0
        heat_boost = 1.15 if (temp_max_c is not None and temp_max_c >= 36.0) else 1.0

        # Necessity & timing decision
        if rain_fc >= 15.0 or rain_recent >= 45.0:
            necessity = "DEFER_RAIN_EXPECTED"
            timing = {
                "en": "Defer irrigation for 48-72 hours due to recent/expected rainfall; ensure field drainage.",
                "mr": "अलीकडील किंवा आगामी पावसामुळे ४८-७२ तास पाणी देणे पुढे ढकला; निचऱ्याची व्यवस्था तपासा.",
                "hi": "हालिया या संभावित बारिश के कारण 48-72 घंटे सिंचाई टालें; जल निकासी की जांच करें।",
            }.get(language, "Defer irrigation due to rainfall.")
        elif soil_moisture_pct is not None and soil_moisture_pct >= 34.0:
            necessity = "NOT_NEEDED"
            timing = {
                "en": "Soil moisture is currently adequate. Re-check root-zone moisture after 3-4 days.",
                "mr": "सध्या जमिनीत पुरेसा ओलावा आहे. ३-४ दिवसांनी पुन्हा ओलावा तपासा.",
                "hi": "मिट्टी में अभी पर्याप्त नमी है। 3-4 दिन बाद फिर से नमी जांचें।",
            }.get(language, "Soil moisture is adequate.")
        elif (soil_moisture_pct is not None and soil_moisture_pct <= 18.0) or (
            rain_recent < 5.0 and temp_max_c is not None and temp_max_c >= 35.0
        ):
            necessity = "IMMEDIATE"
            timing = {
                "en": "Irrigate within 24 hours (early morning or late evening to minimize evaporation).",
                "mr": "२४ तासांच्या आत सकाळी लवकर किंवा संध्याकाळी सिंचन करा (बाष्पीभवन कमी होईल).",
                "hi": "24 घंटे के भीतर सुबह जल्दी या शाम को सिंचाई करें (वाष्पीकरण कम होगा)।",
            }.get(language, "Irrigate within 24 hours.")
        elif missing_info and soil_moisture_pct is None and rainfall_last_7d_mm is None:
            necessity = "INSUFFICIENT_DATA"
            timing = {
                "en": "Share soil type, growth stage, and recent rainfall/soil moisture to schedule irrigation accurately.",
                "mr": "अचूक सिंचन वेळेसाठी मातीचा प्रकार, पिकाची अवस्था आणि ओलावा/पावसाची माहिती द्या.",
                "hi": "सटीक सिंचाई समय के लिए मिट्टी का प्रकार, फसल अवस्था और नमी/बारिश की जानकारी दें।",
            }.get(language, "More farm data needed.")
        else:
            necessity = "SOON_48H"
            timing = {
                "en": "Plan light-to-moderate irrigation within 48 hours if top 10 cm soil feels dry.",
                "mr": "वरची १० सेमी माती कोरडी वाटल्यास ४८ तासांत हलके ते मध्यम पाणी द्या.",
                "hi": "ऊपरी 10 सेमी मिट्टी सूखी लगने पर 48 घंटे के भीतर हल्की से मध्यम सिंचाई करें।",
            }.get(language, "Plan irrigation within 48 hours.")

        est_mm = None
        if has_sufficient_for_volume and necessity in ("IMMEDIATE", "SOON_48H"):
            base_eto_weekly = 28.0 * heat_boost
            gross_mm = base_eto_weekly * kc
            net_mm = max(8.0, round(gross_mm - 0.6 * rain_recent - 0.5 * rain_fc, 1))
            if method_key == "drip":
                net_mm = round(net_mm * 0.8, 1)
            est_mm = net_mm

        uncertainty_level = "HIGH" if len(missing_info) >= 2 else ("MODERATE" if missing_info else "LOW_TO_MODERATE")
        uncertainty_note = (
            "Soil moisture or regional rainfall data is partially missing; verify top-soil feel before irrigating."
            if missing_info
            else "Estimate uses FAO-56 stage crop coefficient (Kc) and local weather; adjust for field drainage."
        )

        return {
            "crop": crop_key,
            "irrigation_necessity": necessity,
            "suggested_timing": timing,
            "estimated_water_requirement_mm": est_mm,
            "rainfall_adjustment_note": f"Adjusted for {rain_recent:.1f}mm past 7d rain and {rain_fc:.1f}mm 48h forecast.",
            "explainability": {
                "what_predicted": f"Irrigation necessity: {necessity}" + (f" (~{est_mm} mm)" if est_mm else ""),
                "why_predicted": timing,
                "data_used": data_used,
                "influencing_factors": [
                    f"Crop stage Kc={kc}",
                    f"Soil holding factor={SOIL_HOLDING_FACTOR.get(soil_key, 1.0)}",
                    f"Irrigation method={method_key}",
                ],
                "uncertainty": {"level": uncertainty_level, "note": uncertainty_note},
                "missing_information": missing_info,
                "next_steps": [timing],
            },
        }


irrigation_service = IrrigationIntelligenceService()
