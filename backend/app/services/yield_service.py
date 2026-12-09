"""
PikVaidya AI — Crop Production & Yield Intelligence Engine (Section 10)
======================================================================
Provides evidence-grounded Maharashtra crop yield estimation ranges,
transparent agronomic adjustment factors, stage-wise management schedules,
irrigation/nutrient/monitoring reminders, and harvest readiness guidance
in English (en), Marathi (mr), and Hindi (hi).

Guiding Principles:
- Never return deterministic single-point yield promises: always return
  (min, expected, max) ranges with explicit assumptions and uncertainty notes.
- Always attach a strict non-guarantee disclaimer.
"""

from typing import Any, Dict, List, Optional, Tuple
from app.schemas.yield_economics import (
    YieldAdjustmentFactor,
    YieldEstimateRequest,
    YieldEstimateResponse,
)


SUPPORTED_CROPS = ("sugarcane", "tomato", "onion", "soybean")

# Baseline Maharashtra agronomic yield benchmarks (tonnes / acre)
CROP_YIELD_BASELINES: Dict[str, Dict[str, Any]] = {
    "sugarcane": {
        "min": 35.0,
        "expected": 45.0,
        "max": 55.0,
        "unit": "tonnes/acre",
        "source": "ICAR-SBI / VSI Maharashtra Suru-Adsali benchmark (35-55 tonnes/acre)",
        "default_stage": "grand_growth",
        "high_yield_varieties": {"co 86032", "com 0265", "ms 10001", "co 94012", "vsi 08005"},
        "optimal_soils": {"black_cotton", "medium_black", "medium_loam", "clay_loam", "deep_black"},
        "marginal_soils": {"sandy", "saline_alkaline", "shallow_murum"},
    },
    "tomato": {
        "min": 12.0,
        "expected": 17.0,
        "max": 22.0,
        "unit": "tonnes/acre",
        "source": "ICAR-IIHR / MPKV Rahuri Maharashtra open-field benchmark (12-22 tonnes/acre)",
        "default_stage": "flowering",
        "high_yield_varieties": {"abhinav", "arka rakshak", "saaho", "phule raja", "namdhari 585"},
        "optimal_soils": {"medium_loam", "sandy_loam", "red_loam", "clay_loam", "black_cotton"},
        "marginal_soils": {"saline_alkaline", "heavy_waterlogged", "shallow_murum"},
    },
    "onion": {
        "min": 8.0,
        "expected": 11.5,
        "max": 15.0,
        "unit": "tonnes/acre",
        "source": "ICAR-DOGR Rajgurunagar Maharashtra Kharif/Rabi benchmark (8-15 tonnes/acre)",
        "default_stage": "bulking",
        "high_yield_varieties": {"n-53", "bhima super", "bhima kiran", "bhima shakti", "agrifound light red"},
        "optimal_soils": {"sandy_loam", "medium_loam", "red_loam", "well_drained_loam"},
        "marginal_soils": {"heavy_clay", "saline_alkaline", "waterlogged"},
    },
    "soybean": {
        "min": 0.7,
        "expected": 1.05,
        "max": 1.4,
        "unit": "tonnes/acre",
        "source": "ICAR-IISR / Maharashtra Kharif Soybean benchmark (0.7-1.4 tonnes/acre)",
        "default_stage": "vegetative",
        "high_yield_varieties": {"js 335", "js 93-05", "macs 1188", "phule sangam", "kds 726"},
        "optimal_soils": {"black_cotton", "medium_black", "well_drained_loam", "clay_loam"},
        "marginal_soils": {"waterlogged", "saline_alkaline", "shallow_murum"},
    },
}

IRRIGATION_MULTIPLIERS: Dict[str, Tuple[float, str]] = {
    "drip": (1.10, "Drip fertigation maintains uniform root-zone moisture and improves nutrient uptake (+10%)."),
    "sprinkler": (1.03, "Sprinkler irrigation supports uniform establishment with moderate water efficiency (+3%)."),
    "furrow": (0.98, "Ridge-and-furrow irrigation gives near-baseline moisture availability (-2%)."),
    "flood": (0.92, "Flood irrigation increases percolation loss and root-zone hypoxia/disease risk (-8%)."),
    "rainfed": (0.76, "Rainfed cultivation faces moisture deficit variability across critical stages (-24%)."),
}

WEATHER_STRESS_MULTIPLIERS: Dict[str, Tuple[float, str]] = {
    "none": (1.00, "No acute weather stress reported."),
    "low": (0.98, "Minor weather fluctuations within crop tolerance (-2%)."),
    "mild": (0.94, "Mild thermal or moisture stress slightly depresses assimilation (-6%)."),
    "moderate": (0.84, "Moderate heat, dry spell, or erratic rain stress reduces yield potential (-16%)."),
    "severe": (0.72, "Severe weather stress (heatwave/drought/excess rain) causes major yield penalty (-28%)."),
    "heat": (0.80, "High thermal stress reduces pollen viability and fruit/cane weight (-20%)."),
    "drought": (0.75, "Moisture deficit limits vegetative expansion and bulking/tillering (-25%)."),
    "excess_rain": (0.78, "Excess rainfall / waterlogging impairs root respiration and triggers rot (-22%)."),
}

DISEASE_SEVERITY_MULTIPLIERS: Dict[str, Tuple[float, str]] = {
    "HEALTHY": (1.00, "Healthy foliage with negligible biotic loss."),
    "MILD": (0.92, "Mild disease incidence causing ~8% photosynthetic/stand loss if managed timely."),
    "MODERATE": (0.81, "Moderate disease pressure causing ~19% potential yield reduction."),
    "SEVERE": (0.66, "Severe active disease pressure causing ~34% potential yield loss."),
}

DISEASE_RISK_MULTIPLIERS: Dict[str, Tuple[float, str]] = {
    "none": (1.00, "Negligible environmental disease pressure."),
    "low": (0.99, "Low background disease risk (-1%)."),
    "moderate": (0.94, "Moderate disease-conducive microclimate risk (-6%)."),
    "high": (0.88, "High disease-conducive microclimate requiring preventive protection (-12%)."),
}

NON_GUARANTEE_DISCLAIMER: Dict[str, str] = {
    "en": (
        "Yield Estimate Disclaimer: Figures shown are planning ranges based on Maharashtra agronomic baselines "
        "and provided inputs. Actual harvest yield depends on localized microclimate, timely pest/disease control, "
        "soil heterogeneity, and management execution; yields are estimates and are NEVER guaranteed."
    ),
    "mr": (
        "उत्पादन अंदाज अस्वीकरण: दिलेले उत्पादन आकडे महाराष्ट्र कृषी मानकांवर आधारित अंदाजित श्रेणी आहेत. "
        "प्रत्यक्ष उत्पादन स्थानिक हवामान, वेळेवर कीड-रोग नियंत्रण, जमिनीचा पोत आणि व्यवस्थापनावर अवलंबून असते; "
        "हे आकडे केवळ नियोजनासाठी आहेत आणि कोणतीही उत्पादन हमी दिली जात नाही."
    ),
    "hi": (
        "उपज अनुमान अस्वीकरण: दिखाए गए आंकड़े महाराष्ट्र कृषि मानकों और आपके इनपुट पर आधारित संभावित सीमा हैं। "
        "वास्तविक उपज स्थानीय मौसम, समय पर रोग-कीट प्रबंधन और मिट्टी की स्थिति पर निर्भर करती है; "
        "ये केवल अनुमान हैं और किसी भी उपज की गारंटी नहीं दी जाती है।"
    ),
}

# Stage-specific & crop-specific multilingual knowledge base
CROP_ADVISORY_KB: Dict[str, Dict[str, Any]] = {
    "sugarcane": {
        "stage_guidance": {
            "germination": {
                "en": "Germination & Establishment (0-45 DAP): Ensure gap-free stand, light frequent irrigation, and pre-emergence weed control.",
                "mr": "उगवण अवस्था (०-४५ दिवस): नांग्या भरणे, हलके व नियमित पाणी देणे आणि उगवणपूर्व तण नियंत्रण करावे.",
                "hi": "अंकुरण अवस्था (0-45 दिन): खाली जगह भरें, हल्की नियमित सिंचाई करें और समय पर खरपतवार नियंत्रण करें।",
            },
            "tillering": {
                "en": "Tillering / Formative Stage (45-120 DAP): Critical for millable cane count; apply split nitrogen and perform light earthing-up.",
                "mr": "फुटवा अवस्था (४५-१२० दिवस): ऊस संख्या वाढवण्यासाठी नत्राचा दुसरा हप्ता द्यावा व बाळबांधणी करावी.",
                "hi": "कल्ले निकलने की अवस्था (45-120 दिन): गन्नों की संख्या बढ़ाने के लिए नाइट्रोजन की दूसरी किस्त दें और हल्की मिट्टी चढ़ाएं।",
            },
            "grand_growth": {
                "en": "Grand Growth Stage (120-270 DAP): Peak water & potash demand; maintain propping/detrashing and scout for Red Rot and Rust.",
                "mr": "जोमदार वाढीची अवस्था (१२०-२७० दिवस): पाणी व पालाशची गरज सर्वाधिक असते; पाचट काढणे, बांधणी व लाल कुजव्या/तांबेरा रोगावर लक्ष ठेवा.",
                "hi": "तीव्र बढ़वार अवस्था (120-270 दिन): पानी और पोटाश की सर्वाधिक आवश्यकता होती है; सूखी पत्तियां हटाएं और लाल सड़न रोग की निगरानी करें।",
            },
            "maturity": {
                "en": "Maturity & Ripening (270-360+ DAP): Withhold excess nitrogen and gradually widen irrigation intervals 15-20 days before harvest to raise Brix%.",
                "mr": "पक्वता अवस्था (२७०-३६०+ दिवस): नत्र बंद करावे व तोडणीपूर्वी १५-२० दिवस पाणी हळूहळू कमी करून साखर उतारा (Brix) वाढवावा.",
                "hi": "परिपक्वता अवस्था (270-360+ दिन): नाइट्रोजन बंद करें और कटाई से 15-20 दिन पहले सिंचाई कम करें ताकि शर्करा (Brix) बढ़े।",
            },
        },
        "management_schedule": {
            "en": [
                "0-45 DAP: Sett treatment, gap filling within 30 DAP, and shallow inter-cultivation.",
                "45-120 DAP: Top-dress nitrogen in splits and complete earthing-up (bandhani) before 120 DAP.",
                "120-240 DAP: Lower dry leaf detrashing at 5th & 7th month and propping to prevent lodging.",
                "270-360 DAP: Monitor hand-refractometer Brix (18-20%) before scheduling factory harvest.",
            ],
            "mr": [
                "०-४५ दिवस: बेणे प्रक्रिया, ३० दिवसांत नांग्या भरणे आणि हलकी कोळपणी करावी.",
                "४५-१२० दिवस: नत्राचे हप्ते देऊन १२० दिवसांपूर्वी मोठी बांधणी पूर्ण करावी.",
                "१२०-२४० दिवस: ५व्या व ७व्या महिन्यात पाचट काढून ऊस लोळू नये म्हणून बांधणी करावी.",
                "२७०-३६० दिवस: तोडणीपूर्वी रिफ्रॅक्टोमीटरने ब्रिक्स (१८-२०%) तपासून कारखाना तोडणी नियोजन करावे.",
            ],
            "hi": [
                "0-45 दिन: बीजोपचार, 30 दिनों के भीतर खाली स्थान भरना और हल्की निराई-गुड़ाई करें।",
                "45-120 दिन: नाइट्रोजन की विभाजित खुराक दें और 120 दिनों से पहले मिट्टी चढ़ाना पूरा करें।",
                "120-240 दिन: 5वें और 7वें महीने में सूखी पत्तियां हटाएं और फसल को गिरने से बचाने के लिए बंधाई करें।",
                "270-360 दिन: कटाई से पहले ब्रिक्स (18-20%) की जांच कर मिल कटाई की योजना बनाएं।",
            ],
        },
        "irrigation_schedule": {
            "en": [
                "Drip: Operate daily/alternate-day for 1.5-2.5 hrs based on pan evaporation (~6-8 mm/day peak grand growth).",
                "Furrow/Flood: 7-10 day interval in summer, 12-15 day interval in winter; avoid waterlogging.",
                "Pre-harvest: Stop irrigation 15-20 days prior to harvest in heavy black cotton soils.",
            ],
            "mr": [
                "ठिबक: बाष्पीभवनानुसार दररोज किंवा एक दिवसाआड १.५-२.५ तास (जोमदार वाढीत ६-८ मिमी/दिन) चालवा.",
                "सरी-वरंबा: उन्हाळ्यात ७-१० दिवसांनी व हिवाळ्यात १२-१५ दिवसांनी पाणी द्या; पाणी साचू देऊ नका.",
                "तोडणीपूर्व: भारी काळ्या जमिनीत तोडणीपूर्वी १५-२० दिवस पाणी बंद करा.",
            ],
            "hi": [
                "ड्रिप: वाष्पीकरण के अनुसार प्रतिदिन या एकांतर दिन 1.5-2.5 घंटे (तीव्र बढ़वार में 6-8 मिमी/दिन) चलाएं।",
                "नाली सिंचाई: गर्मियों में 7-10 दिन और सर्दियों में 12-15 दिन के अंतराल पर सिंचाई करें; जलभराव से बचें।",
                "कटाई पूर्व: भारी काली मिट्टी में कटाई से 15-20 दिन पहले सिंचाई बंद कर दें।",
            ],
        },
        "nutrient_schedule": {
            "en": [
                "Basal (0 DAP): 10% N, 100% P2O5 (45-50 kg/acre), 50% K2O + well-decomposed FYM/compost (8-10 tonnes/acre).",
                "Tillering (45 & 90 DAP): Split Urea/Ammonium Sulphate + Micronutrients (FeSO4, ZnSO4 if deficient).",
                "Grand Growth (120-150 DAP): Final N split + remaining 50% Potash (MOP) via fertigation or side-dressing.",
            ],
            "mr": [
                "लागवड (० दिवस): १०% नत्र, १००% स्फुरद, ५०% पालाश आणि ८-१० टन चांगले कुजलेले शेणखत.",
                "फुटवा (४५ व ९० दिवस): नत्राचे हप्ते आणि कमतरतेनुसार सूक्ष्म अन्नद्रव्ये (लोह, जस्त) द्यावीत.",
                "जोमदार वाढ (१२०-१५० दिवस): शेवटचा नत्र हप्ता आणि उर्वरित ५०% पालाश फर्टिगेशनने द्यावा.",
            ],
            "hi": [
                "बुवाई (0 दिन): 10% नाइट्रोजन, 100% फॉस्फोरस, 50% पोटाश और 8-10 टन सड़ी गोबर की खाद।",
                "कल्ले (45 व 90 दिन): नाइट्रोजन की विभाजित खुराक व सूक्ष्म पोषक तत्व (जिंक, आयरन) दें।",
                "तीव्र बढ़वार (120-150 दिन): अंतिम नाइट्रोजन किस्त व शेष 50% पोटाश फर्टिगेशन से दें।",
            ],
        },
        "monitoring_reminders": {
            "en": [
                "Weekly walk-through for Red Rot (reddened split pith with alcohol odor), Grassy Shoot, and Early Shoot Borer.",
                "Check drip emitter discharge uniformity and soil moisture at 30 cm root depth.",
                "Inspect undersides of leaves for Woolly Aphid and Sugarcane Rust pustules after humid spells.",
            ],
            "mr": [
                "दर आठवड्याला लाल कुजव्या, गवताळ वाढ आणि खोडकिडीसाठी पिकाची पाहणी करा.",
                "ठिबक ड्रीपरचा प्रवाह आणि ३० सेमी खोलीवरील जमिनीतील ओलावा तपासा.",
                "दमट हवामानानंतर पानांच्या खाली लोकरी मावा आणि तांबेरा रोगाची लक्षणे पहा.",
            ],
            "hi": [
                "हर सप्ताह लाल सड़न, घास जैसी बढ़वार और तना छेदक कीट के लिए खेत का निरीक्षण करें।",
                "ड्रिप उत्सर्जक के बहाव और 30 सेमी जड़ गहराई पर मिट्टी की नमी की जांच करें।",
                "नमी वाले मौसम के बाद पत्तियों के नीचे सफेद मक्खी, माहू और रतुआ रोग के लक्षण देखें।",
            ],
        },
        "harvest_guidance": {
            "en": "Harvest when hand-refractometer Brix reaches 18-20% (top-to-bottom ratio ~0.85-0.95), lower leaves dry naturally, and cane emits a metallic sound on tapping. Deliver cut cane to mill within 24 hours to avoid sucrose inversion.",
            "mr": "हातातील रिफ्रॅक्टोमीटरवर ब्रिक्स १८-२०% (वरचा व खालचा रस गुणोत्तर ~०.८५-०.९५) आल्यास व खालची पाने वाळल्यास ऊस तोडणीस योग्य समजावा. साखर घट टाळण्यासाठी तोडलेला ऊस २४ तासांत कारखान्यात पोहोचवावा.",
            "hi": "जब हैंड-रिफ्रैक्टोमीटर ब्रिक्स 18-20% (शीर्ष-से-तल अनुपात ~0.85-0.95) हो जाए और निचली पत्तियां सूख जाएं तब कटाई करें। शर्करा हानि रोकने के लिए कटे गन्ने को 24 घंटे के भीतर मिल पहुंचाएं।",
        },
    },
    "tomato": {
        "stage_guidance": {
            "germination": {
                "en": "Transplanting & Establishment (0-20 DAT): Protect young seedlings from damping-off and sucking pests (whitefly/thrips).",
                "mr": "पुनर्लागवड व स्थिरीकरण (०-२० दिवस): रोपांचे मर रोग आणि पांढरी माशी/फुलकिडींपासून संरक्षण करावे.",
                "hi": "रोपाई और स्थापना (0-20 दिन): पौधों को आद्रगलन (डैम्पिंग ऑफ) और सफेद मक्खी/थ्रिप्स से बचाएं।",
            },
            "vegetative": {
                "en": "Vegetative & Staking (20-40 DAT): Install bamboo/wire staking, remove lower suckers up to first flower cluster, and monitor Early Blight.",
                "mr": "शाखीय वाढ व आधार देणे (२०-४० दिवस): बांबू व तारेचा आधार द्यावा, खालचे बगलफूट काढावेत आणि करपा रोगावर लक्ष ठेवावे.",
                "hi": "वानस्पतिक बढ़वार व सहारा देना (20-40 दिन): बांस-तार से सहारा दें, निचले कल्ले हटाएं और अगेती झुलसा की निगरानी करें।",
            },
            "flowering": {
                "en": "Flowering & Fruit Set (40-65 DAT): Maintain steady soil moisture (avoid dry-wet swings that cause blossom-end rot); spray Boron/Calcium if needed.",
                "mr": "फुलोरा व फळधारणा (४०-६५ दिवस): जमिनीत समतोल ओलावा ठेवा (कोरडे-ओले चक्र टाळा), तसेच कॅल्शियम व बोरॉन फवारणी नियोजन करा.",
                "hi": "फूल और फल बनने की अवस्था (40-65 दिन): मिट्टी में समान नमी बनाए रखें; आवश्यकतानुसार कैल्शियम और बोरॉन का छिड़काव करें।",
            },
            "fruiting": {
                "en": "Fruit Bulking & Ripening (65-110 DAT): Support heavy trusses, check for Late Blight in cool/humid weather, and harvest at breaker/pink stage for distant markets.",
                "mr": "फळ वाढ व पक्वता (६५-११० दिवस): फळघडांना आधार द्या, थंड-दमट हवामानात लेट ब्लाइट तपासा व बाजारपेठेनुसार अर्धपक्व अवस्थेत तोडणी करा.",
                "hi": "फल बढ़वार व पकना (65-110 दिन): फलों के गुच्छों को सहारा दें, नम मौसम में पछेती झुलसा देखें और मंडी दूरी के अनुसार तुड़ाई करें।",
            },
            "maturity": {
                "en": "Harvesting Window (75-130 DAT): Pick every 3-4 days in morning hours, observe chemical PHI strictly, and grade fruits before crate packing.",
                "mr": "तोडणी कालावधी (७५-१३० दिवस): सकाळच्या वेळेत दर ३-४ दिवसांनी तोडणी करा, फवारणीचा प्रतीक्षा कालावधी (PHI) पाळा व प्रतवारी करा.",
                "hi": "तुड़ाई अवधि (75-130 दिन): सुबह के समय हर 3-4 दिन में तुड़ाई करें, दवा छिड़काव का प्रतीक्षा समय (PHI) अवश्य मानें और ग्रेडिंग करें।",
            },
        },
        "management_schedule": {
            "en": [
                "0-20 DAT: Transplant healthy 25-day seedlings on raised beds with plastic/organic mulch.",
                "20-40 DAT: Erect trellising/staking and prune lateral suckers below first truss.",
                "40-75 DAT: Maintain regular fruit-set nutrition (19:19:19 -> 13:0:45) and preventive blight scouting.",
                "75-130 DAT: Harvest at breaker/turning stage for transport or red-ripe for local mandi.",
            ],
            "mr": [
                "०-२० दिवस: गादीवाफ्यावर मल्चिंगसह २५ दिवसांची निरोगी रोपे लावावीत.",
                "२०-४० दिवस: तारेचा आधार (स्टेकिंग) उभारून पहिल्या फुलांच्या गुच्छाखालील बगलफूट काढा.",
                "४०-७५ दिवस: फर्टिगेशनद्वारे संतुलित खत व्यवस्थापन व करपा रोगासाठी प्रतिबंधात्मक पाहणी करा.",
                "७५-१३० दिवस: दूरच्या बाजारासाठी अर्धपक्व व स्थानिक बाजारासाठी पूर्ण लाल अवस्थेत तोडणी करा.",
            ],
            "hi": [
                "0-20 दिन: उठी हुई क्यारियों पर मल्चिंग के साथ 25 दिन की स्वस्थ पौध रोपें।",
                "20-40 दिन: बांस-तार से मचान बनाएं और पहले फूल के गुच्छे के नीचे की अनावश्यक शाखाएं हटाएं।",
                "40-75 दिन: फर्टिगेशन से संतुलित पोषण दें और झुलसा रोग की नियमित निगरानी करें।",
                "75-130 दिन: दूर की मंडी के लिए अर्ध-पकी और स्थानीय बाजार के लिए पूरी लाल अवस्था में तुड़ाई करें।",
            ],
        },
        "irrigation_schedule": {
            "en": [
                "Drip: 45-60 mins daily or alternate day (~3-5 mm/day), avoiding moisture swings during flowering.",
                "Furrow: Light irrigation every 5-7 days in summer and 8-10 days in winter; never flood the collar zone.",
            ],
            "mr": [
                "ठिबक: दररोज किंवा एक दिवसाआड ४५-६० मिनिटे (३-५ मिमी/दिन); फुलोऱ्यात पाण्याचा ताण देऊ नका.",
                "सरी: उन्हाळ्यात ५-७ दिवसांनी व हिवाळ्यात ८-१० दिवसांनी हलके पाणी द्या; खोडाजवळ पाणी साचू देऊ नका.",
            ],
            "hi": [
                "ड्रिप: प्रतिदिन या एकांतर दिन 45-60 मिनट (3-5 मिमी/दिन); फूल आने पर नमी में अचानक उतार-चढ़ाव न होने दें।",
                "नाली सिंचाई: गर्मियों में 5-7 दिन व सर्दियों में 8-10 दिन पर हल्की सिंचाई करें; तने के पास पानी जमा न होने दें।",
            ],
        },
        "nutrient_schedule": {
            "en": [
                "Basal: FYM 8-10 tonnes/acre + NPK baseline as per soil test.",
                "Vegetative to Flowering: Water-soluble 19:19:19 and Calcium Nitrate to prevent blossom-end rot.",
                "Fruiting: High-potash 13:0:45 or 0:0:50 + foliar Boron (0.2%) for firm, uniform fruits.",
            ],
            "mr": [
                "पायाभूत खत: ८-१० टन शेणखत + माती परीक्षणानुसार मुख्य अन्नद्रव्ये.",
                "वाढ ते फुलोरा: १९:१९:१९ आणि कॅल्शियम नायट्रेटचा वापर फळांच्या सड नियंत्रणासाठी करावा.",
                "फळधारणा: फळांच्या चांगल्या रंगासाठी व टिकाऊपणासाठी १३:०:४५ / ०:०:५० आणि बोरॉन द्यावे.",
            ],
            "hi": [
                "आधार खाद: 8-10 टन गोबर खाद + मृदा परीक्षण अनुसार मुख्य पोषक तत्व।",
                "बढ़वार से फूल: 19:19:19 और कैल्शियम नाइट्रेट दें ताकि ब्लॉसम एंड रॉट न हो।",
                "फलन अवस्था: चमकदार और मजबूत फलों के लिए 13:0:45 या 0:0:50 व बोरॉन का उपयोग करें।",
            ],
        },
        "monitoring_reminders": {
            "en": [
                "Install yellow sticky traps (8-10/acre) for Whitefly (TYLCV vector) and pheromone traps for Fruit Borer.",
                "Scout lower older leaves for Early Blight concentric rings and upper canopy after rain/fog for Late Blight.",
            ],
            "mr": [
                "पांढऱ्या माशीसाठी पिवळे चिकट सापळे (८-१०/एकर) आणि फळ पोखणाऱ्या अळीसाठी कामगंध सापळे लावा.",
                "खालच्या पानांवर अर्ली ब्लाइटचे गोल ठिपके आणि पाऊस/धुक्यानंतर लेट ब्लाइटची तपासणी करा.",
            ],
            "hi": [
                "सफेद मक्खी के लिए पीले चिपचिपे ट्रैप (8-10/एकड़) और फल छेदक के लिए फेरोमोन ट्रैप लगाएं।",
                "निचली पत्तियों पर अगेती झुलसा के गोल धब्बे और बारिश/कोहरे के बाद पछेती झुलसा की जांच करें।",
            ],
        },
        "harvest_guidance": {
            "en": "Harvest at breaker/pink stage (10-30% pink blush) for distant APMC transport, or red-ripe for immediate local sale. Pick in cool morning hours, discard cracked/diseased fruits, and respect chemical Pre-Harvest Intervals (PHI).",
            "mr": "दूरच्या बाजारपेठेसाठी फळावर १०-३०% गुलाबी छटा (ब्रेकर अवस्था) असताना आणि स्थानिक विक्रीसाठी पूर्ण लाल झाल्यावर सकाळी तोडणी करावी. फवारणीचा प्रतीक्षा कालावधी (PHI) पूर्ण झाल्याशिवाय तोडणी करू नये.",
            "hi": "दूर की मंडी के लिए 10-30% गुलाबी रंग आने (ब्रेकर स्टेज) पर और स्थानीय बिक्री के लिए पूरी तरह लाल होने पर सुबह तुड़ाई करें। कीटनाशक छिड़काव के बाद निर्धारित प्रतीक्षा अवधि (PHI) का पालन अवश्य करें।",
        },
    },
    "onion": {
        "stage_guidance": {
            "germination": {
                "en": "Transplanting & Root Establishment (0-25 DAT): Plant 6-7 week seedlings on flat/broad-bed furrows; avoid deep planting.",
                "mr": "पुनर्लागवड अवस्था (०-२५ दिवस): ६-७ आठवड्यांची रोपे गादीवाफ्यावर उथळ लावावीत; खोल लागवड टाळावी.",
                "hi": "रोपाई और जड़ स्थापना (0-25 दिन): 6-7 सप्ताह की पौध को उथली गहराई पर रोपें; अधिक गहरी रोपाई से बचें।",
            },
            "vegetative": {
                "en": "Vegetative Leaf Growth (25-55 DAT): Build strong tubular foliage (7-9 leaves) before bulking; keep beds weed-free and scout for Thrips and Purple Blotch.",
                "mr": "पानांची वाढ (२५-५५ दिवस): कांदा पोसण्यापूर्वी ७-९ सशक्त पाने तयार होणे गरजेचे आहे; तणमुक्त ठेवून फुलकिडे व करपा तपासा.",
                "hi": "वानस्पतिक बढ़वार (25-55 दिन): कंद बनने से पहले 7-9 स्वस्थ पत्तियां विकसित होना जरूरी है; खरपतवार हटाएं और थ्रिप्स व बैंगनी धब्बा रोग देखें।",
            },
            "bulking": {
                "en": "Bulb Initiation & Bulking (55-95 DAT): Avoid nitrogen excess (prevents thick-neck/bolting); supply Sulphur & Potash and maintain steady moisture.",
                "mr": "कांदा पोसण्याची अवस्था (५५-९५ दिवस): अतिरिक्त नत्र टाळा (चिंगळी/डेंगळे टाळण्यासाठी); गंधक व पालाश देऊन समतोल ओलावा राखा.",
                "hi": "कंद निर्माण व बढ़वार (55-95 दिन): अतिरिक्त नाइट्रोजन से बचें; सल्फर और पोटाश दें तथा मिट्टी में नियमित नमी बनाए रखें।",
            },
            "maturity": {
                "en": "Neck Fall & Curing (95-120 DAT): Stop irrigation when 50-75% tops fall over; harvest when necks soften and cure bulbs in shade for 10-15 days.",
                "mr": "मान पडणे व सुकवणे (९५-१२० दिवस): ५०-७५% पिकाची मान पडल्यावर पाणी बंद करा; काढणीनंतर सावलीत १०-१५ दिवस कांदा चांगला सुकवा (क्युरिंग).",
                "hi": "गर्दन गिरना व क्योरिंग (95-120 दिन): 50-75% पत्तियों की गर्दन झुकने पर सिंचाई बंद करें; कटाई के बाद छाया में 10-15 दिन सुखाएं।",
            },
        },
        "management_schedule": {
            "en": [
                "0-25 DAT: Transplant treated seedlings on raised beds (BBF) with light irrigation immediately after.",
                "25-55 DAT: Complete weeding/hoeing by 45 DAT and finish all nitrogen splits before 50 DAT.",
                "55-95 DAT: Shift nutrition toward Potash + Sulphur; monitor Purple Blotch, Stemphylium Blight, and Thrips.",
                "95-120 DAT: Withhold water at 50% neck fall; undercut, windrow 3-4 days, trim tops leaving 2-2.5 cm neck, and shade-cure.",
            ],
            "mr": [
                "०-२५ दिवस: गादीवाफ्यावर प्रक्रिया केलेली रोपे लावून लगेच हलके पाणी द्या.",
                "२५-५५ दिवस: ४५ दिवसांपर्यंत खुरपणी पूर्ण करा आणि ५० दिवसांच्या आत सर्व नत्र हप्ते पूर्ण करा.",
                "५५-९५ दिवस: पालाश व गंधकावर भर द्या; करपा (पर्पल ब्लॉच) व फुलकिड्यांची नियमित पाहणी करा.",
                "९५-१२० दिवस: ५०% मान पडताच पाणी बंद करा; काढणीनंतर २-२.५ सेमी मान ठेवून कापणी व सावलीत क्युरिंग करा.",
            ],
            "hi": [
                "0-25 दिन: उठी हुई क्यारियों पर उपचारित पौध रोपकर तुरंत हल्की सिंचाई करें।",
                "25-55 दिन: 45 दिनों तक निराई-गुड़ाई और 50 दिनों के भीतर नाइट्रोजन की सभी किस्तें पूरी करें।",
                "55-95 दिन: पोटाश और सल्फर दें; बैंगनी धब्बा रोग और थ्रिप्स की लगातार निगरानी करें।",
                "95-120 दिन: 50% गर्दन गिरने पर पानी बंद करें; खोदाई के बाद 2-2.5 सेमी गर्दन छोड़ कर छाया में सुखाएं।",
            ],
        },
        "irrigation_schedule": {
            "en": [
                "Drip/Sprinkler: Frequent light cycles (30-45 mins every 2-3 days) keeping upper 15-20 cm root zone moist.",
                "Flood/Bed: Avoid waterlogging (triggers basal rot); stop irrigation 12-15 days before harvest at neck-fall initiation.",
            ],
            "mr": [
                "ठिबक/तुषार: दर २-३ दिवसांनी ३०-४५ मिनिटे हलके पाणी देऊन वरील १५-२० सेमी थर ओला ठेवा.",
                "पाणी साचणे टाळा (मुळकुज टाळण्यासाठी); मान पडू लागताच काढणीपूर्वी १२-१५ दिवस पाणी बंद करा.",
            ],
            "hi": [
                "ड्रिप/स्प्रिंकलर: हर 2-3 दिन में 30-45 मिनट की हल्की सिंचाई से ऊपरी 15-20 सेमी परत नम रखें।",
                "जलभराव से बचें; गर्दन गिरना शुरू होते ही कटाई से 12-15 दिन पहले सिंचाई बंद करें।",
            ],
        },
        "nutrient_schedule": {
            "en": [
                "Basal: FYM 6-8 tonnes/acre + 50% N, 100% P2O5, 50% K2O + Sulphur (10-15 kg/acre).",
                "30-45 DAT: Remaining 50% N split (do NOT apply N after 50 DAT to protect storage life).",
                "55-75 DAT: Remaining 50% K2O (0:0:50) for firm skin, colour, and storage longevity.",
            ],
            "mr": [
                "लागवड: ६-८ टन शेणखत + ५०% नत्र, १००% स्फुरद, ५०% पालाश आणि १०-१५ किलो गंधक/एकर.",
                "३०-४५ दिवस: उर्वरित ५०% नत्र द्या (५० दिवसांनंतर नत्र देऊ नका, साठवण क्षमता टिकवण्यासाठी).",
                "५५-७५ दिवस: कांद्याचा रंग, टिकाऊपणा व वजनासाठी उर्वरित ५०% पालाश द्या.",
            ],
            "hi": [
                "आधार खाद: 6-8 टन गोबर खाद + 50% नाइट्रोजन, 100% फॉस्फोरस, 50% पोटाश और 10-15 किग्रा सल्फर/एकड़।",
                "30-45 दिन: शेष 50% नाइट्रोजन दें (भंडारण क्षमता बचाने के लिए 50 दिन बाद नाइट्रोजन न दें)।",
                "55-75 दिन: कंद की चमक, रंग और भंडारण मजबूती के लिए शेष 50% पोटाश दें।",
            ],
        },
        "monitoring_reminders": {
            "en": [
                "Inspect inner leaf whorls weekly for silvery streaks/curling caused by Onion Thrips.",
                "Check older leaves for elliptical purple lesions (Purple Blotch) and yellow-brown tips (Stemphylium Blight) after morning dew.",
            ],
            "mr": [
                "कांद्याच्या गाभ्यात फुलकिड्यांमुळे (थ्रिप्स) पडणारे पांढुरके चट्टे व पाने वळणे दर आठवड्याला तपासा.",
                "सकाळच्या दवानंतर पानांवर जांभळे ठिपके (पर्पल ब्लॉच) व शेंडे जळणे (स्टेम्फिलियम करपा) तपासत रहा.",
            ],
            "hi": [
                "हर सप्ताह पत्तियों के अंदरूनी हिस्से में थ्रिप्स से होने वाली सफेद धारियों और मुड़ाव की जांच करें।",
                "सुबह की ओस के बाद पत्तियों पर बैंगनी धब्बे (पर्पल ब्लॉच) और झुलसे हुए सिरों (स्टेम्फिलियम) को देखें।",
            ],
        },
        "harvest_guidance": {
            "en": "Harvest when 50-75% of foliage necks fall naturally and outer scales turn dry/firm. Cure bulbs in well-ventilated shade for 10-15 days leaving a 2-2.5 cm neck above the bulb to maximize Chawl storage life.",
            "mr": "५०-७५% कांद्याची मान नैसर्गिकरीत्या पडल्यावर आणि बाहेरील पापुद्रा कोरडा झाल्यावर काढणी करा. कांदा चाळीत साठवण्यापूर्वी २-२.५ सेमी मान ठेवून सावलीत १०-१५ दिवस क्युरिंग करावे.",
            "hi": "जब 50-75% पौधों की गर्दन प्राकृतिक रूप से झुक जाए और बाहरी छिलका सूख जाए तब खोदाई करें। भंडारण से पहले 2-2.5 सेमी गर्दन छोड़ कर छाया में 10-15 दिन क्योरिंग करें।",
        },
    },
    "soybean": {
        "stage_guidance": {
            "germination": {
                "en": "Germination & Emergence (0-15 DAS): Ensure well-drained seedbed and avoid crusting after heavy showers.",
                "mr": "उगवण अवस्था (०-१५ दिवस): पाण्याचा निचरा होणारी जमीन ठेवा आणि अतिपावसानंतर साय धरणे टाळा.",
                "hi": "अंकुरण अवस्था (0-15 दिन): अच्छी जल निकासी वाली भूमि रखें और भारी बारिश के बाद पपड़ी न जमने दें।",
            },
            "vegetative": {
                "en": "Vegetative Branching (15-40 DAS): Keep weed-free up to 35 DAS and scout for defoliator caterpillars.",
                "mr": "शाकीय वाढ (१५-४० दिवस): ३५ दिवसांपर्यंत तणमुक्त ठेवा आणि पाने खाणाऱ्या अळीची पाहणी करा.",
                "hi": "वानस्पतिक बढ़वार (15-40 दिन): 35 दिनों तक खरपतवार मुक्त रखें और पत्ती खाने वाली इल्ली की जांच करें।",
            },
            "flowering": {
                "en": "Flowering & Pod Initiation (40-65 DAS): Critical moisture period; avoid drought stress during pod set.",
                "mr": "फुलोरा व शेंगा धरण्याची अवस्था (४०-६५ दिवस): शेंगा धरताना पाण्याचा ताण पडू देऊ नका.",
                "hi": "फूल और फली बनना (40-65 दिन): नमी की महत्वपूर्ण अवस्था; फली बनते समय सूखे के तनाव से बचें।",
            },
            "maturity": {
                "en": "Pod Filling & Physiological Maturity (65-100 DAS): Harvest when 90% pods turn yellow-brown to prevent shattering.",
                "mr": "शेंगा भरणे व पक्वता (६५-१०० दिवस): ९०% शेंगा पिवळसर-तपकिरी होताच काढणी करा जेणेकरून दाणे गळणार नाहीत.",
                "hi": "दाना भराव और कटाई (65-100 दिन): 90% फलियां पीली-भूरी होने पर कटाई करें ताकि दाने न झड़ें।",
            },
        },
        "management_schedule": {
            "en": ["0-15 DAS: Seed treatment with Rhizobium + PSB.", "15-40 DAS: Intercultural weeding and pest scouting.", "40-65 DAS: Protective irrigation if dry spell > 12 days.", "65-100 DAS: Timely harvest & threshing at 12-14% seed moisture."],
            "mr": ["०-१५ दिवस: रायझोबियम + पीएसबी बीजप्रक्रिया.", "१५-४० दिवस: कोळपणी व अळी नियंत्रण पाहणी.", "४०-६५ दिवस: १२ दिवसांपेक्षा जास्त पावसाचा खंड पडल्यास संरक्षित पाणी.", "६५-१०० दिवस: वेळेवर काढणी व मळणी."],
            "hi": ["0-15 दिन: राइजोबियम + पीएसबी बीजोपचार।", "15-40 दिन: निराई-गुड़ाई और कीट निगरानी।", "40-65 दिन: 12 दिन से अधिक सूखा होने पर संरक्षित सिंचाई।", "65-100 दिन: समय पर कटाई और गहाई।"],
        },
        "irrigation_schedule": {
            "en": ["Rainfed primary; provide 1-2 protective irrigations at flowering and pod-filling if dry spell exceeds 10-12 days."],
            "mr": ["मुख्यतः जिरायती पीक; फुलोरा व शेंगा भरताना पावसाचा खंड पडल्यास १-२ संरक्षित पाण्याच्या पाळ्या द्या."],
            "hi": ["मुख्यतः वर्षा आधारित; फूल व फली भरते समय सूखा पड़ने पर 1-2 संरक्षित सिंचाई दें।"],
        },
        "nutrient_schedule": {
            "en": ["Basal N:P:K + Sulphur as per Soil Health Card verification; avoid excess late Nitrogen."],
            "mr": ["माती परीक्षण पत्रिकेनुसार पेरणीवेळी नत्र:स्फुरद:पालाश व गंधक द्यावे."],
            "hi": ["मृदा स्वास्थ्य कार्ड के अनुसार बुवाई के समय N:P:K और सल्फर दें।"],
        },
        "monitoring_reminders": {
            "en": ["Scout weekly for Spodoptera/Semilooper caterpillars and Yellow Mosaic symptoms."],
            "mr": ["दर आठवड्याला पाने खाणारी अळी व पिवळा मोझॅक लक्षणांची तपासणी करा."],
            "hi": ["हर सप्ताह पत्ती खाने वाली इल्ली और पीला मोज़ेक रोग की जांच करें।"],
        },
        "harvest_guidance": {
            "en": "Harvest promptly at physiological maturity (90-95% yellowed pods) to minimize pod shattering losses.",
            "mr": "९०-९५% शेंगा पिवळ्या पडल्यावर तात्काळ काढणी करावी म्हणजे शेंगा फुटून नुकसान होणार नाही.",
            "hi": "90-95% फलियां पीली होने पर तुरंत कटाई करें ताकि फलियां चटकने से नुकसान न हो।",
        },
    },
}


class YieldIntelligenceService:
    """Computes transparent crop yield ranges and stage-wise agronomic guidance."""

    def normalize_crop(self, crop_name: str) -> str:
        crop = (crop_name or "").strip().lower()
        if crop not in CROP_YIELD_BASELINES:
            raise ValueError(
                f"Unsupported crop '{crop_name}'. Supported crops: {', '.join(SUPPORTED_CROPS)}."
            )
        return crop

    def _resolve_variety_factor(self, crop: str, variety: Optional[str]) -> YieldAdjustmentFactor:
        if not variety or not variety.strip():
            return YieldAdjustmentFactor(
                factor="variety",
                input_value="unspecified",
                multiplier=1.00,
                rationale="No specific variety provided; baseline regional cultivar potential assumed.",
            )
        v_clean = variety.strip().lower()
        high_vars = CROP_YIELD_BASELINES[crop]["high_yield_varieties"]
        if any(hv in v_clean for hv in high_vars):
            return YieldAdjustmentFactor(
                factor="variety",
                input_value=variety.strip(),
                multiplier=1.06,
                rationale=f"Recommended high-yielding Maharashtra cultivar '{variety.strip()}' (+6%).",
            )
        return YieldAdjustmentFactor(
            factor="variety",
            input_value=variety.strip(),
            multiplier=1.00,
            rationale=f"Standard regional variety '{variety.strip()}' assumed at baseline potential.",
        )

    def _resolve_soil_factor(
        self,
        crop: str,
        soil_type: Optional[str],
        soil_suitability: Optional[str],
        soil_suitability_score: Optional[float],
    ) -> YieldAdjustmentFactor:
        if soil_suitability_score is not None:
            mult = round(0.78 + 0.30 * soil_suitability_score, 4)
            return YieldAdjustmentFactor(
                factor="soil_suitability",
                input_value=f"score={soil_suitability_score:.2f}",
                multiplier=mult,
                rationale=f"Quantitative soil suitability index ({soil_suitability_score:.2f}) maps to {mult:.2f}x.",
            )

        if soil_suitability:
            qual_map = {
                "optimal": (1.06, "Optimal soil fertility and drainage (+6%)."),
                "suitable": (1.03, "Suitable soil conditions (+3%)."),
                "moderate": (0.97, "Moderate soil constraints (-3%)."),
                "marginal": (0.87, "Marginal soil suitability reduces root development (-13%)."),
                "poor": (0.76, "Poor soil suitability imposes substantial yield penalty (-24%)."),
            }
            key = soil_suitability.strip().lower()
            if key in qual_map:
                mult, desc = qual_map[key]
                return YieldAdjustmentFactor(
                    factor="soil_suitability",
                    input_value=soil_suitability.strip(),
                    multiplier=mult,
                    rationale=desc,
                )

        if soil_type:
            s_key = soil_type.strip().lower().replace(" ", "_").replace("-", "_")
            kb = CROP_YIELD_BASELINES[crop]
            if any(opt in s_key for opt in kb["optimal_soils"]):
                return YieldAdjustmentFactor(
                    factor="soil_suitability",
                    input_value=soil_type.strip(),
                    multiplier=1.04,
                    rationale=f"Soil '{soil_type.strip()}' is well-suited for {crop} (+4%).",
                )
            if any(m in s_key for m in kb["marginal_soils"]):
                return YieldAdjustmentFactor(
                    factor="soil_suitability",
                    input_value=soil_type.strip(),
                    multiplier=0.84,
                    rationale=f"Soil '{soil_type.strip()}' poses drainage/salinity constraints for {crop} (-16%).",
                )
            return YieldAdjustmentFactor(
                factor="soil_suitability",
                input_value=soil_type.strip(),
                multiplier=0.98,
                rationale=f"Soil '{soil_type.strip()}' assumed near baseline suitability (-2%).",
            )

        return YieldAdjustmentFactor(
            factor="soil_suitability",
            input_value="unspecified",
            multiplier=1.00,
            rationale="Soil characteristics not specified; neutral baseline assumed.",
        )

    def _resolve_irrigation_factor(self, irrigation_method: Optional[str]) -> YieldAdjustmentFactor:
        key = (irrigation_method or "drip").strip().lower()
        for method, (mult, rationale) in IRRIGATION_MULTIPLIERS.items():
            if method in key:
                return YieldAdjustmentFactor(
                    factor="irrigation_method",
                    input_value=irrigation_method or method,
                    multiplier=mult,
                    rationale=rationale,
                )
        return YieldAdjustmentFactor(
            factor="irrigation_method",
            input_value=irrigation_method or "unspecified",
            multiplier=0.96,
            rationale="General conventional irrigation assumed (-4% vs drip benchmark).",
        )

    def _resolve_disease_factor(
        self,
        disease_present: bool,
        disease_severity: Optional[str],
        disease_risk: Optional[str],
        disease_name: Optional[str],
    ) -> YieldAdjustmentFactor:
        if disease_present:
            sev = (disease_severity or "MODERATE").strip().upper()
            mult, rationale = DISEASE_SEVERITY_MULTIPLIERS.get(
                sev, (0.85, "Active disease presence estimated at ~15% yield risk.")
            )
            label = f"present:{sev}" + (f" ({disease_name})" if disease_name else "")
            return YieldAdjustmentFactor(
                factor="disease_impact",
                input_value=label,
                multiplier=mult,
                rationale=rationale,
            )

        risk_key = (disease_risk or "low").strip().lower()
        mult, rationale = DISEASE_RISK_MULTIPLIERS.get(
            risk_key, (0.98, "Background disease risk assumed low.")
        )
        return YieldAdjustmentFactor(
            factor="disease_impact",
            input_value=f"risk:{risk_key}",
            multiplier=mult,
            rationale=rationale,
        )

    def _resolve_weather_factor(self, weather_stress: Optional[str]) -> YieldAdjustmentFactor:
        key = (weather_stress or "none").strip().lower()
        mult, rationale = WEATHER_STRESS_MULTIPLIERS.get(
            key, (0.95, f"Weather stress '{weather_stress}' estimated conservatively (-5%).")
        )
        return YieldAdjustmentFactor(
            factor="weather_stress",
            input_value=key,
            multiplier=mult,
            rationale=rationale,
        )

    def _resolve_stage_key(self, crop: str, growth_stage: Optional[str]) -> str:
        kb_stages = CROP_ADVISORY_KB[crop]["stage_guidance"]
        if not growth_stage:
            return CROP_YIELD_BASELINES[crop]["default_stage"]
        g = growth_stage.strip().lower().replace(" ", "_")
        if g in kb_stages:
            return g
        if "germ" in g or "trans" in g or "seed" in g or "estab" in g:
            return "germination"
        if "tiller" in g or "formative" in g:
            return "tillering" if "tillering" in kb_stages else "vegetative"
        if "veg" in g or "stak" in g:
            return "vegetative" if "vegetative" in kb_stages else "tillering"
        if "grand" in g:
            return "grand_growth" if "grand_growth" in kb_stages else "flowering"
        if "flower" in g:
            return "flowering" if "flowering" in kb_stages else "grand_growth"
        if "fruit" in g:
            return "fruiting" if "fruiting" in kb_stages else "maturity"
        if "bulk" in g:
            return "bulking" if "bulking" in kb_stages else "fruiting"
        if "matur" in g or "ripen" in g or "harv" in g:
            return "maturity"
        return CROP_YIELD_BASELINES[crop]["default_stage"]

    def estimate_yield(self, request: YieldEstimateRequest) -> YieldEstimateResponse:
        crop = self.normalize_crop(request.crop_name)
        baseline = CROP_YIELD_BASELINES[crop]
        kb = CROP_ADVISORY_KB[crop]
        stage_key = self._resolve_stage_key(crop, request.growth_stage)

        factors = [
            self._resolve_variety_factor(crop, request.variety),
            self._resolve_soil_factor(
                crop, request.soil_type, request.soil_suitability, request.soil_suitability_score
            ),
            self._resolve_irrigation_factor(request.irrigation_method),
            self._resolve_disease_factor(
                request.disease_present,
                request.disease_severity,
                request.disease_risk,
                request.disease_name,
            ),
            self._resolve_weather_factor(request.weather_stress),
        ]

        combined_mult = 1.0
        for f in factors:
            combined_mult *= f.multiplier
        # Keep composite adjustment within agronomically plausible bounds [0.40, 1.25]
        combined_mult = max(0.40, min(1.25, combined_mult))

        # Uncertainty spread widens when active disease, severe stress, or missing inputs exist
        extra_downside_uncertainty = 0.0
        missing_inputs = []
        if not request.variety:
            missing_inputs.append("variety")
            extra_downside_uncertainty += 0.04
        if not request.soil_type:
            missing_inputs.append("soil_type")
            extra_downside_uncertainty += 0.04
        if request.disease_present:
            extra_downside_uncertainty += 0.05
        if (request.weather_stress or "none").lower() in ("moderate", "severe", "drought", "heat", "excess_rain"):
            extra_downside_uncertainty += 0.05

        y_expected = round(baseline["expected"] * combined_mult, 2)
        y_min = round(baseline["min"] * combined_mult * (1.0 - extra_downside_uncertainty), 2)
        y_max = round(baseline["max"] * combined_mult, 2)

        # Guarantee strict monotonic range invariant: 0 < min <= expected <= max
        y_min = max(0.5, min(y_min, y_expected))
        y_max = max(y_expected, y_max)

        area = float(request.area_acres)
        total_min = round(y_min * area, 2)
        total_expected = round(y_expected * area, 2)
        total_max = round(y_max * area, 2)

        assumptions = [
            f"Baseline benchmark: {baseline['source']}.",
            f"Composite agronomic adjustment multiplier = {combined_mult:.3f} across 5 transparent factors.",
            f"Field area = {area:.2f} acres; total harvest ranges scale linearly with cultivated acreage.",
            "Assumes timely recommended intercultural operations, basal/split nutrition, and standard harvest recovery.",
        ]
        if missing_inputs:
            assumptions.append(
                f"Missing inputs ({', '.join(missing_inputs)}) defaulted conservatively and widened downside uncertainty."
            )
        if request.disease_present:
            assumptions.append(
                f"Active disease ({request.disease_name or 'unspecified'}, severity={request.disease_severity or 'MODERATE'}) "
                "widens downside yield uncertainty unless timely curative management succeeds."
            )

        uncertainty_notes = {
            "en": (
                f"Estimated yield range ({y_min}-{y_max} tonnes/acre) reflects field-to-field variance from "
                "weather timing, micro-soil heterogeneity, irrigation uniformity, and pest/disease control timeliness."
            ),
            "mr": (
                f"अंदाजित उत्पादन श्रेणी ({y_min}-{y_max} टन/एकर) हवामानातील बदल, जमिनीतील सूक्ष्म फरक, "
                "पाणी व्यवस्थापन आणि कीड-रोग नियंत्रणाच्या वेळेनुसार बदलणारी अनिश्चितता दर्शवते."
            ),
            "hi": (
                f"अनुमानित उपज सीमा ({y_min}-{y_max} टन/एकड़) मौसम की अनिश्चितता, मिट्टी की विविधता, "
                "सिंचाई और समय पर रोग-कीट प्रबंधन के कारण होने वाले संभावित अंतर को दर्शाती है।"
            ),
        }

        return YieldEstimateResponse(
            crop_name=crop,
            area_acres=area,
            growth_stage=stage_key,
            preferred_language=request.preferred_language,
            growth_stage_guidance=kb["stage_guidance"][stage_key],
            management_schedule=kb["management_schedule"],
            irrigation_schedule=kb["irrigation_schedule"],
            nutrient_schedule=kb["nutrient_schedule"],
            monitoring_reminders=kb["monitoring_reminders"],
            harvest_guidance=kb["harvest_guidance"],
            expected_yield_min=y_min,
            expected_yield_expected=y_expected,
            expected_yield_max=y_max,
            yield_unit=baseline["unit"],
            total_expected_yield_min=total_min,
            total_expected_yield_expected=total_expected,
            total_expected_yield_max=total_max,
            total_yield_unit="tonnes",
            baseline_range={
                "min": baseline["min"],
                "expected": baseline["expected"],
                "max": baseline["max"],
                "unit": baseline["unit"],
                "source": baseline["source"],
            },
            adjustment_factors=factors,
            assumptions=assumptions,
            uncertainty_notes=uncertainty_notes,
            non_guarantee_disclaimer=NON_GUARANTEE_DISCLAIMER,
        )


yield_service = YieldIntelligenceService()
