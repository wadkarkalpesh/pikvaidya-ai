"""
PikVaidya AI — Farmer-Friendly 7-Section Response Formatter
===========================================================
Formats crop disease screening, RAG knowledge, CIBRC prescriptions, organic
options, and weather/KVK safety rules into simple, jargon-free Marathi, Hindi,
or English guidance following the 7-section farmer communication standard.
"""

from typing import Any, Dict, List, Optional


FARMER_SECTION_HEADERS: Dict[str, Dict[str, str]] = {
    "en": {
        "problem": "**1. What is the problem?**",
        "reason": "**2. Main reason**",
        "now": "**3. What should you do now?**",
        "treatment": "**4. Which treatment can help?**",
        "apply": "**5. How to apply the treatment**",
        "prevent": "**6. How to prevent it**",
        "recheck": "**7. When to check again**",
        "source": "**Information source:**",
    },
    "mr": {
        "problem": "**१. काय समस्या आहे?**",
        "reason": "**२. मुख्य कारण**",
        "now": "**३. आता लगेच काय करावे?**",
        "treatment": "**४. कोणता उपाय मदत करू शकतो?**",
        "apply": "**५. उपचार कसा करावा?**",
        "prevent": "**६. पुढे हा रोग कसा टाळावा?**",
        "recheck": "**७. पुन्हा पीक कधी तपासावे?**",
        "source": "**माहितीचा स्रोत:**",
    },
    "hi": {
        "problem": "**1. समस्या क्या है?**",
        "reason": "**2. मुख्य कारण**",
        "now": "**3. अभी तुरंत क्या करें?**",
        "treatment": "**4. कौन सा उपचार मदद कर सकता है?**",
        "apply": "**5. उपचार कैसे करें?**",
        "prevent": "**6. आगे इस रोग से कैसे बचें?**",
        "recheck": "**7. फसल की दोबारा जांच कब करें?**",
        "source": "**जानकारी का स्रोत:**",
    },
}


def format_farmer_disease_guidance(
    lang: str,
    disease_name: str,
    diag_result: Optional[Dict[str, Any]] = None,
    advisory_ak: Optional[Dict[str, Any]] = None,
    weather_result: Optional[Dict[str, Any]] = None,
    rag_summary: Optional[str] = None,
    source_label: Optional[str] = None,
) -> str:
    """Formats a crop disease response into the 7-section farmer-friendly standard."""
    l = lang if lang in ("en", "mr", "hi") else "en"
    hdr = FARMER_SECTION_HEADERS[l]
    adv = advisory_ak if isinstance(advisory_ak, dict) else {}
    ak_sec = adv.get("advisory_sections") or {}
    chems = adv.get("chemical_prescriptions") or []
    is_chem_ok = bool(adv.get("is_chemical_permitted") and chems)
    suppression = (adv.get("chemical_suppression_reason") or {}).get(l) or (
        (adv.get("chemical_suppression_reason") or {}).get("en")
    )

    is_uncertain = bool(diag_result and diag_result.get("is_uncertain"))
    is_healthy = bool(diag_result and diag_result.get("is_healthy"))
    conf_pct = round(float(diag_result.get("confidence", 0.0)) * 100, 1) if diag_result else None

    def _pick(section_key: str, default_map: Dict[str, str]) -> str:
        sec_obj = ak_sec.get(section_key)
        if isinstance(sec_obj, dict):
            val = sec_obj.get(l) or sec_obj.get("en")
            if val and str(val).strip():
                return str(val).strip()
        return default_map[l]

    # 1. What is the problem?
    if is_healthy:
        p1 = {
            "en": (
                f"Your crop leaf looks mostly healthy (**{disease_name}**). "
                f"{f'Photo match is {conf_pct}%. ' if conf_pct is not None else ''}"
                "Still check the rest of your field to be sure, as a single photo does not cover the whole crop."
            ),
            "mr": (
                f"तुमच्या पिकाचे पान निरोगी दिसत आहे (**{disease_name}**). "
                f"{f'फोटो जुळणी {conf_pct}% आहे. ' if conf_pct is not None else ''}"
                "तरीही संपूर्ण शेतातील इतर झाडे पाहून खात्री करा."
            ),
            "hi": (
                f"आपकी फसल की पत्ती स्वस्थ दिख रही है (**{disease_name}**)। "
                f"{f'फोटो मिलान {conf_pct}% है। ' if conf_pct is not None else ''}"
                "फिर भी पूरे खेत के अन्य पौधों की जांच जरूर करें।"
            ),
        }[l]
    elif is_uncertain:
        top_cands = diag_result.get("top_candidates") or []
        cand_str = ", ".join(
            f"{c.get('disease')} ({c.get('probability_pct')}%)"
            for c in top_cands[:3]
            if isinstance(c, dict)
        )
        cand_note = {
            "en": f" Top AI possibilities to verify with your KVK: {cand_str}." if cand_str else "",
            "mr": f" KVK तज्ज्ञांसोबत पडताळण्यासाठी संभाव्य शक्यता: {cand_str}." if cand_str else "",
            "hi": f" KVK विशेषज्ञ से जांचने के लिए संभावित विकल्प: {cand_str}." if cand_str else "",
        }[l]
        p1 = {
            "en": (
                f"We could not identify the problem with certainty from this photo ({conf_pct}% AI match — not an expert-confirmed diagnosis) — chemical sprays are withheld.{cand_note} "
                "Two problems can look similar on a leaf, so we should check the symptoms carefully before deciding on treatment. "
                "Please upload a clearer close-up photo in daylight and tell us what spots, yellowing, or pests you see."
            ),
            "mr": (
                f"या फोटोवरून रोगाची पक्की ओळख पटलेली नाही (जुळणी: {conf_pct}% — हे तज्ज्ञ-प्रमाणित निदान नाही).{cand_note} "
                "पानांवर दोन वेगवेगळ्या समस्या सारख्या दिसू शकतात, त्यामुळे उपचाराआधी लक्षणे नीट तपासणे गरजेचे आहे. "
                "कृपया दिवसाच्या उजेडात पानाचा जवळून स्पष्ट फोटो पाठवा आणि पानांवर डाग, पिवळेपणा किंवा कीड आहे का ते सांगा."
            ),
            "hi": (
                f"इस फोटो से समस्या की पक्की पहचान नहीं हो पाई है (मिलान: {conf_pct}% — यह विशेषज्ञ-पुष्ट निदान नहीं है)।{cand_note} "
                "पत्ती पर दो अलग रोग एक जैसे दिख सकते हैं, इसलिए इलाज से पहले लक्षण ठीक से जांचना जरूरी है। "
                "कृपया दिन की रोशनी में पत्ती की साफ और नजदीकी फोटो भेजें और बताएं कि धब्बे, पीलापन या कीट दिख रहे हैं या नहीं।"
            ),
        }[l]
    else:
        symptom_hint = _pick(
            "disease_identification",
            {
                "en": f"Your crop may be affected by **{disease_name}**.",
                "mr": f"तुमच्या पिकावर **{disease_name}** चा प्रादुर्भाव झाला असण्याची शक्यता आहे.",
                "hi": f"आपकी फसल में **{disease_name}** की समस्या हो सकती है।",
            },
        )
        photo_note = {
            "en": f" (Photo check match: {conf_pct}% — this is a helpful guide, not a 100% guarantee.)",
            "mr": f" (फोटो तपासणी जुळणी: {conf_pct}% — हा प्राथमिक अंदाज आहे, अंतिम खात्री नाही.)",
            "hi": f" (फोटो जांच मिलान: {conf_pct}% — यह शुरुआती अनुमान है, पक्की गारंटी नहीं।)",
        }[l] if conf_pct is not None else ""
        damage_note = {
            "en": " If ignored, it can weaken the plants and reduce your harvest.",
            "mr": " दुर्लक्ष केल्यास इतर झाडांवर पसरून उत्पादनात घट होऊ शकते.",
            "hi": " समय पर ध्यान न देने पर यह दूसरे पौधों में फैलकर उपज कम कर सकता है।",
        }[l]
        p1 = f"{symptom_hint}{photo_note}{damage_note}"
        if rag_summary and len(rag_summary.strip()) < 360 and disease_name.lower() not in rag_summary.lower():
            p1 = f"{p1}\n{rag_summary.strip()}"

    # 2. Main reason
    p2 = _pick(
        "cause_and_spread",
        {
            "en": "Crop diseases usually start from infected seed/planting material, leftover diseased leaves in the soil, high humidity, or insects carrying the infection from nearby plants.",
            "mr": "असे रोग बहुतेक वेळा रोगट बियाणे/बेणे, शेतातील जुन्या पिकांचे अवशेष, जास्त आर्द्रता किंवा किडींच्या माध्यमातून पसरतात.",
            "hi": "ऐसी समस्याएं अक्सर संक्रमित बीज/पौध सामग्री, खेत में बचे पुराने फसल अवशेष, अधिक नमी या कीटों के माध्यम से फैलती हैं।",
        },
    )

    # 3. What should you do now?
    immediate_txt = _pick(
        "immediate_actions",
        {
            "en": "Walk through the field, gently remove badly affected leaves or plants, and keep them away from healthy rows.",
            "mr": "शेताची पाहणी करून जास्त खराब झालेली पाने किंवा झाडे वेगळी काढा आणि शेताबाहेर नष्ट करा.",
            "hi": "खेत की जांच करें, ज्यादा खराब पत्तियां या पौधे सावधानी से निकालकर खेत से दूर नष्ट करें।",
        },
    )
    field_mgmt = _pick(
        "cultural_management",
        {
            "en": "Avoid waterlogging, water near the roots instead of wetting leaves, and remove weeds around the field.",
            "mr": "शेतात पाणी साचू देऊ नका, पानांवर पाणी पडणार नाही याची काळजी घ्या आणि बांधावरचे तण काढा.",
            "hi": "खेत में जलभराव न होने दें, पत्तियों को भिगोने के बजाय जड़ों के पास सिंचाई करें और खरपतवार साफ रखें।",
        },
    )
    p3 = f"1. {immediate_txt}\n2. {field_mgmt}"

    # 4. Which treatment can help?
    if is_healthy:
        p4 = {
            "en": "**A. Chemical treatment:** Not needed right now because the leaf appears healthy.\n**B. Organic and natural methods:** Keep the field clean, give balanced water and nutrients, and watch for early spots.",
            "mr": "**अ. रासायनिक उपाय:** पान निरोगी दिसत असल्याने सध्या कोणत्याही फवारणीची गरज नाही.\n**ब. सेंद्रिय आणि नैसर्गिक उपाय:** शेत स्वच्छ ठेवा आणि संतुलित पाणी व खते द्या.",
            "hi": "**अ. रासायनिक उपचार:** पत्ती स्वस्थ दिख रही है, इसलिए अभी किसी दवा के छिड़काव की जरूरत नहीं है।\n**ब. जैविक और प्राकृतिक तरीके:** खेत साफ रखें और संतुलित सिंचाई व खाद दें।",
        }[l]
    else:
        if is_chem_ok:
            chem = chems[0]
            cname = chem.get("chemical_name") or chem.get("active_ingredient")
            dosage = chem.get("approved_dosage")
            phi = chem.get("pre_harvest_interval_phi")
            chem_line = {
                "en": f"**A. Chemical treatment:** Verified option: **{cname}** (Dosage: {dosage}; Wait period before harvest / PHI: {phi}). Always check the bottle label and confirm with your local KVK or agri-officer.",
                "mr": f"**अ. रासायनिक उपाय:** प्रमाणित औषध: **{cname}** (प्रमाण: {dosage}; काढणीपूर्वीचा कालावधी: {phi}). वापरण्यापूर्वी बाटलीवरील लेबल वाचा आणि जवळच्या KVK किंवा कृषी तज्ज्ञांचा सल्ला घ्या.",
                "hi": f"**अ. रासायनिक उपचार:** प्रमाणित दवा: **{cname}** (मात्रा: {dosage}; कटाई से पहले प्रतीक्षा समय / PHI: {phi})। उपयोग से पहले बोतल का लेबल पढ़ें और नजदीकी KVK या कृषि विशेषज्ञ से पुष्टि करें।",
            }[l]
        else:
            reason_note = suppression or {
                "en": "No verified chemical spray is recommended right now because the diagnosis is not confirmed enough or reliable label details are unavailable. Please consult your nearest KVK or qualified agricultural expert before spraying.",
                "mr": "सध्या कोणतेही रासायनिक औषध सुचवलेले नाही, कारण रोगाची खात्री पुरेशी नाही किंवा प्रमाणित लेबल माहिती उपलब्ध नाही. फवारणीपूर्वी कृपया जवळच्या कृषी विज्ञान केंद्राशी (KVK) संपर्क साधा.",
                "hi": "अभी कोई रासायनिक दवा नहीं सुझाई जा रही है क्योंकि पहचान पूरी तरह पक्की नहीं है या प्रमाणित लेबल जानकारी उपलब्ध नहीं है। छिड़काव से पहले अपने नजदीकी KVK या कृषि विशेषज्ञ से सलाह लें।",
            }[l]
            chem_line = {
                "en": f"**A. Chemical treatment:** {reason_note}",
                "mr": f"**अ. रासायनिक उपाय:** {reason_note}",
                "hi": f"**अ. रासायनिक उपचार:** {reason_note}",
            }[l]

        org_txt = _pick(
            "organic_biological_control",
            {
                "en": "Use verified organic/biological support such as neem-based spray or Trichoderma where recommended for your crop, along with clean field practices. Avoid unverified home mixtures.",
                "mr": "पिकानुसार शिफारस केलेला निंबोळी अर्क किंवा ट्रायकोडर्मा सारखे प्रमाणित जैविक उपाय वापरा आणि शेत स्वच्छ ठेवा. अप्रमाणित घरगुती मिश्रणे टाळा.",
                "hi": "फसल के अनुसार अनुशंसित नीम आधारित घोल या ट्राइकोडर्मा जैसे प्रमाणित जैविक उपायों का उपयोग करें और खेत साफ रखें। अप्रमाणित घरेलू नुस्खों से बचें।",
            },
        )
        org_line = {
            "en": f"**B. Organic and natural methods:** {org_txt}",
            "mr": f"**ब. सेंद्रिय आणि नैसर्गिक उपाय:** {org_txt}",
            "hi": f"**ब. जैविक और प्राकृतिक तरीके:** {org_txt}",
        }[l]
        p4 = f"{chem_line}\n{org_line}"

    # 5. How to apply the treatment
    weather_ok = True
    if isinstance(weather_result, dict) and weather_result.get("is_safe_to_spray") is False:
        weather_ok = False
    if is_chem_ok:
        chem = chems[0]
        dosage = chem.get("approved_dosage")
        phi = chem.get("pre_harvest_interval_phi")
        weather_step = {
            "en": "Wait for calm, dry weather (avoid spraying before rain or in strong wind).",
            "mr": "सध्या हवामान फवारणीसाठी योग्य नाही; पाऊस किंवा जोरदार वारा थांबल्यावरच फवारणी करा.",
            "hi": "अभी मौसम छिड़काव के अनुकूल नहीं है; बारिश या तेज हवा रुकने पर ही छिड़काव करें।",
        }[l] if not weather_ok else {
            "en": "Spray during cool morning or evening hours in calm weather.",
            "mr": "सकाळी लवकर किंवा संध्याकाळी वारा शांत असताना फवारणी करा.",
            "hi": "सुबह या शाम के शांत और ठंडे समय में छिड़काव करें।",
        }[l]
        p5 = {
            "en": (
                f"1. Mix **{chem.get('chemical_name')}** strictly at the label rate ({dosage}) in clean water.\n"
                f"2. {weather_step}\n"
                f"3. Wear gloves, a mask, and eye protection while mixing and spraying, and wash hands and face with soap afterward.\n"
                f"4. Do not enter the sprayed field until the spray dries, and wait at least **{phi}** before harvesting.\n"
                "5. No treatment guarantees a 100% cure, but proper spraying helps slow the spread."
            ),
            "mr": (
                f"1. स्वच्छ पाण्यात **{chem.get('chemical_name')}** लेबलवरील योग्य प्रमाणात ({dosage}) मिसळा.\n"
                f"2. {weather_step}\n"
                f"3. औषध मिसळताना व फवारताना हातमोजे, मास्क आणि चष्मा वापरा आणि नंतर साबणाने हात-तोंड धुवा.\n"
                f"4. फवारणी वाळेपर्यंत शेतात जाऊ नका आणि काढणीपूर्वी किमान **{phi}** वाट पहा.\n"
                "5. कोणताही उपाय १००% रोग बरा करेल याची हमी नसते, पण वेळेवर उपायाने प्रसार कमी होतो."
            ),
            "hi": (
                f"1. साफ पानी में **{chem.get('chemical_name')}** को लेबल की सही मात्रा ({dosage}) के अनुसार घोलें।\n"
                f"2. {weather_step}\n"
                f"3. घोल बनाते और छिड़काव करते समय दस्ताने, मास्क और चश्मा पहनें, और बाद में साबुन से हाथ-चेहरा धोएं।\n"
                f"4. छिड़काव सूखने तक खेत में न जाएं और कटाई से पहले कम से कम **{phi}** रुकें।\n"
                "5. कोई भी दवा 100% इलाज की गारंटी नहीं देती, लेकिन सही समय पर उपाय से रोग का फैलाव रुकता है।"
            ),
        }[l]
    else:
        p5 = {
            "en": (
                "1. Focus on removing infected plant parts and improving drainage/airflow first.\n"
                "2. If applying a verified organic/biological option, follow the label rate in cool morning or evening hours.\n"
                "3. Keep wash water away from wells, ponds, or canals, and consult your nearest KVK if symptoms spread."
            ),
            "mr": (
                "1. प्रथम रोगट पाने/झाडे काढून टाका आणि शेतात पाणी साचणार नाही याची व्यवस्था करा.\n"
                "2. प्रमाणित जैविक उपाय वापरत असल्यास सकाळी किंवा संध्याकाळी पॅकवरील प्रमाणानुसार फवारणी करा.\n"
                "3. विहीर, तलाव किंवा कालव्याजवळ पंप धुवू नका आणि प्रादुर्भाव वाढल्यास KVK तज्ज्ञांचा सल्ला घ्या."
            ),
            "hi": (
                "1. पहले संक्रमित पत्तियां/पौधे हटाएं और खेत में जल निकासी व हवा की आवाजाही ठीक करें।\n"
                "2. यदि प्रमाणित जैविक उपाय उपयोग कर रहे हैं तो सुबह या शाम को पैकेट के निर्देशानुसार प्रयोग करें।\n"
                "3. कुएं, तालाब या नहर के पास पंप न धोएं, और लक्षण बढ़ने पर नजदीकी KVK विशेषज्ञ से मिलें।"
            ),
        }[l]

    # 6. How to prevent it
    p6 = _pick(
        "prevention_next_season",
        {
            "en": "Next season, use healthy certified seed/planting material, rotate crops where possible, keep proper plant spacing, and clean leftover plant debris after harvest.",
            "mr": "पुढील हंगामात निरोगी व प्रमाणित बियाणे/बेणे वापरा, पिकांची फेरपालट करा, योग्य अंतर ठेवा आणि काढणीनंतर जुने अवशेष स्वच्छ करा.",
            "hi": "अगले मौसम में स्वस्थ व प्रमाणित बीज/पौध उपयोग करें, फसल चक्र अपनाएं, पौधों के बीच उचित दूरी रखें और कटाई के बाद अवशेष साफ करें।",
        },
    )

    # 7. When to check again
    p7 = _pick(
        "monitoring_recheck",
        {
            "en": "Check your crop again in **4 to 5 days**. Look at new leaves to see if spots have stopped spreading. If more plants turn yellow, wilt, or worsen, contact your nearest KVK or local agricultural officer.",
            "mr": "**४ ते ५ दिवसांनी** पुन्हा पिकाची पाहणी करा. नवीन पानांवर डाग किंवा लक्षणे वाढत नाहीत ना ते पहा. त्रास वाढल्यास तात्काळ जवळच्या KVK किंवा कृषी अधिकाऱ्यांशी संपर्क साधा.",
            "hi": "**4 से 5 दिन बाद** फिर से फसल की जांच करें। देखें कि नई पत्तियों पर धब्बे या लक्षण बढ़ तो नहीं रहे हैं। यदि समस्या बढ़े तो नजदीकी KVK या कृषि अधिकारी से संपर्क करें।",
        },
    )

    src = source_label or {
        "en": "ICAR / State Agricultural Universities (MPKV, VNMKV, PDKV) & CIBRC Guidelines",
        "mr": "ICAR / राज्य कृषी विद्यापीठे (MPKV, VNMKV, PDKV) आणि CIBRC मार्गदर्शक तत्त्वे",
        "hi": "ICAR / कृषि विश्वविद्यालय (MPKV, VNMKV, PDKV) और CIBRC दिशानिर्देश",
    }[l]

    parts = [
        f"{hdr['problem']}\n{p1}",
        f"{hdr['reason']}\n{p2}",
        f"{hdr['now']}\n{p3}",
        f"{hdr['treatment']}\n{p4}",
        f"{hdr['apply']}\n{p5}",
        f"{hdr['prevent']}\n{p6}",
        f"{hdr['recheck']}\n{p7}",
        f"{hdr['source']} {src}",
    ]
    return "\n\n".join(parts)
