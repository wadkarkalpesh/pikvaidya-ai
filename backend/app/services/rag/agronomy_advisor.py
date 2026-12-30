"""
PikVaidya AI — Practical 5-Section Agronomy Advisor (ICAR / MPKV Grounded)
=========================================================================
Provides concise, everyday-language answers in Marathi, Hindi, and Basic
English for seed quantity, crop spacing, sowing/planting, fertilizer dosage,
and harvesting across Sugarcane, Tomato, Onion, and Soybean.

Format (only relevant sections shown):
  1. Direct Answer
  2. Required Quantity
  3. Step-by-Step Guidance
  4. Important Advice
  5. One Follow-up Question (only if missing context is needed)
"""

import re
from typing import Any, Dict, List, Optional


SEVEN_SECTION_HEADERS: Dict[str, Dict[str, str]] = {
    "en": {
        "direct": "**1. Direct Answer:**",
        "quantity": "**2. Required Quantity:**",
        "why": "**3. Why Is It Needed?**",
        "steps": "**4. How to Do It?**",
        "advice": "**5. Important Precautions:**",
        "source": "**6. Source:**",
        "followup": "**7. Next Step:**",
    },
    "mr": {
        "direct": "**१. थेट उत्तर:**",
        "quantity": "**२. आवश्यक प्रमाण:**",
        "why": "**३. हे का आवश्यक आहे?**",
        "steps": "**४. हे कसे करावे?**",
        "advice": "**५. महत्त्वाची काळजी:**",
        "source": "**६. स्रोत:**",
        "followup": "**७. पुढचे पाऊल:**",
    },
    "hi": {
        "direct": "**1. सीधा उत्तर:**",
        "quantity": "**2. जरूरी मात्रा:**",
        "why": "**3. यह क्यों जरूरी है?**",
        "steps": "**4. इसे कैसे करें?**",
        "advice": "**5. जरूरी सावधानियां:**",
        "source": "**6. स्रोत:**",
        "followup": "**7. अगला कदम:**",
    },
}

# Backward-compatible alias
FIVE_SECTION_HEADERS = SEVEN_SECTION_HEADERS

DEFAULT_AGRONOMY_SOURCE: Dict[str, str] = {
    "en": "ICAR & Maharashtra Agricultural Universities (MPKV Rahuri, VNMKV Parbhani, PDKV Akola)",
    "mr": "भारतीय कृषी संशोधन परिषद (ICAR) व महाराष्ट्र कृषी विद्यापीठे (MPKV राहुरी, VNMKV परभणी, PDKV अकोला)",
    "hi": "भारतीय कृषि अनुसंधान परिषद (ICAR) एवं महाराष्ट्र कृषि विश्वविद्यालय (MPKV राहुरी, VNMKV परभणी, PDKV अकोला)",
}


def format_five_section_advice(
    lang: str,
    direct_answer: str,
    required_quantity: Optional[str] = None,
    steps: Optional[List[str]] = None,
    important_advice: Optional[str] = None,
    followup_question: Optional[str] = None,
    why_needed: Optional[str] = None,
    source: Optional[str] = None,
) -> str:
    """Formats practical farming guidance into the 7-section structure, omitting unused sections."""
    l = lang if lang in ("en", "mr", "hi") else "en"
    hdr = SEVEN_SECTION_HEADERS[l]
    parts: List[str] = [f"{hdr['direct']}\n{direct_answer.strip()}"]
    if required_quantity and required_quantity.strip():
        parts.append(f"{hdr['quantity']}\n{required_quantity.strip()}")
    if why_needed and why_needed.strip():
        parts.append(f"{hdr['why']}\n{why_needed.strip()}")
    if steps:
        numbered = "\n".join(f"{idx}. {s.strip()}" for idx, s in enumerate(steps, 1) if s.strip())
        if numbered:
            parts.append(f"{hdr['steps']}\n{numbered}")
    if important_advice and important_advice.strip():
        parts.append(f"{hdr['advice']}\n{important_advice.strip()}")
    if source and source.strip():
        parts.append(f"{hdr['source']}\n{source.strip()}")
    if followup_question and followup_question.strip():
        parts.append(f"{hdr['followup']}\n{followup_question.strip()}")
    return "\n\n".join(parts)


def detect_agronomy_intent(message: str) -> Optional[str]:
    """Detects practical agronomy intent when the query is not primarily a disease diagnosis."""
    if not message:
        return None
    m = message.lower()

    # Disease/pest markers take precedence when present unless explicitly asking seed/spacing/harvest
    disease_markers = (
        "disease", "blight", "rot", "rust", "mosaic", "virus", "spot", "spots", "yellowing",
        "fungus", "fungicide", "insecticide", "pesticide", "caterpillar", "mite", "thrips",
        "रोग", "करपा", "तांबेरा", "कुजवा", "डाग", "कीड", "अळी", "फवारणी", "औषध",
        "झुलसा", "सड़न", "धब्बा", "कीट", "इल्ली", "छिड़काव", "दवा", "karpa", "tambera", "favarni", "chidkav",
    )
    has_disease_word = any(w in m for w in disease_markers)

    if any(w in m for w in (
        "spacing", "distance", "row to row", "plant to plant", "antar", "duri", "अंतर", "दूरी", "ओळीतील", "कतार",
    )):
        return "spacing"

    if any(w in m for w in (
        "seed", "seed rate", "how much seed", "planting material", "setts", "sow", "sowing", "lagvad", "lagwad",
        "buvai", "buwai", "perni", "biane", "biyani", "beej", "लागवड", "बियाणे", "बेणे", "पेरणी",
        "रोपे", "लावावीत", "बुवाई", "बीज", "किती टाकू", "किती करावी", "कितनी करनी", "रोपाई",
    )):
        return "seed_planting"

    if any(w in m for w in (
        "harvest", "harvesting", "maturity", "ready to harvest", "picking", "pick", "kapni", "kadhni", "katai",
        "todani", "tudai", "कापणी", "काढणी", "तोडणी", "कटाई", "तुड़ाई", "पक्व", "पकने",
    )):
        return "harvesting"

    if not has_disease_word and any(w in m for w in (
        "fertilizer", "urea", "dap", "mop", "npk", "nutrient", "manure", "khat", "khate", "khad", "khaad",
        "खत", "युरिया", "खाद", "यूरिया", "उर्वरक",
    )):
        return "fertilizer"

    return None


# Grounded ICAR / MPKV Rahuri / VNMKV / PDKV Maharashtra Agronomy Packages
AGRONOMY_DATA: Dict[str, Dict[str, Dict[str, Any]]] = {
    "sugarcane": {
        "seed_planting": {
            "direct": {
                "en": "For sugarcane planting, use healthy two-bud or three-bud setts from an 8–10 month old disease-free seed crop.",
                "mr": "ऊस लागवडीसाठी ८ ते १० महिने वयाच्या रोगमुक्त बियाणे मळ्यातील निरोगी दोन किंवा तीन डोळ्यांची कांडी (बेणे) वापरा.",
                "hi": "गन्ने की बुवाई के लिए 8 से 10 महीने पुरानी रोग-मुक्त फसल से स्वस्थ दो या तीन आंख वाले टुकड़े (बीज गन्ना) लें।",
            },
            "quantity": {
                "en": "- **Per acre:** **10,000 to 12,000 two-bud setts** (about **2.5 to 3 tonnes** of seed cane).\n- **Per hectare:** **25,000 to 30,000 two-bud setts** (about **6 to 7.5 tonnes**).",
                "mr": "- **प्रति एकर:** **१०,००० ते १२,००० दोन डोळ्यांची कांडी** (सुमारे **२.५ ते ३ टन** बेणे).\n- **प्रति हेक्टर:** **२५,००० ते ३०,००० दोन डोळ्यांची कांडी** (सुमारे **६ ते ७.५ टन**).",
                "hi": "- **प्रति एकड़:** **10,000 से 12,000 दो आंख वाले टुकड़े** (लगभग **2.5 से 3 टन** बीज गन्ना)।\n- **प्रति हेक्टेयर:** **25,000 से 30,000 दो आंख वाले टुकड़े** (लगभग **6 से 7.5 टन**)।",
            },
            "steps": {
                "en": [
                    "Prepare deep ploughing and open ridges and furrows **90 to 120 cm** apart.",
                    "Select healthy, disease-free cane and cut setts cleanly with a sharp knife.",
                    "Treat setts before planting as advised by your local agricultural officer to protect against rot.",
                    "Place setts end-to-end in the furrow with buds facing sideways, cover with **2 to 3 cm** soil, and give light irrigation.",
                ],
                "mr": [
                    "जमीन खोल नांगरून **९० ते १२० सेमी** अंतरावर सऱ्या पाडा.",
                    "रोगमुक्त पिकातील निरोगी बेणे निवडून धारदार कोयत्याने दोन डोळ्यांचे तुकडे करा.",
                    "कुजवा टाळण्यासाठी लागवडीपूर्वी कृषी अधिकाऱ्यांच्या सल्ल्यानुसार बेणे प्रक्रिया करा.",
                    "सरीत डोळे बाजूला राहतील असे बेणे लावून **२ ते ३ सेमी** मातीची भर द्या आणि हलके पाणी द्या.",
                ],
                "hi": [
                    "खेत की गहरी जुताई करके **90 से 120 सेमी** की दूरी पर नालियां (कूड़) बनाएं।",
                    "रोग-मुक्त खेत से स्वस्थ गन्ना चुनकर तेज धार से दो आंख वाले टुकड़े काटें।",
                    "सड़न से बचाने के लिए बुवाई से पहले कृषि अधिकारी की सलाह से बीज उपचार करें।",
                    "नालियों में आंखें बगल में रखते हुए टुकड़े रखें, **2 से 3 सेमी** मिट्टी से ढकें और हल्की सिंचाई करें।",
                ],
            },
            "advice": {
                "en": "Never use setts from red-rot or mosaic-affected fields. For single-bud nursery seedlings, seed quantity is lower.",
                "mr": "लाल कुजवा किंवा केवडा (मोझॅक) झालेल्या शेतातील बेणे अजिबात वापरू नका. एक-डोळा रोपवाटिका पद्धतीत बेणे कमी लागते.",
                "hi": "लाल सड़न या मोज़ेक रोग वाले खेत से बीज गन्ना कभी न लें। सिंगल-बड पौध विधि में बीज कम लगता है।",
            },
            "followup": {
                "en": "Are you planting two-bud setts directly in furrows or using single-bud nursery seedlings?",
                "mr": "तुम्ही थेट सरीत दोन डोळ्यांचे बेणे लावणार आहात की एक-डोळा रोपे (ट्रे) लावणार आहात?",
                "hi": "क्या आप सीधे नाली में दो आंख वाले टुकड़े बोएंगे या सिंगल-बड पौध (ट्रे) लगाएंगे?",
            },
        },
        "spacing": {
            "direct": {
                "en": "Keep **90 to 120 cm (3 to 4 feet)** distance between sugarcane rows for good sunlight, airflow, and easy interculture.",
                "mr": "ऊस पिकात चांगला सूर्यप्रकाश, हवा खेळती राहण्यासाठी आणि आंतरमशागतीसाठी दोन सऱ्यांमध्ये **९० ते १२० सेमी (३ ते ४ फूट)** अंतर ठेवा.",
                "hi": "गन्ने में अच्छी धूप, हवा और निराई-गुड़ाई के लिए कतार से कतार की दूरी **90 से 120 सेमी (3 से 4 फीट)** रखें।",
            },
            "quantity": {
                "en": "- **Normal row spacing:** **90 to 105 cm** (Suru / Pre-seasonal).\n- **Wide-row / drip spacing:** **120 to 150 cm (4 to 5 feet)** for paired-row or tractor work.",
                "mr": "- **सामान्य सरी अंतर:** **९० ते १०५ सेमी** (सुरू / पूर्वहंगामी).\n- **रुंद सरी / ठिबक पद्धत:** **१२० ते १५० सेमी (४ ते ५ फूट)**.",
                "hi": "- **सामान्य कतार दूरी:** **90 से 105 सेमी** (सुरू / पूर्व-मौसमी)।\n- **चौड़ी कतार / ड्रिप विधि:** **120 से 150 सेमी (4 से 5 फीट)**।",
            },
            "steps": {
                "en": [
                    "Mark straight furrows at **90 to 120 cm** spacing.",
                    "If using wide-row **120 cm** spacing, keep paired rows **30 cm** apart if intercropping.",
                ],
                "mr": [
                    "**९० ते १२० सेमी** अंतरावर सरळ सऱ्या पाडा.",
                    "रुंद सरी (**१२० सेमी**) पद्धतीत आंतरपीक घ्यायचे असल्यास पट्टा पद्धत वापरू शकता.",
                ],
                "hi": [
                    "**90 से 120 सेमी** की दूरी पर सीधी नालियां बनाएं।",
                    "चौड़ी कतार (**120 सेमी**) में सहफसली खेती के लिए जोड़ी कतार विधि अपना सकते हैं।",
                ],
            },
            "advice": {
                "en": "Very narrow spacing increases humidity and fungal diseases like rust.",
                "mr": "खूप जवळ लागवड केल्यास शेतात आर्द्रता वाढून तांबेरा रोगाचा धोका वाढतो.",
                "hi": "बहुत घनी बुवाई से खेत में नमी बढ़ती है और रतुआ जैसे रोग जल्दी लगते हैं।",
            },
            "followup": {
                "en": "Are you using flood irrigation or drip irrigation in your sugarcane field?",
                "mr": "तुमच्या ऊस शेतात पाटपाणी आहे की ठिबक सिंचन?",
                "hi": "क्या आपके गन्ने के खेत में खुला पानी है या ड्रिप सिंचाई?",
            },
        },
        "fertilizer": {
            "direct": {
                "en": "Sugarcane needs balanced Nitrogen, Phosphorus, and Potash (NPK) split across planting and early growth stages based on your soil test.",
                "mr": "ऊस पिकाला माती परीक्षणानुसार नत्र, स्फुरद आणि पालाश (NPK) ही खते लागवडीपासून मोठ्या बांधणीपर्यंत विभागून द्यावीत.",
                "hi": "गन्ने को मिट्टी जांच के अनुसार नाइट्रोजन, फास्फोरस और पोटाश (NPK) बुवाई से लेकर मिट्टी चढ़ाने तक बांटकर देना चाहिए।",
            },
            "quantity": {
                "en": "- **General Suru Sugarcane (MPKV/ICAR):** **250 kg N : 115 kg P₂O₅ : 115 kg K₂O per hectare** (~**100 kg N : 46 kg P₂O₅ : 46 kg K₂O per acre**).\n- **Product note — Urea (46% N):**\n  1. **Product name:** Urea (46% Nitrogen).\n  2. **Why it is needed:** Gives nitrogen for green leaf growth and tillering (it is a **fertilizer**, NOT a disease medicine).\n  3. **Quantity required:** Total ~**215 kg Urea per acre** split across **4 doses** (do not put all at once).\n  4. **How to apply:** Apply near the root zone and cover with soil, or give through drip.\n  5. **When to apply:** At planting (10%), 6–8 weeks (40%), 12–14 weeks (10%), and earthing-up (40%).\n  6. **Safety precautions:** Never apply Urea on wet leaves or to cure diseases; excess Urea invites pests and rust.",
                "mr": "- **सुरू ऊस सर्वसाधारण प्रमाण (MPKV/ICAR):** **२५० किलो नत्र : ११५ किलो स्फुरद : ११५ किलो पालाश प्रति हेक्टर** (सुमारे **१०० किलो नत्र : ४६ किलो स्फुरद : ४६ किलो पालाश प्रति एकर**).\n- **खत माहिती — युरिया (४६% नत्र):**\n  1. **उत्पादनाचे नाव:** युरिया (४६% नत्र).\n  2. **कशासाठी गरजेचे:** पानांची हिरवी वाढ व फुटव्यांसाठी नत्र देते (**हे खत आहे, रोगाचे औषध नाही**).\n  3. **प्रमाण:** एकरी एकूण सुमारे **२१५ किलो युरिया** **४ हप्त्यांत** विभागून द्या (एकाच वेळी टाकू नका).\n  4. **कसे द्यावे:** मुळांजवळ मातीत मिसळून द्या किंवा ठिबकमधून द्या.\n  5. **कधी द्यावे:** लागवड (१०%), ६–८ आठवडे (४०%), १२–१४ आठवडे (१०%) आणि मोठी बांधणी (४०%).\n  6. **काळजी:** ओल्या पानांवर किंवा रोग बरा करण्यासाठी युरिया टाकू नका; जास्त युरियाने कीड व तांबेरा वाढतो.",
                "hi": "- **सुरू गन्ना सामान्य मात्रा (MPKV/ICAR):** **250 किग्रा नाइट्रोजन : 115 किग्रा फास्फोरस : 115 किग्रा पोटाश प्रति हेक्टेयर** (लगभग **100 किग्रा N : 46 किग्रा P₂O₅ : 46 किग्रा K₂O प्रति एकड़**)।\n- **खाद विवरण — यूरिया (46% N):**\n  1. **उत्पाद का नाम:** यूरिया (46% नाइट्रोजन)।\n  2. **क्यों जरूरी है:** पत्तों की बढ़वार और कल्लों के लिए नाइट्रोजन देता है (**यह खाद है, बीमारी की दवा नहीं**)।\n  3. **मात्रा:** प्रति एकड़ कुल लगभग **215 किग्रा यूरिया** **4 किस्तों** में बांटकर दें (एक साथ न डालें)।\n  4. **कैसे डालें:** जड़ों के पास मिट्टी में मिलाकर दें या ड्रिप से चलाएं।\n  5. **कब डालें:** बुवाई (10%), 6–8 सप्ताह (40%), 12–14 सप्ताह (10%) और मिट्टी चढ़ाते समय (40%)।\n  6. **सावधानी:** गीले पत्तों पर या रोग ठीक करने के लिए यूरिया न डालें; ज्यादा यूरिया से कीट व रतुआ बढ़ते हैं।",
            },
            "steps": {
                "en": [
                    "Give full Phosphorus and Potash at planting (or split Potash at earthing-up).",
                    "Split Nitrogen (Urea) into 4 doses instead of one heavy dose.",
                    "Irrigate lightly after applying soil fertilizer.",
                ],
                "mr": [
                    "संपूर्ण स्फुरद आणि पालाश लागवडीच्या वेळी (किंवा पालाश बांधणीला विभागून) द्या.",
                    "युरिया एकाच वेळी न देता ४ हप्त्यांत विभागून द्या.",
                    "खत दिल्यानंतर हलके पाणी द्या.",
                ],
                "hi": [
                    "पूरा फास्फोरस और पोटाश बुवाई के समय (या पोटाश मिट्टी चढ़ाते समय बांटकर) दें।",
                    "यूरिया को एक साथ न डालकर 4 किस्तों में बांटकर दें।",
                    "खाद डालने के बाद हल्की सिंचाई करें।",
                ],
            },
            "advice": {
                "en": "Always adjust doses using your Soil Health Card. Urea is a fertilizer, not a disease treatment.",
                "mr": "माती आरोग्य पत्रिकेनुसार खताचे प्रमाण ठरवा. युरिया हे खत आहे, रोगावरील औषध नाही.",
                "hi": "मिट्टी स्वास्थ्य कार्ड के अनुसार खाद की मात्रा तय करें। यूरिया एक खाद है, रोग की दवा नहीं।",
            },
            "followup": {
                "en": "Do you have a recent soil test report, and is your sugarcane Suru, Pre-seasonal, or Adsali?",
                "mr": "तुमच्याकडे माती परीक्षण अहवाल आहे का, आणि ऊस सुरू, पूर्वहंगामी की आडसाली आहे?",
                "hi": "क्या आपके पास मिट्टी जांच रिपोर्ट है, और आपका गन्ना सुरू, पूर्व-मौसमी या अडसाली है?",
            },
        },
        "harvesting": {
            "direct": {
                "en": "Harvest sugarcane when the crop matures (11–12 months for Suru, 14–16 months for Adsali) and juice Brix reaches 18–20%.",
                "mr": "सुरू ऊस ११–१२ महिन्यांत आणि आडसाली ऊस १४–१६ महिन्यांत पक्व होतो (ब्रिक्स १८–२०%) तेव्हा कापणी करावी.",
                "hi": "सुरू गन्ना 11–12 महीने में और अडसाली गन्ना 14–16 महीने में पकता है (ब्रिक्स 18–20% होने पर कटाई करें)।",
            },
            "quantity": {
                "en": "- **Maturity age:** **11–12 months** (Suru) | **14–16 months** (Adsali).\n- **Stop irrigation:** **15 to 20 days** before harvesting.",
                "mr": "- **पक्वता कालावधी:** **११–१२ महिने** (सुरू) | **१४–१६ महिने** (आडसाली).\n- **पाणी बंद करणे:** कापणीपूर्वी **१५ ते २० दिवस** आधी पाणी बंद करा.",
                "hi": "- **पकने का समय:** **11–12 महीने** (सुरू) | **14–16 महीने** (अडसाली)।\n- **सिंचाई बंद करें:** कटाई से **15 से 20 दिन** पहले पानी बंद कर दें।",
            },
            "steps": {
                "en": [
                    "Stop irrigation 15–20 days before harvest so sugar content increases.",
                    "Cut the cane cleanly at ground level to get higher weight and healthy ratoon.",
                    "Send harvested cane to the sugar mill within 24 hours to avoid sucrose loss.",
                ],
                "mr": [
                    "साखर उतारा वाढण्यासाठी कापणीपूर्वी १५–२० दिवस पाणी बंद करा.",
                    "जमिनीलगत धारदार कोयत्याने तोडणी करा म्हणजे वजन चांगले मिळते व खोडवा चांगला येतो.",
                    "तोडलेला ऊस २४ तासांच्या आत कारखान्याला पाठवा.",
                ],
                "hi": [
                    "चीनी की मात्रा बढ़ाने के लिए कटाई से 15–20 दिन पहले सिंचाई रोक दें।",
                    "जमीन की सतह से सटाकर कटाई करें ताकि वजन अच्छा मिले और पेड़ी फसल स्वस्थ रहे।",
                    "कटाई के 24 घंटे के अंदर गन्ना मिल में पहुंचाएं।",
                ],
            },
            "advice": {
                "en": "Do not burn trash if you plan to keep a ratoon crop; trash mulching saves moisture.",
                "mr": "खोडवा ठेवायचा असल्यास पाचट जाळू नका; पाचट आच्छादनामुळे ओलावा टिकतो.",
                "hi": "यदि पेड़ी फसल रखनी है तो सूखी पत्तियां (पतेला) न जलाएं; मल्चिंग से नमी बचती है।",
            },
            "followup": {
                "en": "How many months old is your sugarcane crop right now?",
                "mr": "तुमचा ऊस सध्या किती महिन्यांचा झाला आहे?",
                "hi": "अभी आपकी गन्ने की फसल कितने महीने की हो गई है?",
            },
        },
    },
    "onion": {
        "seed_planting": {
            "direct": {
                "en": "For onion, raise healthy seedlings in a nursery and transplant them at 6–8 weeks of age.",
                "mr": "कांद्यासाठी रोपवाटिकेत निरोगी रोपे तयार करून ६ ते ८ आठवड्यांनी लागवड करावी.",
                "hi": "प्याज के लिए नर्सरी में स्वस्थ पौध तैयार करके 6 से 8 सप्ताह की उम्र में रोपाई करें।",
            },
            "quantity": {
                "en": "- **Seed rate:** **3 to 4 kg per acre** (**8 to 10 kg per hectare**) for nursery sowing.",
                "mr": "- **बियाणे प्रमाण:** रोपवाटिकेसाठी **३ ते ४ किलो प्रति एकर** (**८ ते १० किलो प्रति हेक्टर**).",
                "hi": "- **बीज की मात्रा:** नर्सरी के लिए **3 से 4 किग्रा प्रति एकड़** (**8 से 10 किग्रा प्रति हेक्टेयर**)।",
            },
            "steps": {
                "en": [
                    "Prepare raised nursery beds (**1 m wide, 15 cm high**) with well-rotted compost.",
                    "Sow treated seed thinly in lines **5 to 7 cm** apart.",
                    "Transplant healthy pencil-thick seedlings at **6–7 weeks** (Kharif) or **7–8 weeks** (Rabi).",
                ],
                "mr": [
                    "कुजलेले शेणखत मिसळून **१ मीटर रुंद व १५ सेमी उंच** गादीवाफे तयार करा.",
                    "**५ ते ७ सेमी** अंतरावर पातळ ओळीत बीजप्रक्रिया केलेले बियाणे पेरा.",
                    "पेन्सिलसारख्या जाडीची निरोगी रोपे **६–७ आठवड्यांनी** (खरीप) किंवा **७–८ आठवड्यांनी** (रब्बी) लावा.",
                ],
                "hi": [
                    "अच्छी सड़ी गोबर खाद मिलाकर **1 मीटर चौड़ी और 15 सेमी ऊंची** उठी हुई क्यारियां बनाएं।",
                    "**5 से 7 सेमी** की दूरी पर कतारों में उपचारित बीज की पतली बुवाई करें।",
                    "पेंसिल जैसी मोटी स्वस्थ पौध **6–7 सप्ताह** (खरीफ) या **7–8 सप्ताह** (रबी) में रोपें।",
                ],
            },
            "advice": {
                "en": "Avoid sowing too densely in the nursery, as weak seedlings catch damping-off and blight easily.",
                "mr": "रोपवाटिकेत खूप दाट पेरणी करू नका; अशक्त रोपांवर मर व करपा रोग लवकर येतो.",
                "hi": "नर्सरी में बहुत घनी बुवाई न करें; कमजोर पौध में गलन और झुलसा जल्दी लगता है।",
            },
            "followup": {
                "en": "Which season are you growing onion in — Kharif, Rangda, or Rabi?",
                "mr": "तुम्ही कांदा कोणत्या हंगामात लावत आहात — खरीप, रांगडा की रब्बी?",
                "hi": "आप प्याज किस मौसम में लगा रहे हैं — खरीफ, रांगड़ा या रबी?",
            },
        },
        "spacing": {
            "direct": {
                "en": "Plant onion seedlings at **15 x 10 cm** spacing for uniform, good-sized bulbs.",
                "mr": "एकसारख्या आणि चांगल्या आकाराच्या कांद्यासाठी रोपे **१५ x १० सेमी** अंतरावर लावा.",
                "hi": "समान और अच्छे आकार के प्याज के लिए पौध **15 x 10 सेमी** की दूरी पर लगाएं।",
            },
            "quantity": {
                "en": "- **Row-to-row:** **15 cm**\n- **Plant-to-plant:** **10 cm**\n- **Planting depth:** **2 to 3 cm** (do not bury deep).",
                "mr": "- **दोन ओळीतील अंतर:** **१५ सेमी**\n- **दोन रोपांतील अंतर:** **१० सेमी**\n- **खोली:** **२ ते ३ सेमी** (खोल लावू नका).",
                "hi": "- **कतार से कतार:** **15 सेमी**\n- **पौधे से पौधे:** **10 सेमी**\n- **गहराई:** **2 से 3 सेमी** (ज्यादा गहरी न लगाएं)।",
            },
            "steps": {
                "en": [
                    "Level the main field and make flat beds or broad-bed furrows (BBF).",
                    "Trim the top one-third of tall seedling leaves if needed and plant at **15 x 10 cm**.",
                    "Give light irrigation immediately after transplanting.",
                ],
                "mr": [
                    "शेत सपाट करून सरी-वरंबा किंवा गादीवाफे (BBF) तयार करा.",
                    "रोपांची लागवड **१५ x १० सेमी** अंतरावर उथळ करा.",
                    "लागवडीनंतर लगेच हलके पाणी द्या.",
                ],
                "hi": [
                    "खेत समतल करके क्यारियां या उठी हुई मेड़ें (BBF) बनाएं।",
                    "**15 x 10 सेमी** की दूरी पर उथली रोपाई करें।",
                    "रोपाई के तुरंत बाद हल्की सिंचाई करें।",
                ],
            },
            "advice": {
                "en": "Deep planting reduces bulb size; very close spacing increases purple blotch and thrips.",
                "mr": "खोल लागवड केल्यास कांद्याचा आकार लहान राहतो; खूप दाट लागवडीने करपा व फुलकिडे वाढतात.",
                "hi": "गहरी रोपाई से कंद छोटा रहता है; बहुत घनी रोपाई से झुलसा और थ्रिप्स बढ़ते हैं।",
            },
            "followup": None,
        },
        "fertilizer": {
            "direct": {
                "en": "Onion needs balanced NPK with Sulphur for good bulb size and storage life. Stop nitrogen after 45 days.",
                "mr": "कांद्याचा आकार व साठवणूक क्षमता वाढण्यासाठी NPK सोबत गंधक (सल्फर) गरजेचे असते. ४५ दिवसांनंतर नत्र (युरिया) बंद करा.",
                "hi": "प्याज के अच्छे आकार और भंडारण के लिए NPK के साथ सल्फर (गंधक) जरूरी है। 45 दिन के बाद नाइट्रोजन बंद कर दें।",
            },
            "quantity": {
                "en": "- **General Onion (ICAR-DOGR / MPKV):** **40 kg N : 20 kg P₂O₅ : 20 kg K₂O per acre** + **8–12 kg Sulphur per acre**.\n- **Product note — Urea (46% N):**\n  1. **Product name:** Urea (46% Nitrogen).\n  2. **Why it is needed:** Supports early leaf growth (it is a **fertilizer**, NOT a disease cure).\n  3. **Quantity required:** About **43 kg Urea/acre** at transplanting + **43 kg Urea/acre** at 30–40 days after transplanting.\n  4. **How to apply:** Broadcast evenly in moist soil or apply through drip.\n  5. **When to apply:** Half at planting and half at 30–40 days; stop by 45 days.\n  6. **Safety precautions:** Late Urea after 45 days causes thick necks, rotting in storage, and fungal blight.",
                "mr": "- **कांदा सर्वसाधारण प्रमाण (ICAR-DOGR / MPKV):** **४० किलो नत्र : २० किलो स्फुरद : २० किलो पालाश प्रति एकर** + **८–१२ किलो गंधक (सल्फर) प्रति एकर**.\n- **खत माहिती — युरिया (४६% नत्र):**\n  1. **उत्पादनाचे नाव:** युरिया (४६% नत्र).\n  2. **कशासाठी गरजेचे:** सुरुवातीच्या पानांच्या वाढीसाठी (**हे खत आहे, रोगाचे औषध नाही**).\n  3. **प्रमाण:** लागवडीला सुमारे **४३ किलो/एकर** आणि ३०–४० दिवसांनी **४३ किलो/एकर**.\n  4. **कसे द्यावे:** ओलसर जमिनीत समप्रमाणात द्या किंवा ठिबकमधून द्या.\n  5. **कधी द्यावे:** निम्मे लागवडीला आणि निम्मे ३०–४० दिवसांनी; ४५ दिवसांनंतर बंद करा.\n  6. **काळजी:** ४५ दिवसांनंतर युरिया दिल्यास मान जाड होते, कांदा साठवणुकीत सडतो व करपा वाढतो.",
                "hi": "- **प्याज सामान्य मात्रा (ICAR-DOGR / MPKV):** **40 किग्रा N : 20 किग्रा P₂O₅ : 20 किग्रा K₂O प्रति एकड़** + **8–12 किग्रा सल्फर प्रति एकड़**।\n- **खाद विवरण — यूरिया (46% N):**\n  1. **उत्पाद का नाम:** यूरिया (46% नाइट्रोजन)।\n  2. **क्यों जरूरी है:** शुरुआती पत्तों की बढ़वार के लिए (**यह खाद है, बीमारी की दवा नहीं**)।\n  3. **मात्रा:** रोपाई पर लगभग **43 किग्रा/एकड़** और 30–40 दिन बाद **43 किग्रा/एकड़**।\n  4. **कैसे डालें:** नम मिट्टी में बराबर बुरकाव करें या ड्रिप से दें।\n  5. **कब डालें:** आधा रोपाई पर और आधा 30–40 दिन पर; 45 दिन बाद बंद कर दें।\n  6. **सावधानी:** 45 दिन बाद यूरिया डालने से गर्दन मोटी होती है, भंडारण में प्याज सड़ता है और झुलसा बढ़ता है।",
            },
            "steps": {
                "en": [
                    "Mix full Phosphorus, Potash, Sulphur, and half Nitrogen before transplanting.",
                    "Give the remaining Nitrogen at 30–40 days after transplanting.",
                    "Do not apply Urea after 45 days.",
                ],
                "mr": [
                    "लागवडीपूर्वी संपूर्ण स्फुरद, पालाश, गंधक आणि निम्मे नत्र जमिनीत मिसळा.",
                    "उरलेले निम्मे नत्र ३०–४० दिवसांनी द्या.",
                    "४५ दिवसांनंतर युरिया अजिबात देऊ नका.",
                ],
                "hi": [
                    "रोपाई से पहले पूरा फास्फोरस, पोटाश, सल्फर और आधा नाइट्रोजन मिट्टी में मिलाएं।",
                    "बचा आधा नाइट्रोजन रोपाई के 30–40 दिन बाद दें।",
                    "45 दिन के बाद यूरिया बिल्कुल न डालें।",
                ],
            },
            "advice": {
                "en": "Check your soil test first so you do not waste money on extra fertilizer.",
                "mr": "अनावश्यक खर्च टाळण्यासाठी माती परीक्षणानुसारच खते वापरा.",
                "hi": "फालतू खर्च से बचने के लिए मिट्टी जांच के अनुसार ही खाद डालें।",
            },
            "followup": {
                "en": "How many days has it been since you transplanted your onion?",
                "mr": "तुमच्या कांद्याची लागवड करून किती दिवस झाले आहेत?",
                "hi": "आपकी प्याज की रोपाई किए कितने दिन हो गए हैं?",
            },
        },
        "harvesting": {
            "direct": {
                "en": "Harvest onion when **50 to 75% of the plant tops (necks) bend over naturally** and turn yellow.",
                "mr": "कांद्याच्या **५० ते ७५% माना नैसर्गिकरीत्या पिवळ्या पडून वाकल्यावर** कांदा काढणीस तयार होतो.",
                "hi": "जब प्याज के **50 से 75% पौधों की गर्दन (पत्ते) पीली पड़कर अपने आप झुक जाएं**, तब कटाई करें।",
            },
            "quantity": {
                "en": "- **Maturity sign:** **50–75% neck fall** (usually **100–120 days** after transplanting).\n- **Stop watering:** **10 to 15 days** before harvest.\n- **Field curing:** **3 to 5 days** in windrows, then **10 to 15 days** shade curing.",
                "mr": "- **पक्वतेचे लक्षण:** **५०–७५% मान पडणे** (साधारण **१००–१२० दिवसांत**).\n- **पाणी बंद:** काढणीपूर्वी **१० ते १५ दिवस** आधी.\n- **सुकावणी (क्युअरिंग):** शेतात **३–५ दिवस** आणि सावलीत **१०–१५ दिवस**.",
                "hi": "- **पकने का संकेत:** **50–75% गर्दन गिरना** (लगभग **100–120 दिन** में)।\n- **पानी बंद:** कटाई से **10 से 15 दिन** पहले।\n- **सुखाना (क्योरिंग):** खेत में **3–5 दिन** और छांव में **10–15 दिन**।",
            },
            "steps": {
                "en": [
                    "Stop irrigation 10–15 days before harvesting.",
                    "Pull bulbs gently and cure them in the field for 3–5 days with tops covering the next row's bulbs.",
                    "Cut tops leaving a **2 to 2.5 cm** neck above the bulb, and cure in shade before storage.",
                ],
                "mr": [
                    "काढणीपूर्वी १०–१५ दिवस पाणी बंद करा.",
                    "कांदे उपटून ३–५ दिवस शेतात पातीखाली झाकून सुकवा (उन्हाने डाग पडत नाहीत).",
                    "कांद्यावर **२ ते २.५ सेमी** मान ठेवून पात कापा आणि सावलीत १०–१५ दिवस सुकवून चाळीत साठवा.",
                ],
                "hi": [
                    "कटाई से 10–15 दिन पहले सिंचाई बंद करें।",
                    "प्याज उखाड़कर 3–5 दिन खेत में पत्तों से ढककर सुखाएं ताकि धूप से दाग न पड़ें।",
                    "कंद के ऊपर **2 से 2.5 सेमी** गर्दन छोड़कर पत्ते काटें और छांव में सुखाकर भंडारण करें।",
                ],
            },
            "advice": {
                "en": "Do not cut the neck too close to the bulb; leaving 2–2.5 cm prevents storage rot.",
                "mr": "कांद्याची मान अगदी मुळाशी कापू नका; २–२.५ सेमी मान ठेवल्यास कांदा चाळीत सडत नाही.",
                "hi": "गर्दन को कंद से बिल्कुल सटाकर न काटें; 2–2.5 सेमी छोड़ने से भंडारण में सड़न नहीं होती।",
            },
            "followup": None,
        },
    },
    "tomato": {
        "seed_planting": {
            "direct": {
                "en": "Raise tomato seedlings in a protected nursery/pro-tray and transplant at 25–30 days (4–5 leaf stage).",
                "mr": "टोमॅटोची रोपे गादीवाफ्यावर किंवा प्रो-ट्रेमध्ये तयार करून २५ ते ३० दिवसांनी (४–५ पानांवर) लागवड करा.",
                "hi": "टमाटर की पौध नर्सरी या प्रो-ट्रे में तैयार करके 25 से 30 दिन (4–5 पत्ती अवस्था) में रोपाई करें।",
            },
            "quantity": {
                "en": "- **Hybrid seed:** **60 to 80 g per acre** (**150 to 200 g per hectare**).\n- **Open-pollinated seed:** **120 to 160 g per acre** (**300 to 400 g per hectare**).",
                "mr": "- **संकरित (हायब्रीड) बियाणे:** **६० ते ८० ग्रॅम प्रति एकर** (**१५० ते २०० ग्रॅम प्रति हेक्टर**).\n- **सुधारित (OP) बियाणे:** **१२० ते १६० ग्रॅम प्रति एकर** (**३०० ते ४०० ग्रॅम प्रति हेक्टर**).",
                "hi": "- **हाइब्रिड बीज:** **60 से 80 ग्राम प्रति एकड़** (**150 से 200 ग्राम प्रति हेक्टेयर**)।\n- **सामान्य (OP) बीज:** **120 से 160 ग्राम प्रति एकड़** (**300 से 400 ग्राम प्रति हेक्टेयर**)।",
            },
            "steps": {
                "en": [
                    "Sow seeds in clean cocopeat pro-trays or raised nursery beds under insect-proof net.",
                    "Water lightly every day without waterlogging.",
                    "Transplant healthy seedlings in the evening at 25–30 days and irrigate immediately.",
                ],
                "mr": [
                    "कीड-प्रतिबंधक जाळीखाली प्रो-ट्रे किंवा गादीवाफ्यावर बियाणे पेरा.",
                    "पाणी साचू न देता दररोज हलके पाणी द्या.",
                    "२५–३० दिवसांची निरोगी रोपे संध्याकाळी शेतात लावून लगेच पाणी द्या.",
                ],
                "hi": [
                    "कीट-रोधी जाली के नीचे प्रो-ट्रे या उठी हुई क्यारी में बीज बोएं।",
                    "जलभराव किए बिना रोज हल्का पानी दें।",
                    "25–30 दिन की स्वस्थ पौध शाम के समय खेत में लगाकर तुरंत सिंचाई करें।",
                ],
            },
            "advice": {
                "en": "Using an insect-proof net in the nursery protects seedlings from whitefly and leaf curl virus.",
                "mr": "रोपवाटिकेत कीड-प्रतिबंधक जाळी वापरल्यास पांढरी माशी व चुरडा-मुरडा विषाणूपासून बचाव होतो.",
                "hi": "नर्सरी में कीट-रोधी जाली लगाने से सफेद मक्खी और पत्ती मरोड़ वायरस से बचाव होता है।",
            },
            "followup": {
                "en": "Are you growing a hybrid variety or a local/open-pollinated tomato variety?",
                "mr": "तुम्ही संकरित (हायब्रीड) वाण लावत आहात की देशी/सुधारित वाण?",
                "hi": "क्या आप हाइब्रिड किस्म लगा रहे हैं या सामान्य किस्म?",
            },
        },
        "spacing": {
            "direct": {
                "en": "Plant tomato at **60 to 90 cm** between rows and **45 to 60 cm** between plants depending on variety.",
                "mr": "टोमॅटोची लागवड वाणानुसार दोन ओळींत **६० ते ९० सेमी** आणि दोन झाडांत **४५ ते ६० सेमी** अंतरावर करा.",
                "hi": "टमाटर में किस्म के अनुसार कतार से कतार **60 से 90 सेमी** और पौधे से पौधे **45 से 60 सेमी** दूरी रखें।",
            },
            "quantity": {
                "en": "- **Determinate (bush):** **60 x 45 cm**\n- **Indeterminate (tall/staked):** **90 x 45–60 cm**",
                "mr": "- **बुटके वाण:** **६० x ४५ सेमी**\n- **उंच/तारेवरचे वाण:** **९० x ४५–६० सेमी**",
                "hi": "- **बौनी किस्म:** **60 x 45 सेमी**\n- **लंबी/सहारे वाली किस्म:** **90 x 45–60 सेमी**",
            },
            "steps": {
                "en": [
                    "Prepare raised beds **90 cm** apart with drip line if available.",
                    "Plant seedlings at **45 to 60 cm** spacing along the row.",
                    "Provide bamboo/wire staking for tall varieties at 25–30 days.",
                ],
                "mr": [
                    "**९० सेमी** अंतरावर गादीवाफे तयार करून ठिबक नळी टाका.",
                    "सरीवर **४५ ते ६० सेमी** अंतरावर रोपे लावा.",
                    "उंच वाणांना २५–३० दिवसांनी बांबू व तारेचा आधार द्या.",
                ],
                "hi": [
                    "**90 सेमी** की दूरी पर उठी हुई मेड़ें बनाएं और ड्रिप लाइन बिछाएं।",
                    "कतार में **45 से 60 सेमी** दूरी पर पौधे लगाएं।",
                    "लंबी किस्मों को 25–30 दिन पर बांस और तार का सहारा दें।",
                ],
            },
            "advice": {
                "en": "Proper spacing lets air dry morning dew quickly, reducing early and late blight.",
                "mr": "योग्य अंतरामुळे सकाळचे दव लवकर सुकते व करपा रोग कमी राहतो.",
                "hi": "सही दूरी से सुबह की ओस जल्दी सूखती है और झुलसा रोग कम लगता है।",
            },
            "followup": None,
        },
        "fertilizer": {
            "direct": {
                "en": "Tomato needs balanced NPK plus Calcium and Boron for strong flowering and crack-free fruits.",
                "mr": "टोमॅटोला चांगली फळे व फुलधारणेसाठी संतुलित NPK सोबत कॅल्शियम व बोरॉन देणे गरजेचे असते.",
                "hi": "टमाटर में अच्छे फूल और फल के लिए संतुलित NPK के साथ कैल्शियम और बोरॉन जरूरी होता है।",
            },
            "quantity": {
                "en": "- **General Tomato (MPKV/ICAR):** **40–80 kg N : 20–40 kg P₂O₅ : 20–40 kg K₂O per acre** (higher for hybrids).\n- **Product note — Urea (46% N):**\n  1. **Product name:** Urea (46% Nitrogen).\n  2. **Why it is needed:** Supports early stem/leaf growth (**fertilizer**, NOT a disease treatment).\n  3. **Quantity required:** Split in **3 doses** (at planting, 25 days, 45 days) as per soil test.\n  4. **How to apply:** Side-dress near roots or give via drip.\n  5. **When to apply:** Vegetative stage; reduce Nitrogen once fruiting starts.\n  6. **Safety precautions:** Excess Urea during fruiting causes soft growth, blight, and fruit drop.",
                "mr": "- **टोमॅटो सर्वसाधारण प्रमाण:** **४०–८० किलो नत्र : २०–४० किलो स्फुरद : २०–४० किलो पालाश प्रति एकर** (हायब्रीडसाठी जास्त).\n- **खत माहिती — युरिया (४६% नत्र):**\n  1. **उत्पादनाचे नाव:** युरिया (४६% नत्र).\n  2. **कशासाठी गरजेचे:** सुरुवातीच्या वाढीसाठी नत्र देते (**हे खत आहे, रोगाचे औषध नाही**).\n  3. **प्रमाण:** माती परीक्षणानुसार **३ हप्त्यांत** विभागून द्या.\n  4. **कसे द्यावे:** मुळांजवळ मातीत किंवा ठिबकमधून द्या.\n  5. **कधी द्यावे:** लागवड, २५ दिवस आणि ४५ दिवसांनी; फळे लागल्यावर नत्र कमी करा.\n  6. **काळजी:** फळधारणेच्या काळात जास्त युरिया टाकल्यास करपा वाढतो व फळे गळतात.",
                "hi": "- **टमाटर सामान्य मात्रा:** **40–80 किग्रा N : 20–40 किग्रा P₂O₅ : 20–40 किग्रा K₂O प्रति एकड़** (हाइब्रिड के लिए अधिक)।\n- **खाद विवरण — यूरिया (46% N):**\n  1. **उत्पाद का नाम:** यूरिया (46% नाइट्रोजन)।\n  2. **क्यों जरूरी है:** शुरुआती बढ़वार के लिए (**यह खाद है, बीमारी की दवा नहीं**)।\n  3. **मात्रा:** मिट्टी जांच के अनुसार **3 किस्तों** में दें।\n  4. **कैसे डालें:** जड़ों के पास मिट्टी में या ड्रिप से दें।\n  5. **कब डालें:** रोपाई, 25 दिन और 45 दिन पर; फल लगते समय नाइट्रोजन कम करें।\n  6. **सावधानी:** फलन के समय ज्यादा यूरिया से झुलसा बढ़ता है और फूल-फल झड़ते हैं।",
            },
            "steps": {
                "en": [
                    "Apply compost and basal Phosphorus/Potash before transplanting.",
                    "Split Nitrogen and Potash through early growth and flowering.",
                    "Watch for Calcium deficiency (blossom-end rot) and consult KVK if needed.",
                ],
                "mr": [
                    "लागवडीपूर्वी शेणखत व पायाभूत स्फुरद/पालाश द्या.",
                    "वाढीच्या व फुलोऱ्याच्या काळात नत्र व पालाश विभागून द्या.",
                    "फळांच्या खालच्या बाजूला काळे डाग दिसल्यास कॅल्शियम कमतरतेसाठी KVK सल्ला घ्या.",
                ],
                "hi": [
                    "रोपाई से पहले गोबर खाद और आधारभूत फास्फोरस/पोटाश डालें।",
                    "बढ़वार और फूल आने पर नाइट्रोजन व पोटाश बांटकर दें।",
                    "फल के नीचे काला धब्बा दिखे तो कैल्शियम की कमी के लिए KVK से सलाह लें।",
                ],
            },
            "advice": {
                "en": "Do not apply Urea to stop leaf spots or blight; it is only a fertilizer.",
                "mr": "पानांवरील डाग किंवा करपा थांबवण्यासाठी युरिया टाकू नका; ते फक्त खत आहे.",
                "hi": "पत्तों के धब्बे या झुलसा रोकने के लिए यूरिया न डालें; यह सिर्फ खाद है।",
            },
            "followup": None,
        },
        "harvesting": {
            "direct": {
                "en": "Tomato picking starts **60 to 75 days** after transplanting when fruits reach the breaker/pink or red stage.",
                "mr": "लागवडीनंतर **६० ते ७५ दिवसांत** टोमॅटोची तोडणी सुरू होते (फळे पिवळसर-गुलाबी किंवा लाल झाल्यावर तोडावीत).",
                "hi": "रोपाई के **60 से 75 दिन बाद** टमाटर की तुड़ाई शुरू होती है (फल गुलाबी या लाल होने पर तोड़ें)।",
            },
            "quantity": {
                "en": "- **First harvest:** **60–75 days** after transplanting.\n- **Picking interval:** Every **3 to 4 days**.",
                "mr": "- **पहिली तोडणी:** लागवडीनंतर **६०–७५ दिवसांनी**.\n- **तोडणी अंतर:** दर **३ ते ४ दिवसांनी**.",
                "hi": "- **पहली तुड़ाई:** रोपाई के **60–75 दिन बाद**।\n- **तुड़ाई अंतराल:** हर **3 से 4 दिन** में।",
            },
            "steps": {
                "en": [
                    "Pick fruits in cool morning hours with the stem cap intact.",
                    "Pick at pink/breaker stage for distant markets, or full red for local sale.",
                    "Wait until any chemical Pre-Harvest Interval (PHI) has passed before picking.",
                ],
                "mr": [
                    "सकाळच्या थंड वेळेत देठासह फळे तोडा.",
                    "लांबच्या बाजारासाठी गुलाबी/तांबूस अवस्थेत आणि स्थानिक बाजारासाठी पूर्ण लाल झाल्यावर तोडा.",
                    "कोणतीही फवारणी केली असल्यास काढणीपूर्वीचा प्रतीक्षा काळ (PHI) पूर्ण झाल्यावरच तोडणी करा.",
                ],
                "hi": [
                    "सुबह के ठंडे समय में डंठल सहित फल तोड़ें।",
                    "दूर की मंडी के लिए गुलाबी अवस्था में और नजदीकी बाजार के लिए पूरी तरह लाल होने पर तोड़ें।",
                    "यदि कोई छिड़काव किया है तो प्रतीक्षा समय (PHI) पूरा होने के बाद ही तुड़ाई करें।",
                ],
            },
            "advice": {
                "en": "Sort out cracked or diseased fruits separately so healthy crates stay fresh.",
                "mr": "तडकलेली किंवा रोगट फळे वेगळी काढा म्हणजे चांगली फळे खराब होणार नाहीत.",
                "hi": "फटे या खराब फल अलग कर दें ताकि बाकी टमाटर सुरक्षित रहें।",
            },
            "followup": None,
        },
    },
    "soybean": {
        "seed_planting": {
            "direct": {
                "en": "For soybean, use **26 to 30 kg** of certified, germination-tested seed per acre (**65 to 75 kg per hectare**).",
                "mr": "सोयाबीन पेरणीसाठी उगवणक्षमता तपासलेले **२६ ते ३० किलो प्रति एकर** (**६५ ते ७५ किलो प्रति हेक्टर**) प्रमाणित बियाणे वापरा.",
                "hi": "सोयाबीन की बुवाई के लिए अंकुरण जांच किया हुआ **26 से 30 किग्रा प्रति एकड़** (**65 से 75 किग्रा प्रति हेक्टेयर**) प्रमाणित बीज लें।",
            },
            "quantity": {
                "en": "- **Per acre:** **26 to 30 kg seed**\n- **Per hectare:** **65 to 75 kg seed**\n- **Sowing depth:** **3 to 4 cm** (never deeper than 5 cm).",
                "mr": "- **प्रति एकर:** **२६ ते ३० किलो बियाणे**\n- **प्रति हेक्टर:** **६५ ते ७५ किलो बियाणे**\n- **पेरणी खोली:** **३ ते ४ सेमी** (५ सेमी पेक्षा खोल पेरू नका).",
                "hi": "- **प्रति एकड़:** **26 से 30 किग्रा बीज**\n- **प्रति हेक्टेयर:** **65 से 75 किग्रा बीज**\n- **बुवाई गहराई:** **3 से 4 सेमी** (5 सेमी से ज्यादा गहरा न बोएं)।",
            },
            "steps": {
                "en": [
                    "Test seed germination (at least 70% needed) before sowing.",
                    "Treat seed with recommended Rhizobium/PSB biofertilizer before sowing.",
                    "Sow after **75–100 mm** good monsoon rain at **3 to 4 cm** depth.",
                ],
                "mr": [
                    "पेरणीपूर्वी बियाण्याची उगवणक्षमता तपासा (किमान ७०% असावी).",
                    "पेरणीपूर्वी रायझोबियम आणि पीएसबी (PSB) जिवाणू संवर्धकाची बीजप्रक्रिया करा.",
                    "चांगला पेरणीयोग्य पाऊस (**७५–१०० मिमी**) झाल्यावर **३ ते ४ सेमी** खोल पेरणी करा.",
                ],
                "hi": [
                    "बुवाई से पहले बीज के अंकुरण की जांच करें (कम से कम 70% होना चाहिए)।",
                    "बुवाई से पहले राइजोबियम और PSB जैव-उर्वरक से बीजोपचार करें।",
                    "अच्छी बारिश (**75–100 मिमी**) के बाद **3 से 4 सेमी** गहराई पर बुवाई करें।",
                ],
            },
            "advice": {
                "en": "Do not sow in dry soil or too deep, as soybean seedlings fail to emerge.",
                "mr": "कोरड्या जमिनीत किंवा खूप खोल पेरणी करू नका; सोयाबीनची उगवण कमी होते.",
                "hi": "सूखी मिट्टी में या बहुत गहरी बुवाई न करें, इससे अंकुरण कम होता है।",
            },
            "followup": None,
        },
        "spacing": {
            "direct": {
                "en": "Sow soybean at **45 cm** between rows and **5 to 7.5 cm** between plants.",
                "mr": "सोयाबीनची पेरणी दोन ओळींत **४५ सेमी** आणि दोन रोपांत **५ ते ७.५ सेमी** अंतरावर करा.",
                "hi": "सोयाबीन की बुवाई कतार से कतार **45 सेमी** और पौधे से पौधे **5 से 7.5 सेमी** दूरी पर करें।",
            },
            "quantity": {
                "en": "- **Row-to-row:** **45 cm** (1.5 feet)\n- **Plant-to-plant:** **5 to 7.5 cm**",
                "mr": "- **दोन ओळीतील अंतर:** **४५ सेमी** (१.५ फूट)\n- **दोन रोपांतील अंतर:** **५ ते ७.५ सेमी**",
                "hi": "- **कतार से कतार:** **45 सेमी** (1.5 फीट)\n- **पौधे से पौधे:** **5 से 7.5 सेमी**",
            },
            "steps": {
                "en": [
                    "Use a seed drill or Broad Bed Furrow (BBF) planter set to **45 cm** row spacing.",
                    "Keep dead furrows at regular intervals for rainwater drainage.",
                ],
                "mr": [
                    "**४५ सेमी** अंतरावर पाभरीने किंवा बीबीएफ (BBF) यंत्राने पेरणी करा.",
                    "अतिरिक्त पावसाचे पाणी निघून जाण्यासाठी ठराविक अंतरावर सऱ्या काढा.",
                ],
                "hi": [
                    "**45 सेमी** दूरी पर सीड ड्रिल या बीबीएफ (BBF) मशीन से बुवाई करें।",
                    "अतिरिक्त बारिश के पानी की निकासी के लिए बीच-बीच में नालियां बनाएं।",
                ],
            },
            "advice": {
                "en": "BBF planting protects soybean from both heavy rain waterlogging and dry spells.",
                "mr": "बीबीएफ (BBF) पद्धतीमुळे अतिवृष्टी आणि पावसाचा ताण या दोन्हींपासून सोयाबीनचे संरक्षण होते.",
                "hi": "बीबीएफ (BBF) विधि से बुवाई करने पर भारी बारिश और सूखे दोनों से फसल बचती है।",
            },
            "followup": None,
        },
        "fertilizer": {
            "direct": {
                "en": "Soybean is a legume and fixes much of its own nitrogen, so it mainly needs Phosphorus, Sulphur, and a small starter dose of Nitrogen.",
                "mr": "सोयाबीन हे कडधान्य पीक असल्यामुळे स्वतः नत्र तयार करते; त्यामुळे त्याला स्फुरद, गंधक आणि सुरुवातीला थोडे नत्र लागते.",
                "hi": "सोयाबीन दलहनी फसल है और खुद नाइट्रोजन बनाती है, इसलिए इसे मुख्य रूप से फास्फोरस, सल्फर और बुवाई पर हल्की नाइट्रोजन चाहिए।",
            },
            "quantity": {
                "en": "- **General Soybean (VNMKV/PDKV/ICAR):** **12 kg N : 24–30 kg P₂O₅ : 12 kg K₂O per acre** + **8 kg Sulphur per acre** at sowing.\n- **Product note — Urea (46% N):**\n  1. **Product name:** Urea (46% Nitrogen).\n  2. **Why it is needed:** Only a small starter dose if DAP is not used (**fertilizer**, NOT a disease medicine).\n  3. **Quantity required:** **Zero extra Urea** if DAP (18:46:0) is applied at sowing.\n  4. **How to apply:** Mix basal fertilizer in soil at sowing.\n  5. **When to apply:** At sowing only.\n  6. **Safety precautions:** Heavy Urea makes plants leafy, invites caterpillars, and reduces pod filling.",
                "mr": "- **सोयाबीन सर्वसाधारण प्रमाण:** पेरणीच्या वेळी **१२ किलो नत्र : २४–३० किलो स्फुरद : १२ किलो पालाश प्रति एकर** + **८ किलो गंधक प्रति एकर**.\n- **खत माहिती — युरिया (४६% नत्र):**\n  1. **उत्पादनाचे नाव:** युरिया (४६% नत्र).\n  2. **कशासाठी गरजेचे:** फक्त पेरणीला थोड्या सुरुवातीच्या वाढीसाठी (**हे खत आहे, रोगाचे औषध नाही**).\n  3. **प्रमाण:** पेरणीला डीएपी (DAP) दिले असल्यास **वेगळा युरिया देण्याची गरज नाही**.\n  4. **कसे द्यावे:** पेरणीच्या वेळी मातीत मिसळून द्या.\n  5. **कधी द्यावे:** फक्त पेरणीच्या वेळी.\n  6. **काळजी:** जास्त युरिया दिल्यास पाने जास्त वाढतात, अळीचा प्रादुर्भाव वाढतो आणि शेंगा कमी भरतात.",
                "hi": "- **सोयाबीन सामान्य मात्रा:** बुवाई पर **12 किग्रा N : 24–30 किग्रा P₂O₅ : 12 किग्रा K₂O प्रति एकड़** + **8 किग्रा सल्फर प्रति एकड़**।\n- **खाद विवरण — यूरिया (46% N):**\n  1. **उत्पाद का नाम:** यूरिया (46% नाइट्रोजन)।\n  2. **क्यों जरूरी है:** सिर्फ बुवाई के समय हल्की शुरुआत के लिए (**यह खाद है, बीमारी की दवा नहीं**)।\n  3. **मात्रा:** यदि बुवाई पर DAP डाला है तो **अलग से यूरिया की जरूरत नहीं**।\n  4. **कैसे डालें:** बुवाई के समय मिट्टी में मिलाकर दें।\n  5. **कब डालें:** केवल बुवाई के समय।\n  6. **सावधानी:** ज्यादा यूरिया डालने से पत्ते बढ़ते हैं, इल्ली का प्रकोप बढ़ता है और फलियां कम भरती हैं।",
            },
            "steps": {
                "en": [
                    "Apply full Phosphorus, Potash, and Sulphur at sowing.",
                    "Avoid top-dressing Urea on standing soybean unless a soil test shows severe deficiency.",
                ],
                "mr": [
                    "पेरणीच्या वेळी संपूर्ण स्फुरद, पालाश व गंधक द्या.",
                    "उभ्या सोयाबीनवर वरखत म्हणून युरिया टाकू नका.",
                ],
                "hi": [
                    "बुवाई के समय पूरा फास्फोरस, पोटाश और सल्फर दें।",
                    "खड़ी सोयाबीन फसल में ऊपर से यूरिया न डालें।",
                ],
            },
            "advice": {
                "en": "Treat seeds with Rhizobium culture instead of spending on extra Urea.",
                "mr": "जास्त युरियावर खर्च करण्यापेक्षा पेरणीपूर्वी रायझोबियमची बीजप्रक्रिया करा.",
                "hi": "ज्यादा यूरिया पर खर्च करने के बजाय बुवाई से पहले राइजोबियम से बीजोपचार करें।",
            },
            "followup": None,
        },
        "harvesting": {
            "direct": {
                "en": "Harvest soybean when **90 to 95% of pods turn yellow/brown** and leaves fall off (**95 to 110 days** after sowing).",
                "mr": "सोयाबीनच्या **९० ते ९५% शेंगा पिवळसर-तपकिरी होऊन पाने गळल्यावर** (पेरणीपासून **९५ ते ११० दिवसांत**) कापणी करावी.",
                "hi": "जब सोयाबीन की **90 से 95% फलियां पीली-भूरी हो जाएं** और पत्ते झड़ जाएं (बुवाई से **95 से 110 दिन** बाद), तब कटाई करें।",
            },
            "quantity": {
                "en": "- **Maturity:** **95–110 days** (when **90–95% pods** turn golden/brown).\n- **Safe grain moisture for storage:** **10 to 12%**.",
                "mr": "- **पक्वता कालावधी:** **९५–११० दिवस** (**९०–९५% शेंगा** पिवळ्या-तपकिरी झाल्यावर).\n- **साठवणुकीसाठी ओलावा:** **१० ते १२%**.",
                "hi": "- **पकने का समय:** **95–110 दिन** (**90–95% फलियां** सूखने पर)।\n- **भंडारण के लिए नमी:** **10 से 12%**।",
            },
            "steps": {
                "en": [
                    "Harvest promptly once pods dry so they do not shatter in the field.",
                    "Dry harvested bundles in the sun for 2–3 days before threshing.",
                    "Clean and dry grain to 10–12% moisture before bagging.",
                ],
                "mr": [
                    "शेंगा तडकून दाणे गळू नयेत म्हणून पक्व होताच वेळेत कापणी करा.",
                    "मळणीपूर्वी पेंढ्या २–३ दिवस उन्हात चांगल्या वाळवा.",
                    "दाणे १०–१२% ओलाव्यापर्यंत वाळवून स्वच्छ गोण्यांत भरा.",
                ],
                "hi": [
                    "फलियां चटककर दाने झड़ने से पहले समय पर कटाई करें।",
                    "गहाई (थ्रेशिंग) से पहले 2–3 दिन धूप में अच्छी तरह सुखाएं।",
                    "दाने 10–12% नमी तक सुखाकर साफ बोरियों में भरें।",
                ],
            },
            "advice": {
                "en": "Do not delay harvesting after pods dry, and avoid threshing at high drum speed to prevent seed cracking.",
                "mr": "कापणी उशिरा करू नका आणि मळणी यंत्राचा वेग मध्यम ठेवा म्हणजे दाणे फुटणार नाहीत.",
                "hi": "कटाई में देरी न करें और थ्रेशर की गति मध्यम रखें ताकि दाने न टूटें।",
            },
            "followup": None,
        },
    },
}


def build_practical_agronomy_reply(
    lang: str,
    crop: Optional[str],
    intent: str,
    has_soil_report: bool = False,
    has_crop_stage: bool = False,
    has_irrigation_info: bool = False,
) -> Optional[str]:
    """Returns a grounded 5-section practical answer for seed, spacing, fertilizer, or harvesting."""
    l = lang if lang in ("en", "mr", "hi") else "en"
    if not crop or crop not in AGRONOMY_DATA:
        return None
    entry = AGRONOMY_DATA[crop].get(intent)
    if not entry:
        return None

    followup = entry["followup"].get(l) if isinstance(entry.get("followup"), dict) else None
    # Do not re-ask information already known from farm/soil/crop profile
    if intent == "fertilizer" and has_soil_report:
        followup = None
    if intent == "spacing" and has_irrigation_info:
        followup = None
    if intent == "harvesting" and has_crop_stage:
        followup = None

    why_txt = entry["why"].get(l) if isinstance(entry.get("why"), dict) else None
    src_txt = entry["source"].get(l) if isinstance(entry.get("source"), dict) else DEFAULT_AGRONOMY_SOURCE[l]

    return format_five_section_advice(
        lang=l,
        direct_answer=entry["direct"][l],
        required_quantity=entry["quantity"][l],
        why_needed=why_txt,
        steps=entry["steps"][l],
        important_advice=entry["advice"][l],
        source=src_txt,
        followup_question=followup,
    )
