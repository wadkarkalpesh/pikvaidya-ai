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
        "visible_problem": "**1. What Problem Is Visible?**",
        "possible_causes": "**2. What May Be Causing It?**",
        "seriousness": "**3. How Serious Does It Appear?**",
        "do_now": "**4. What Should You Do Now?**",
        "evidence_treatments": "**5. What Treatment Options Are Supported by Evidence?**",
        "precautions": "**6. What Precautions Are Necessary?**",
        "check_next": "**7. What Should You Check Next?**",
        "source": "**Information source:**",
    },
    "mr": {
        "visible_problem": "**१. कोणती समस्या दिसत आहे?**",
        "possible_causes": "**२. यामागे काय कारणे असू शकतात?**",
        "seriousness": "**३. समस्या किती गंभीर दिसते?**",
        "do_now": "**४. आता काय करावे?**",
        "evidence_treatments": "**५. पुराव्यावर आधारित उपचार कोणते आहेत?**",
        "precautions": "**६. कोणती काळजी घेणे आवश्यक आहे?**",
        "check_next": "**७. पुढे काय तपासावे?**",
        "source": "**माहितीचा स्रोत:**",
    },
    "hi": {
        "visible_problem": "**1. क्या समस्या दिख रही है?**",
        "possible_causes": "**2. इसके क्या कारण हो सकते हैं?**",
        "seriousness": "**3. यह समस्या कितनी गंभीर दिखती है?**",
        "do_now": "**4. अभी आपको क्या करना चाहिए?**",
        "evidence_treatments": "**5. सबूत के आधार पर कौन से उपचार उपलब्ध हैं?**",
        "precautions": "**6. कौन सी सावधानियां जरूरी हैं?**",
        "check_next": "**7. आगे क्या जांच करनी चाहिए?**",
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
    differential_candidates: Optional[List[Dict[str, Any]]] = None,
) -> str:
    """Formats a crop health investigation response into the 7-part farmer-friendly standard.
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

    stage_note = ""
    if crop_stage:
        stage_clean = crop_stage.replace("_", " ").strip()
        stage_note = {
            "en": f" (stage: {stage_clean})",
            "mr": f" (अवस्था: {stage_clean})",
            "hi": f" (अवस्था: {stage_clean})",
        }[l]

    # 1. What Problem Is Visible?
    if is_healthy:
        s1_visible = {
            "en": f"On your **{crop_label}**{stage_note}, the leaf looks healthy and no major disease spots are visible.",
            "mr": f"तुमच्या **{crop_label}**{stage_note} पिकाचे पान निरोगी दिसत आहे, त्यावर रोगाचे मोठे डाग नाहीत.",
            "hi": f"आपकी **{crop_label}**{stage_note} फसल की पत्ती स्वस्थ दिख रही है और रोग के बड़े धब्बे नहीं हैं।",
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
                "en": f" It looks closer to **{cand_joined}**, but we cannot confirm from this photo alone.",
                "mr": f" हे **{cand_joined}** सारखे दिसते, पण फक्त या फोटोवरून खात्री देता येत नाही.",
                "hi": f" यह **{cand_joined}** जैसा दिखता है, लेकिन सिर्फ इस फोटो से पक्का नहीं कहा जा सकता।",
            }[l]
        s1_visible = {
            "en": (
                f"On your **{crop_label}**{stage_note}, this is a **possible finding, not a confirmed diagnosis**.{cand_note} "
                "Please upload another clear, close-up photo in daylight so we can check better."
            ),
            "mr": (
                f"तुमच्या **{crop_label}**{stage_note} पिकावर हा **फक्त प्राथमिक अंदाज आहे, पक्के निदान नाही**.{cand_note} "
                "कृपया दिवसाच्या उजेडात पानाचा जवळून आणखी एक स्पष्ट फोटो पाठवा."
            ),
            "hi": (
                f"आपकी **{crop_label}**{stage_note} फसल पर यह **सिर्फ संभावित पहचान है, पक्की पुष्टि नहीं**।{cand_note} "
                "कृपया दिन की रोशनी में पत्ती की एक और साफ, नजदीकी फोटो भेजें।"
            ),
        }[l]
    else:
        sym_brief = _pick(
            ["problem_explanation", "disease_identification"],
            {
                "en": f"Possible **{disease_label}** on your **{crop_label}**{stage_note} (AI screening guide, not a confirmed lab diagnosis).",
                "mr": f"तुमच्या **{crop_label}**{stage_note} पिकावर संभाव्य **{disease_label}** दिसत आहे (हा AI अंदाज आहे, प्रयोगशाळेचे पक्के निदान नाही).",
                "hi": f"आपकी **{crop_label}**{stage_note} फसल पर संभावित **{disease_label}** दिख रहा है (यह AI मार्गदर्शन है, प्रयोगशाला की पक्की जांच नहीं)।",
            },
        )
        s1_visible = (
            f"**{crop_label}**{stage_note} — **{disease_label}** ({'AI screening, not lab-confirmed' if l == 'en' else ('प्राथमिक AI अंदाज' if l == 'mr' else 'संभावित AI पहचान')}): {sym_brief}"
        )
        if rag_summary and len(rag_summary.strip()) < 300 and disease_label.lower() not in rag_summary.lower():
            s1_visible = f"{s1_visible}\n{rag_summary.strip()}"

    # 2. What May Be Causing It? (Differential Causes)
    s2_causes = ""
    if not is_healthy:
        base_cause = _pick(
            ["possible_causes", "cause_and_spread"],
            {
                "en": "Similar symptoms can be caused by fungal/bacterial infection, sucking insects, nutrient deficiency, or water stress.",
                "mr": "अशी लक्षणे बुरशीजन्य/जिवाणूजन्य रोग, रस शोषणारी कीड, अन्नद्रव्यांची कमतरता किंवा पाण्याच्या ताणामुळे दिसू शकतात.",
                "hi": "ऐसे लक्षण फफूंद/जीवाणु रोग, रस चूसने वाले कीट, पोषक तत्वों की कमी या पानी के तनाव से हो सकते हैं।",
            },
        )
        diff_lines: List[str] = [base_cause]
        if isinstance(differential_candidates, list) and differential_candidates:
            for dc in differential_candidates[:3]:
                if isinstance(dc, dict) and dc.get("cause_name"):
                    c_name = localize_disease_name(dc["cause_name"], l) if dc.get("category") == "biotic_disease" else dc["cause_name"]
                    chk = dc.get("distinguishing_check") or ""
                    diff_lines.append(f"- **{c_name}**: {chk}" if chk else f"- **{c_name}**")
        s2_causes = "\n".join(diff_lines)

    # 3. How Serious Does It Appear? (Honest severity — never fabricate lesion %)
    if is_healthy:
        s3_seriousness = {
            "en": "Low concern right now — the checked leaf looks healthy, but keep watching nearby plants.",
            "mr": "सध्या धोका कमी आहे — तपासलेले पान निरोगी दिसते, पण आजूबाजूच्या झाडांवर लक्ष ठेवा.",
            "hi": "अभी चिंता कम है — जांची गई पत्ती स्वस्थ दिखती है, लेकिन आसपास के पौधों पर नजर रखें।",
        }[l]
    elif is_uncertain:
        s3_seriousness = {
            "en": "Cannot judge seriousness from this photo alone because the visual match is uncertain.",
            "mr": "फोटोवरून खात्रीशीर निदान नसल्याने गंभीरता अचूक सांगता येत नाही.",
            "hi": "इस फोटो से पहचान पक्की न होने के कारण गंभीरता का सटीक आकलन नहीं किया जा सकता।",
        }[l]
    else:
        weather_risk_high = isinstance(weather_result, dict) and str(weather_result.get("risk_tier") or "").upper() in ("HIGH", "CRITICAL")
        if weather_risk_high:
            s3_seriousness = {
                "en": "Needs prompt attention: exact leaf damage percentage cannot be measured from one photo, but current humid weather can help the problem spread faster.",
                "mr": "तात्काळ लक्ष देणे गरजेचे आहे: एका फोटोवरून नेमके नुकसान टक्केवारीत मोजता येत नाही, पण सध्याचे दमट हवामान रोग वेगाने पसरवू शकते.",
                "hi": "तुरंत ध्यान देना जरूरी है: एक फोटो से सटीक नुकसान प्रतिशत नहीं मापा जा सकता, लेकिन अभी की नमी इसे तेजी से फैला सकती है।",
            }[l]
        else:
            s3_seriousness = {
                "en": "Moderate attention needed: exact damage percentage cannot be measured from one photo alone; check how many plants are affected in your field.",
                "mr": "मध्यम काळजी आवश्यक: एका फोटोवरून नेमके नुकसान मोजता येत नाही; शेतातील किती झाडांवर त्रास आहे ते तपासा.",
                "hi": "मध्यम ध्यान जरूरी है: एक फोटो से सटीक नुकसान नहीं मापा जा सकता; खेत में कितने पौधे प्रभावित हैं यह जांचें।",
            }[l]

    # 4. What Should You Do Now?
    if is_healthy:
        s4_do_now = {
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
        s4_do_now = f"1. {step1}\n2. {step2}"

    # 5. What Treatment Options Are Supported by Evidence?
    s5_treatments = ""
    if not is_healthy:
        bio_step = _pick(
            ["biological_management", "organic_biological_control"],
            {
                "en": "Natural/biological option: Use recommended neem-based spray or Trichoderma where advised for your crop.",
                "mr": "नैसर्गिक/जैविक पर्याय: पिकानुसार शिफारस केलेला निंबोळी अर्क किंवा ट्रायकोडर्मा वापरा.",
                "hi": "प्राकृतिक/जैविक विकल्प: फसल के अनुसार अनुशंसित नीम आधारित घोल या ट्राइकोडर्मा का उपयोग करें।",
            },
        )
        if is_chem_ok:
            chem_block = _format_verified_products_block(l, crop_label, disease_label, chems)
        else:
            chem_block = UNVERIFIED_CHEMICAL_NOTICE[l]
        s5_treatments = f"{bio_step}\n\n{chem_block}"
        if include_urea_note:
            s5_treatments = f"{s5_treatments}\n\n{format_urea_fertilizer_guidance(l, resolved_crop, has_nutrient_deficiency=has_nutrient_deficiency)}"
    elif include_urea_note:
        s5_treatments = format_urea_fertilizer_guidance(l, resolved_crop, has_nutrient_deficiency=has_nutrient_deficiency)

    # 6. What Precautions Are Necessary?
    s6_precautions = ""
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

        s6_precautions = {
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

    # 7. What Should You Check Next?
    s7_check_next = _pick(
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

    parts = [f"{hdr['visible_problem']}\n{s1_visible}"]
    if s2_causes:
        parts.append(f"{hdr['possible_causes']}\n{s2_causes}")
    parts.append(f"{hdr['seriousness']}\n{s3_seriousness}")
    parts.append(f"{hdr['do_now']}\n{s4_do_now}")
    if s5_treatments:
        parts.append(f"{hdr['evidence_treatments']}\n{s5_treatments}")
    if s6_precautions:
        parts.append(f"{hdr['precautions']}\n{s6_precautions}")
    parts.append(f"{hdr['check_next']}\n{s7_check_next}")
    parts.append(f"{hdr['source']} {src}")

    return "\n\n".join(parts)
