import uuid

import pytest
from pydantic import ValidationError

from doceval.db import session_scope
from doceval.retrieval.service import IndexMissing, RetrievalConfig, fuse, retrieve

PAGES = [
    "Photosynthesis converts sunlight into chemical energy inside chloroplasts.",
    "The central bank raised interest rates to slow inflation in 2023.",
    "Volcanoes erupt when magma rises through cracks in the crust.",
]


def search(question, config, documents=None, **kwargs):
    with session_scope() as session:
        return retrieve(session, question, config, documents, **kwargs)


@pytest.mark.parametrize("strategy", ["keyword", "semantic", "hybrid", "hybrid_rerank"])
def test_every_strategy_ranks_the_right_page_first(add_document, config, strategy):
    document_id = add_document(PAGES)
    result = search("Why did the bank raise interest rates?", config(strategy))
    top = result.hits[0]
    assert (top.page_number, top.document_id, top.rank) == (2, str(document_id), 1)
    assert PAGES[1][top.char_start : top.char_end].split()[:3] == top.text.split()[:3]
    scores = [h.score for h in result.hits]
    assert scores == sorted(scores, reverse=True)
    assert result.timings_ms["total"] > 0


def test_top_k_and_min_score_limit_results(add_document, config):
    add_document(PAGES)
    assert len(search("magma sunlight rates", config("semantic", top_k=2)).hits) == 2
    assert search("magma", config("hybrid_rerank", min_score=1.0)).hits[0].page_number == 3
    assert search("magma unicorn", config("hybrid_rerank", min_score=1.0)).hits == []


def test_document_filter(add_document, config):
    add_document(PAGES, "a.pdf")
    other = add_document(["Interest rates and gardening tips."], "b.pdf")
    hits = search("interest rates", config("hybrid"), [other]).hits
    assert {h.document for h in hits} == {"b.pdf"}
    assert search("interest rates", config("hybrid"), [uuid.uuid4()]).hits == []


def test_keyword_search_treats_query_syntax_as_text(add_document, config):
    add_document(PAGES)
    for question in ["magma' | !crust & (", "'; DROP TABLE documents; --", "??? !!!", "the of and"]:
        search(question, config("keyword"))
    assert search("magma' | !crust", config("keyword")).hits[0].page_number == 3


def test_missing_index_is_not_built_unless_allowed(add_document, config):
    add_document(PAGES)
    with pytest.raises(IndexMissing):
        search("magma", config("semantic", chunk_size=400))
    assert search("magma", config("semantic", chunk_size=400), allow_indexing=True).hits


def test_fusion_matches_hand_calculation():
    a, b, c = (uuid.UUID(int=i) for i in range(3))
    fused = dict(fuse([a, b], [b, c], 1, 1))
    best = 2 / 61
    assert fused[b] == pytest.approx((1 / 62 + 1 / 61) / best)
    assert fused[a] == pytest.approx((1 / 61) / best)
    assert next(iter(fused)) == b
    assert [i for i, _ in fuse([a, b], [b, c], 0, 1)] == [b, c]


def test_invalid_configurations_are_rejected():
    for bad in (
        {"top_k": 0},
        {"chunk_size": 300, "chunk_overlap": 300},
        {"strategy": "hybrid", "keyword_weight": 0, "semantic_weight": 0},
        {"strategy": "magic"},
    ):
        with pytest.raises(ValidationError):
            RetrievalConfig(**bad)
