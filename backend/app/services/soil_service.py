"""
PikVaidya AI — Soil & Nutrient Intelligence Service
===================================================
Parses Soil Health Card PDFs/text, evaluates soil metrics strictly against
ICAR Soil Health Card & MPKV Rahuri Maharashtra standards, and generates
crop-stage-specific nutrient recommendations for Sugarcane, Tomato, and Onion.

Strict Data Honesty Rules:
1. NEVER invent, impute, or silently fill missing soil parameters.
2. Absent parameters stay None and are explicitly marked NOT_MEASURED
   (provenance="not_measured", is_measured=False).
3. Regional Maharashtra baseline info (if district/soil_type given) is returned
   separately as regional_baseline_context with provenance="estimated_regional".
"""

import io
import re
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy.orm import Session

from app.models.soil_report import SoilReport
from app.schemas.soil import (
    SoilAnalysisRequest,
    SoilAnalysisResponse,
    SoilParameterEvaluation,
    SoilParameterStatus,
    StageNutrientRecommendation,
)

logger = logging.getLogger(__name__)

try:
    import pypdf
    PYPDF_AVAILABLE = True
except ImportError:
    PYPDF_AVAILABLE = False


SOIL_CITATIONS: List[Dict[str, str]] = [
    {
        "source_name": "ICAR Soil Health Card",
        "organization": "Indian Council of Agricultural Research (ICAR) / Dept. of Agriculture & Farmers Welfare",
        "citation": "ICAR Soil Health Card Fertility Rating & Critical Limit Guidelines (Macro & Micronutrients)",
    },
    {
        "source_name": "MPKV Rahuri",
        "organization": "Mahatma Phule Krishi Vidyapeeth, Rahuri, Maharashtra",
        "citation": "MPKV Rahuri Krishi Darshani — Crop-Stage Nutrient & Soil Amendment Recommendations",
    },
]

PARAMETER_DEFINITIONS: List[Dict[str, Any]] = [
    {
        "key": "ph",
        "unit": "pH units",
        "ref_range": "6.5 - 7.5 (Neutral)",
        "label": {"en": "Soil pH", "mr": "जमिनीचा सामू (pH)", "hi": "मिट्टी का पीएच (pH)"},
    },
    {
        "key": "ec_ds_m",
        "unit": "dS/m",
        "ref_range": "<= 1.0 dS/m (Normal)",
        "label": {"en": "Electrical Conductivity (EC)", "mr": "विद्युत वाहकता / क्षारता (EC)", "hi": "विद्युत चालकता (EC)"},
    },
    {
        "key": "organic_carbon_pct",
        "unit": "%",
        "ref_range": "0.50 - 0.75 % (Medium / Optimal)",
        "label": {"en": "Organic Carbon (OC)", "mr": "सेंद्रिय कर्ब (OC)", "hi": "जैविक कार्बन (OC)"},
    },
    {
        "key": "nitrogen_kg_ha",
        "unit": "kg/ha",
        "ref_range": "280 - 560 kg/ha",
        "label": {"en": "Available Nitrogen (N)", "mr": "उपलब्ध नत्र (N)", "hi": "उपलब्ध नाइट्रोजन (N)"},
    },
    {
        "key": "phosphorus_kg_ha",
        "unit": "kg/ha",
        "ref_range": "10 - 25 kg/ha",
        "label": {"en": "Available Phosphorus (P)", "mr": "उपलब्ध स्फुरद (P)", "hi": "उपलब्ध फास्फोरस (P)"},
    },
    {
        "key": "potassium_kg_ha",
        "unit": "kg/ha",
        "ref_range": "120 - 280 kg/ha",
        "label": {"en": "Available Potassium (K)", "mr": "उपलब्ध पालाश (K)", "hi": "उपलब्ध पोटाश (K)"},
    },
    {
        "key": "zinc_ppm",
        "unit": "ppm",
        "ref_range": ">= 0.6 ppm (Optimal: 0.6 - 1.2 ppm)",
        "label": {"en": "DTPA Zinc (Zn)", "mr": "जस्त (Zn)", "hi": "जिंक / जस्ता (Zn)"},
    },
    {
        "key": "iron_ppm",
        "unit": "ppm",
        "ref_range": ">= 4.5 ppm (Optimal: 4.5 - 10.0 ppm)",
        "label": {"en": "DTPA Iron (Fe)", "mr": "लोह (Fe)", "hi": "लोहा / आयरन (Fe)"},
    },
    {
        "key": "boron_ppm",
        "unit": "ppm",
        "ref_range": ">= 0.5 ppm (Optimal: 0.5 - 1.0 ppm)",
        "label": {"en": "Hot-Water Boron (B)", "mr": "बोरॉन (B)", "hi": "बोरॉन (B)"},
    },
    {
        "key": "sulphur_ppm",
        "unit": "ppm",
        "ref_range": ">= 10.0 ppm (Optimal: 10.0 - 20.0 ppm)",
        "label": {"en": "Available Sulphur (S)", "mr": "गंधक (S)", "hi": "सल्फर / गंधक (S)"},
    },
    {
        "key": "manganese_ppm",
        "unit": "ppm",
        "ref_range": ">= 2.0 ppm (Optimal: 2.0 - 5.0 ppm)",
        "label": {"en": "DTPA Manganese (Mn)", "mr": "मँगनीज (Mn)", "hi": "मैंगनीज (Mn)"},
    },
    {
        "key": "copper_ppm",
        "unit": "ppm",
        "ref_range": ">= 0.2 ppm (Optimal: 0.2 - 1.0 ppm)",
        "label": {"en": "DTPA Copper (Cu)", "mr": "तांबे (Cu)", "hi": "कॉपर / तांबा (Cu)"},
    },
    {
        "key": "soil_moisture_pct",
        "unit": "%",
        "ref_range": "15.0 - 35.0 % (Field-capacity range)",
        "label": {"en": "Soil Moisture", "mr": "जमिनीतील ओलावा", "hi": "मिट्टी की नमी"},
    },
]

# Crop-stage nutrient packages (MPKV Rahuri & ICAR)
CROP_STAGE_PACKAGES: Dict[str, Dict[str, Any]] = {
    "sugarcane": {
        "npk_total": "250:115:115 kg NPK/ha (Suru) | 340:170:170 kg NPK/ha (Adsali) - MPKV Rahuri",
        "stages": {
            "germination": {
                "label": {"en": "Planting / Germination (0-45 DAP)", "mr": "लागवड व उगवण अवस्था (०-४५ दिवस)", "hi": "रोपाई और अंकुरण अवस्था (0-45 दिन)"},
                "guidance": {
                    "en": [
                        "Apply 10% of recommended N (25 kg N/ha) + 50% P2O5 (57.5 kg/ha) + 50% K2O (57.5 kg/ha) as basal dose with 20-25 t/ha well-rotted FYM/compost.",
                        "Treat seed setts with Azospirillum + PSB bio-fertilizer slurry before planting.",
                    ],
                    "mr": [
                        "लागवडीच्या वेळी १०% नत्र (२५ किलो/हे.), ५०% स्फुरद (५७.५ किलो/हे.) आणि ५०% पालाश (५७.५ किलो/हे.) २०-२५ टन शेणखतासोबत द्यावे.",
                        "लागवडीपूर्वी बेण्यावर अ‍ॅझोस्पिरिलम आणि पीएसबी जिवाणू खतांची प्रक्रिया करावी.",
                    ],
                    "hi": [
                        "बुवाई के समय 10% नाइट्रोजन (25 किग्रा/हे.), 50% फास्फोरस और 50% पोटाश गोबर की खाद के साथ आधार खुराक में दें।",
                        "गन्ने के टुकड़ों का एजोटोबैक्टर और पीएसबी से बीजोपचार करें।",
                    ],
                },
            },
            "tillering": {
                "label": {"en": "Tillering / Formative Stage (45-120 DAP)", "mr": "फुटवे येण्याची अवस्था (४५-१२० दिवस)", "hi": "कल्ले निकलने की अवस्था (45-120 दिन)"},
                "guidance": {
                    "en": [
                        "Apply 40% N (100 kg N/ha) at 6-8 weeks (first top-dressing) and 10% N (25 kg N/ha) at 12-14 weeks.",
                        "Incorporate Azotobacter @ 5 kg/ha with moist soil near root zone.",
                    ],
                    "mr": [
                        "लागवडीनंतर ६-८ आठवड्यांनी ४०% नत्र (१०० किलो/हे.) आणि १२-१४ आठवड्यांनी १०% नत्र (२५ किलो/हे.) मात्रा द्यावी.",
                        "मुळांजवळील ओलसर मातीत अ‍ॅझोटोबॅक्टर ५ किलो/हे. मिसळून द्यावे.",
                    ],
                    "hi": [
                        "6-8 सप्ताह पर 40% नाइट्रोजन और 12-14 सप्ताह पर 10% नाइट्रोजन की टॉप ड्रेसिंग करें।",
                        "जड़ों के पास नम मिट्टी में एजोटोबैक्टर 5 किग्रा/हे. मिलाएं।",
                    ],
                },
            },
            "grand_growth": {
                "label": {"en": "Grand Growth / Earthing-Up (120-240 DAP)", "mr": "जोमदार वाढ व बांधणी अवस्था (१२०-२४० दिवस)", "hi": "मुख्य बढ़वार और मिट्टी चढ़ाने की अवस्था (120-240 दिन)"},
                "guidance": {
                    "en": [
                        "Apply final 40% N (100 kg N/ha) + remaining 50% P2O5 (57.5 kg/ha) + 50% K2O (57.5 kg/ha) at final earthing-up (120-135 DAP).",
                        "For drip fertigation, split water-soluble NPK every 8-10 days to maximize nutrient use efficiency.",
                    ],
                    "mr": [
                        "मोठ्या बांधणीच्या वेळी (१२०-१३५ दिवस) उर्वरित ४०% नत्र (१०० किलो/हे.), ५०% स्फुरद (५७.५ किलो/हे.) आणि ५०% पालाश (५७.५ किलो/हे.) द्यावे.",
                        "ठिबक सिंचनाद्वारे दर ८-१० दिवसांनी विद्राव्य खतांची मात्रा विभागून द्यावी.",
                    ],
                    "hi": [
                        "अंतिम मिट्टी चढ़ाते समय (120-135 दिन) शेष 40% नाइट्रोजन, 50% फास्फोरस और 50% पोटाश दें।",
                        "ड्रिप फर्टिगेशन में हर 8-10 दिन में घुलनशील उर्वरक दें।",
                    ],
                },
            },
            "maturity": {
                "label": {"en": "Ripening / Maturity Stage (240+ DAP)", "mr": "पक्वता व साखर साठवण अवस्था (२४०+ दिवस)", "hi": "परिपक्वता अवस्था (240+ दिन)"},
                "guidance": {
                    "en": [
                        "Stop all nitrogenous fertilizers at least 60-75 days before harvest to improve Brix/sucrose recovery.",
                        "Supplement foliar Potash (00:00:50 @ 10 g/L) only if soil K is deficient to boost sugar translocation.",
                    ],
                    "mr": [
                        "तोडणीपूर्वी किमान ६०-७५ दिवस आधी नत्रयुक्त खते पूर्णपणे बंद करावीत जेणेकरून साखर उतारा चांगला मिळेल.",
                        "मातीत पालाश कमी असल्यास ०:००:५० (१० ग्रॅम/लिटर) फवारणी उपयुक्त ठरते.",
                    ],
                    "hi": [
                        "कटाई से 60-75 दिन पहले नाइट्रोजन देना बंद करें ताकि शर्करा की मात्रा बढ़े।",
                        "पोटाश की कमी होने पर 00:00:50 का पर्ण छिड़काव करें।",
                    ],
                },
            },
        },
    },
    "tomato": {
        "npk_total": "100:50:50 kg NPK/ha (Varieties) | 200:100:100 kg NPK/ha (Hybrids) - MPKV Rahuri",
        "stages": {
            "germination": {
                "label": {"en": "Transplanting / Establishment (0-20 DAT)", "mr": "पुनर्लागवड व मुळे धरण्याची अवस्था (०-२० दिवस)", "hi": "रोपाई और स्थापना अवस्था (0-20 दिन)"},
                "guidance": {
                    "en": [
                        "Apply 20-25 t/ha FYM + 50% N + 100% P2O5 + 50% K2O as basal dressing in raised beds.",
                        "Avoid excess nitrogen right after transplanting to prevent succulent stems prone to damping-off.",
                    ],
                    "mr": [
                        "लागवडीवेळी २०-२५ टन शेणखत, ५०% नत्र, १००% स्फुरद आणि ५०% पालाश गादीवाफ्यावर द्यावे.",
                        "लागवडीनंतर लगेच अति नत्र देणे टाळावे.",
                    ],
                    "hi": [
                        "रोपाई के समय 20-25 टन गोबर की खाद, 50% N, 100% P और 50% K आधार खुराक में दें।",
                    ],
                },
            },
            "vegetative": {
                "label": {"en": "Vegetative Canopy Development (20-40 DAT)", "mr": "शाकीय वाढीची अवस्था (२०-४० दिवस)", "hi": "वानस्पतिक वृद्धि अवस्था (20-40 दिन)"},
                "guidance": {
                    "en": [
                        "Apply 25% N top-dressing at 25-30 DAT (or fertigate 19:19:19 via drip).",
                        "Include Calcium Nitrate (5 kg/ha) in drip fertigation to build cell wall strength.",
                    ],
                    "mr": [
                        "लागवडीनंतर २५-३० दिवसांनी २५% नत्र द्यावे किंवा ठिबकद्वारे १९:१९:१९ द्यावे.",
                        "झाडाची रोगप्रतिकारक शक्ती वाढवण्यासाठी कॅल्शियम नायट्रेटचा वापर करावा.",
                    ],
                    "hi": [
                        "25-30 दिन पर 25% नाइट्रोजन दें या ड्रिप से 19:19:19 चलाएं।",
                    ],
                },
            },
            "flowering_fruiting": {
                "label": {"en": "Flowering & Fruit Set (40-90 DAT)", "mr": "फुलोरा व फळधारणा अवस्था (४०-९० दिवस)", "hi": "फूल और फल बनने की अवस्था (40-90 दिन)"},
                "guidance": {
                    "en": [
                        "Apply remaining 25% N and 50% K2O (or switch to 13:00:45 / 00:52:34 in drip fertigation).",
                        "Maintain Calcium + Boron balance to prevent Blossom End Rot and flower drop.",
                    ],
                    "mr": [
                        "फळधारणेवेळी उर्वरित २५% नत्र व ५०% पालाश द्यावे (ठिबकद्वारे १३:००:४५ किंवा ०:५२:३४).",
                        "फळ सड (Blossom End Rot) व फुलगळ टाळण्यासाठी कॅल्शियम व बोरॉन संतुलन राखावे.",
                    ],
                    "hi": [
                        "शेष 25% नाइट्रोजन और 50% पोटाश दें (ड्रिप में 13:00:45 या 00:52:34)।",
                        "फूल झड़ने व फल सड़न रोकने हेतु कैल्शियम और बोरॉन का संतुलन बनाए रखें।",
                    ],
                },
            },
            "maturity": {
                "label": {"en": "Fruit Ripening & Picking (90+ DAT)", "mr": "फळे पिकणे व तोडणी अवस्था (९०+ दिवस)", "hi": "फल पकने और तुड़ाई की अवस्था (90+ दिन)"},
                "guidance": {
                    "en": [
                        "Shift to high-potassium water-soluble grade (00:00:50 @ 5 kg/ha weekly via drip) for uniform color and TSS.",
                        "Reduce nitrogen application during active harvesting to preserve fruit firmness.",
                    ],
                    "mr": [
                        "फळांना चांगला रंग व वजन येण्यासाठी ०:००:५० (५ किलो/हे.) ठिबकद्वारे द्यावे.",
                        "तोडणीच्या काळात नत्र खते कमी करावीत जेणेकरून फळे टणक राहतील.",
                    ],
                    "hi": [
                        "फलों के बेहतर रंग और गुणवत्ता के लिए 00:00:50 पोटाश ड्रिप से दें और नाइट्रोजन कम करें।",
                    ],
                },
            },
        },
    },
    "onion": {
        "npk_total": "100:50:50 kg NPK/ha + 20-30 kg Sulphur/ha (Kharif/Rabi) - ICAR-DOGR / MPKV",
        "stages": {
            "germination": {
                "label": {"en": "Transplanting / Seedling Establishment (0-20 DAT)", "mr": "रोप पुनर्लागवड अवस्था (०-२० दिवस)", "hi": "रोपाई अवस्था (0-20 दिन)"},
                "guidance": {
                    "en": [
                        "Apply 50% N (50 kg/ha), 100% P2O5 (50 kg/ha), 100% K2O (50 kg/ha), and 20-30 kg elemental Sulphur/ha as basal dose with 20 t/ha FYM.",
                        "Root-dip seedlings in Azospirillum + PSB solution before transplanting.",
                    ],
                    "mr": [
                        "लागवडीवेळी ५०% नत्र (५० किलो/हे.), १००% स्फुरद (५० किलो/हे.), १००% पालाश (५० किलो/हे.) आणि २०-३० किलो गंधक (सल्फर) शेणखतासोबत द्यावे.",
                    ],
                    "hi": [
                        "रोपाई के समय 50% N, 100% P, 100% K और 20-30 किग्रा सल्फर/हे. गोबर खाद के साथ आधार खुराक में दें।",
                    ],
                },
            },
            "vegetative": {
                "label": {"en": "Active Vegetative Leaf Growth (20-45 DAT)", "mr": "पातीची वाढ अवस्था (२०-४५ दिवस)", "hi": "पत्तियों की वृद्धि अवस्था (20-45 दिन)"},
                "guidance": {
                    "en": [
                        "Apply remaining 50% N (50 kg/ha) in two equal splits at 30 DAT and 45 DAT.",
                        "Avoid excess nitrogen beyond 45 DAT, as late N causes thick necks, splits, and storage rot.",
                    ],
                    "mr": [
                        "उर्वरित ५०% नत्र (५० किलो/हे.) दोन समान हप्त्यांत लागवडीनंतर ३० व ४५ दिवसांनी द्यावे.",
                        "४५ दिवसांनंतर अति नत्र देऊ नये, अन्यथा डेंगळे येऊन कांद्याची साठवण क्षमता कमी होते.",
                    ],
                    "hi": [
                        "शेष 50% नाइट्रोजन 30 और 45 दिन पर दो बराबर भागों में दें। 45 दिन के बाद अधिक नाइट्रोजन न दें।",
                    ],
                },
            },
            "bulb_development": {
                "label": {"en": "Bulb Initiation & Enlargement (45-85 DAT)", "mr": "कांदा पोसण्याची / कंद वाढ अवस्था (४५-८५ दिवस)", "hi": "कंद बनने और बढ़ने की अवस्था (45-85 दिन)"},
                "guidance": {
                    "en": [
                        "Focus on Potash and Sulphur nutrition; apply 00:00:50 (5 kg/ha via drip) or foliar spray of 13:00:45 (5 g/L) to increase bulb weight and pungency.",
                        "Maintain uniform light irrigation; avoid waterlogging.",
                    ],
                    "mr": [
                        "कांदा पोसण्याच्या काळात पालाश व गंधकावर भर द्या; ०:००:५० ठिबकद्वारे द्यावे जेणेकरून कांद्याचा आकार व टिकाऊपणा वाढेल.",
                    ],
                    "hi": [
                        "कंद के आकार और भंडारण क्षमता बढ़ाने हेतु 00:00:50 पोटाश और सल्फर प्रबंधन पर ध्यान दें।",
                    ],
                },
            },
            "maturity": {
                "label": {"en": "Neck Fall & Maturity (85+ DAT)", "mr": "मान पडणे व काढणी अवस्था (८५+ दिवस)", "hi": "गर्दन झुकने और कटाई की अवस्था (85+ दिन)"},
                "guidance": {
                    "en": [
                        "Discontinue all fertilizers and withhold irrigation 10-15 days before harvest (when 50% neck fall occurs) to ensure proper curing.",
                    ],
                    "mr": [
                        "५०% कांद्याची मान पडल्यावर काढणीपूर्वी १०-१५ दिवस आधी सर्व खते व पाणी बंद करावे.",
                    ],
                    "hi": [
                        "50% गर्दन झुकने पर कटाई से 10-15 दिन पहले सभी उर्वरक और सिंचाई बंद कर दें।",
                    ],
                },
            },
        },
    },
    "soybean": {
        "npk_total": "20:60:20 kg N:P2O5:K2O/ha + 20 kg Sulphur/ha (only after Soil Health Card verification)",
        "stages": {
            "vegetative": {
                "label": {"en": "Vegetative & Basal Establishment (0-35 DAS)", "mr": "शाकीय वाढ अवस्था (०-३५ दिवस)", "hi": "वानस्पतिक अवस्था (0-35 दिन)"},
                "guidance": {
                    "en": ["Verify Soil Health Card before basal phosphorus/sulphur application; prioritize Rhizobium + PSB seed inoculation."],
                    "mr": ["माती परीक्षण पत्रिकेनुसार स्फुरद व गंधक द्यावे; रायझोबियम व पीएसबी बीजप्रक्रिया करावी."],
                    "hi": ["मृदा स्वास्थ्य कार्ड के अनुसार फास्फोरस/सल्फर दें; राइजोबियम और पीएसबी बीजोपचार करें।"],
                },
            },
            "flowering": {
                "label": {"en": "Flowering & Pod Fill (35-75 DAS)", "mr": "फुलोरा व शेंगा भरणे (३५-७५ दिवस)", "hi": "फूल और फली भराव (35-75 दिन)"},
                "guidance": {
                    "en": ["Avoid late nitrogen top-dressing; monitor micronutrient foliage health."],
                    "mr": ["उशिरा अतिरिक्त नत्र देऊ नका; सूक्ष्मअन्नद्रव्यांची कमतरता तपासा."],
                    "hi": ["देर से अतिरिक्त नाइट्रोजन न दें; सूक्ष्म पोषक तत्वों की कमी की जांच करें।"],
                },
            },
        },
    },
}

REGIONAL_MAHARASHTRA_BASELINES: Dict[str, Dict[str, Any]] = {
    "black_cotton": {
        "typical_soil_class": "Deep to Medium Black Vertisol (Regur)",
        "typical_ph_range": "7.5 - 8.4 (Slightly to moderately alkaline)",
        "common_regional_deficiencies": ["Nitrogen (N)", "Organic Carbon (OC)", "Zinc (Zn)", "Iron (Fe)"],
        "note": "Regional MPKV soil survey baseline only — NOT a field measurement. Upload your Soil Health Card for plot-accurate values.",
    },
    "red_soil": {
        "typical_soil_class": "Red / Lateritic Alfisol (Konkan / Western Ghats)",
        "typical_ph_range": "5.2 - 6.4 (Acidic to slightly acidic)",
        "common_regional_deficiencies": ["Phosphorus (P)", "Calcium", "Boron (B)", "Organic Carbon (OC)"],
        "note": "Regional MPKV/BSKKV survey baseline only — NOT a field measurement.",
    },
    "loamy": {
        "typical_soil_class": "Alluvial / Medium Loamy Soil",
        "typical_ph_range": "6.6 - 7.8",
        "common_regional_deficiencies": ["Nitrogen (N)", "Zinc (Zn)", "Sulphur (S)"],
        "note": "Regional baseline only — NOT a field measurement.",
    },
}


class SoilIntelligenceService:
    """Soil Health Card parser, ICAR/MPKV threshold evaluator, and stage nutrient advisor."""

    # Regex patterns covering English and common Marathi/Hindi Soil Health Card labels
    FIELD_PATTERNS: Dict[str, List[re.Pattern]] = {
        "ph": [
            re.compile(r"(?:soil\s*)?p\s*h\s*(?:\([^)]*\))?\s*[:=\-]?\s*(\d+(?:\.\d+)?)", re.IGNORECASE),
            re.compile(r"सामू\s*(?:\([^)]*\))?\s*[:=\-]?\s*(\d+(?:\.\d+)?)", re.UNICODE),
        ],
        "ec_ds_m": [
            re.compile(r"(?:electrical\s*conductivity|\bec\b)\s*(?:\([^)]*\))?\s*[:=\-]?\s*(\d+(?:\.\d+)?)", re.IGNORECASE),
            re.compile(r"क्षारता\s*[:=\-]?\s*(\d+(?:\.\d+)?)", re.UNICODE),
        ],
        "organic_carbon_pct": [
            re.compile(r"(?:organic\s*carbon|\boc\b)\s*(?:\([^)]*\))?\s*[:=\-]?\s*(\d+(?:\.\d+)?)", re.IGNORECASE),
            re.compile(r"सेंद्रिय\s*कर्ब\s*[:=\-]?\s*(\d+(?:\.\d+)?)", re.UNICODE),
        ],
        "nitrogen_kg_ha": [
            re.compile(r"(?:available\s*)?(?:nitrogen|\bn\b)\s*(?:\(kg/ha\)|kg/ha)?\s*[:=\-]?\s*(\d+(?:\.\d+)?)", re.IGNORECASE),
            re.compile(r"नत्र\s*(?:\([^)]*\))?\s*[:=\-]?\s*(\d+(?:\.\d+)?)", re.UNICODE),
        ],
        "phosphorus_kg_ha": [
            re.compile(r"(?:available\s*)?(?:phosphorus|phosphorous|p2o5|\bp\b)\s*(?:\(kg/ha\)|kg/ha)?\s*[:=\-]?\s*(\d+(?:\.\d+)?)", re.IGNORECASE),
            re.compile(r"स्फुरद\s*(?:\([^)]*\))?\s*[:=\-]?\s*(\d+(?:\.\d+)?)", re.UNICODE),
        ],
        "potassium_kg_ha": [
            re.compile(r"(?:available\s*)?(?:potassium|potash|k2o|\bk\b)\s*(?:\(kg/ha\)|kg/ha)?\s*[:=\-]?\s*(\d+(?:\.\d+)?)", re.IGNORECASE),
            re.compile(r"पालाश\s*(?:\([^)]*\))?\s*[:=\-]?\s*(\d+(?:\.\d+)?)", re.UNICODE),
        ],
        "zinc_ppm": [
            re.compile(r"(?:dtpa\s*)?(?:zinc|\bzn\b)\s*(?:\(ppm\)|ppm|\(mg/kg\))?\s*[:=\-]?\s*(\d+(?:\.\d+)?)", re.IGNORECASE),
            re.compile(r"जस्त\s*[:=\-]?\s*(\d+(?:\.\d+)?)", re.UNICODE),
        ],
        "iron_ppm": [
            re.compile(r"(?:dtpa\s*)?(?:iron|\bfe\b)\s*(?:\(ppm\)|ppm|\(mg/kg\))?\s*[:=\-]?\s*(\d+(?:\.\d+)?)", re.IGNORECASE),
            re.compile(r"लोह\s*[:=\-]?\s*(\d+(?:\.\d+)?)", re.UNICODE),
        ],
        "boron_ppm": [
            re.compile(r"(?:hot[- ]water\s*)?(?:boron|\bb\b)\s*(?:\(ppm\)|ppm|\(mg/kg\))?\s*[:=\-]?\s*(\d+(?:\.\d+)?)", re.IGNORECASE),
            re.compile(r"बोरॉन\s*[:=\-]?\s*(\d+(?:\.\d+)?)", re.UNICODE),
        ],
        "sulphur_ppm": [
            re.compile(r"(?:available\s*)?(?:sulphur|sulfur|\bs\b)\s*(?:\(ppm\)|ppm|\(mg/kg\))?\s*[:=\-]?\s*(\d+(?:\.\d+)?)", re.IGNORECASE),
            re.compile(r"गंधक\s*[:=\-]?\s*(\d+(?:\.\d+)?)", re.UNICODE),
        ],
        "manganese_ppm": [
            re.compile(r"(?:dtpa\s*)?(?:manganese|\bmn\b)\s*(?:\(ppm\)|ppm|\(mg/kg\))?\s*[:=\-]?\s*(\d+(?:\.\d+)?)", re.IGNORECASE),
        ],
        "copper_ppm": [
            re.compile(r"(?:dtpa\s*)?(?:copper|\bcu\b)\s*(?:\(ppm\)|ppm|\(mg/kg\))?\s*[:=\-]?\s*(\d+(?:\.\d+)?)", re.IGNORECASE),
        ],
        "soil_moisture_pct": [
            re.compile(r"(?:soil\s*)?moisture\s*(?:\(%\)|%)?\s*[:=\-]?\s*(\d+(?:\.\d+)?)", re.IGNORECASE),
        ],
    }

    SOIL_TYPE_PATTERNS: List[Tuple[re.Pattern, str]] = [
        (re.compile(r"black\s*cotton|medium\s*black|heavy\s*black|vertisol|काळी\s*जमीन", re.IGNORECASE), "black_cotton"),
        (re.compile(r"sandy\s*loam|हलकी\s*जमीन", re.IGNORECASE), "sandy_loam"),
        (re.compile(r"clay\s*loam", re.IGNORECASE), "clay_loam"),
        (re.compile(r"red\s*soil|तांबडी\s*जमीन", re.IGNORECASE), "red_soil"),
        (re.compile(r"laterite|जांभी\s*जमीन", re.IGNORECASE), "laterite"),
        (re.compile(r"loamy|alluvial|मध्यम\s*जमीन", re.IGNORECASE), "loamy"),
    ]

    def extract_text_from_upload(self, content: bytes, filename: str) -> str:
        """Extracts plain text from uploaded Soil Health Card PDF or text bytes."""
        lower_name = (filename or "").lower()
        if lower_name.endswith(".pdf") or content[:4] == b"%PDF":
            if not PYPDF_AVAILABLE:
                raise RuntimeError("pypdf is required to parse PDF soil reports.")
            reader = pypdf.PdfReader(io.BytesIO(content))
            pages = [(page.extract_text() or "") for page in reader.pages]
            return "\n".join(pages).strip()

        try:
            return content.decode("utf-8").strip()
        except UnicodeDecodeError:
            return content.decode("latin-1", errors="replace").strip()

    def parse_soil_report_text(self, text: str) -> Dict[str, Any]:
        """
        Parses numeric soil test metrics and soil type from extracted report text.
        Absent parameters remain None (never guessed or invented).
        """
        parsed: Dict[str, Any] = {defn["key"]: None for defn in PARAMETER_DEFINITIONS}
        parsed["soil_type"] = None

        if not text:
            return parsed

        # Normalize Devanagari digits if present
        dev_to_ascii = str.maketrans("०१२३४५६७८९", "0123456789")
        normalized = text.translate(dev_to_ascii)

        for key, patterns in self.FIELD_PATTERNS.items():
            for pat in patterns:
                match = pat.search(normalized)
                if match:
                    try:
                        val = float(match.group(1))
                        # Sanity bounds check per parameter so stray page numbers aren't parsed as pH=45
                        if key == "ph" and not (0.0 <= val <= 14.0):
                            continue
                        if key == "soil_moisture_pct" and not (0.0 <= val <= 100.0):
                            continue
                        parsed[key] = round(val, 3)
                        break
                    except ValueError:
                        continue

        for pat, canonical_type in self.SOIL_TYPE_PATTERNS:
            if pat.search(normalized):
                parsed["soil_type"] = canonical_type
                break

        return parsed

    def analyze_soil(
        self,
        request: SoilAnalysisRequest,
        db: Optional[Session] = None,
        user_id: Optional[int] = None,
        raw_report_filename: Optional[str] = None,
        raw_extracted_text: Optional[str] = None,
    ) -> SoilAnalysisResponse:
        """
        Evaluates all provided soil parameters against ICAR/MPKV thresholds,
        marks missing parameters explicitly as NOT_MEASURED, generates stage-specific
        advice, and optionally persists a SoilReport row.
        """
        crop_clean = (request.crop_name or "sugarcane").strip().lower()
        unsupported_crop_notice = None
        if crop_clean not in CROP_STAGE_PACKAGES:
            unsupported_crop_notice = (
                f"Crop '{crop_clean}' does not have a dedicated ICAR/MPKV stage package; "
                "using general Maharashtra baseline nutrient thresholds."
            )
            crop_clean = "sugarcane"

        stage_clean = self._normalize_stage(crop_clean, request.growth_stage)
        source_type = (request.source_type or "farmer_reported").strip().lower()
        if source_type not in ("measured_lab_report", "farmer_reported", "estimated_regional"):
            source_type = "farmer_reported"

        evaluations: List[SoilParameterEvaluation] = []
        measured_params: List[str] = []
        unmeasured_params: List[str] = []

        for defn in PARAMETER_DEFINITIONS:
            key = defn["key"]
            val = getattr(request, key, None)
            if val is None:
                unmeasured_params.append(key)
                evaluations.append(
                    SoilParameterEvaluation(
                        parameter=key,
                        label=defn["label"],
                        value=None,
                        unit=defn["unit"],
                        status=SoilParameterStatus.NOT_MEASURED,
                        provenance="not_measured",
                        is_measured=False,
                        is_estimated=False,
                        reference_range=defn["ref_range"],
                        interpretation={
                            "en": "Not measured in provided soil report. No value has been assumed or fabricated.",
                            "mr": "दिलेल्या माती परीक्षण अहवालात ही नोंद उपलब्ध नाही. कोणतेही मूल्य अंदाजाने धरलेले नाही.",
                            "hi": "दिए गए मृदा रिपोर्ट में यह पैरामीटर मापा नहीं गया है। कोई अनुमानित मान नहीं जोड़ा गया है।",
                        },
                        corrective_action=None,
                    )
                )
            else:
                measured_params.append(key)
                status, interp, action = self._evaluate_parameter(key, float(val))
                is_est = source_type == "estimated_regional"
                evaluations.append(
                    SoilParameterEvaluation(
                        parameter=key,
                        label=defn["label"],
                        value=round(float(val), 3),
                        unit=defn["unit"],
                        status=status,
                        provenance=source_type,
                        is_measured=not is_est,
                        is_estimated=is_est,
                        reference_range=defn["ref_range"],
                        interpretation=interp,
                        corrective_action=action,
                    )
                )

        # Optional separate regional baseline context (never mixed into measured values)
        regional_context = None
        soil_type_key = (request.soil_type or "").strip().lower()
        if soil_type_key in REGIONAL_MAHARASHTRA_BASELINES:
            regional_context = {
                "provenance": "estimated_regional",
                "soil_type": soil_type_key,
                **REGIONAL_MAHARASHTRA_BASELINES[soil_type_key],
            }
        elif request.district:
            regional_context = {
                "provenance": "estimated_regional",
                "district": request.district,
                **REGIONAL_MAHARASHTRA_BASELINES["black_cotton"],
            }

        stage_rec = self._build_stage_recommendations(crop_clean, stage_clean, evaluations)
        summary = self._build_overall_summary(crop_clean, measured_params, unmeasured_params, evaluations)
        honesty_notice = self._build_data_honesty_notice(measured_params, unmeasured_params, source_type)
        if unsupported_crop_notice:
            honesty_notice = f"{unsupported_crop_notice} {honesty_notice}"

        report_id: Optional[int] = None
        created_at: Optional[datetime] = datetime.now(timezone.utc)

        if request.save_report and db is not None:
            report = SoilReport(
                user_id=user_id,
                farm_id=request.farm_id,
                crop_name=crop_clean,
                growth_stage=stage_clean,
                soil_type=request.soil_type,
                ph=request.ph,
                ec_ds_m=request.ec_ds_m,
                organic_carbon_pct=request.organic_carbon_pct,
                nitrogen_kg_ha=request.nitrogen_kg_ha,
                phosphorus_kg_ha=request.phosphorus_kg_ha,
                potassium_kg_ha=request.potassium_kg_ha,
                zinc_ppm=request.zinc_ppm,
                iron_ppm=request.iron_ppm,
                boron_ppm=request.boron_ppm,
                sulphur_ppm=request.sulphur_ppm,
                manganese_ppm=request.manganese_ppm,
                copper_ppm=request.copper_ppm,
                soil_moisture_pct=request.soil_moisture_pct,
                source_type=source_type,
                measured_parameters=measured_params,
                raw_report_filename=raw_report_filename,
                raw_extracted_text=raw_extracted_text,
                measured_at=request.measured_at,
            )
            db.add(report)
            db.commit()
            db.refresh(report)
            report_id = report.id
            created_at = report.created_at

        return SoilAnalysisResponse(
            report_id=report_id,
            crop_name=crop_clean,
            growth_stage=stage_clean,
            soil_type=request.soil_type,
            source_type=source_type,
            measured_parameters=measured_params,
            unmeasured_parameters=unmeasured_params,
            parameter_evaluations=evaluations,
            regional_baseline_context=regional_context,
            stage_recommendations=stage_rec,
            overall_soil_health_summary=summary,
            data_honesty_notice=honesty_notice,
            citations=SOIL_CITATIONS,
            created_at=created_at,
        )

    def _evaluate_parameter(
        self, key: str, val: float
    ) -> Tuple[SoilParameterStatus, Dict[str, str], Optional[Dict[str, str]]]:
        """Classifies a single measured parameter against ICAR Soil Health Card / MPKV standards."""
        if key == "ph":
            if val < 6.5:
                return (
                    SoilParameterStatus.ACIDIC,
                    {
                        "en": f"Acidic soil (pH {val:.2f} < 6.5). Phosphorus fixation and Ca/Mg availability may decline.",
                        "mr": f"आम्लयुक्त जमीन (सामू {val:.2f} < ६.५). स्फुरदची उपलब्धता कमी होऊ शकते.",
                        "hi": f"अम्लीय मिट्टी (pH {val:.2f} < 6.5)। फास्फोरस की उपलब्धता कम हो सकती है।",
                    },
                    {
                        "en": "Apply agricultural lime / dolomite based on lime-requirement test and incorporate FYM.",
                        "mr": "माती परीक्षणानुसार कृषी चुना / डोलोमाइट व सेंद्रिय खत वापरावे.",
                        "hi": "मृदा परीक्षण के अनुसार कृषि चूना और गोबर की खाद मिलाएं।",
                    },
                )
            if val > 8.5:
                return (
                    SoilParameterStatus.ALKALINE,
                    {
                        "en": f"Strongly alkaline / sodic soil (pH {val:.2f} > 8.5). Micronutrients (Zn, Fe) get locked up.",
                        "mr": f"अति चोपण / अल्कधर्मी जमीन (सामू {val:.2f} > ८.५). जस्त व लोह उपलब्धता घटते.",
                        "hi": f"क्षारीय मिट्टी (pH {val:.2f} > 8.5)। जिंक और लोहे की कमी हो सकती है।",
                    },
                    {
                        "en": "Apply Gypsum based on gypsum requirement + 10-15 t/ha FYM / pressmud compost + green manuring (Dhaincha).",
                        "mr": "जिप्सम आवश्यकतेनुसार जिप्सम + १०-१५ टन शेणखत / प्रेसमड आणि ताग/धैंचा हिरवळीचे खत गाडावे.",
                        "hi": "जिप्सम के साथ गोबर की खाद / प्रेसमड और ढैंचा हरी खाद का उपयोग करें।",
                    },
                )
            if val > 7.5:
                return (
                    SoilParameterStatus.HIGH,
                    {
                        "en": f"Mildly alkaline soil (pH {val:.2f}, 7.5-8.5). Common in Maharashtra black cotton soils.",
                        "mr": f"किंचित अल्कधर्मी जमीन (सामू {val:.2f}, ७.५-८.५).",
                        "hi": f"हल्की क्षारीय मिट्टी (pH {val:.2f}, 7.5-8.5)।",
                    },
                    {
                        "en": "Use elemental sulphur/organic compost to buffer rhizosphere pH and improve micronutrient uptake.",
                        "mr": "सेंद्रिय खते व गंधकाचा वापर करून जमिनीचा सामू संतुलित ठेवावा.",
                        "hi": "जैविक खाद और गंधक का उपयोग कर पीएच संतुलित रखें।",
                    },
                )
            return (
                SoilParameterStatus.OPTIMAL,
                {
                    "en": f"Neutral / Optimal soil pH ({val:.2f}, ideal 6.5-7.5).",
                    "mr": f"उत्तम उदासीन सामू ({val:.2f}, आदर्श ६.५-७.५).",
                    "hi": f"उत्तम और संतुलित पीएच ({val:.2f}, आदर्श 6.5-7.5)।",
                },
                None,
            )

        if key == "ec_ds_m":
            if val > 1.0:
                return (
                    SoilParameterStatus.SALINE,
                    {
                        "en": f"Saline soil (EC {val:.2f} dS/m > 1.0 dS/m). Soluble salts can cause osmotic root stress.",
                        "mr": f"क्षारयुक्त जमीन (EC {val:.2f} dS/m > १.०). मुळांवर क्षारांचा ताण येऊ शकतो.",
                        "hi": f"लवणीय मिट्टी (EC {val:.2f} dS/m > 1.0)। जड़ों पर लवण का तनाव पड़ सकता है।",
                    },
                    {
                        "en": "Improve subsurface drainage, leach excess salts with good-quality irrigation water, and apply FYM/pressmud.",
                        "mr": "निचरा प्रणाली सुधारा, गोड्या पाण्याने क्षार धुऊन काढा आणि सेंद्रिय खत वापरा.",
                        "hi": "जल निकासी सुधारें, साफ पानी से सिंचाई द्वारा लवण बहाएं और जैविक खाद डालें।",
                    },
                )
            return (
                SoilParameterStatus.OPTIMAL,
                {
                    "en": f"Normal non-saline EC ({val:.2f} dS/m <= 1.0).",
                    "mr": f"क्षारता सुरक्षित मर्यादेत ({val:.2f} dS/m <= १.०).",
                    "hi": f"विद्युत चालकता सामान्य सीमा में है ({val:.2f} dS/m <= 1.0)।",
                },
                None,
            )

        # Threshold table: (low_cut, high_cut, low_action, high_note)
        thresholds: Dict[str, Tuple[float, float, Dict[str, str], Dict[str, str]]] = {
            "organic_carbon_pct": (
                0.50,
                0.75,
                {
                    "en": "Incorporate 10-20 t/ha well-rotted FYM/compost, crop residues, or green manure (Sunhemp/Dhaincha).",
                    "mr": "प्रति हेक्टरी १०-२० टन चांगले कुजलेले शेणखत, पाचट किंवा हिरवळीचे खत जमिनीत गाडावे.",
                    "hi": "10-20 टन/हेक्टेयर सड़ी गोबर खाद या हरी खाद (ढैंचा/सनई) मिट्टी में मिलाएं।",
                },
                {
                    "en": "High organic carbon; maintain with periodic compost.",
                    "mr": "सेंद्रिय कर्ब मुबलक आहे.",
                    "hi": "जैविक कार्बन पर्याप्त/उच्च है।",
                },
            ),
            "nitrogen_kg_ha": (
                280.0,
                560.0,
                {
                    "en": "Apply recommended N in split doses per crop stage + Azotobacter/Azospirillum bio-fertilizer.",
                    "mr": "पिकाच्या अवस्थेनुसार नत्राची मात्रा विभागून द्या व अ‍ॅझोटोबॅक्टर जिवाणू खत वापरा.",
                    "hi": "फसल की अवस्था के अनुसार नाइट्रोजन की मात्रा किस्तों में दें और जैव उर्वरक मिलाएं।",
                },
                {
                    "en": "Nitrogen is high; avoid excess urea to prevent succulent growth and foliar disease susceptibility.",
                    "mr": "नत्राचे प्रमाण जास्त आहे; युरियाचा अतिरिक्त वापर टाळावा.",
                    "hi": "नाइट्रोजन अधिक है; अत्यधिक यूरिया न डालें।",
                },
            ),
            "phosphorus_kg_ha": (
                10.0,
                25.0,
                {
                    "en": "Apply basal SSP/DAP per MPKV dose along with PSB (Phosphate Solubilizing Bacteria) @ 5 kg/ha.",
                    "mr": "लागवडीवेळी शिफारशीत स्फुरद खतासोबत पीएसबी जिवाणू खत ५ किलो/हे. वापरावे.",
                    "hi": "आधार खुराक में फास्फोरस उर्वरक के साथ पीएसबी (PSB) 5 किग्रा/हे. का प्रयोग करें।",
                },
                {
                    "en": "Phosphorus is high; reduce basal P dose by 25% to avoid Zn lock-up.",
                    "mr": "स्फुरद जास्त आहे; जस्ताची कमतरता टाळण्यासाठी स्फुरद मात्रा २५% कमी करावी.",
                    "hi": "फास्फोरस अधिक है; जिंक की कमी से बचने हेतु फास्फोरस 25% कम करें।",
                },
            ),
            "potassium_kg_ha": (
                120.0,
                280.0,
                {
                    "en": "Supplement MOP (Muriate of Potash) or SOP (00:00:50) to improve crop water balance and disease tolerance.",
                    "mr": "पालाश (MOP किंवा ००:००:५०) ची मात्रा द्या जेणेकरून पिकाची रोगप्रतिकारक शक्ती वाढेल.",
                    "hi": "पोटाश (MOP या 00:00:50) दें जिससे फसल की रोग प्रतिरोधक क्षमता बढ़े।",
                },
                {
                    "en": "Potassium is high; follow maintenance dose only.",
                    "mr": "पालाश भरपूर आहे; केवळ संतुलित मात्रा ठेवा.",
                    "hi": "पोटाश पर्याप्त/उच्च है।",
                },
            ),
            "zinc_ppm": (
                0.6,
                1.2,
                {
                    "en": "Apply Zinc Sulphate (ZnSO4) @ 20-25 kg/ha soil application or 0.5% foliar spray (5 g/L).",
                    "mr": "जमिनीतून झिंक सल्फेट २०-२५ किलो/हे. द्यावे किंवा ०.५% (५ ग्रॅम/लिटर) फवारणी करावी.",
                    "hi": "मिट्टी में जिंक सल्फेट 20-25 किग्रा/हे. डालें या 0.5% (5 ग्राम/लीटर) का छिड़काव करें।",
                },
                {
                    "en": "Zinc is sufficient; skip extra ZnSO4 application.",
                    "mr": "जस्त पुरेसे आहे; अतिरिक्त मात्रा टाळा.",
                    "hi": "जिंक पर्याप्त है।",
                },
            ),
            "iron_ppm": (
                4.5,
                10.0,
                {
                    "en": "Apply Ferrous Sulphate (FeSO4) @ 25 kg/ha with FYM or 0.5% chelated Fe foliar spray.",
                    "mr": "शेणखतातून फेरस सल्फेट २५ किलो/हे. द्यावे किंवा चिलेटेड लोहाची ०.५% फवारणी करावी.",
                    "hi": "गोबर खाद के साथ फेरस सल्फेट 25 किग्रा/हे. डालें या 0.5% छिड़काव करें।",
                },
                {
                    "en": "Iron level is adequate/high.",
                    "mr": "लोहाचे प्रमाण पुरेसे आहे.",
                    "hi": "लोहे की मात्रा पर्याप्त है।",
                },
            ),
            "boron_ppm": (
                0.5,
                1.0,
                {
                    "en": "Apply Borax @ 5-10 kg/ha in soil or Solubor @ 1-1.5 g/L foliar spray during pre-flowering.",
                    "mr": "मातीतून बोरॅक्स ५-१० किलो/हे. किंवा फुलोऱ्यापूर्वी सोल्यूबोर १-१.५ ग्रॅम/लिटर फवारावे.",
                    "hi": "मिट्टी में बोरेक्स 5-10 किग्रा/हे. या फूल आने से पहले 1-1.5 ग्राम/लीटर छिड़काव करें।",
                },
                {
                    "en": "Boron is high; avoid excess boron to prevent leaf-tip toxicity.",
                    "mr": "बोरॉन जास्त आहे; अतिरिक्त वापर टाळा (पाने करपू शकतात).",
                    "hi": "बोरॉन अधिक है; अतिरिक्त उपयोग से बचें।",
                },
            ),
            "sulphur_ppm": (
                10.0,
                20.0,
                {
                    "en": "Apply Elemental Sulphur or Bentonite Sulphur @ 20-30 kg/ha (critical for onion pungency & cane juice).",
                    "mr": "प्रति हेक्टरी २०-३० किलो गंधक (सल्फर) द्यावे.",
                    "hi": "20-30 किग्रा/हेक्टेयर सल्फर (गंधक) का प्रयोग करें।",
                },
                {
                    "en": "Sulphur is adequate/high.",
                    "mr": "गंधक प्रमाण पुरेसे आहे.",
                    "hi": "सल्फर पर्याप्त है।",
                },
            ),
            "manganese_ppm": (
                2.0,
                5.0,
                {
                    "en": "Apply Manganese Sulphate @ 10 kg/ha or 0.3% foliar spray.",
                    "mr": "मँगनीज सल्फेट १० किलो/हे. किंवा ०.३% फवारणी करावी.",
                    "hi": "मैंगनीज सल्फेट 10 किग्रा/हे. या 0.3% छिड़काव करें।",
                },
                {
                    "en": "Manganese is sufficient.",
                    "mr": "मँगनीज पुरेसे आहे.",
                    "hi": "मैंगनीज पर्याप्त है।",
                },
            ),
            "copper_ppm": (
                0.2,
                1.0,
                {
                    "en": "Apply Copper Sulphate @ 5 kg/ha with compost if deficiency symptoms appear.",
                    "mr": "कमतरता असल्यास कॉपर सल्फेट ५ किलो/हे. शेणखतासोबत द्यावे.",
                    "hi": "कमी होने पर कॉपर सल्फेट 5 किग्रा/हे. गोबर की खाद के साथ दें।",
                },
                {
                    "en": "Copper is sufficient/high.",
                    "mr": "तांब्याचे प्रमाण पुरेसे आहे.",
                    "hi": "कॉपर पर्याप्त है।",
                },
            ),
            "soil_moisture_pct": (
                15.0,
                35.0,
                {
                    "en": "Low root-zone moisture; schedule light drip/furrow irrigation before nutrient application.",
                    "mr": "जमिनीतील ओलावा कमी आहे; खते देण्यापूर्वी हलके पाणी द्यावे.",
                    "hi": "मिट्टी में नमी कम है; खाद देने से पहले हल्की सिंचाई करें।",
                },
                {
                    "en": "High soil moisture; ensure surface drainage before field operations.",
                    "mr": "जमिनीत जास्त ओलावा आहे; निचऱ्याची काळजी घ्या.",
                    "hi": "मिट्टी में नमी अधिक है; जल निकासी सुनिश्चित करें।",
                },
            ),
        }

        low_cut, high_cut, low_action, high_note = thresholds[key]
        if val < low_cut:
            return (
                SoilParameterStatus.LOW,
                {
                    "en": f"Low ({val:.2f} < {low_cut}). Below ICAR Soil Health Card critical limit.",
                    "mr": f"कमी प्रमाण ({val:.2f} < {low_cut}). ICAR मानकानुसार कमतरता आहे.",
                    "hi": f"कम स्तर ({val:.2f} < {low_cut})। ICAR मानक के अनुसार कमी है।",
                },
                low_action,
            )
        if val > high_cut:
            return (
                SoilParameterStatus.HIGH,
                {
                    "en": f"High ({val:.2f} > {high_cut}). Above standard ICAR medium range.",
                    "mr": f"जास्त प्रमाण ({val:.2f} > {high_cut}).",
                    "hi": f"अधिक स्तर ({val:.2f} > {high_cut})।",
                },
                high_note,
            )
        return (
            SoilParameterStatus.OPTIMAL,
            {
                "en": f"Optimal / Medium ({val:.2f}, within ICAR range {low_cut}-{high_cut}).",
                "mr": f"मध्यम व उत्तम प्रमाण ({val:.2f}, ICAR मर्यादा {low_cut}-{high_cut}).",
                "hi": f"उत्तम / मध्यम स्तर ({val:.2f}, ICAR सीमा {low_cut}-{high_cut})।",
            },
            None,
        )

    def _normalize_stage(self, crop_name: str, growth_stage: Optional[str]) -> str:
        raw = (growth_stage or "").strip().lower().replace(" ", "_")
        stages = CROP_STAGE_PACKAGES[crop_name]["stages"]
        if raw in stages:
            return raw
        aliases = {
            "seedling": "germination",
            "planting": "germination",
            "transplanting": "germination",
            "flowering": "flowering_fruiting" if crop_name == "tomato" else "vegetative",
            "fruiting": "flowering_fruiting" if crop_name == "tomato" else "grand_growth",
            "bulbing": "bulb_development" if crop_name == "onion" else "grand_growth",
            "ripening": "maturity",
            "harvest": "maturity",
        }
        mapped = aliases.get(raw)
        if mapped and mapped in stages:
            return mapped
        if crop_name == "sugarcane":
            return "grand_growth"
        if crop_name == "tomato":
            return "flowering_fruiting"
        return "vegetative"

    def _build_stage_recommendations(
        self,
        crop_name: str,
        stage_name: str,
        evaluations: List[SoilParameterEvaluation],
    ) -> StageNutrientRecommendation:
        pkg = CROP_STAGE_PACKAGES[crop_name]
        stage_data = pkg["stages"][stage_name]

        guidance = {lang: list(stage_data["guidance"][lang]) for lang in ("en", "mr", "hi")}
        micro_advice: Dict[str, List[str]] = {"en": [], "mr": [], "hi": []}
        amendment_advice: Dict[str, List[str]] = {"en": [], "mr": [], "hi": []}

        eval_map = {e.parameter: e for e in evaluations}

        # Dynamic adjustments based strictly on measured parameters
        for macro_key, macro_name in [
            ("nitrogen_kg_ha", ("Nitrogen", "नत्र", "नाइट्रोजन")),
            ("phosphorus_kg_ha", ("Phosphorus", "स्फुरद", "फास्फोरस")),
            ("potassium_kg_ha", ("Potassium", "पालाश", "पोटाश")),
        ]:
            ev = eval_map.get(macro_key)
            if ev and ev.is_measured and ev.status == SoilParameterStatus.LOW and ev.corrective_action:
                guidance["en"].append(f"Measured {macro_name[0]} is LOW ({ev.value} {ev.unit}): {ev.corrective_action['en']}")
                guidance["mr"].append(f"मोजलेले {macro_name[1]} कमी ({ev.value} {ev.unit}) आहे: {ev.corrective_action['mr']}")
                guidance["hi"].append(f"मापा गया {macro_name[2]} कम ({ev.value} {ev.unit}) है: {ev.corrective_action['hi']}")
            elif ev and ev.is_measured and ev.status == SoilParameterStatus.HIGH and ev.corrective_action:
                guidance["en"].append(f"Measured {macro_name[0]} is HIGH ({ev.value} {ev.unit}): {ev.corrective_action['en']}")
                guidance["mr"].append(f"मोजलेले {macro_name[1]} जास्त ({ev.value} {ev.unit}) आहे: {ev.corrective_action['mr']}")
                guidance["hi"].append(f"मापा गया {macro_name[2]} अधिक ({ev.value} {ev.unit}) है: {ev.corrective_action['hi']}")

        for micro_key in ("zinc_ppm", "iron_ppm", "boron_ppm", "sulphur_ppm", "manganese_ppm", "copper_ppm"):
            ev = eval_map.get(micro_key)
            if ev and ev.is_measured and ev.status == SoilParameterStatus.LOW and ev.corrective_action:
                micro_advice["en"].append(f"{ev.label['en']} ({ev.value} ppm): {ev.corrective_action['en']}")
                micro_advice["mr"].append(f"{ev.label['mr']} ({ev.value} ppm): {ev.corrective_action['mr']}")
                micro_advice["hi"].append(f"{ev.label['hi']} ({ev.value} ppm): {ev.corrective_action['hi']}")

        if not micro_advice["en"]:
            micro_advice["en"].append("No measured micronutrient deficiencies detected; apply foliar micronutrients only after Soil Health Card verification.")
            micro_advice["mr"].append("मोजलेल्या सूक्ष्मअन्नद्रव्यांची कमतरता आढळली नाही; माती परीक्षणानुसारच सूक्ष्मअन्नद्रव्ये वापरावीत.")
            micro_advice["hi"].append("मापे गए सूक्ष्म पोषक तत्वों की कोई कमी नहीं पाई गई; मृदा कार्ड के अनुसार ही उपयोग करें।")

        for amend_key in ("ph", "ec_ds_m", "organic_carbon_pct"):
            ev = eval_map.get(amend_key)
            if ev and ev.is_measured and ev.status != SoilParameterStatus.OPTIMAL and ev.corrective_action:
                amendment_advice["en"].append(f"{ev.label['en']} ({ev.value}): {ev.corrective_action['en']}")
                amendment_advice["mr"].append(f"{ev.label['mr']} ({ev.value}): {ev.corrective_action['mr']}")
                amendment_advice["hi"].append(f"{ev.label['hi']} ({ev.value}): {ev.corrective_action['hi']}")

        if not amendment_advice["en"]:
            amendment_advice["en"].append("Maintain soil organic matter with 10-20 t/ha well-rotted FYM/compost prior to planting.")
            amendment_advice["mr"].append("लागवडीपूर्वी १०-२० टन चांगले कुजलेले शेणखत किंवा कंपोस्ट खत जमिनीत मिसळावे.")
            amendment_advice["hi"].append("बुवाई से पहले 10-20 टन/हे. सड़ी हुई गोबर की खाद या कम्पोस्ट मिलाएं।")

        has_any_measured = any(e.is_measured for e in evaluations)
        npk_out = pkg["npk_total"] if has_any_measured else "Not prescribed (measured soil report values required)"
        if not has_any_measured:
            guidance["en"] = [
                "Exact fertilizer quantities are withheld until measured soil test values (pH, EC, N, P, K) are provided."
            ]
            guidance["mr"] = [
                "माती तपासणीची मोजलेली मूल्ये (सामू, N, P, K) दिल्याशिवाय अचूक खत मात्रा सुचवली जात नाही."
            ]
            guidance["hi"] = [
                "मिट्टी जांच के मापे गए मान (pH, N, P, K) दिए बिना सटीक उर्वरक मात्रा निर्धारित नहीं की जाती।"
            ]

        return StageNutrientRecommendation(
            crop_name=crop_name,
            growth_stage=stage_name,
            stage_label=stage_data["label"],
            recommended_npk_ratio=npk_out,
            nutrient_guidance=guidance,
            micronutrient_advice=micro_advice,
            amendment_advice=amendment_advice,
        )

    def _build_overall_summary(
        self,
        crop_name: str,
        measured: List[str],
        unmeasured: List[str],
        evaluations: List[SoilParameterEvaluation],
    ) -> Dict[str, str]:
        issues = [e for e in evaluations if e.is_measured and e.status not in (SoilParameterStatus.OPTIMAL, SoilParameterStatus.NOT_MEASURED)]
        if not measured:
            return {
                "en": f"No measured soil parameters were supplied for {crop_name}. Showing ICAR/MPKV stage guidance only without fabricated soil scores.",
                "mr": f"{crop_name} पिकासाठी कोणतेही मोजलेले माती घटक दिलेले नाहीत. केवळ ICAR/MPKV अवस्थानिहाय सल्ला दाखवला आहे.",
                "hi": f"{crop_name} फसल के लिए कोई मापा गया मृदा मान नहीं दिया गया। केवल ICAR/MPKV चरण सलाह दिखाई गई है।",
            }
        issue_names_en = ", ".join(e.label["en"] for e in issues) or "None"
        return {
            "en": f"Evaluated {len(measured)} measured parameter(s) ({len(unmeasured)} not measured) for {crop_name}. Attention needed for: {issue_names_en}.",
            "mr": f"{crop_name} साठी {len(measured)} मोजलेल्या घटकांचे परीक्षण केले ({len(unmeasured)} घटक मोजलेले नाहीत). सुधारणेची गरज: {len(issues)} घटक.",
            "hi": f"{crop_name} के लिए {len(measured)} मापे गए मानकों का मूल्यांकन किया गया ({len(unmeasured)} अमापित)। सुधार आवश्यक: {len(issues)} मानक।",
        }

    def _build_data_honesty_notice(
        self, measured: List[str], unmeasured: List[str], source_type: str
    ) -> Dict[str, str]:
        return {
            "en": (
                f"Measurement Transparency: {len(measured)} parameter(s) originate from '{source_type}'. "
                f"{len(unmeasured)} parameter(s) are explicitly marked NOT_MEASURED and were NOT fabricated."
            ),
            "mr": (
                f"माहिती पारदर्शकता: {len(measured)} घटक '{source_type}' स्त्रोतावर आधारित आहेत. "
                f"उर्वरित {len(unmeasured)} घटक NOT_MEASURED (मोजलेले नाहीत) असे दर्शवले असून कोणताही अंदाज धरलेला नाही."
            ),
            "hi": (
                f"डेटा पारदर्शिता: {len(measured)} पैरामीटर '{source_type}' से प्राप्त हैं। "
                f"{len(unmeasured)} पैरामीटर स्पष्ट रूप से NOT_MEASURED चिह्नित हैं और कोई मान काल्पनिक नहीं है।"
            ),
        }


soil_service = SoilIntelligenceService()
