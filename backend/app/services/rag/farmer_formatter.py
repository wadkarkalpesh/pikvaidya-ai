"""
PikVaidya AI — Farmer-Friendly 8-Section Response Formatter
===========================================================
Formats crop disease screening, RAG knowledge, CIBRC prescriptions, organic
options, fertilizer/urea rules, and weather/KVK safety rules into simple,
jargon-free Marathi, Hindi, or Basic English guidance following the 8-section
local agricultural assistant standard.
"""

import re
from typing import Any, Dict, List, Optional


FARMER_SECTION_HEADERS: Dict[str, Dict[str, str]] = {
    "en": {
        "crop": "**1. Your Crop:**",
        "problem": "**2. Problem Found:**",
        "symptoms": "**3. What Is Happening:**",
        "causes": "**4. Why It May Be Happening:**",
        "solve": "**5. How to Solve It:**",
        "products": "**6. Products You Can Use:**",
        "safety": "**7. Safety:**",
        "next_step": "**8. Next Step:**",
        "source": "**Information source:**",
    },
    "mr": {
        "crop": "**१. तुमचे पीक:**",
        "problem": "**२. आढळलेली समस्या:**",
        "symptoms": "**३. पिकावर काय परिणाम होत आहे:**",
        "causes": "**४. हे का होत असावे:**",
        "solve": "**५. उपाय कसा करावा:**",
        "products": "**६. वापरता येणारी औषधे / खते:**",
        "safety": "**७. सुरक्षितता आणि काळजी:**",
        "next_step": "**८. पुढचे पाऊल:**",
        "source": "**माहितीचा स्रोत:**",
    },
    "hi": {
        "crop": "**1. आपकी फसल:**",
        "problem": "**2. मिली समस्या:**",
        "symptoms": "**3. फसल पर क्या असर हो रहा है:**",
        "causes": "**4. यह क्यों हो रहा होगा:**",
        "solve": "**5. समाधान कैसे करें:**",
        "products": "**6. उपयोग किए जाने वाले उत्पाद:**",
        "safety": "**7. सुरक्षा और सावधानियाँ:**",
        "next_step": "**8. अगला कदम:**",
        "source": "**जानकारी का स्रोत:**",
    },
}

UNVERIFIED_CHEMICAL_NOTICE: Dict[str, str] = {
    "en": "We cannot verify a suitable chemical treatment right now. Please contact your local agricultural officer before applying any chemical.",
    "mr": "सध्या योग्य रासायनिक उपचाराची खात्री देता येत नाही. कोणतेही रासायनिक औषध वापरण्यापूर्वी कृपया आपल्या स्थानिक कृषी अधिकाऱ्यांशी संपर्क साधा.",
    "hi": "अभी किसी उपयुक्त रासायनिक उपचार की पुष्टि नहीं हो सकी है। कोई भी रसायन डालने से पहले कृपया अपने स्थानीय कृषि अधिकारी से संपर्क करें।",
}

CROP_LABELS: Dict[str, Dict[str, str]] = {
    "sugarcane": {"en": "Sugarcane", "mr": "ऊस", "hi": "गन्ना"},
    "tomato": {"en": "Tomato", "mr": "टोमॅटो", "hi": "टमाटर"},
    "onion": {"en": "Onion", "mr": "कांदा", "hi": "प्याज"},
    "soybean": {"en": "Soybean", "mr": "सोयाबीन", "hi": "सोयाबीन"},
}

DISEASE_LABELS: Dict[str, Dict[str, str]] = {
    # Sugarcane
    "healthy": {"en": "Healthy Crop", "mr": "निरोगी पीक", "hi": "स्वस्थ फसल"},
    "mosaic": {"en": "Sugarcane Mosaic Virus", "mr": "उसावरील केवडा / मोझॅक रोग (विषाणूजन्य)", "hi": "गन्ने का मोज़ेक रोग (वायरस)"},
    "redrot": {"en": "Red Rot", "mr": "उसावरील लाल कुजवा (रेड रॉट)", "hi": "गन्ने का लाल सड़न रोग (रेड रॉट)"},
    "rust": {"en": "Leaf Rust", "mr": "तांबेरा रोग", "hi": "पत्ती का रतुआ रोग (रस्ट)"},
    "yellow": {"en": "Yellow Leaf Disease", "mr": "पाने पिवळी पडण्याचा रोग", "hi": "पीली पत्ती रोग"},
    # Tomato
    "bacterial_spot": {"en": "Bacterial Leaf Spot", "mr": "जिवाणूजन्य ठिपके रोग", "hi": "जीवाणु धब्बा रोग"},
    "early_blight": {"en": "Early Blight", "mr": "लवकर येणारा करपा", "hi": "अगेती झुलसा"},
    "late_blight": {"en": "Late Blight", "mr": "उशिरा येणारा करपा", "hi": "पछेती झुलसा"},
    "leaf_mold": {"en": "Leaf Mold", "mr": "पानांवरील बुरशी (लीफ मोल्ड)", "hi": "पत्ती का फफूंद रोग"},
    "mosaic_virus": {"en": "Tomato Mosaic Virus", "mr": "टोमॅटो मोझॅक विषाणू", "hi": "टमाटर मोज़ेक वायरस"},
    "septoria_leaf_spot": {"en": "Septoria Leaf Spot", "mr": "पानांवरील ठिपके (सेप्टोरिया)", "hi": "सेप्टोरिया पत्ती धब्बा"},
    "spider_mites": {"en": "Spider Mites", "mr": "कोळी कीड (स्पायडर माईट्स)", "hi": "मकड़ी कीट (माइट्स)"},
    "target_spot": {"en": "Target Spot", "mr": "टार्गेट स्पॉट बुरशी", "hi": "टारगेट धब्बा रोग"},
    "yellow_leaf_curl_virus": {"en": "Yellow Leaf Curl Virus", "mr": "पाने मुरडण्याचा पिवळा विषाणू (चुरडा-मुरडा)", "hi": "पत्ती मरोड़ पीला वायरस"},
    # Onion
    "onion___healthy": {"en": "Healthy Onion", "mr": "निरोगी कांदा", "hi": "स्वस्थ प्याज"},
    "onion___iris_yellow_virus": {"en": "Iris Yellow Spot Virus", "mr": "आयरिस पिवळे ठिपके (विषाणूजन्य)", "hi": "आयरिस पीला धब्बा वायरस"},
    "onion___purple_blotch": {"en": "Purple Blotch", "mr": "जांभळा करपा", "hi": "बैंगनी धब्बा रोग (पर्पल ब्लॉच)"},
    "onion___stemphylium_blight": {"en": "Stemphylium Blight", "mr": "स्टेमफिलियम करपा", "hi": "स्टेमफिलियम झुलसा"},
    # Soybean
    "caterpillar": {"en": "Caterpillar Pest Damage", "mr": "अळीचा प्रादुर्भाव", "hi": "इल्ली (सुंडी) का प्रकोप"},
    "diabrotica_speciosa": {"en": "Leaf Beetle Damage", "mr": "पाने कुरतडणारी कीड", "hi": "पत्ती खाने वाला भृंग कीट"},
}


def localize_crop_name(crop_name: Optional[str], lang: str) -> str:
    l = lang if lang in ("en", "mr", "hi") else "en"
    if not crop_name:
        return {"en": "Your crop", "mr": "तुमचे पीक", "hi": "आपकी फसल"}[l]
    key = crop_name.strip().lower()
    if key in CROP_LABELS:
        return CROP_LABELS[key][l]
    return crop_name.strip().replace("_", " ").title()


def localize_disease_name(disease_name: Any, lang: str) -> str:
    l = lang if lang in ("en", "mr", "hi") else "en"
    if isinstance(disease_name, dict):
        disease_name = disease_name.get(l) or disease_name.get("en") or ""
    if not disease_name:
        return {"en": "Crop problem", "mr": "पिकावरील समस्या", "hi": "फसल की समस्या"}[l]
    raw = disease_name.strip()
    norm = raw.lower().replace(" ", "_")
    if norm in DISEASE_LABELS:
        return DISEASE_LABELS[norm][l]
    if norm.startswith("onion___") and norm in DISEASE_LABELS:
        return DISEASE_LABELS[norm][l]
    # Strip technical prefixes like "Tomato___" or "Onion___"
    cleaned = re.sub(r"^(?:tomato|sugarcane|onion|soybean)_{2,3}", "", raw, flags=re.IGNORECASE)
    return cleaned.replace("_", " ").strip()


def _clean_technical_prefixes(text: str) -> str:
    """Removes internal tier/severity tags that should not be shown to farmers."""
    if not text:
        return ""
    cleaned = re.sub(
        r"(?:Severity:\s*[A-Z_]+\s*\|\s*Confidence Tier:\s*[A-Z_]+\.\s*|"
        r"तीव्रता:\s*[A-Z_]+\s*\|\s*विश्वासार्हता स्तर:\s*[A-Z_]+\.\s*|"
        r"गंभीरता:\s*[A-Z_]+\s*\|\s*विश्वास स्तर:\s*[A-Z_]+[।.]\s*)",
        "",
        text,
    )
    return cleaned.strip()


def format_urea_fertilizer_guidance(
    lang: str,
    crop_name: Optional[str] = None,
    has_nutrient_deficiency: bool = False,
    nutrient_note: Optional[str] = None,
) -> str:
    """Explains that Urea is a fertilizer, not a disease treatment, in simple language."""
    l = lang if lang in ("en", "mr", "hi") else "en"
    crop_lbl = localize_crop_name(crop_name, l) if crop_name else {"en": "your crop", "mr": "तुमचे पीक", "hi": "आपकी फसल"}[l]
    if has_nutrient_deficiency:
        extra = f"\n- {nutrient_note}" if nutrient_note else ""
        return {
            "en": (
                f"**Fertilizer vs. Medicine:** Urea is a **fertilizer** (gives nitrogen for green leaf growth), "
                f"not a medicine to cure plant diseases. Since a nutrient need was found for {crop_lbl}, "
                f"use only the soil-test recommended amount.{extra}"
            ),
            "mr": (
                f"**खत आणि औषध यातील फरक:** युरिया हे **खत** आहे (पानांच्या वाढीसाठी नत्र देते), "
                f"तो रोगांवरचा इलाज नाही. {crop_lbl} पिकासाठी अन्नद्रव्याची कमतरता आढळल्याने "
                f"केवळ माती परीक्षणाप्रमाणेच मोजून खत वापरा.{extra}"
            ),
            "hi": (
                f"**खाद और दवा में अंतर:** यूरिया एक **खाद** है (पत्तों की बढ़वार के लिए नाइट्रोजन देती है), "
                f"यह फसल की बीमारी की दवा नहीं है। {crop_lbl} में पोषक तत्व की कमी मिलने पर ही "
                f"मिट्टी जांच के अनुसार संतुलित मात्रा में उपयोग करें।{extra}"
            ),
        }[l]
    return {
        "en": (
            "**Fertilizer vs. Medicine:** Urea is a **fertilizer** (helps leaves grow), not a treatment for crop diseases. "
            "Do not apply Urea to cure leaf spots or infections. Excess Urea makes leaves soft and can worsen disease. "
            "Use Urea only when a soil test or nitrogen deficiency shows your crop needs it."
        ),
        "mr": (
            "**खत आणि औषध यातील फरक:** युरिया हे **खत** आहे, पिकांच्या रोगांवरचे औषध नाही. "
            "पानांवरील डाग किंवा रोग बरे करण्यासाठी युरिया टाकू नका. जास्त युरियाने पाने कोवळी होतात आणि रोग वाढू शकतो. "
            "माती परीक्षण किंवा नत्राची कमतरता असेल तरच युरिया वापरा."
        ),
        "hi": (
            "**खाद और दवा में अंतर:** यूरिया एक **खाद** है, यह फसल की बीमारी की दवा नहीं है। "
            "पत्तों के धब्बे या रोग ठीक करने के लिए यूरिया न डालें। ज्यादा यूरिया से पत्ते नरम पड़ते हैं और रोग बढ़ सकता है। "
            "यूरिया तभी डालें जब मिट्टी जांच या नाइट्रोजन की कमी दिखे।"
        ),
    }[l]


def _format_verified_products_block(
    lang: str,
    crop_label: str,
    disease_label: str,
    chems: List[Dict[str, Any]],
) -> str:
    """Formats verified chemical/product recommendations with all 8 required label fields."""
    l = lang if lang in ("en", "mr", "hi") else "en"
    blocks: List[str] = []
    for chem in chems[:2]:
        name = chem.get("chemical_name") or chem.get("active_ingredient") or "Verified product"
        purpose = chem.get("target_disease_or_pest") or chem.get("target_pathogen_or_vector") or {
            "en": f"Helps control {disease_label}",
            "mr": f"{disease_label} नियंत्रणासाठी",
            "hi": f"{disease_label} की रोकथाम के लिए",
        }[l]
        approved = f"{crop_label} — {disease_label}"
        dosage = chem.get("approved_dosage") or chem.get("dosage") or {
            "en": "Check official bottle label",
            "mr": "बाटलीवरील अधिकृत लेबल पहा",
            "hi": "बोतल पर दिया आधिकारिक लेबल देखें",
        }[l]
        method = chem.get("application_method") or {
            "en": "Clean water spray on leaves",
            "mr": "स्वच्छ पाण्यात मिसळून पानांवर फवारणी",
            "hi": "साफ पानी में घोलकर पत्तों पर छिड़काव",
        }[l]
        ppe_obj = chem.get("ppe") or chem.get("ppe_guidelines") or {}
        if isinstance(ppe_obj, dict):
            ppe_txt = ppe_obj.get(l) or ppe_obj.get("en") or ""
        else:
            ppe_txt = str(ppe_obj or "")
        if not ppe_txt:
            ppe_txt = {
                "en": "Gloves, mask, protective glasses, and full-sleeve clothes",
                "mr": "हातमोजे, मास्क, चष्मा आणि पूर्ण बाह्यांचे कपडे",
                "hi": "दस्ताने, मास्क, चश्मा और पूरी बांह के कपड़े",
            }[l]
        rei = chem.get("re_entry_interval_rei")
        phi = chem.get("pre_harvest_interval_phi") or (
            f"{chem.get('phi_days')} days" if chem.get("phi_days") is not None else None
        )

        if l == "mr":
            lines = [
                f"- **औषधाचे नाव:** {name}",
                f"- **कशासाठी वापरावे:** {purpose}",
                f"- **मंजूर पीक व रोग:** {approved}",
                f"- **अधिकृत प्रमाण (लेबलनुसार):** {dosage}",
                f"- **वापरण्याची पद्धत:** {method}",
                f"- **सुरक्षा साधने:** {ppe_txt}",
            ]
            if rei:
                lines.append(f"- **शेतात पुन्हा जाण्याचा कालावधी (REI):** {rei}")
            if phi:
                lines.append(f"- **काढणीपूर्वीचा प्रतीक्षा काळ (PHI):** {phi}")
        elif l == "hi":
            lines = [
                f"- **दवा / उत्पाद का नाम:** {name}",
                f"- **उपयोग का उद्देश्य:** {purpose}",
                f"- **स्वीकृत फसल और रोग:** {approved}",
                f"- **सही मात्रा (लेबल के अनुसार):** {dosage}",
                f"- **उपयोग का तरीका:** {method}",
                f"- **सुरक्षा उपकरण:** {ppe_txt}",
            ]
            if rei:
                lines.append(f"- **खेत में दोबारा प्रवेश समय (REI):** {rei}")
            if phi:
                lines.append(f"- **कटाई से पहले प्रतीक्षा समय (PHI):** {phi}")
        else:
            lines = [
                f"- **Product / Chemical Name:** {name}",
                f"- **Purpose:** {purpose}",
                f"- **Approved Crop & Disease:** {approved}",
                f"- **Recommended Dosage (Official Label):** {dosage}",
                f"- **Application Method:** {method}",
                f"- **Required Protective Equipment:** {ppe_txt}",
            ]
            if rei:
                lines.append(f"- **Re-Entry Interval (REI):** {rei}")
            if phi:
                lines.append(f"- **Pre-Harvest Interval (PHI):** {phi}")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def format_farmer_disease_guidance(
    lang: str,
    disease_name: str,
    diag_result: Optional[Dict[str, Any]] = None,
    advisory_ak: Optional[Dict[str, Any]] = None,
    weather_result: Optional[Dict[str, Any]] = None,
    rag_summary: Optional[str] = None,
    source_label: Optional[str] = None,
    crop_name: Optional[str] = None,
    crop_stage: Optional[str] = None,
    include_urea_note: bool = False,
    has_nutrient_deficiency: bool = False,
) -> str:
    """Formats a crop disease response into the 8-section farmer-friendly standard.
    Omits unnecessary sections when not relevant (e.g. healthy crops).
    """
    l = lang if lang in ("en", "mr", "hi") else "en"
    hdr = FARMER_SECTION_HEADERS[l]
    adv = advisory_ak if isinstance(advisory_ak, dict) else {}
    ak_sec = adv.get("advisory_sections") or {}
    chems = adv.get("chemical_prescriptions") or []
    is_chem_ok = bool(adv.get("is_chemical_permitted") and chems)

    is_uncertain = bool(diag_result and diag_result.get("is_uncertain"))
    is_healthy = bool(diag_result and diag_result.get("is_healthy"))

    resolved_crop = crop_name or (diag_result.get("crop") if isinstance(diag_result, dict) else None)
    crop_label = localize_crop_name(resolved_crop, l)
    disease_label = localize_disease_name(disease_name, l)

    def _pick(section_keys: List[str], default_map: Dict[str, str]) -> str:
        for key in section_keys:
            sec_obj = ak_sec.get(key)
            if isinstance(sec_obj, dict):
                val = sec_obj.get(l) or sec_obj.get("en")
                if val and str(val).strip():
                    return _clean_technical_prefixes(str(val).strip())
        return default_map[l]

    # 1. Your Crop
    stage_note = ""
    if crop_stage:
        stage_clean = crop_stage.replace("_", " ").strip()
        stage_note = {
            "en": f" (stage: {stage_clean})",
            "mr": f" (अवस्था: {stage_clean})",
            "hi": f" (अवस्था: {stage_clean})",
        }[l]
    s1_crop = f"{crop_label}{stage_note}"

    # 2. Problem Found
    if is_healthy:
        s2_problem = {
            "en": f"No major disease seen. Your {crop_label} leaf looks healthy.",
            "mr": f"सध्या कोणताही मोठा रोग दिसत नाही. तुमचे {crop_label} पीक निरोगी दिसत आहे.",
            "hi": f"अभी कोई बड़ी बीमारी नहीं दिख रही है। आपकी {crop_label} की पत्ती स्वस्थ दिख रही है।",
        }[l]
    elif is_uncertain:
        top_cands = (diag_result or {}).get("top_candidates") or []
        cand_names = [
            localize_disease_name(c.get("disease"), l)
            for c in top_cands[:2]
            if isinstance(c, dict) and c.get("disease")
        ]
        cand_note = ""
        if cand_names:
            cand_joined = ", ".join(cand_names)
            cand_note = {
                "en": f" It looks closer to **{cand_joined}**, but we cannot be sure from this photo alone.",
                "mr": f" हे **{cand_joined}** सारखे दिसते, पण फक्त या फोटोवरून खात्री देता येत नाही.",
                "hi": f" यह **{cand_joined}** जैसा दिखता है, लेकिन सिर्फ इस फोटो से पक्का नहीं कहा जा सकता।",
            }[l]
        s2_problem = {
            "en": (
                f"This is a **possible diagnosis, not a confirmed diagnosis**.{cand_note} "
                "Please upload another clear, close-up photo in daylight so we can check better."
            ),
            "mr": (
                f"हा **फक्त प्राथमिक अंदाज आहे, पक्के निदान नाही**.{cand_note} "
                "कृपया दिवसाच्या उजेडात पानाचा जवळून आणखी एक स्पष्ट फोटो पाठवा."
            ),
            "hi": (
                f"यह **सिर्फ संभावित पहचान है, पक्की पुष्टि नहीं**।{cand_note} "
                "कृपया दिन की रोशनी में पत्ती की एक और साफ, नजदीकी फोटो भेजें।"
            ),
        }[l]
    else:
        s2_problem = {
            "en": f"Possible **{disease_label}** (this is a helpful guide, not a confirmed lab diagnosis).",
            "mr": f"संभाव्य **{disease_label}** (हा प्राथमिक अंदाज आहे, प्रयोगशाळेचे अंतिम निदान नाही).",
            "hi": f"संभावित **{disease_label}** (यह शुरुआती मार्गदर्शन है, प्रयोगशाला की पक्की जांच नहीं)।",
        }[l]

    # 3. What Is Happening (Symptoms)
    if is_healthy:
        s3_symptoms = {
            "en": "The leaves appear green and normal without clear disease spots. Still check other plants across your field.",
            "mr": "पाने हिरवीगार व सामान्य दिसत आहेत, त्यावर रोगाचे स्पष्ट डाग नाहीत. तरीही शेतातील इतर झाडे तपासा.",
            "hi": "पत्ते हरे और सामान्य दिख रहे हैं, उन पर रोग के साफ धब्बे नहीं हैं। फिर भी खेत के अन्य पौधों की जांच करें।",
        }[l]
    elif is_uncertain:
        s3_symptoms = {
            "en": "Two different crop problems can look similar on a leaf. Could you tell me if the spots are dry, wet, powdery, or if you see small insects?",
            "mr": "पानांवर दोन वेगवेगळ्या समस्या सारख्या दिसू शकतात. पानांवरील डाग कोरडे आहेत, ओलसर आहेत, पांढरी भुकटी आहे की लहान किडे दिसत आहेत?",
            "hi": "पत्तों पर दो अलग समस्याएं एक जैसी दिख सकती हैं। क्या धब्बे सूखे हैं, गीले हैं, सफेद पाउडर जैसे हैं या छोटे कीड़े दिख रहे हैं?",
        }[l]
    else:
        s3_symptoms = _pick(
            ["problem_explanation", "disease_identification"],
            {
                "en": f"Spots, yellowing, or drying on the leaves can weaken your {crop_label} plants and reduce your harvest if ignored.",
                "mr": f"पानांवरील डाग, पिवळेपणा किंवा करप्यामुळे {crop_label} झाडे कमकुवत होतात आणि दुर्लक्ष केल्यास उत्पन्न घटू शकते.",
                "hi": f"पत्तों पर धब्बे, पीलापन या सूखने से {crop_label} के पौधे कमजोर हो जाते हैं और ध्यान न देने पर उपज कम हो सकती है।",
            },
        )
        if rag_summary and len(rag_summary.strip()) < 300 and disease_label.lower() not in rag_summary.lower():
            s3_symptoms = f"{s3_symptoms}\n{rag_summary.strip()}"

    # 4. Why It May Be Happening (only when not healthy)
    s4_causes = ""
    if not is_healthy:
        s4_causes = _pick(
            ["possible_causes", "cause_and_spread"],
            {
                "en": "This often starts from infected seed or old crop leaves, high humidity, or insects carrying infection between plants.",
                "mr": "हा त्रास बहुतेक वेळा रोगट बियाणे, शेतातील जुने अवशेष, जास्त आर्द्रता किंवा किडींमुळे पसरतो.",
                "hi": "यह अक्सर संक्रमित बीज, खेत में बचे पुराने अवशेष, अधिक नमी या कीटों के कारण फैलता है।",
            },
        )

    # 5. How to Solve It (clear numbered steps, most important first)
    if is_healthy:
        s5_solve = {
            "en": (
                "1. Keep your field clean and remove weeds around the rows.\n"
                "2. Water near the roots in the morning and avoid waterlogging.\n"
                "3. Give balanced fertilizer based on your soil health report."
            ),
            "mr": (
                "1. शेत स्वच्छ ठेवा आणि बांधावरील तण काढा.\n"
                "2. सकाळी मुळांजवळ पाणी द्या आणि शेतात पाणी साचू देऊ नका.\n"
                "3. माती परीक्षणानुसार संतुलित खते द्या."
            ),
            "hi": (
                "1. खेत साफ रखें और मेड़ों का खरपतवार हटाएं।\n"
                "2. सुबह जड़ों के पास सिंचाई करें और खेत में पानी न भरने दें।\n"
                "3. मिट्टी जांच रिपोर्ट के अनुसार संतुलित खाद दें।"
            ),
        }[l]
    else:
        step1 = _pick(
            ["immediate_precautions", "immediate_actions"],
            {
                "en": "Remove badly damaged leaves or plants gently and keep them away from healthy rows.",
                "mr": "जास्त खराब झालेली पाने किंवा झाडे सावधपणे काढून शेताबाहेर नष्ट करा.",
                "hi": "ज्यादा खराब पत्तियों या पौधों को सावधानी से निकालकर खेत से दूर नष्ट करें।",
            },
        )
        step2 = _pick(
            ["cultural_management"],
            {
                "en": "Avoid waterlogging, water near the roots instead of wetting leaves, and remove weeds.",
                "mr": "शेतात पाणी साचू देऊ नका, पानांवर पाणी न टाकता मुळांजवळ पाणी द्या आणि तण काढा.",
                "hi": "खेत में पानी जमा न होने दें, पत्तों को भिगोने के बजाय जड़ों के पास पानी दें और खरपतवार हटाएं।",
            },
        )
        step3 = _pick(
            ["biological_management", "organic_biological_control"],
            {
                "en": "Use recommended natural options like neem-based spray or Trichoderma where advised for your crop.",
                "mr": "पिकानुसार शिफारस केलेला निंबोळी अर्क किंवा ट्रायकोडर्मा सारखे नैसर्गिक उपाय वापरा.",
                "hi": "फसल के अनुसार अनुशंसित नीम आधारित घोल या ट्राइकोडर्मा जैसे प्राकृतिक उपाय अपनाएं।",
            },
        )
        s5_solve = f"1. {step1}\n2. {step2}\n3. {step3}"

    # 6. Products You Can Use (only when relevant — omit for healthy leaf unless nutrient deficiency)
    s6_products = ""
    if not is_healthy:
        if is_chem_ok:
            s6_products = _format_verified_products_block(l, crop_label, disease_label, chems)
        else:
            s6_products = UNVERIFIED_CHEMICAL_NOTICE[l]
        if include_urea_note:
            s6_products = f"{s6_products}\n\n{format_urea_fertilizer_guidance(l, resolved_crop, has_nutrient_deficiency=has_nutrient_deficiency)}"
    elif include_urea_note:
        s6_products = format_urea_fertilizer_guidance(l, resolved_crop, has_nutrient_deficiency=has_nutrient_deficiency)

    # 7. Safety (shown when problem found or treatment/spray discussed)
    s7_safety = ""
    if not is_healthy:
        weather_ok = True
        if isinstance(weather_result, dict) and weather_result.get("is_safe_to_spray") is False:
            weather_ok = False
        weather_line = {
            "en": "Do not spray right now because rain or strong wind can wash the spray away.",
            "mr": "सध्या पाऊस किंवा जोरदार वारा असल्याने फवारणी करू नका.",
            "hi": "अभी बारिश या तेज हवा की वजह से छिड़काव न करें।",
        }[l] if not weather_ok else {
            "en": "Spray only in cool morning or evening hours when the wind is calm.",
            "mr": "सकाळी लवकर किंवा संध्याकाळी वारा शांत असतानाच फवारणी करा.",
            "hi": "सुबह या शाम के शांत मौसम में ही छिड़काव करें।",
        }[l]

        s7_safety = {
            "en": (
                f"1. {weather_line}\n"
                "2. Always wear gloves, a mask, and eye protection while mixing or spraying, and wash with soap afterward.\n"
                "3. Keep wash water away from wells, ponds, and canals. Never invent mixtures or increase the label dose."
            ),
            "mr": (
                f"1. {weather_line}\n"
                "2. औषध मिसळताना व फवारताना हातमोजे, मास्क आणि चष्मा वापरा; नंतर साबणाने हात-तोंड धुवा.\n"
                "3. विहीर, तलाव किंवा कालव्याजवळ पंप धुवू नका. स्वतःच्या मनाने औषधे एकत्र मिसळू नका."
            ),
            "hi": (
                f"1. {weather_line}\n"
                "2. घोल बनाते और छिड़काव करते समय दस्ताने, मास्क और चश्मा पहनें; बाद में साबुन से हाथ-मुंह धोएं।\n"
                "3. कुएं, तालाब या नहर के पास पंप न धोएं। अपने मन से अलग-अलग दवाइयाँ न मिलाएं।"
            ),
        }[l]

    # 8. Next Step
    s8_next = _pick(
        ["monitoring_schedule", "monitoring_recheck"],
        {
            "en": "Check your crop again in **4 to 5 days**. See if new leaves stay clean. If the problem spreads, visit your nearest Krishi Vigyan Kendra (KVK) or local agricultural officer.",
            "mr": "**४ ते ५ दिवसांनी** पुन्हा पिकाची पाहणी करा. नवीन पानांवर डाग वाढत नाहीत ना ते पहा. त्रास वाढल्यास जवळच्या कृषी विज्ञान केंद्राशी (KVK) किंवा कृषी अधिकाऱ्यांशी संपर्क साधा.",
            "hi": "**4 से 5 दिन बाद** फिर से फसल की जांच करें। देखें कि नए पत्तों पर लक्षण बढ़ तो नहीं रहे। यदि समस्या बढ़े तो अपने नजदीकी KVK या कृषि अधिकारी से मिलें।",
        },
    )

    src = source_label or {
        "en": "ICAR / State Agricultural Universities (MPKV, VNMKV, PDKV) & CIBRC Guidelines",
        "mr": "ICAR / राज्य कृषी विद्यापीठे (MPKV, VNMKV, PDKV) आणि CIBRC मार्गदर्शक तत्त्वे",
        "hi": "ICAR / कृषि विश्वविद्यालय (MPKV, VNMKV, PDKV) और CIBRC दिशानिर्देश",
    }[l]

    parts = [
        f"{hdr['crop']} {s1_crop}",
        f"{hdr['problem']}\n{s2_problem}",
        f"{hdr['symptoms']}\n{s3_symptoms}",
    ]
    if s4_causes:
        parts.append(f"{hdr['causes']}\n{s4_causes}")
    parts.append(f"{hdr['solve']}\n{s5_solve}")
    if s6_products:
        parts.append(f"{hdr['products']}\n{s6_products}")
    if s7_safety:
        parts.append(f"{hdr['safety']}\n{s7_safety}")
    parts.append(f"{hdr['next_step']}\n{s8_next}")
    parts.append(f"{hdr['source']} {src}")

    return "\n\n".join(parts)
