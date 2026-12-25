import math

import pytest

from doceval.evaluations.metrics import (
    Need,
    aggregate,
    answer_metrics,
    citation_metrics,
    classify_failure,
    contains_required,
    evidence_needs,
    numeric_correct,
    parse_numbers,
    percentile,
    retrieval_metrics,
    support_score,
    token_f1,
)

A1, A2, A3, B1 = ("a", 1), ("a", 2), ("a", 3), ("b", 1)


def needs(**grades):
    """needs(a1=1, a2=3): one need per page, with its grade."""
    return [Need(frozenset([(k[0], int(k[1]))]), g) for k, g in grades.items()]


def test_retrieval_metrics_match_hand_calculation():
    m = retrieval_metrics([A3, A1, A1, B1], needs(a1=1, a2=1), 4)
    assert m["recall_at_k"] == 0.5
    assert m["precision_at_k"] == 0.5
    assert m["mrr"] == 0.5
    # The repeated page counts once, at rank 2.
    assert m["ndcg_at_k"] == pytest.approx((1 / math.log2(3)) / (1 + 1 / math.log2(3)))


def test_ndcg_uses_graded_relevance():
    relevant = needs(a1=3, a2=1)
    good = retrieval_metrics([A1, A2], relevant, 2)["ndcg_at_k"]
    swapped = retrieval_metrics([A2, A1], relevant, 2)["ndcg_at_k"]
    assert good == pytest.approx(1.0) and swapped < 1


def test_retrieval_metrics_edges():
    assert retrieval_metrics([A1], [], 5)["recall_at_k"] is None
    empty = retrieval_metrics([], needs(a1=1), 5)
    assert (empty["recall_at_k"], empty["precision_at_k"], empty["mrr"]) == (0, 0, 0)
    assert retrieval_metrics([A3, A1], needs(a1=1), 1)["recall_at_k"] == 0


def test_alternative_pages_count_as_one_need():
    sources = [
        {"document": "a", "pages": [1, 2], "any_of": "fact"},
        {"document": "b", "pages": [1], "any_of": "fact"},
        {"document": "a", "pages": [3], "relevance": 2},
    ]
    found = evidence_needs(sources)
    assert found == [Need(frozenset([A3]), 2), Need(frozenset([A1, A2, B1]), 1)]
    assert retrieval_metrics([B1], found, 5)["recall_at_k"] == 0.5
    both = retrieval_metrics([A3, A1, A2], found, 5)
    assert (both["recall_at_k"], both["precision_at_k"], both["ndcg_at_k"]) == (1, 1, pytest.approx(1))
    assert citation_metrics([A2], 0, found, [True], "x", ["x"])["citation_recall"] == 0.5


def test_token_f1():
    assert token_f1("The cat sat", "cat sat") == 1.0
    assert token_f1("cat ran", "cat sat") == 0.5
    assert token_f1("", "cat") == 0.0


@pytest.mark.parametrize(
    ("text", "numbers"),
    [
        ("$1,234.50 and 7%", [1234.5, 7]),
        ("3.2 million people", [3_200_000]),
        ("-4 degrees", [-4]),
        ("COVID19 v2", []),
        ("Between 1990 and 2000.", [1990, 2000]),
    ],
)
def test_parse_numbers(text, numbers):
    assert parse_numbers(text) == numbers


def test_numeric_correct():
    assert numeric_correct("It was 1,200 units.", "1200") == 1
    assert numeric_correct("It was 1.2 thousand", "1200") == 1
    assert numeric_correct("It was 1,300 units.", "1200") == 0
    assert numeric_correct("anything", "no digits") is None


def case(**kwargs):
    base = {"answerable": True, "expected_answer": "Paris", "answer_type": "text", "must_include": []}
    return base | kwargs


def test_answer_correct_rules():
    assert answer_metrics(case(), "paris.", False)["answer_correct"] == 1
    assert answer_metrics(case(), "London", False)["answer_correct"] == 0
    required = case(must_include=["Paris|City of Light", "France"])
    assert answer_metrics(required, "The City of Light, in France", False)["answer_correct"] == 1
    assert answer_metrics(required, "Paris", False)["answer_correct"] == 0
    # A required phrase must match whole words.
    assert answer_metrics(case(must_include=["art"]), "A party", False)["answer_correct"] == 0


def test_percent_sign_and_word_are_equal():
    assert answer_metrics(case(expected_answer="31 percent"), "31%", False)["exact_match"] == 1
    assert answer_metrics(case(must_include=["31"]), "It was 31%.", False)["answer_correct"] == 1


def test_abstention_scoring():
    unanswerable = case(answerable=False, expected_answer="")
    assert answer_metrics(unanswerable, "", True)["answer_correct"] == 1
    assert answer_metrics(unanswerable, "Paris", False)["abstention_correct"] == 0
    abstained = answer_metrics(case(), "I cannot answer about Paris", True)
    assert (abstained["answer_correct"], abstained["abstention_correct"]) == (0, 0)


def test_a_valid_citation_is_not_automatically_a_correct_one():
    m = citation_metrics([A1, B1], 1, needs(a1=1, a2=1), [True, False], "cats", ["cats", "dogs"])
    assert m["citation_validity"] == pytest.approx(2 / 3)
    assert m["citation_precision"] == 0.5
    assert m["citation_recall"] == 0.5
    assert m["page_accuracy"] == 1.0  # B1 is another document, so only A1 counts here.
    assert m["quote_verified"] == 0.5
    wrong_page = citation_metrics([A3], 0, needs(a1=1), [True], "cats", ["dogs"])
    assert (wrong_page["citation_validity"], wrong_page["citation_precision"]) == (1, 0)
    assert wrong_page["page_accuracy"] == 0


def test_support_heuristic():
    assert support_score("Sales rose 5 percent", ["Sales rose by 5 percent in May"]) == 1
    assert support_score("Sales rose 6 percent", ["Sales rose by 5 percent in May"]) == 0
    assert support_score("Purple elephants dance", ["Sales rose"]) == 0
    assert support_score("anything", []) is None


def test_a_number_repeated_from_the_question_is_not_an_unsupported_claim():
    evidence = ["Thirty-one percent of adults said they were worse off"]
    answer = "31 percent of adults said they were worse off in 2023"
    assert support_score(answer, evidence) == 0
    assert support_score(answer, evidence, "How many adults were worse off in 2023?") > 0.7
    assert support_score("32 percent were worse off in 2023", evidence, "Worse off in 2023?") == 0


def test_numbers_written_as_words_match_digits():
    assert contains_required("Sixty-three percent of adults", ["63"]) == 1
    assert contains_required("63 percent of adults", ["sixty-three"]) == 1
    assert contains_required("Sixty percent of adults", ["63"]) == 0
    assert numeric_correct("There are twelve risks", "12") == 1


ANSWER = {"abstention_reason": None, "invalid_citations": []}


@pytest.mark.parametrize(
    ("answerable", "scores", "answer", "error", "expected"),
    [
        (True, {}, ANSWER, "timeout", "provider_error"),
        (True, {"answer_correct": 0, "recall_at_k": 0}, ANSWER, None, "retrieval_miss"),
        (True, {"answer_correct": 0, "recall_at_k": 0.5}, ANSWER, None, "insufficient_context"),
        (
            True,
            {"answer_correct": 0, "recall_at_k": 1, "first_relevant_rank": 5},
            ANSWER,
            None,
            "incorrect_ranking",
        ),
        (
            True,
            {"answer_correct": 0, "recall_at_k": 1, "first_relevant_rank": 1},
            ANSWER,
            None,
            "incorrect_answer",
        ),
        (
            True,
            {"answer_correct": 0, "recall_at_k": 1, "first_relevant_rank": 1},
            ANSWER | {"abstention_reason": "model_abstained"},
            None,
            "incorrect_abstention",
        ),
        (True, {}, ANSWER | {"abstention_reason": "no_valid_citation"}, None, "invalid_citation"),
        (True, {"answer_correct": 1, "citation_precision": 0}, ANSWER, None, "invalid_citation"),
        (True, {"answer_correct": 1, "support_heuristic": 0.1}, ANSWER, None, "unsupported_claim"),
        (True, {"answer_correct": 1, "support_heuristic": 0.9}, ANSWER, None, None),
        (False, {"answer_correct": 0}, ANSWER, None, "incorrect_abstention"),
        (False, {"answer_correct": 1}, ANSWER | {"abstention_reason": "model_abstained"}, None, None),
        (True, {"recall_at_k": 1, "first_relevant_rank": 1}, None, None, None),
        (True, {"recall_at_k": 0}, None, None, "retrieval_miss"),
    ],
)
def test_failure_classification(answerable, scores, answer, error, expected):
    assert classify_failure({"answerable": answerable}, scores, answer, error) == expected


def test_percentile():
    assert percentile([], 0.5) is None
    assert percentile([4, 1, 3, 2], 0.5) == 2.5
    assert percentile([1, 2, 3, 4, 5], 0.95) == pytest.approx(4.8)


def row(correct, *, cached=False, error=None, ms=100.0, failure=None):
    answer = {"cached": cached, "generation_ms": ms, "input_tokens": 10, "output_tokens": 5, "cost_usd": 0.01}
    return {
        "error": error,
        "scores": {} if error else {"answer_correct": correct},
        "answer": {} if error else answer,
        "retrieval": {} if error else {"timings_ms": {"total": 10.0}},
        "failure": failure,
        "failure_override": None,
        "category": "factual",
    }


def test_aggregate_separates_cached_latency_and_counts_errors_as_wrong():
    rows = [row(1), row(0, failure="incorrect_answer"), row(1, cached=True, ms=9999)]
    rows.append(row(None, error="HTTP 500", failure="provider_error"))
    m = aggregate(rows)
    assert m["deterministic"]["answer_correct"] == {"mean": 0.5, "n": 4}
    assert m["deterministic"]["recall_at_k"] == {"mean": None, "n": 0}
    assert m["error_rate"] == 0.25
    assert m["latency_ms"]["generation"] == {"n": 2, "mean": 100, "p50": 100, "p95": 100}
    assert m["latency_ms"]["cached_generations"] == 1
    assert (m["input_tokens"], m["output_tokens"]) == (30, 15)
    assert m["estimated_cost_usd"] == pytest.approx(0.03) and m["spent_usd"] == pytest.approx(0.02)
    assert m["failures"] == {"incorrect_answer": 1, "provider_error": 1}


def test_human_override_replaces_the_automatic_failure():
    fixed = row(0, failure="incorrect_answer") | {"failure_override": "none"}
    assert aggregate([fixed])["failures"] == {}
