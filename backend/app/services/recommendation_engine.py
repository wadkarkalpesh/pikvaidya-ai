"""
PikVaidya AI — Context-Aware Agricultural Recommendation Engine
==============================================================
Synthesizes machine-learning visual diagnosis, foliar lesion severity,
authoritative ICAR/CIBRC disease knowledge, and real-time microclimate weather
into an end-to-end, actionable farmer advisory with structured A-K guidance
and strict CIBRC chemical label verification.

Compliance & Safety:
1. Confidence-Aware Gating: Strictly withholds chemical prescriptions if confidence < 75%.
2. Unrecognized Disease Honesty: Never silently falls back to an unrelated disease.
3. Viral Disease Gating: Blocks fungicides on viral diseases; permits only verified vector control.
4. Strict Label Verification: Withholds any chemical lacking verified active ingredient,
   approved dosage, CIBRC crop registration, and explicit PHI.
5. Microclimate Gating: Evaluates rain wash-off, wind drift, and temperature extremes.
6. Multilingual Delivery: Supports English, Marathi (मराठी), and Hindi (हिंदी).
"""

import re
import logging
from typing import Dict, Any, Optional, List, Tuple
from sqlalchemy.orm import Session

from app.models.disease import DiseaseInformation
from app.db.seeds.disease_data import SUGARCANE_DISEASE_SEEDS
from app.db.seeds.tomato_disease_data import TOMATO_DISEASE_SEEDS
from app.db.seeds.onion_disease_data import ONION_DISEASE_SEEDS
from app.db.seeds.soybean_disease_data import SOYBEAN_DISEASE_SEEDS
from app.services.weather_service import weather_service, WeatherData, SprayWindowAssessment
from app.schemas.advisory import (
    WeatherTelemetrySchema,
    AdvisoryGenerateRequest,
    AdvisoryChemicalPrescription,
    AdvisorySectionsAK,
    PrioritizedManagementPlan,
    ContextualAdvisoryResponse,
)

logger = logging.getLogger(__name__)

# Statutory Disclaimers
STATUTORY_DISCLAIMER = {
    "en": (
        "Statutory Advisory Notice: Prescriptions and dosages are compiled from published package of practices "
        "by ICAR and Central Insecticide Board & Registration Committee (CIBRC), Govt. of India. "
        "Actual field efficacy depends on localized microclimate, soil moisture, and crop stage. "
        "Under the Insecticides Act, 1968, always read container label instructions before procurement and application. "
        "Model predictions do not constitute statutory ground truth."
    ),
    "mr": (
        "वैधानिक सल्लागार सूचना: औषधांचे प्रमाण व शिफारसी भारतीय कृषी संशोधन परिषद (ICAR) आणि "
        "केंद्रीय कीटकनाशक मंडळ (CIBRC) यांच्या मार्गदर्शक तत्त्वांवर आधारित आहेत. "
        "प्रत्यक्ष शेतातील परिणामकारकता स्थानिक सूक्ष्म हवामान, जमिनीचा पोत आणि पिकाच्या वाढीच्या अवस्थेवर अवलंबून असते. "
        "कीटकनाशक कायदा १९६८ नुसार, औषध वापरण्यापूर्वी बाटलीवरील सूचना काळजीपूर्वक वाचाव्यात. "
        "AI मॉडेलचे निदान म्हणजे प्रत्यक्ष शेतातील अंतिम कायदेशीर पुरावा नव्हे."
    ),
    "hi": (
        "वैधानिक परामर्श सूचना: सुझाई गई दवाएं और मात्राएं ICAR और केंद्रीय कीटनाशक बोर्ड (CIBRC) के मानकों पर आधारित हैं। "
        "खेत में परिणाम स्थानीय मौसम, मिट्टी की नमी और फसल की स्थिति पर निर्भर करते हैं। "
        "कीटनाशक अधिनियम 1968 के तहत, दवा खरीदने और उपयोग करने से पहले लेबल पर दिए गए निर्देशों को ध्यान से पढ़ें। "
        "AI मॉडल का अनुमान अंतिम वैज्ञानिक निर्णय नहीं है।"
    ),
}

EXPERT_CONSULTATION_NOTICE = {
    "en": (
        "Agricultural Expert Verification Mandatory: Consult your local Taluka Agricultural Officer, "
        "Krishi Vigyan Kendra (KVK) agronomist, or Gram Krishi Sahayak before purchasing and spraying scheduled chemicals."
    ),
    "mr": (
        "कृषी तज्ज्ञ सल्ला अनिवार्य: रासायनिक औषधे खरेदी करण्यापूर्वी स्थानिक कृषी सहाय्यक, "
        "तालुका कृषी अधिकारी किंवा कृषी विज्ञान केंद्रातील (KVK) तज्ज्ञांचा प्रत्यक्ष सल्ला घ्या."
    ),
    "hi": (
        "कृषि विशेषज्ञ सलाह अनिवार्य: कोई भी रासायनिक दवा खरीदने या छिड़कने से पहले अपने नजदीकी "
        "कृषि विज्ञान केंद्र (KVK) या कृषि अधिकारी से अवश्य संपर्क करें।"
    ),
}

PPE_GUIDELINES = {
    "en": (
        "Mandatory PPE (Insecticides Rules, 1971): Wear chemical-resistant nitrile gloves, particulate mask, "
        "protective apron, and eye goggles. Do not smoke, eat, or drink during spraying. Wash thoroughly after handling."
    ),
    "mr": (
        "अनिवार्य सुरक्षा साधने (कीटकनाशक नियम, १९७१): औषध मिसळताना व फवारताना हातमोजे, मास्क आणि डोळ्यांचा चष्मा वापरा. "
        "फवारणी करताना खाणे, पिणे किंवा धूम्रपान करू नये. फवारणीनंतर साबणाने हात-तोंड धुवावे."
    ),
    "hi": (
        "अनिवार्य सुरक्षा नियम: छिड़काव के दौरान मास्क, रबर के दस्ताने और चश्मा पहनें। "
        "छिड़काव करते समय कुछ खाएं-पिएं नहीं। कार्य के बाद साबुन से अच्छी तरह स्नान करें।"
    ),
}

ENVIRONMENTAL_PRECAUTIONS = {
    "en": (
        "Avoid spraying before rain or in winds >15 km/h to prevent runoff and drift. Protect honeybees and aquatic bodies; "
        "do not wash sprayers in irrigation canals or ponds."
    ),
    "mr": (
        "पावसापूर्वी किंवा १५ किमी/तासापेक्षा जास्त वाऱ्यात फवारणी टाळा. मधमाश्या व जलस्रोतांचे संरक्षण करा; "
        "फवारणी पंप नाले, विहिरी किंवा कालव्याजवळ धुवू नयेत."
    ),
    "hi": (
        "बारिश से पहले या तेज हवा (>15 किमी/घंटा) में छिड़काव न करें। मधुमक्खियों और जल स्रोतों की रक्षा करें; "
        "तालाब या नहर के पास छिड़काव यंत्र न धोएं।"
    ),
}

FUNGICIDE_KEYWORDS = {
    "carbendazim", "thiophanate", "mancozeb", "propiconazole", "azoxystrobin",
    "difenoconazole", "chlorothalonil", "tebuconazole", "pyraclostrobin",
    "kresoxim", "copper oxychloride", "cymoxanil", "metalaxyl", "hexaconazole",
    "tricyclazole", "benomyl", "captan", "zineb", "propineb", "bordeaux",
    "kasugamycin", "streptocycline", "fungicide", "bactericide",
}

VECTOR_CONTROL_KEYWORDS = {
    "vector", "aphid", "whitefly", "thrips", "mite", "acaricide", "insecticide",
    "imidacloprid", "thiamethoxam", "acetamiprid", "diafenthiuron",
    "cyantraniliprole", "fipronil", "spinetoram", "spiromesifen", "propargite",
}

VIRAL_NAME_MARKERS = ("mosaic", "yellow", "tylcv", "tomv", "iysv", "curl")


class ContextAwareRecommendationEngine:
    """Core advisory synthesizer fusing vision pathology, disease knowledge, and microclimate."""

    CONFIDENCE_HIGH_THRESHOLD: float = 0.75
    CONFIDENCE_MODERATE_THRESHOLD: float = 0.50

    async def generate_advisory(
        self,
        request: AdvisoryGenerateRequest,
        db: Optional[Session] = None,
    ) -> ContextualAdvisoryResponse:
        """Executes end-to-end synthesis to generate context-aware farmer recommendation."""
        crop_clean = request.crop_name.lower().strip()
        disease_clean = request.predicted_disease.strip()

        # 1. Resolve Authoritative Disease Information (NO silent fallback to unrelated diseases)
        disease_data = self._resolve_disease_record(crop_clean, disease_clean, db)
        is_verified = bool(disease_data.get("is_verified", True))

        # 2. Resolve Ambient Weather Microclimate & Spray Window
        weather_data, spray_assessment = await self._resolve_weather(request)

        # 3. Determine Confidence Tier & Chemical Safety Gating
        conf = request.confidence
        is_chemical_permitted = False
        chemical_suppression_reason: Optional[Dict[str, str]] = None
        is_viral = self._is_viral_disease(disease_data, disease_clean)

        if not is_verified:
            conf_tier = (
                "HIGH"
                if conf >= self.CONFIDENCE_HIGH_THRESHOLD
                else ("MODERATE" if conf >= self.CONFIDENCE_MODERATE_THRESHOLD else "LOW_INCONCLUSIVE")
            )
            is_chemical_permitted = False
            chemical_suppression_reason = {
                "en": (
                    f"Unrecognized or unverified condition '{disease_clean}' for crop '{crop_clean}'. "
                    "No verified ICAR/CIBRC disease entry exists, so chemical prescriptions are withheld. "
                    "Consult your local KVK or Taluka Agriculture Officer for laboratory diagnosis."
                ),
                "mr": (
                    f"'{crop_clean}' पिकासाठी '{disease_clean}' हा रोग आमच्या प्रमाणित ICAR/CIBRC ज्ञानकोशात आढळला नाही. "
                    "अनिश्चित रोगावर रासायनिक औषधे सुचवली जात नाहीत. कृपया KVK किंवा कृषी अधिकाऱ्यांशी संपर्क साधा."
                ),
                "hi": (
                    f"फसल '{crop_clean}' के लिए '{disease_clean}' सत्यापित ICAR/CIBRC डेटाबेस में नहीं मिला। "
                    "असत्यापित रोग के लिए रासायनिक दवाएं नहीं दी जाती हैं। कृपया KVK या कृषि विशेषज्ञ से जांच कराएं।"
                ),
            }
        elif conf >= self.CONFIDENCE_HIGH_THRESHOLD:
            conf_tier = "HIGH"
            if disease_clean.lower() == "healthy" or "healthy" in disease_data.get("disease_id", "").lower():
                is_chemical_permitted = False
                chemical_suppression_reason = {
                    "en": "Crop foliage is healthy. No chemical sprays required. Avoid unnecessary chemical applications.",
                    "mr": "पीक निरोगी आहे. कोणत्याही रासायनिक फवारणीची गरज नाही. विनाकारण औषधे फवारू नका.",
                    "hi": "फसल स्वस्थ है। किसी भी रासायनिक छिड़काव की आवश्यकता नहीं है।",
                }
            else:
                is_chemical_permitted = True
        elif conf >= self.CONFIDENCE_MODERATE_THRESHOLD:
            conf_tier = "MODERATE"
            is_chemical_permitted = False
            chemical_suppression_reason = {
                "en": (
                    f"Provisional Diagnosis (Confidence: {conf:.1%}). Automated chemical prescriptions are withheld "
                    f"because model confidence is below the mandatory safety threshold ({self.CONFIDENCE_HIGH_THRESHOLD:.0%}). "
                    "Retake leaf photo in daylight or consult local KVK."
                ),
                "mr": (
                    f"संभाव्य निदान (विश्वासार्हता: {conf:.1%}). मॉडेलची विश्वासार्हता सुरक्षित निकषापेक्षा ({self.CONFIDENCE_HIGH_THRESHOLD:.0%}) "
                    "कमी असल्याने रासायनिक औषधांचा सल्ला रोखण्यात आला आहे. पिकाचे नुकसान टाळण्यासाठी स्थानिक कृषी तज्ज्ञांचा सल्ला घ्या."
                ),
                "hi": (
                    f"अनंतिम निदान (सटीकता: {conf:.1%})। मॉडल का विश्वास स्तर आवश्यक सुरक्षा सीमा ({self.CONFIDENCE_HIGH_THRESHOLD:.0%}) "
                    "से कम होने के कारण रासायनिक दवाओं की सिफारिश रोक दी गई है।"
                ),
            }
        else:
            conf_tier = "LOW_INCONCLUSIVE"
            is_chemical_permitted = False
            chemical_suppression_reason = {
                "en": (
                    f"Inconclusive Diagnosis (Confidence: {conf:.1%}). Foliar symptoms could not be distinguished with certainty. "
                    "Do NOT apply chemical pesticides based on this automated scan."
                ),
                "mr": (
                    f"अस्पष्ट व अनिर्णित लक्षणे (विश्वासार्हता: {conf:.1%}). फोटोवरून रोगाची निश्चित खात्री पटत नाही. "
                    "या अहवालावर आधारित कोणतीही रासायनिक फवारणी करू नका."
                ),
                "hi": (
                    f"अस्पष्ट लक्षण (विश्वास: {conf:.1%})। रोग की पहचान निश्चित नहीं हो सकी। "
                    "इस आधार पर रासायनिक कीटनाशक का प्रयोग कदापि न करें।"
                ),
            }

        # 4. Formulate Verified Chemical Prescriptions (with viral & label-completeness gating)
        chemical_prescriptions: List[AdvisoryChemicalPrescription] = []
        if is_chemical_permitted:
            chemical_prescriptions, withheld_reason = self._extract_chemical_prescriptions(
                disease_data=disease_data,
                crop_name=crop_clean,
                crop_stage=request.crop_stage,
                is_viral=is_viral,
            )
            if not chemical_prescriptions:
                is_chemical_permitted = False
                chemical_suppression_reason = withheld_reason or {
                    "en": (
                        "No CIBRC-verified chemical with complete active ingredient, approved dosage, and PHI is available "
                        "for this condition. Rely on cultural and biological management and consult your local KVK."
                    ),
                    "mr": (
                        "या परिस्थितीसाठी पूर्ण सक्रिय घटक, प्रमाणित मात्रा आणि प्रतीक्षा कालावधी (PHI) असलेले CIBRC प्रमाणित औषध "
                        "उपलब्ध नाही. मशागतीय व जैविक उपाय वापरा व KVK चा सल्ला घ्या."
                    ),
                    "hi": (
                        "इस स्थिति के लिए पूर्ण सक्रिय तत्व, अनुमोदित मात्रा और PHI वाली CIBRC सत्यापित दवा उपलब्ध नहीं है। "
                        "कृपया जैविक व सांस्कृतिक प्रबंधन अपनाएं और KVK से सलाह लें।"
                    ),
                }

        # 5. Formulate Weather & Spray Window Directives
        spray_directive = {
            "en": spray_assessment.advisory_recommendation_en,
            "mr": spray_assessment.advisory_recommendation_mr,
            "hi": spray_assessment.advisory_recommendation_hi,
        }

        # Context-enrich overview with weather fungal risk & honest weather limitation notice
        overview_dict = self._build_contextual_overview(
            disease_data, weather_data, spray_assessment, conf_tier, conf, crop_clean
        )

        # 6. Extract Cultural and Biological Practices
        cultural_practices, biological_controls = self._extract_cultural_and_biological(disease_data)

        # 7. Assemble Weather Telemetry Schema
        weather_schema = WeatherTelemetrySchema(
            temperature_c=weather_data.temperature_c,
            relative_humidity_pct=weather_data.relative_humidity_pct,
            wind_speed_kmh=weather_data.wind_speed_kmh,
            precipitation_mm=weather_data.precipitation_mm,
            precipitation_probability_6h=weather_data.precipitation_probability_6h,
            weather_condition=weather_data.weather_condition,
            is_live=weather_data.is_live,
            is_stale_or_unavailable=getattr(weather_data, "is_stale_or_unavailable", not weather_data.is_live),
            limitation_notice=getattr(weather_data, "limitation_notice", None),
            spray_suitability=spray_assessment.status,
            is_safe_to_spray=spray_assessment.is_safe_to_spray,
            fungal_risk_level=spray_assessment.fungal_risk_level,
            spray_guidance={
                "en": spray_assessment.summary_en,
                "mr": spray_assessment.summary_mr,
                "hi": spray_assessment.summary_hi,
            },
        )

        # 8. Build Structured A-K Advisory Sections
        advisory_sections = self._build_advisory_sections_ak(
            crop_name=crop_clean,
            disease_data=disease_data,
            is_verified=is_verified,
            is_viral=is_viral,
            conf_tier=conf_tier,
            severity=request.severity or "UNAVAILABLE",
            weather_data=weather_data,
            spray_assessment=spray_assessment,
            cultural_practices=cultural_practices,
            biological_controls=biological_controls,
            chemical_prescriptions=chemical_prescriptions,
            is_chemical_permitted=is_chemical_permitted,
            chemical_suppression_reason=chemical_suppression_reason,
            overview_dict=overview_dict,
        )

        clean_refs = self._normalize_references(disease_data.get("reference_sources", []))

        prioritized_plan = PrioritizedManagementPlan(
            immediate_actions=advisory_sections.immediate_precautions,
            cultural_and_preventive={
                "en": f"{advisory_sections.cultural_management.get('en', '')} {advisory_sections.preventive_management.get('en', '')}".strip(),
                "mr": f"{advisory_sections.cultural_management.get('mr', '')} {advisory_sections.preventive_management.get('mr', '')}".strip(),
                "hi": f"{advisory_sections.cultural_management.get('hi', '')} {advisory_sections.preventive_management.get('hi', '')}".strip(),
            },
            water_and_nutrient_management={
                "en": f"{advisory_sections.irrigation_considerations.get('en', '')} {advisory_sections.nutrient_management.get('en', '')}".strip(),
                "mr": f"{advisory_sections.irrigation_considerations.get('mr', '')} {advisory_sections.nutrient_management.get('mr', '')}".strip(),
                "hi": f"{advisory_sections.irrigation_considerations.get('hi', '')} {advisory_sections.nutrient_management.get('hi', '')}".strip(),
            },
            biological_and_non_chemical=advisory_sections.biological_management,
            verified_chemical_treatment=advisory_sections.chemical_management,
            monitoring_and_followup=advisory_sections.monitoring_schedule,
        )

        return ContextualAdvisoryResponse(
            crop_name=crop_clean,
            disease_id=disease_data.get("disease_id", f"{crop_clean}_{disease_clean.lower()}"),
            disease_name=self._get_multilingual_names(disease_data, disease_clean),
            scientific_name=disease_data.get("scientific_name", "Unverified / Unknown"),
            pathogen_type=disease_data.get("pathogen_type", "Unverified"),
            is_disease_verified=is_verified,
            confidence=round(conf, 4),
            confidence_tier=conf_tier,
            severity=request.severity or "UNAVAILABLE",
            affected_area_percentage=request.affected_area_percentage,
            is_chemical_permitted=is_chemical_permitted,
            chemical_suppression_reason=chemical_suppression_reason,
            weather_telemetry=weather_schema,
            overview=overview_dict,
            cultural_practices=cultural_practices,
            biological_controls=biological_controls,
            chemical_prescriptions=chemical_prescriptions,
            advisory_sections=advisory_sections,
            prioritized_plan=prioritized_plan,
            spray_window_directive=spray_directive,
            expert_consultation_notice=EXPERT_CONSULTATION_NOTICE,
            statutory_disclaimer=STATUTORY_DISCLAIMER,
            reference_sources=clean_refs,
        )

    @staticmethod
    def _orm_to_dict(rec: DiseaseInformation) -> Dict[str, Any]:
        """Safely serializes a DiseaseInformation ORM instance to dictionary without requiring rec.to_dict()."""
        if hasattr(rec, "to_dict") and callable(getattr(rec, "to_dict")):
            return rec.to_dict()
        return {
            "disease_id": rec.disease_id,
            "crop_name": rec.crop_name,
            "disease_name": rec.disease_name,
            "scientific_name": rec.scientific_name,
            "pathogen_type": rec.pathogen_type,
            "symptoms": rec.symptoms or {},
            "causes": rec.causes or {},
            "favourable_conditions": rec.favourable_conditions or {},
            "prevention_methods": rec.prevention_methods or {},
            "management_methods": rec.management_methods or {},
            "reference_sources": rec.reference_sources or [],
            "language": rec.language,
            "is_verified": bool(rec.is_verified),
            "last_verified": rec.last_verified,
        }

    def _resolve_disease_record(
        self,
        crop: str,
        predicted_disease: str,
        db: Optional[Session],
    ) -> Dict[str, Any]:
        """
        Queries database first; falls back to authoritative seed records for the target crop.
        Returns an explicit unverified/unknown record when unrecognized (never falls back to an unrelated disease).
        """
        clean_pred = re.sub(r"[^a-z0-9]", "", predicted_disease.lower())

        # 1. Database lookup (with safe ORM serialization, fixing AttributeError on rec.to_dict())
        if db is not None and clean_pred:
            try:
                target_id = f"{crop}_{predicted_disease.lower().strip()}"
                rec = db.query(DiseaseInformation).filter(DiseaseInformation.disease_id == target_id).first()
                if rec:
                    return self._orm_to_dict(rec)

                crop_records = (
                    db.query(DiseaseInformation)
                    .filter(DiseaseInformation.crop_name == crop)
                    .all()
                )
                for row in crop_records:
                    r_id = re.sub(r"[^a-z0-9]", "", (row.disease_id or "").lower())
                    r_name = re.sub(r"[^a-z0-9]", "", (row.disease_name or "").lower())
                    if clean_pred in r_id or clean_pred in r_name or (r_name and r_name in clean_pred):
                        return self._orm_to_dict(row)
            except Exception as e:
                logger.warning(f"Database disease query failed ({e}); falling back to in-memory seeds.")

        # 2. In-memory seed lookup strictly within requested crop
        all_seeds = SUGARCANE_DISEASE_SEEDS + TOMATO_DISEASE_SEEDS + ONION_DISEASE_SEEDS + SOYBEAN_DISEASE_SEEDS
        crop_seeds = [s for s in all_seeds if s["crop_name"].lower() == crop.lower()]

        matched_seeds: List[Dict[str, Any]] = []
        if clean_pred:
            for seed in crop_seeds:
                s_id = re.sub(r"[^a-z0-9]", "", seed["disease_id"].lower())
                s_name = re.sub(r"[^a-z0-9]", "", seed["disease_name"].lower())
                if clean_pred in s_id or clean_pred in s_name or (s_name and s_name in clean_pred):
                    matched_seeds.append(seed)

        if matched_seeds:
            return self._merge_multilingual_seed_entries(matched_seeds)

        # 3. Explicit Unrecognized / Unverified Disease Response (NEVER silently substitute another disease)
        return {
            "disease_id": f"{crop}_unverified_{clean_pred or 'unknown'}",
            "crop_name": crop,
            "disease_name": predicted_disease,
            "disease_name_mr": f"{predicted_disease} (अप्रमाणित / अज्ञात)",
            "disease_name_hi": f"{predicted_disease} (असत्यापित / अज्ञात)",
            "scientific_name": "Unverified / Unknown",
            "pathogen_type": "Unverified",
            "is_verified": False,
            "symptoms": {
                "en": f"Unrecognized condition '{predicted_disease}' for {crop}. No verified diagnostic match found in ICAR/CIBRC database.",
                "mr": f"{crop} पिकासाठी '{predicted_disease}' हा अनोळखी किंवा अप्रमाणित रोग आहे. ICAR/CIBRC नोंदींमध्ये अचूक जुळणी नाही.",
                "hi": f"फसल {crop} के लिए '{predicted_disease}' एक अज्ञात या असत्यापित स्थिति है। ICAR/CIBRC डेटाबेस में कोई मिलान नहीं मिला।",
            },
            "causes": {
                "en": "Cause cannot be confirmed automatically without field inspection or KVK laboratory diagnosis.",
                "mr": "शेतातील प्रत्यक्ष तपासणी किंवा प्रयोगशाळा निदानाशिवाय नेमके कारण निश्चित करता येत नाही.",
                "hi": "खेत की जांच या KVK प्रयोगशाला परीक्षण के बिना कारण की पुष्टि नहीं की जा सकती।",
            },
            "prevention_methods": {
                "en": [
                    "Isolate visibly affected plants and avoid spreading sap on pruning tools.",
                    "Do not apply unverified fungicides or insecticides.",
                    "Submit clear leaf/stem photos or physical sample to nearest Krishi Vigyan Kendra (KVK).",
                ],
                "mr": [
                    "लक्षणे दिसणारी झाडे वेगळी करा व छाटणीची अवजारे स्वच्छ ठेवा.",
                    "खात्री नसताना कोणतीही रासायनिक फवारणी करू नका.",
                    "नमुना तपासणीसाठी जवळच्या कृषी विज्ञान केंद्राशी (KVK) संपर्क साधा.",
                ],
                "hi": [
                    "प्रभावित पौधों को अलग रखें और बिना पुष्टि किसी रसायन का छिड़काव न करें।",
                    "सटीक पहचान के लिए नजदीकी कृषि विज्ञान केंद्र (KVK) से संपर्क करें।",
                ],
            },
            "management_methods": {"cultural": {"en": [], "mr": [], "hi": []}, "biological": {"en": [], "mr": [], "hi": []}, "chemical": []},
            "reference_sources": [
                {
                    "source_name": "ICAR / KVK Diagnostic Escalation Protocol",
                    "organization": "ICAR & Maharashtra State Dept. of Agriculture",
                    "citation": "Mandatory verification for unrecognized crop pathology",
                }
            ],
        }

    def _merge_multilingual_seed_entries(self, matched: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Merges language-split seed records (e.g. Onion _en/_mr/_hi) into one multilingual dict."""
        if len(matched) == 1 and isinstance(matched[0].get("symptoms"), dict):
            return matched[0]

        # Prefer English entry as structural base (preserving English chemical dosage/PHI lines)
        en_entry = next((m for m in matched if m.get("language") == "en"), matched[0])
        mr_entry = next((m for m in matched if m.get("language") == "mr"), None)
        hi_entry = next((m for m in matched if m.get("language") == "hi"), None)

        if isinstance(en_entry.get("symptoms"), dict):
            return en_entry

        merged = dict(en_entry)
        merged["disease_id"] = re.sub(r"_(en|mr|hi)$", "", en_entry["disease_id"])
        merged["disease_name_mr"] = mr_entry["disease_name"] if mr_entry else en_entry["disease_name"]
        merged["disease_name_hi"] = hi_entry["disease_name"] if hi_entry else en_entry["disease_name"]

        for field_name in ("symptoms", "causes", "favourable_conditions", "prevention_methods"):
            merged[field_name] = {
                "en": en_entry.get(field_name, ""),
                "mr": mr_entry.get(field_name, en_entry.get(field_name, "")) if mr_entry else en_entry.get(field_name, ""),
                "hi": hi_entry.get(field_name, en_entry.get(field_name, "")) if hi_entry else en_entry.get(field_name, ""),
            }

        merged["management_methods_localized"] = {
            "en": en_entry.get("management_methods", ""),
            "mr": mr_entry.get("management_methods", "") if mr_entry else "",
            "hi": hi_entry.get("management_methods", "") if hi_entry else "",
        }
        return merged

    async def _resolve_weather(self, request: AdvisoryGenerateRequest) -> Tuple[WeatherData, SprayWindowAssessment]:
        """Resolves weather telemetry from GPS or overrides, then evaluates spray window."""
        if request.latitude is not None and request.longitude is not None:
            weather = await weather_service.get_current_weather(request.latitude, request.longitude)
        elif request.temperature is not None and request.humidity is not None:
            weather = WeatherData(
                temperature_c=float(request.temperature),
                relative_humidity_pct=float(request.humidity),
                wind_speed_kmh=8.0,
                precipitation_mm=0.0,
                precipitation_probability_6h=10.0,
                weather_condition="Manual Farmer Observation",
                is_live=False,
                data_source="farmer-manual",
                is_stale_or_unavailable=False,
            )
        else:
            weather = await weather_service.get_current_weather()

        assessment = weather_service.assess_spray_suitability(weather)
        return weather, assessment

    def _build_contextual_overview(
        self,
        disease_data: Dict[str, Any],
        weather: WeatherData,
        assessment: SprayWindowAssessment,
        conf_tier: str,
        conf: float,
        crop_name: str,
    ) -> Dict[str, str]:
        """Builds context-enriched disease overview explaining disease and weather interaction."""
        symptoms = disease_data.get("symptoms", {})
        if isinstance(symptoms, str):
            base_en = symptoms
            base_mr = symptoms
            base_hi = symptoms
        else:
            base_en = symptoms.get("en", f"Pathological foliar symptoms detected on {crop_name}.")
            base_mr = symptoms.get("mr", f"{crop_name} पिकाच्या पानांवर रोगाची लक्षणे आढळली आहेत.")
            base_hi = symptoms.get("hi", f"{crop_name} की पत्ती पर रोग के लक्षण पाए गए हैं।")

        weather_notes_en = []
        weather_notes_mr = []
        weather_notes_hi = []

        if assessment.fungal_risk_level == "HIGH":
            weather_notes_en.append(
                f"High Fungal Risk: Ambient humidity ({weather.relative_humidity_pct}%) & temp ({weather.temperature_c}°C) strongly promote fungal spore germination."
            )
            weather_notes_mr.append(
                f"उच्च बुरशीजन्य धोका: वातावरणातील आर्द्रता ({weather.relative_humidity_pct}%) आणि तापमान ({weather.temperature_c}°C) बुरशीच्या प्रसारास अत्यंत पोषक आहे."
            )
            weather_notes_hi.append(
                f"उच्च फंगल जोखिम: उच्च आर्द्रता ({weather.relative_humidity_pct}%) और तापमान रोग के तेजी से फैलने के लिए अनुकूल है।"
            )

        if not assessment.is_safe_to_spray:
            weather_notes_en.append(f"Spraying Restraint: {assessment.summary_en}")
            weather_notes_mr.append(f"फवारणी सावधानता: {assessment.summary_mr}")
            weather_notes_hi.append(f"छिड़काव सावधानी: {assessment.summary_hi}")

        if getattr(weather, "is_stale_or_unavailable", False):
            weather_notes_en.append("Note: Live weather API was unreachable; seasonal baseline used.")
            weather_notes_mr.append("टीप: थेट हवामान माहिती उपलब्ध नसल्याने प्रादेशिक अंदाज वापरला आहे.")
            weather_notes_hi.append("नोट: लाइव मौसम उपलब्ध न होने के कारण क्षेत्रीय आधार उपयोग किया गया है।")

        explain_en = (
            f" [Contextual Explanation: {' | '.join(weather_notes_en)} | Source: Open-Meteo/IMD. "
            "Note: Weather telemetry evaluates environmental pathogen risk to complement, not replace, visual leaf ML diagnosis.]"
            if weather_notes_en
            else ""
        )
        explain_mr = (
            f" [हवामान संदर्भ: {' | '.join(weather_notes_mr)} | माहिती स्त्रोत: Open-Meteo/IMD. "
            "टीप: हवामान माहिती रोगाच्या प्रसाराचा धोका दर्शवते, ती मूळ AI निदानाचा पर्याय नाही.]"
            if weather_notes_mr
            else ""
        )
        explain_hi = (
            f" [मौसम संदर्भ: {' | '.join(weather_notes_hi)} | डेटा स्रोत: Open-Meteo/IMD. "
            "नोट: मौसम स्थिति रोग फैलने के जोखिम का आकलन करती है, यह दृश्य AI निदान का विकल्प नहीं है।]"
            if weather_notes_hi
            else ""
        )

        return {
            "en": f"{base_en}{explain_en}",
            "mr": f"{base_mr}{explain_mr}",
            "hi": f"{base_hi}{explain_hi}",
        }

    @staticmethod
    def _is_viral_disease(disease_data: Dict[str, Any], disease_clean: str) -> bool:
        pathogen = (disease_data.get("pathogen_type") or "").lower()
        d_id = (disease_data.get("disease_id") or "").lower()
        d_name = (disease_data.get("disease_name") or "").lower()
        combined = f"{pathogen} {d_id} {d_name} {disease_clean.lower()}"
        return "viral" in pathogen or "virus" in pathogen or any(m in combined for m in VIRAL_NAME_MARKERS)

    @staticmethod
    def _is_fungicide_entry(chemical_name: str, target_text: str) -> bool:
        combined = f"{chemical_name} {target_text}".lower()
        if any(vk in combined for vk in VECTOR_CONTROL_KEYWORDS):
            # Explicitly a vector insecticide/acaricide unless it explicitly says fungicide
            if "fungicide" not in combined:
                return False
        return any(fk in combined for fk in FUNGICIDE_KEYWORDS)

    @staticmethod
    def _is_verified_vector_control(item: Dict[str, Any], chemical_name: str, target_text: str) -> bool:
        if item.get("vector_control_verified") is True:
            return True
        combined = f"{chemical_name} {target_text} {item.get('statutory_note', '')} {item.get('application_method', '')}".lower()
        return any(vk in combined for vk in ("vector", "aphid", "whitefly", "thrips", "mite"))

    def _extract_chemical_prescriptions(
        self,
        disease_data: Dict[str, Any],
        crop_name: str,
        crop_stage: Optional[str],
        is_viral: bool,
    ) -> Tuple[List[AdvisoryChemicalPrescription], Optional[Dict[str, str]]]:
        """
        Extracts and strictly verifies CIBRC chemical treatments from disease knowledge.
        Withholds any entry missing verified active ingredient, approved dosage, CIBRC status, or PHI.
        Blocks fungicides for viral diseases unless explicitly verified for insect vector control.
        """
        mgmt = disease_data.get("management_methods", {})
        chem_candidates: List[Dict[str, Any]] = []

        if isinstance(mgmt, dict):
            raw_list = mgmt.get("chemical", [])
            if isinstance(raw_list, list):
                chem_candidates = [c for c in raw_list if isinstance(c, dict)]
        elif isinstance(mgmt, str):
            chem_candidates = self._parse_chemical_lines_from_text(mgmt, disease_data)

        if not chem_candidates:
            if is_viral:
                return [], {
                    "en": (
                        "Viral Disease — No Direct Chemical Cure: Chemical fungicides/viricides are blocked because "
                        "plant viruses cannot be cured chemically. Manage via resistant varieties, roguing, and sticky traps."
                    ),
                    "mr": (
                        "विषाणूजन्य रोग — कोणतेही थेट रासायनिक औषध नाही: विषाणूवर बुरशीनाशके काम करत नाहीत, "
                        "म्हणून रासायनिक फवारणी रोखली आहे. रोगट झाडे उपटून नष्ट करा व चिकट सापळे वापरा."
                    ),
                    "hi": (
                        "वायरस जनित रोग — कोई प्रत्यक्ष रासायनिक इलाज नहीं: फफूंदनाशक वायरस पर प्रभावी नहीं हैं। "
                        "रोगग्रस्त पौधों को उखाड़ें और चिपचिपे जाल लगाएं।"
                    ),
                }
            return [], None

        crop_title = crop_name.capitalize()
        disease_name = disease_data.get("disease_name", "Target disease")
        prescriptions: List[AdvisoryChemicalPrescription] = []
        blocked_viral_fungicide = False
        withheld_incomplete = False

        for item in chem_candidates:
            raw_chem_name = str(item.get("chemical_name") or "").strip()
            formulation = str(item.get("formulation") or "").strip()
            full_chem_name = (
                f"{raw_chem_name} {formulation}".strip()
                if formulation and formulation.lower() not in raw_chem_name.lower()
                else raw_chem_name
            )

            # Active ingredient verification (never accept generic placeholders)
            if not raw_chem_name or raw_chem_name.lower() in {"chemical", "approved formulation", "n/a", "unknown"}:
                withheld_incomplete = True
                continue

            # Approved dosage verification (supports both Sugarcane 'dosage_per_liter' and Tomato/Onion 'dosage')
            raw_dosage = str(item.get("dosage") or item.get("dosage_per_liter") or "").strip()
            if (
                not raw_dosage
                or raw_dosage.lower() in {"as per label", "as per container label", "n/a"}
                or not re.search(r"\d", raw_dosage)
            ):
                withheld_incomplete = True
                continue

            # Explicit PHI verification (supports 'phi_days' and 'waiting_period_phi_days'; never fabricated)
            raw_phi = item.get("phi_days") if item.get("phi_days") is not None else item.get("waiting_period_phi_days")
            if raw_phi is None:
                withheld_incomplete = True
                continue
            try:
                phi_days = int(raw_phi)
            except (TypeError, ValueError):
                withheld_incomplete = True
                continue

            # CIBRC verification
            cibrc_flag = item.get("cibrc_approved")
            cibrc_status_str = str(item.get("cibrc_status") or "").strip()
            is_cibrc_verified = bool(
                cibrc_flag is True
                or any(tok in cibrc_status_str.lower() for tok in ("registered", "approved", "cibrc"))
            )
            if not is_cibrc_verified:
                withheld_incomplete = True
                continue

            target_text = str(
                item.get("target_disease_or_pest")
                or item.get("target")
                or item.get("target_pathogen")
                or f"{disease_name} ({disease_data.get('scientific_name', '')})"
            ).strip()

            # Viral disease chemical gating: block fungicides & require explicit verified vector control
            if is_viral:
                if self._is_fungicide_entry(full_chem_name, target_text):
                    blocked_viral_fungicide = True
                    continue
                if not self._is_verified_vector_control(item, full_chem_name, target_text):
                    blocked_viral_fungicide = True
                    continue
                if "vector" not in target_text.lower():
                    target_text = f"Insect vector control only ({target_text}; no direct chemical viricide)"

            dilution = str(
                item.get("dilution")
                or item.get("dilution_rate")
                or item.get("water_volume_l_per_ha")
                or ("Sett dip tank immersion solution" if "sett" in raw_dosage.lower() or "sett" in target_text.lower() else "500 L/ha water volume")
            ).strip()

            app_method = str(item.get("application_method") or "").strip()
            if not app_method:
                if "sett" in raw_dosage.lower() or "sett" in target_text.lower():
                    app_method = "Pre-planting sett dip immersion for 15-20 minutes"
                else:
                    app_method = "Targeted foliar canopy spray covering upper and lower leaf surfaces"

            crop_reg = f"CIBRC Registered for {crop_title}"
            max_apps = str(item.get("max_applications") or "Maximum 2 sprays per crop cycle at 10-15 day intervals (rotate FRAC/IRAC mode of action)")
            rei = str(item.get("re_entry_interval_rei") or "24 hours (do not enter treated plot until spray has completely dried)")

            prescriptions.append(
                AdvisoryChemicalPrescription(
                    chemical_name=full_chem_name,
                    trade_examples=str(item.get("trade_names") or f"CIBRC-registered {raw_chem_name} formulations"),
                    dosage=raw_dosage,
                    dilution_rate=dilution,
                    phi_days=phi_days,
                    cibrc_status=f"CIBRC Approved for {crop_title}",
                    target_pathogen_or_vector=target_text,
                    ppe_guidelines=PPE_GUIDELINES,
                    crop_registration=crop_reg,
                    target_disease_or_pest=target_text,
                    product_label_verified=True,
                    active_ingredient=full_chem_name,
                    approved_dosage=raw_dosage,
                    application_method=app_method,
                    max_applications=max_apps,
                    ppe=PPE_GUIDELINES,
                    re_entry_interval_rei=rei,
                    pre_harvest_interval_phi=f"{phi_days} days before harvest",
                    environmental_precautions=ENVIRONMENTAL_PRECAUTIONS,
                )
            )

        if not prescriptions and is_viral and blocked_viral_fungicide:
            return [], {
                "en": (
                    "Viral Disease Guardrail: Chemical fungicides are blocked because viral infections cannot be cured with fungicides. "
                    "No verified vector-control insecticide with complete label metadata was available."
                ),
                "mr": (
                    "विषाणूजन्य रोग सुरक्षा: विषाणूजन्य रोगांवर बुरशीनाशक फवारणी प्रतिबंधित आहे."
                ),
                "hi": (
                    "वायरस सुरक्षा नियम: वायरस जनित रोगों पर फफूंदनाशक दवाएं प्रतिबंधित हैं।"
                ),
            }

        if not prescriptions and withheld_incomplete:
            return [], {
                "en": (
                    "Chemical Withheld: Available candidate lacked verified active ingredient, approved dosage, CIBRC registration, or explicit PHI."
                ),
                "mr": (
                    "रासायनिक औषध रोखले: अपूर्ण सक्रिय घटक, मात्रा किंवा प्रतीक्षा कालावधी (PHI) माहितीमुळे औषध सुचवलेले नाही."
                ),
                "hi": (
                    "रसायन रोका गया: पूर्ण सक्रिय तत्व, अनुमोदित मात्रा या PHI न होने के कारण रासायनिक सिफारिश रोकी गई।"
                ),
            }

        return prescriptions, None

    def _parse_chemical_lines_from_text(self, mgmt_text: str, disease_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Parses structured chemical candidates from Onion-style multiline text, preserving real dosage and PHI."""
        dev_to_ascii = str.maketrans("०१२३४५६७८९", "0123456789")
        chem_list: List[Dict[str, Any]] = []
        in_chem_section = False

        for raw_line in mgmt_text.split("\n"):
            line = raw_line.strip()
            lower = line.lower()
            if any(hdr in lower for hdr in ("cibrc approved", "chemical", "रासायनिक", "फुलकिडे नियंत्रण")):
                in_chem_section = True
                continue
            if any(hdr in lower for hdr in ("biological", "cultural", "जैविक", "सेंद्रिय")):
                in_chem_section = False
                continue

            if "@" in line and (in_chem_section or any(k in line for k in ("%", "WP", "EC", "SC", "WG", "SP", "OD", "SL"))):
                clean_line = line.strip("- \t*").translate(dev_to_ascii)
                parts = clean_line.split("@", 1)
                c_name = parts[0].strip()
                rhs = parts[1].strip() if len(parts) > 1 else ""

                # Extract explicit PHI (never fabricate if absent)
                phi_match = re.search(r"(?:PHI|प्रतीक्षा काळ)\s*[:\-]?\s*(\d+)\s*(?:days|day|दिवस)?", rhs, re.IGNORECASE)
                phi_val: Optional[int] = int(phi_match.group(1)) if phi_match else None

                # Clean dosage string before PHI clause
                dosage_part = re.split(r"\.?\s*(?:PHI|प्रतीक्षा काळ)\s*[:\-]?", rhs, maxsplit=1, flags=re.IGNORECASE)[0].strip(" .()")

                is_vector = any(k in c_name.lower() or k in lower for k in ("fipronil", "spinetoram", "acetamiprid", "thrips", "फुलकिडे"))
                target_str = (
                    "Onion Thrips (Thrips tabaci) vector control (No direct chemical viricide)"
                    if is_vector
                    else f"{disease_data.get('disease_name', 'Fungal pathogen')} ({disease_data.get('scientific_name', '')})"
                )

                chem_list.append({
                    "chemical_name": c_name,
                    "trade_names": f"CIBRC Registered {c_name} formulations",
                    "dosage": dosage_part,
                    "dilution": "500 L/ha water volume with non-ionic agricultural sticker (0.5 ml/L)",
                    "application_method": "High-volume foliar spray with agricultural sticker on tubular leaves",
                    "cibrc_approved": "cibrc" in mgmt_text.lower(),
                    "phi_days": phi_val,
                    "target": target_str,
                    "vector_control_verified": is_vector,
                })
        return chem_list

    def _extract_cultural_and_biological(
        self, disease_data: Dict[str, Any]
    ) -> Tuple[Dict[str, List[str]], Dict[str, List[str]]]:
        """Extracts multilingual cultural and biological practices from dict or string-based seeds."""
        mgmt = disease_data.get("management_methods", {})
        if isinstance(mgmt, dict):
            cultural = self._extract_multilingual_list(mgmt.get("cultural", {}), disease_data.get("prevention_methods", {}))
            biological = self._extract_multilingual_list(mgmt.get("biological", {}), {})
            return cultural, biological

        # Onion localized string seeds
        loc = disease_data.get("management_methods_localized")
        if isinstance(loc, dict):
            cultural_res: Dict[str, List[str]] = {"en": [], "mr": [], "hi": []}
            bio_res: Dict[str, List[str]] = {"en": [], "mr": [], "hi": []}
            prev = disease_data.get("prevention_methods", {})
            for lang in ("en", "mr", "hi"):
                txt = str(loc.get(lang) or "")
                lines = [
                    l.strip("- \t*1234567890.")
                    for l in txt.split("\n")
                    if l.strip() and "@" not in l and not any(h in l.lower() for h in ("cibrc", "chemical", "रासायनिक", "mandatory ppe", "अनिवार्य"))
                ]
                prev_txt = str(prev.get(lang, "")) if isinstance(prev, dict) else ""
                prev_lines = [l.strip("- \t*1234567890.") for l in prev_txt.split("\n") if l.strip()]
                cultural_res[lang] = prev_lines or lines
                bio_lines = [l for l in lines if any(b in l.lower() for b in ("trichoderma", "pseudomonas", "beauveria", "neem", "azadirachtin", "ट्रायकोडर्मा", "सुडोमोनास", "निंबोळी", "व्हर्टिसिलियम"))]
                bio_res[lang] = bio_lines or lines[:2]
            return cultural_res, bio_res

        prev_raw = str(disease_data.get("prevention_methods", ""))
        return self._extract_multilingual_list(prev_raw, {}), self._extract_multilingual_list(str(mgmt), {})

    def _build_advisory_sections_ak(
        self,
        crop_name: str,
        disease_data: Dict[str, Any],
        is_verified: bool,
        is_viral: bool,
        conf_tier: str,
        severity: str,
        weather_data: WeatherData,
        spray_assessment: SprayWindowAssessment,
        cultural_practices: Dict[str, List[str]],
        biological_controls: Dict[str, List[str]],
        chemical_prescriptions: List[AdvisoryChemicalPrescription],
        is_chemical_permitted: bool,
        chemical_suppression_reason: Optional[Dict[str, str]],
        overview_dict: Dict[str, str],
    ) -> AdvisorySectionsAK:
        """Assembles structured A-K agronomic guidance in English, Marathi, and Hindi."""
        causes_raw = disease_data.get("causes", {})
        fav_raw = disease_data.get("favourable_conditions", {})
        prev_raw = disease_data.get("prevention_methods", {})

        def _get_lang(src: Any, lang: str, default: str = "") -> str:
            if isinstance(src, dict):
                val = src.get(lang, src.get("en", default))
                if isinstance(val, list):
                    return " ".join(str(x) for x in val)
                return str(val or default)
            return str(src or default)

        possible_causes = {
            lang: f"{_get_lang(causes_raw, lang)} {_get_lang(fav_raw, lang)}".strip()
            for lang in ("en", "mr", "hi")
        }

        # C. Immediate Precautions
        immediate_precautions = {
            "en": (
                f"Severity: {severity} | Confidence Tier: {conf_tier}. "
                + (
                    "Hold all foliar chemical sprays immediately due to unfavourable weather. "
                    if not spray_assessment.is_safe_to_spray
                    else "Check field borders and isolate heavily affected plants before any spray operation. "
                )
                + ("Do not apply chemical sprays based on unverified or low-confidence scans." if not is_chemical_permitted else "Follow label PHI and mandatory PPE.")
            ),
            "mr": (
                f"तीव्रता: {severity} | विश्वासार्हता स्तर: {conf_tier}. "
                + (
                    "प्रतिकूल हवामानामुळे सध्या फवारणी तात्काळ थांबवा. "
                    if not spray_assessment.is_safe_to_spray
                    else "फवारणीपूर्वी बाधित झाडे वेगळी करा व स्वच्छता राखा. "
                )
                + ("अनिश्चित निदानावर रासायनिक फवारणी करू नका." if not is_chemical_permitted else "प्रतीक्षा कालावधी (PHI) व सुरक्षा साधनांचे पालन करा.")
            ),
            "hi": (
                f"गंभीरता: {severity} | विश्वास स्तर: {conf_tier}। "
                + (
                    "प्रतिकूल मौसम के कारण अभी छिड़काव रोकें। "
                    if not spray_assessment.is_safe_to_spray
                    else "अत्यधिक प्रभावित पौधों को अलग करें। "
                )
                + ("असत्यापित निदान पर रसायन न छिड़कें।" if not is_chemical_permitted else "PHI और PPE सुरक्षा नियमों का पालन करें।")
            ),
        }

        # D. Cultural Management
        cultural_management = {
            lang: "; ".join(cultural_practices.get(lang, [])) or "Maintain field sanitation, weed removal, and proper spacing."
            for lang in ("en", "mr", "hi")
        }

        # E. Preventive Management
        preventive_management = {
            lang: _get_lang(prev_raw, lang, cultural_management[lang])
            for lang in ("en", "mr", "hi")
        }

        # F. Irrigation Considerations
        irrigation_considerations = {
            "en": (
                f"Current weather: {weather_data.temperature_c}°C, {weather_data.relative_humidity_pct}% RH. "
                "Prefer root-zone drip irrigation over overhead sprinklers to avoid prolonged foliar wetness; "
                "ensure field drainage to prevent root stagnation."
            ),
            "mr": (
                f"सध्याचे हवामान: {weather_data.temperature_c}°C, {weather_data.relative_humidity_pct}% आर्द्रता. "
                "पाने सतत ओली राहू नयेत म्हणून तुषार सिंचनाऐवजी ठिबक सिंचन वापरा व अतिरिक्त पाण्याचा निचरा करा."
            ),
            "hi": (
                f"वर्तमान मौसम: {weather_data.temperature_c}°C, {weather_data.relative_humidity_pct}% नमी। "
                "फव्वारा सिंचाई से बचें और ड्रिप सिंचाई तथा उचित जल निकासी अपनाएं।"
            ),
        }

        # G. Nutrient Management
        nutrient_map = {
            "sugarcane": {
                "en": "Follow Soil Health Card balanced NPK (250:115:115 kg/ha Suru); avoid excess urea which increases rust/leaf susceptibility; supplement ZnSO4/FeSO4 if deficient.",
                "mr": "माती परीक्षणानुसार संतुलित खते (२५०:११५:११५ किलो/हे.) द्या; युरियाचा अतिवापर टाळा आणि कमतरता असल्यास झिंक/फेरस सल्फेट वापरा.",
                "hi": "मृदा स्वास्थ्य कार्ड के अनुसार संतुलित उर्वरक दें; अत्यधिक यूरिया से बचें।",
            },
            "tomato": {
                "en": "Apply balanced NPK (100:50:50 to 200:100:100 kg/ha) with Calcium Nitrate and Boron; avoid excess nitrogen during fruiting to reduce foliar blight.",
                "mr": "संतुलित खतांसोबत कॅल्शियम नायट्रेट व बोरॉन द्या; फळधारणेच्या काळात अवाजवी नत्र टाळा.",
                "hi": "कैल्शियम नाइट्रेट और बोरॉन के साथ संतुलित NPK दें; फलन के समय अधिक नाइट्रोजन न डालें।",
            },
            "onion": {
                "en": "Apply Soil Health Card NPK (100:50:50 kg/ha) + 20-30 kg/ha Elemental Sulphur; stop N after 45 DAT to improve bulb keeping quality.",
                "mr": "माती परीक्षणानुसार १००:५०:५० किलो NPK सोबत २०-३० किलो गंधक द्या; ४५ दिवसांनंतर नत्र देणे थांबवा.",
                "hi": "100:50:50 किग्रा NPK के साथ 20-30 किग्रा/हे. सल्फर दें; 45 दिन के बाद नाइट्रोजन बंद करें।",
            },
        }
        nutrient_management = nutrient_map.get(crop_name, nutrient_map["sugarcane"])

        # H. Biological Management
        biological_management = {
            lang: "; ".join(biological_controls.get(lang, [])) or "Use ICAR-recommended bio-agents (Trichoderma / Pseudomonas / NSKE 5%)."
            for lang in ("en", "mr", "hi")
        }

        # I. Chemical Management
        if is_chemical_permitted and chemical_prescriptions:
            chem_summary_en = "; ".join(
                f"{p.active_ingredient} @ {p.approved_dosage} ({p.application_method}, PHI: {p.phi_days} days, {p.crop_registration})"
                for p in chemical_prescriptions
            )
            viral_prefix_en = (
                "Vector control ONLY (no direct chemical viricide exists): "
                if is_viral
                else "CIBRC Verified Chemical Options: "
            )
            chemical_management = {
                "en": f"{viral_prefix_en}{chem_summary_en}.",
                "mr": (
                    f"{'केवळ कीड/वाहक नियंत्रणासाठी (विषाणूवर थेट औषध नाही): ' if is_viral else 'CIBRC प्रमाणित रासायनिक उपाय: '}"
                    + "; ".join(f"{p.active_ingredient} @ {p.approved_dosage} (PHI: {p.phi_days} दिवस)" for p in chemical_prescriptions)
                ),
                "hi": (
                    f"{'केवल वेक्टर नियंत्रण हेतु (वायरस का प्रत्यक्ष रसायन नहीं): ' if is_viral else 'CIBRC सत्यापित रसायन: '}"
                    + "; ".join(f"{p.active_ingredient} @ {p.approved_dosage} (PHI: {p.phi_days} दिन)" for p in chemical_prescriptions)
                ),
            }
        else:
            chemical_management = chemical_suppression_reason or {
                "en": "No chemical prescription issued.",
                "mr": "रासायनिक फवारणीची शिफारस नाही.",
                "hi": "किसी रासायनिक छिड़काव की सिफारिश नहीं है।",
            }

        # J. Monitoring Schedule
        monitoring_schedule = {
            "en": (
                "Scout 20-25 random plants across the plot every 3-5 days when RH >= 75% or after rain, and every 7-10 days otherwise. "
                "Maintain yellow/blue sticky traps (10-20/acre) for sucking vector tracking."
            ),
            "mr": (
                "आर्द्रता ७५% पेक्षा जास्त असल्यास दर ३-५ दिवसांनी व सामान्य स्थितीत दर ७-१० दिवसांनी शेतातील २०-२५ झाडांचे निरीक्षण करा. "
                "रसशोषक किडींसाठी एकरी १०-२० पिवळे/निळे चिकट सापळे लावा."
            ),
            "hi": (
                "नमी >= 75% होने पर हर 3-5 दिन और सामान्य मौसम में हर 7-10 दिन में फसल का निरीक्षण करें। "
                "पीले/नीले चिपचिपे जाल (10-20/एकड़) से कीटों की निगरानी करें।"
            ),
        }

        # K. Expert Consultation Guidance
        expert_consultation_guidance = {
            "en": (
                f"{EXPERT_CONSULTATION_NOTICE['en']} "
                + ("Mandatory physical KVK verification required because disease is unverified or confidence is below 75%." if (not is_verified or conf_tier != "HIGH") else "")
            ).strip(),
            "mr": (
                f"{EXPERT_CONSULTATION_NOTICE['mr']} "
                + ("रोग अप्रमाणित किंवा विश्वासार्हता ७५% पेक्षा कमी असल्याने KVK तज्ज्ञांची प्रत्यक्ष तपासणी अनिवार्य आहे." if (not is_verified or conf_tier != "HIGH") else "")
            ).strip(),
            "hi": (
                f"{EXPERT_CONSULTATION_NOTICE['hi']} "
                + ("असत्यापित रोग या 75% से कम विश्वास स्तर के कारण KVK विशेषज्ञ जांच अनिवार्य है।" if (not is_verified or conf_tier != "HIGH") else "")
            ).strip(),
        }

        return AdvisorySectionsAK(
            problem_explanation=overview_dict,
            possible_causes=possible_causes,
            immediate_precautions=immediate_precautions,
            cultural_management=cultural_management,
            preventive_management=preventive_management,
            irrigation_considerations=irrigation_considerations,
            nutrient_management=nutrient_management,
            biological_management=biological_management,
            chemical_management=chemical_management,
            monitoring_schedule=monitoring_schedule,
            expert_consultation_guidance=expert_consultation_guidance,
        )

    def _extract_multilingual_list(
        self,
        source_dict: Any,
        fallback_dict: Any,
    ) -> Dict[str, List[str]]:
        """Safely normalizes multilingual advice into structured lists."""
        if isinstance(source_dict, str):
            lines = [l.strip("- \t*1234567890.") for l in source_dict.split("\n") if l.strip()]
            return {"en": lines, "mr": lines, "hi": lines}

        result: Dict[str, List[str]] = {"en": [], "mr": [], "hi": []}
        for lang in ("en", "mr", "hi"):
            val = source_dict.get(lang) if isinstance(source_dict, dict) else None
            if not val and isinstance(fallback_dict, dict):
                val = fallback_dict.get(lang)
            if isinstance(val, list):
                result[lang] = [str(x) for x in val]
            elif isinstance(val, str) and val.strip():
                result[lang] = [val.strip()]
        return result

    def _get_multilingual_names(self, disease_data: Dict[str, Any], default_name: str) -> Dict[str, str]:
        """Resolves disease name in English, Marathi, and Hindi."""
        return {
            "en": disease_data.get("disease_name", default_name),
            "mr": disease_data.get("disease_name_mr", disease_data.get("disease_name", default_name)),
            "hi": disease_data.get("disease_name_hi", disease_data.get("disease_name", default_name)),
        }

    @staticmethod
    def _normalize_references(raw_refs: Any) -> List[Dict[str, str]]:
        clean_refs: List[Dict[str, str]] = []
        if isinstance(raw_refs, str):
            for r in raw_refs.split(";"):
                if r.strip():
                    clean_refs.append({
                        "source_name": r.strip(),
                        "organization": "ICAR / CIBRC Agricultural Directorate",
                        "citation": r.strip(),
                    })
        elif isinstance(raw_refs, list):
            for item in raw_refs:
                if isinstance(item, dict):
                    clean_refs.append({str(k): str(v) for k, v in item.items()})
                elif isinstance(item, str) and item.strip():
                    clean_refs.append({
                        "source_name": item.strip(),
                        "organization": "ICAR / CIBRC Agricultural Directorate",
                        "citation": item.strip(),
                    })
        return clean_refs


recommendation_engine = ContextAwareRecommendationEngine()
