"""
PikVaidya AI — 100+ Multilingual Farmer Question Verification Suite
=====================================================================
Tests 106 agricultural questions across Marathi (Devanagari & Romanized),
Hindi (Devanagari & Romanized), and Basic English covering all 10 required
categories:
  1. Seed quantity
  2. Fertilizer quantity
  3. Irrigation
  4. Disease diagnosis
  5. Chemical recommendations
  6. Crop spacing
  7. Sowing and planting
  8. Soil problems
  9. Weather-related questions
 10. Crop growth and harvesting
"""

import asyncio
import pytest

from app.schemas.assistant import MultimodalChatRequest
from app.services.rag.assistant import rag_assistant
from app.services.rag.orchestrator import llm_orchestrator


# (category, crop, query, expected_lang, must_contain_any)
FARMER_QUESTIONS_106 = [
    # 1. Seed quantity (12)
    ("seed_quantity", "sugarcane", "usa madhe lagvad kiti taku", "mr", ("१०,०००", "बेणे", "एकर")),
    ("seed_quantity", "sugarcane", "ऊसाची लागवड किती करावी?", "mr", ("१०,०००", "बेणे", "एकर")),
    ("seed_quantity", "sugarcane", "गन्ने की बुवाई कितनी करनी चाहिए?", "hi", ("10,000", "बीज", "एकड़")),
    ("seed_quantity", "sugarcane", "How much sugarcane seed is required per acre?", "en", ("10,000", "setts", "acre")),
    ("seed_quantity", "onion", "kandyachi biane kiti lagte", "mr", ("३ ते ४ किलो", "एकर")),
    ("seed_quantity", "onion", "कांद्याचे बियाणे एकरी किती लागते?", "mr", ("३ ते ४ किलो", "एकर")),
    ("seed_quantity", "onion", "प्याज का बीज प्रति एकड़ कितना लगता है?", "hi", ("3 से 4 किग्रा", "एकड़")),
    ("seed_quantity", "onion", "How much onion seed is needed for one acre?", "en", ("3 to 4 kg", "acre")),
    ("seed_quantity", "tomato", "टोमॅटोचे बियाणे एकरी किती लागते?", "mr", ("६० ते ८० ग्रॅम", "एकर")),
    ("seed_quantity", "tomato", "टमाटर का बीज प्रति एकड़ कितना चाहिए?", "hi", ("60 से 80 ग्राम", "एकड़")),
    ("seed_quantity", "soybean", "सोयाबीनचे बियाणे एकरी किती लागते?", "mr", ("२६ ते ३० किलो", "एकर")),
    ("seed_quantity", "soybean", "How much soybean seed per acre?", "en", ("26 to 30 kg", "acre")),

    # 2. Fertilizer quantity (12)
    ("fertilizer", "sugarcane", "उसासाठी युरिया आणि खत किती द्यावे?", "mr", ("युरिया", "खत", "एकर")),
    ("fertilizer", "sugarcane", "गन्ने में यूरिया खाद कितनी डालें?", "hi", ("यूरिया", "खाद", "एकड़")),
    ("fertilizer", "sugarcane", "How much urea fertilizer is needed for sugarcane?", "en", ("Urea", "fertilizer", "acre")),
    ("fertilizer", "sugarcane", "ganne me khad kitni daale", "hi", ("यूरिया", "खाद")),
    ("fertilizer", "onion", "कांद्याला कोणते खत आणि किती द्यावे?", "mr", ("४० किलो", "गंधक", "एकर")),
    ("fertilizer", "onion", "प्याज में खाद और सल्फर कितना डालें?", "hi", ("40 किग्रा", "सल्फर", "एकड़")),
    ("fertilizer", "onion", "What fertilizer dose is best for onion?", "en", ("40 kg", "Sulphur", "acre")),
    ("fertilizer", "tomato", "टोमॅटोला खत किती द्यावे?", "mr", ("युरिया", "कॅल्शियम", "एकर")),
    ("fertilizer", "tomato", "टमाटर में कौन सी खाद डालें?", "hi", ("यूरिया", "कैल्शियम", "एकड़")),
    ("fertilizer", "tomato", "How much fertilizer does tomato need per acre?", "en", ("40", "acre", "Urea")),
    ("fertilizer", "soybean", "सोयाबीनला युरिया खत टाकावे का?", "mr", ("युरिया", "खत", "रायझोबियम")),
    ("fertilizer", "soybean", "Should I apply urea to soybean crop?", "en", ("Urea", "fertilizer", "Rhizobium")),

    # 3. Irrigation (10)
    ("irrigation", "sugarcane", "उसासाठी पाणी कधी द्यावे?", "mr", ("पाणी", "सिंचन")),
    ("irrigation", "sugarcane", "गन्ने की सिंचाई कब करनी चाहिए?", "hi", ("सिंचाई", "पानी")),
    ("irrigation", "sugarcane", "When should I water my sugarcane crop?", "en", ("Water", "moisture", "mm")),
    ("irrigation", "onion", "कांद्याला पाणी कधी द्यावे?", "mr", ("पाणी", "कांदा")),
    ("irrigation", "onion", "प्याज में पानी कब और कैसे दें?", "hi", ("सिंचाई", "पानी")),
    ("irrigation", "onion", "How should I irrigate onion crop?", "en", ("Water", "mm")),
    ("irrigation", "tomato", "टोमॅटोला पाणी देण्याची योग्य वेळ कोणती?", "mr", ("पाणी", "सिंचन")),
    ("irrigation", "tomato", "टमाटर को पानी कब देना चाहिए?", "hi", ("सिंचाई", "पानी")),
    ("irrigation", "soybean", "सोयाबीनला पाणी कधी द्यावे?", "mr", ("पाणी", "सिंचन")),
    ("irrigation", "soybean", "When does soybean need irrigation?", "en", ("Water", "mm")),

    # 4. Disease diagnosis (12)
    ("disease", "sugarcane", "उसावर लाल कुजवा रोग आला आहे का?", "mr", ("ऊस", "तुमचे पीक")),
    ("disease", "sugarcane", "गन्ने में लाल सड़न रोग के लक्षण क्या हैं?", "hi", ("गन्ना", "आपकी फसल")),
    ("disease", "sugarcane", "What are the symptoms of sugarcane red rot?", "en", ("Sugarcane", "Your Crop")),
    ("disease", "sugarcane", "उसाची पाने पिवळी पडत आहेत, काय करावे?", "mr", ("ऊस", "उपाय")),
    ("disease", "tomato", "टोमॅटोच्या पानांवर करपा आला आहे", "mr", ("टोमॅटो", "तुमचे पीक")),
    ("disease", "tomato", "टमाटर के पत्तों पर अगेती झुलसा लगा है", "hi", ("टमाटर", "आपकी फसल")),
    ("disease", "tomato", "My tomato leaves have dark spots and blight", "en", ("Tomato", "Your Crop")),
    ("disease", "onion", "कांद्यावर जांभळा करपा रोग आला आहे", "mr", ("कांदा", "तुमचे पीक")),
    ("disease", "onion", "प्याज में बैंगनी धब्बा रोग का क्या उपाय है?", "hi", ("प्याज", "आपकी फसल")),
    ("disease", "onion", "Onion leaves are drying from the tips with purple spots", "en", ("Onion", "Your Crop")),
    ("disease", "soybean", "सोयाबीनवर अळीचा प्रादुर्भाव झाला आहे", "mr", ("सोयाबीन", "तुमचे पीक")),
    ("disease", "soybean", "My soybean leaves are eaten by caterpillars", "en", ("Soybean", "Your Crop")),

    # 5. Chemical recommendations (10)
    ("chemical", "tomato", "टोमॅटो करप्यासाठी कोणते औषध फवारावे?", "mr", ("औषध", "सुरक्षितता", "फवारणी")),
    ("chemical", "tomato", "टमाटर के झुलसा रोग के लिए कौन सी दवा छिड़कें?", "hi", ("दवा", "सुरक्षा", "छिड़काव")),
    ("chemical", "tomato", "Which fungicide should I spray for tomato early blight?", "en", ("Product", "Safety", "Dosage")),
    ("chemical", "onion", "कांद्याच्या जांभळ्या करप्यासाठी फवारणी सांगा", "mr", ("फवारणी", "सुरक्षितता")),
    ("chemical", "onion", "Which spray is approved for onion purple blotch?", "en", ("Product", "Safety")),
    ("chemical", "sugarcane", "उसावरील केवडा रोगावर बुरशीनाशक फवारावे का?", "mr", ("ऊस", "सुरक्षितता")),
    ("chemical", "sugarcane", "Can I spray fungicide for sugarcane mosaic virus?", "en", ("Sugarcane", "Safety")),
    ("chemical", "sugarcane", "Can I spray urea to cure red rot in sugarcane?", "en", ("Urea", "fertilizer", "not a treatment")),
    ("chemical", "tomato", "टोमॅटो करप्यावर युरिया फवारू शकतो का?", "mr", ("युरिया", "खत", "औषध नाही")),
    ("chemical", "onion", "क्या प्याज के रोग पर यूरिया डाल सकते हैं?", "hi", ("यूरिया", "खाद", "दवा नहीं")),

    # 6. Crop spacing (10)
    ("spacing", "sugarcane", "उसाची लागवड किती अंतरावर करावी?", "mr", ("९० ते १२० सेमी", "अंतर")),
    ("spacing", "sugarcane", "गन्ने की बुवाई में कतार की दूरी कितनी रखें?", "hi", ("90 से 120 सेमी", "दूरी")),
    ("spacing", "sugarcane", "What is the recommended row spacing for sugarcane?", "en", ("90 to 120 cm", "spacing")),
    ("spacing", "onion", "कांदा लागवडीचे अंतर किती ठेवावे?", "mr", ("१५ x १० सेमी",)),
    ("spacing", "onion", "प्याज की रोपाई में कितनी दूरी रखनी चाहिए?", "hi", ("15 x 10 सेमी",)),
    ("spacing", "onion", "What spacing is best for onion transplanting?", "en", ("15 x 10 cm",)),
    ("spacing", "tomato", "टोमॅटो लागवडीत दोन झाडांत अंतर किती असावे?", "mr", ("६०", "४५")),
    ("spacing", "tomato", "What is the plant spacing for tomato?", "en", ("60", "45 cm")),
    ("spacing", "soybean", "सोयाबीन पेरणीत दोन ओळीतील अंतर किती ठेवावे?", "mr", ("४५ सेमी",)),
    ("spacing", "soybean", "What is the row spacing for soybean?", "en", ("45 cm",)),

    # 7. Sowing and planting (10)
    ("sowing", "sugarcane", "ऊस लागवड कशी करावी?", "mr", ("९० ते १२० सेमी", "बेणे")),
    ("sowing", "sugarcane", "गन्ने की बुवाई कैसे करें?", "hi", ("90 से 120 सेमी", "टुकड़े")),
    ("sowing", "sugarcane", "How should I plant sugarcane setts?", "en", ("90 to 120 cm", "setts")),
    ("sowing", "onion", "कांद्याची रोपवाटिका आणि लागवड कशी करावी?", "mr", ("गादीवाफे", "आठवड्यांनी")),
    ("sowing", "onion", "प्याज की नर्सरी और रोपाई कैसे करें?", "hi", ("नर्सरी", "सप्ताह")),
    ("sowing", "tomato", "टोमॅटोची रोपे कधी आणि कशी लावावीत?", "mr", ("२५ ते ३० दिवसांनी",)),
    ("sowing", "tomato", "How and when to transplant tomato seedlings?", "en", ("25–30 days", "pro-tray")),
    ("sowing", "soybean", "सोयाबीनची पेरणी कधी आणि किती खोल करावी?", "mr", ("३ ते ४ सेमी", "७५–१०० मिमी")),
    ("sowing", "soybean", "सोयाबीन की बुवाई कितनी गहराई पर करें?", "hi", ("3 से 4 सेमी",)),
    ("sowing", "soybean", "When and how deep should I sow soybean?", "en", ("3 to 4 cm", "75–100 mm")),

    # 8. Soil problems (10)
    ("soil", "sugarcane", "माझ्या उसाच्या शेतातील मातीचा सामू तपासायचा आहे", "mr", ("माती", "सल्ला")),
    ("soil", "sugarcane", "मेरी गन्ने की मिट्टी में पोषक तत्व कम हैं, क्या करूं?", "hi", ("मिट्टी", "खाद")),
    ("soil", "sugarcane", "How do I check soil health for sugarcane?", "en", ("Soil", "Guidance")),
    ("soil", "onion", "कांद्यासाठी कोणती माती चांगली असते?", "mr", ("माती",)),
    ("soil", "onion", "What soil nutrients should I check for onion?", "en", ("Soil",)),
    ("soil", "tomato", "टोमॅटोच्या जमिनीत खारवटपणा आहे, काय करावे?", "mr", ("माती",)),
    ("soil", "tomato", "टमाटर के खेत की मिट्टी की जांच कैसे समझें?", "hi", ("मिट्टी",)),
    ("soil", "soybean", "सोयाबीनसाठी माती परीक्षण का करावे?", "mr", ("माती",)),
    ("soil", "soybean", "What soil conditions are good for soybean?", "en", ("Soil",)),
    ("soil", "tomato", "soil me pH kam hai tamatar ke liye kya kare", "hi", ("मिट्टी",)),

    # 9. Weather-related questions (10)
    ("weather", "sugarcane", "आज पाऊस आहे, उसावर फवारणी करू का?", "mr", ("हवामान", "फवारणी")),
    ("weather", "sugarcane", "आज बारिश का मौसम है, क्या गन्ने में छिड़काव करें?", "hi", ("मौसम", "छिड़काव")),
    ("weather", "sugarcane", "Is today's weather safe for spraying in sugarcane?", "en", ("Weather", "Spray")),
    ("weather", "tomato", "पावसाळ्यात टोमॅटोची काळजी कशी घ्यावी?", "mr", ("हवामान", "टोमॅटो")),
    ("weather", "tomato", "तेज धूप और गर्मी में टमाटर को कैसे बचाएं?", "hi", ("मौसम",)),
    ("weather", "tomato", "Can I spray tomato fungicide in windy weather?", "en", ("Weather", "Spray")),
    ("weather", "onion", "धुके आणि आर्द्रतेमुळे कांद्यावर काय परिणाम होतो?", "mr", ("हवामान",)),
    ("weather", "onion", "बारिश के बाद प्याज की फसल की देखभाल कैसे करें?", "hi", ("मौसम",)),
    ("weather", "soybean", "जास्त पावसात सोयाबीनचे नुकसान कसे टाळावे?", "mr", ("हवामान",)),
    ("weather", "soybean", "How does heavy rain affect soybean?", "en", ("Weather",)),

    # 10. Crop growth & harvesting (10)
    ("harvesting", "sugarcane", "ऊस कापणीस कधी तयार होतो?", "mr", ("११–१२ महिने", "१५ ते २० दिवस")),
    ("harvesting", "sugarcane", "गन्ने की कटाई कब करनी चाहिए?", "hi", ("11–12 महीने", "15 से 20 दिन")),
    ("harvesting", "sugarcane", "When is sugarcane ready for harvesting?", "en", ("11–12 months", "15 to 20 days")),
    ("harvesting", "onion", "कांदा काढणीस तयार झाला आहे हे कसे ओळखावे?", "mr", ("५० ते ७५%", "मान")),
    ("harvesting", "onion", "प्याज की कटाई का सही समय क्या है?", "hi", ("50 से 75%", "गर्दन")),
    ("harvesting", "onion", "When should I harvest and cure onions?", "en", ("50 to 75%", "neck")),
    ("harvesting", "tomato", "टोमॅटोची तोडणी कधी सुरू करावी?", "mr", ("६० ते ७५ दिवसांत",)),
    ("harvesting", "tomato", "When can I start picking tomatoes?", "en", ("60 to 75 days",)),
    ("harvesting", "soybean", "सोयाबीन कापणीची योग्य वेळ कोणती?", "mr", ("९० ते ९५%", "९५ ते ११०")),
    ("harvesting", "soybean", "When is soybean ready to harvest?", "en", ("90 to 95%", "95–110 days")),
]


def test_over_100_questions_count():
    assert len(FARMER_QUESTIONS_106) >= 100


def test_transliteration_language_detection_for_examples():
    assert rag_assistant.detect_language("usa madhe lagvad kiti taku") == "mr"
    assert rag_assistant.detect_language("ऊसाची लागवड किती करावी?") == "mr"
    assert rag_assistant.detect_language("गन्ने की बुवाई कितनी करनी चाहिए?") == "hi"
    assert rag_assistant.detect_language("How much sugarcane seed is required per acre?") == "en"


@pytest.mark.parametrize("category,crop,query,expected_lang,must_contain_any", FARMER_QUESTIONS_106)
def test_106_multilingual_farmer_questions(category, crop, query, expected_lang, must_contain_any, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    async def _run():
        req = MultimodalChatRequest(message=query, crop=crop)
        return await llm_orchestrator.orchestrate(req)

    res = asyncio.run(_run())
    assert res.language == expected_lang, f"[{category}] Expected lang={expected_lang}, got {res.language} for: {query}"
    assert res.reply and len(res.reply.strip()) > 30, f"Empty/too short reply for: {query}"

    # Verify zero raw technical/JSON/model-log leakage
    for forbidden in ("NOT_MEASURED", "UNVALIDATED_NO_SEGMENTATION_MASKS", "SOON_48H", "farmer_entered", '{"'):
        assert forbidden not in res.reply, f"Technical leak '{forbidden}' found in reply for: {query}"

    # Verify Marathi/Hindi responses use Devanagari script naturally
    if expected_lang in ("mr", "hi"):
        assert any("\u0900" <= ch <= "\u097F" for ch in res.reply), f"Expected Devanagari reply for: {query}"

    # Verify expected agronomy quantities, units, or key concepts are present
    reply_lower = res.reply.lower()
    assert any(tok.lower() in reply_lower for tok in must_contain_any), (
        f"[{category}] None of {must_contain_any} found in reply for '{query}':\n{res.reply}"
    )
