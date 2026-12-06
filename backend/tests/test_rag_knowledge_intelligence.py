"""
PikVaidya AI — Automated Tests: Intelligent Knowledge Base & Hybrid RAG
=======================================================================
Covers 4-crop knowledge indexing (sugarcane, tomato, onion, soybean),
Marathi/Hindi/English retrieval, content deduplication, outdated-chunk
exclusion, conflicting-advice warning, insufficient-evidence KVK fallback,
and absence of zero-hallucination claims.
"""

from app.services.rag.grounding import AgriculturalGroundingEngine
from app.services.rag.indexer import AgriculturalRAGIndexer, DocumentChunk, RetrievalResult, rag_indexer


def test_rag_indexes_all_four_crops_including_soybean():
    crops_indexed = {c.crop.lower() for c in rag_indexer.chunks}
    for crop in ("sugarcane", "tomato", "onion", "soybean"):
        assert crop in crops_indexed

    soy_res = rag_indexer.search("soybean caterpillar control", top_k=3, crop_filter="soybean")
    assert len(soy_res) >= 1
    assert any(r.chunk.crop == "soybean" for r in soy_res)


def test_rag_multilingual_marathi_hindi_english_retrieval():
    mr_res = rag_indexer.search("उसावरील तांबेरा उपाय", top_k=3, language_filter="mr")
    hi_res = rag_indexer.search("टमाटर झुलसा रोकथाम", top_k=3, language_filter="hi")
    en_res = rag_indexer.search("onion purple blotch spray", top_k=3, language_filter="en")
    assert mr_res and mr_res[0].chunk.language == "mr"
    assert hi_res and hi_res[0].chunk.language == "hi"
    assert en_res and en_res[0].chunk.language == "en"


def test_rag_deduplication_and_outdated_exclusion():
    idx = AgriculturalRAGIndexer()
    c1 = DocumentChunk(
        chunk_id="c1",
        disease_id="soybean_caterpillar",
        crop="soybean",
        disease_name="Soybean Caterpillar",
        scientific_name="",
        pathogen_type="Insect",
        section="cultural",
        language="en",
        text="Install 5 pheromone traps per acre for soybean caterpillar monitoring.",
        metadata={"publication_year": 2024},
    )
    c_dup = DocumentChunk(
        chunk_id="c_dup",
        disease_id="soybean_caterpillar",
        crop="soybean",
        disease_name="Soybean Caterpillar",
        scientific_name="",
        pathogen_type="Insect",
        section="cultural",
        language="en",
        text="Install 5 pheromone traps per acre for soybean caterpillar monitoring.",
        metadata={"publication_year": 2024},
    )
    c_old = DocumentChunk(
        chunk_id="c_old",
        disease_id="soybean_caterpillar",
        crop="soybean",
        disease_name="Soybean Caterpillar",
        scientific_name="",
        pathogen_type="Insect",
        section="chemical",
        language="en",
        text="Outdated banned spray recommendation for soybean caterpillar.",
        metadata={"publication_year": 2012, "is_outdated": True},
    )
    idx.index_chunks([c1, c_dup, c_old])
    assert len(idx.chunks) == 2

    results = idx.search("soybean caterpillar", top_k=5)
    returned_ids = {r.chunk.chunk_id for r in results}
    assert "c1" in returned_ids
    assert "c_old" not in returned_ids


def test_grounding_conflict_warning_and_insufficient_evidence_kvk_fallback():
    # Insufficient / out-of-domain query falls back safely to KVK boundary notice
    empty_resp = AgriculturalGroundingEngine.synthesize_response(
        query="stock market advice",
        retrieval_results=[],
        language="en",
    )
    assert empty_resp.is_grounded is False
    assert "KVK" in empty_resp.answer or "Sugarcane" in empty_resp.answer

    # Conflicting viral vs chemical chunk surfaces a confirmation warning
    viral_chunk = DocumentChunk(
        chunk_id="v1",
        disease_id="onion_iyv",
        crop="onion",
        disease_name="Iris Yellow Virus",
        scientific_name="",
        pathogen_type="Viral",
        section="cultural",
        language="en",
        text="Use blue sticky traps and rogue infected plants.",
        metadata={"references": ["ICAR-DOGR"]},
    )
    chem_chunk = DocumentChunk(
        chunk_id="ch1",
        disease_id="onion_iyv",
        crop="onion",
        disease_name="Iris Yellow Virus",
        scientific_name="",
        pathogen_type="Fungal",
        section="chemical",
        language="en",
        text="Older fungicide note.",
        metadata={"references": ["Legacy Bulletin"], "is_outdated": True},
    )
    res = AgriculturalGroundingEngine.synthesize_response(
        query="onion virus spray",
        retrieval_results=[
            RetrievalResult(chunk=viral_chunk, score=0.9, lexical_score=5.0, dense_score=0.7, rank=1),
            RetrievalResult(chunk=chem_chunk, score=0.5, lexical_score=2.0, dense_score=0.4, rank=2),
        ],
        language="en",
    )
    assert "nearest KVK" in res.answer
    assert "zero hallucination" not in res.answer.lower()
    assert "hallucination-free" not in res.answer.lower()
