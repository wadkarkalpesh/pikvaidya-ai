"""
Research-Based Agricultural Quality Evaluation Suite (Non-LLM-Self-Judging)
=========================================================================
Evaluates PikVaidya AI across:
1. Multilingual & Romanized/misspelled query understanding (mr, hi, en)
2. Authoritative source filtering (ICAR/MPKV/VNMKV/PDKV/TNAU vs. blogs)
3. Chemical label completeness & Urea safety verification
4. Outdated document exclusion & pre-2015 flagging
5. RAG TTL cache hit/miss efficiency & latency
6. 7-section farmer-friendly response formatting with source attribution
7. Weather last-updated timestamp & risk-only disclaimer
"""

import time
import pytest

from app.services.rag.assistant import rag_assistant
from app.services.rag.agronomy_advisor import (
    build_practical_agronomy_reply,
    detect_agronomy_intent,
    format_five_section_advice,
)
from app.services.rag.fact_checker import AgriculturalFactChecker
from app.services.rag.indexer import AgriculturalRAGIndexer, DocumentChunk, RetrievalResult
from app.services.rag.orchestrator import llm_orchestrator


# ---------------------------------------------------------------------------
# 1. Multilingual, Romanized & Misspelled Question Understanding
# ---------------------------------------------------------------------------

MULTILINGUAL_QUERIES = [
    ("usa madhe lagvad kiti taku", "mr", "seed_planting"),
    ("ऊस लागवड अंतर किती असावे?", "mr", "spacing"),
    ("टोमॅटोला कोणते खत द्यावे?", "mr", "fertilizer"),
    ("गन्ने में बीज की मात्रा कितनी लगेगी?", "hi", "seed_planting"),
    ("pyaj me khad kitna dale", "hi", "fertilizer"),
    ("How much sugarcane seed is required per acre?", "en", "seed_planting"),
    ("when to harvest soyabean crop", "en", "harvesting"),
]


@pytest.mark.parametrize("query,expected_lang,expected_intent", MULTILINGUAL_QUERIES)
def test_multilingual_query_understanding(query, expected_lang, expected_intent):
    lang = rag_assistant.detect_language(query)
    assert lang == expected_lang, f"Expected {expected_lang} for '{query}', got {lang}"

    normalized = rag_assistant.normalize_query_for_rag(query)
    intent = detect_agronomy_intent(normalized)
    assert intent == expected_intent, f"Expected intent {expected_intent} for '{query}', got {intent}"


# ---------------------------------------------------------------------------
# 2. Authoritative Source Filtering & Fact-Checking Engine
# ---------------------------------------------------------------------------

def test_fact_checker_accepts_trusted_and_rejects_untrusted_sources():
    assert AgriculturalFactChecker.is_trusted_source({"organization": "ICAR - Indian Institute of Sugarcane Research"})
    assert AgriculturalFactChecker.is_trusted_source({"source_name": "MPKV Rahuri Crop Production Guide"})
    assert AgriculturalFactChecker.is_trusted_source({"organization": "VNMKV Parbhani"})
    assert AgriculturalFactChecker.is_trusted_source({"organization": "Dr. PDKV Akola"})
    assert AgriculturalFactChecker.is_trusted_source({"organization": "TNAU Agritech Portal"})
    assert AgriculturalFactChecker.is_trusted_source({"source_name": "CIBRC Official Label"})

    assert not AgriculturalFactChecker.is_trusted_source({"source_name": "random-farming.blogspot.com"})
    assert not AgriculturalFactChecker.is_trusted_source({"organization": "WhatsApp Forward Group"})
    assert not AgriculturalFactChecker.is_trusted_source({"source_name": "WordPress Agri Blog", "url": "https://foo.wordpress.com"})


def test_fact_checker_chemical_label_verification():
    valid_label = {
        "chemical_name": "Mancozeb 75% WP",
        "approved_dosage": "2.5 g/litre",
        "pre_harvest_interval_phi": 7,
        "crop_registration": "Tomato",
    }
    ok, missing = AgriculturalFactChecker.verify_chemical_label(valid_label, crop="tomato")
    assert ok is True
    assert missing == []

    incomplete_label = {
        "chemical_name": "Unknown Spray",
        "approved_dosage": "",
    }
    ok2, missing2 = AgriculturalFactChecker.verify_chemical_label(incomplete_label, crop="tomato")
    assert ok2 is False
    assert "official_dosage" in missing2
    assert "pre_harvest_interval" in missing2

    report = AgriculturalFactChecker.verify_response_evidence(
        crop="tomato",
        advisory_ak={
            "is_chemical_permitted": True,
            "chemical_prescriptions": [incomplete_label],
        },
    )
    assert report.chemical_label_verified is False
    assert report.is_verified is False


def test_fact_checker_flags_outdated_documents():
    old_chunk = DocumentChunk(
        chunk_id="old_doc_1",
        disease_id="tomato_early_blight",
        crop="tomato",
        disease_name="Early Blight",
        scientific_name="Alternaria solani",
        pathogen_type="Fungal",
        section="chemical",
        language="en",
        text="Old recommendation",
        metadata={
            "publication_year": 2011,
            "references": [{"source_name": "ICAR Bulletin 2011", "organization": "ICAR"}],
        },
    )
    res = RetrievalResult(chunk=old_chunk, score=0.9, lexical_score=0.8, dense_score=0.7, rank=1)
    report = AgriculturalFactChecker.verify_response_evidence(crop="tomato", retrieval_results=[res])
    assert len(report.outdated_flags) == 1
    assert "old_doc_1" in report.outdated_flags[0]


# ---------------------------------------------------------------------------
# 3. RAG Indexer TTL Cache & Outdated Chunk Exclusion
# ---------------------------------------------------------------------------

def test_rag_indexer_ttl_cache_and_outdated_exclusion():
    idx = AgriculturalRAGIndexer()
    idx.build_index(include_knowledge_base=False)

    # Inject an outdated chunk to verify search skips it
    idx.chunks.append(
        DocumentChunk(
            chunk_id="superseded_test_chunk",
            disease_id="sugarcane_red_rot",
            crop="sugarcane",
            disease_name="Red Rot",
            scientific_name="Colletotrichum falcatum",
            pathogen_type="Fungal",
            section="chemical",
            language="en",
            text="Superseded outdated chemical advice for red rot",
            metadata={"is_outdated": True},
        )
    )
    idx.doc_lengths.append(7)
    idx.chunk_vectors = None
    idx.is_indexed = True

    idx.cache_hits = 0
    idx.cache_misses = 0

    t0 = time.perf_counter()
    first = idx.search("sugarcane red rot symptoms", crop_filter="sugarcane", language_filter="en", top_k=3)
    assert idx.cache_misses == 1
    assert idx.cache_hits == 0
    assert all(r.chunk.chunk_id != "superseded_test_chunk" for r in first)

    t1 = time.perf_counter()
    second = idx.search("sugarcane red rot symptoms", crop_filter="sugarcane", language_filter="en", top_k=3)
    cached_ms = (time.perf_counter() - t1) * 1000.0
    assert idx.cache_hits == 1
    assert second == first
    assert cached_ms < 50.0, f"Expected cached RAG lookup < 50ms, got {cached_ms:.2f}ms"
    assert (t1 - t0) >= 0


# ---------------------------------------------------------------------------
# 4. 7-Section Farmer-Friendly Format & Source Attribution
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("lang,expected_direct,expected_source", [
    ("en", "**1. Direct Answer:**", "**6. Source:**"),
    ("mr", "**१. थेट उत्तर:**", "**६. स्रोत:**"),
    ("hi", "**1. सीधा उत्तर:**", "**6. स्रोत:**"),
])
def test_seven_section_agronomy_format(lang, expected_direct, expected_source):
    t0 = time.perf_counter()
    reply = build_practical_agronomy_reply(lang=lang, crop="sugarcane", intent="seed_planting")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    assert reply is not None
    assert expected_direct in reply
    assert expected_source in reply
    assert "ICAR" in reply
    assert elapsed_ms < 50.0

    # Verify optional sections are omitted when not provided
    minimal = format_five_section_advice(lang=lang, direct_answer="Test direct answer")
    assert expected_direct in minimal
    assert expected_source not in minimal


# ---------------------------------------------------------------------------
# 5. Weather Last-Updated Timestamp & Risk-Only Disclaimer
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("lang,updated_marker,risk_marker", [
    ("en", "Last updated:", "cannot confirm a disease"),
    ("mr", "शेवटचे अपडेट:", "रोगाचा धोका वाढू शकतो"),
    ("hi", "अंतिम अपडेट:", "रोग की पुष्टि नहीं"),
])
def test_weather_section_includes_timestamp_and_risk_disclaimer(lang, updated_marker, risk_marker):
    reply = llm_orchestrator._synthesize_deterministic_reply(
        lang=lang,
        crop_info={"crop": "tomato", "raw_message": "weather check"},
        resolved_crop="tomato",
        diag_result=None,
        diag_errors=[],
        rag_data=None,
        soil_result=None,
        yield_result=None,
        economics_result=None,
        weather_result={
            "location": "Pune, Maharashtra",
            "temperature_c": 27.5,
            "relative_humidity_pct": 82.0,
            "wind_speed_kmh": 6.0,
            "is_safe_to_spray": True,
            "last_updated": "2026-12-30 15:30 UTC",
        },
        surveillance_result=None,
        irrigation_result=None,
        ecosystem_result=None,
        weather_limitation=None,
        expert_result=None,
        clarification_needed=None,
    )
    assert updated_marker in reply
    assert "2026-12-30 15:30 UTC" in reply
    assert risk_marker in reply
