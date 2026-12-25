"""Evaluation metrics and failure classification. Pure functions, no I/O.

Everything here is deterministic. Model-judged scores live in judge.py and are stored separately.
Relevance is judged per page, because pages stay comparable when chunk sizes change.
"""

import math
import re
import unicodedata
from collections import Counter
from collections.abc import Iterable
from typing import Any, NamedTuple

PageRef = tuple[str, int]  # (document filename, page number)

FAILURES = [
    "retrieval_miss",
    "incorrect_ranking",
    "insufficient_context",
    "incorrect_answer",
    "invalid_citation",
    "unsupported_claim",
    "incorrect_abstention",
    "provider_error",
]
RANKING_CUTOFF = 3  # First relevant chunk below this rank counts as a ranking problem.
SUPPORT_THRESHOLD = 0.6

_STOPWORDS = set(
    "a an the of in on at to for and or is are was were be been by with as from that this these those it its "
    "which who what when where how than then their there has have had not no do does did can may will".split()
)


class Need(NamedTuple):
    """One piece of evidence a question needs. Finding any one of its pages satisfies it."""

    pages: frozenset[PageRef]
    relevance: int = 1


def evidence_needs(sources: Iterable[dict[str, Any]]) -> list[Need]:
    """Every expected page is a separate need, unless sources share an `any_of` name: those pages all
    state the same fact, so one of them is enough."""
    needs: list[Need] = []
    groups: dict[str, tuple[set[PageRef], int]] = {}
    for source in sources:
        refs = {(source["document"], int(page)) for page in source.get("pages", [])}
        grade = int(source.get("relevance", 1))
        if name := source.get("any_of"):
            pages, best = groups.get(name, (set(), 0))
            groups[name] = (pages | refs, max(best, grade))
        else:
            needs.extend(Need(frozenset([ref]), grade) for ref in sorted(refs))
    return needs + [Need(frozenset(pages), grade) for pages, grade in groups.values()]


def _covered(needs: list[Need], pages: set[PageRef]) -> float:
    return sum(bool(n.pages & pages) for n in needs) / len(needs)


def retrieval_metrics(retrieved: list[PageRef], needs: list[Need], k: int) -> dict[str, float | None]:
    """`retrieved` holds one page per retrieved chunk, best first."""
    if not needs:
        names = ("recall_at_k", "precision_at_k", "mrr", "ndcg_at_k", "first_relevant_rank")
        return dict.fromkeys(names)
    relevant = frozenset().union(*(n.pages for n in needs))
    top = retrieved[:k]
    first = next((i for i, ref in enumerate(top, 1) if ref in relevant), None)
    # A need earns its gain once, at the best rank that satisfies it; repeats of a page are skipped.
    dcg, open_needs = 0.0, list(needs)
    for i, ref in enumerate(dict.fromkeys(top), 1):
        met = [n for n in open_needs if ref in n.pages]
        if met:
            dcg += (2 ** max(n.relevance for n in met) - 1) / math.log2(i + 1)
            open_needs = [n for n in open_needs if ref not in n.pages]
    ideal = sorted((n.relevance for n in needs), reverse=True)[:k]
    idcg = sum((2**g - 1) / math.log2(i + 1) for i, g in enumerate(ideal, 1))
    return {
        "recall_at_k": _covered(needs, set(top)),
        # Divided by what was returned, so a threshold that returns fewer chunks is not punished.
        "precision_at_k": sum(ref in relevant for ref in top) / len(top) if top else 0.0,
        "mrr": 1 / first if first else 0.0,
        "ndcg_at_k": dcg / idcg,
        "first_relevant_rank": float(first) if first else None,
    }


_SMALL = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
    "sixteen seventeen eighteen nineteen"
).split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
_NUMBER_WORDS = re.compile(
    rf"\b(?:({'|'.join(_TENS)})(?:[\s-]({'|'.join(_SMALL[1:10])}))?|({'|'.join(_SMALL)}))\b", re.IGNORECASE
)


def digits_for_words(text: str) -> str:
    """ "Sixty-three percent" -> "63 percent". Covers zero to ninety-nine."""

    def value(match: re.Match[str]) -> str:
        tens, unit, small = (g.lower() if g else None for g in match.groups())
        if small:
            return str(_SMALL.index(small))
        return str((_TENS.index(tens or "") + 2) * 10 + (_SMALL.index(unit) if unit else 0))

    return _NUMBER_WORDS.sub(value, text)


def normalize_answer(text: str) -> str:
    text = digits_for_words(unicodedata.normalize("NFKC", text).lower().replace("\u2019", "'"))
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text)
    text = re.sub(r"[^\w\s.-]", " ", text.replace("%", " percent"))
    text = re.sub(r"(?<!\d)\.|\.(?!\d)", " ", text)
    text = re.sub(r"-", " ", text)
    text = re.sub(r"\b(a|an|the)\b", " ", text)
    return " ".join(text.split())


def exact_match(answer: str, expected: str) -> float:
    return float(normalize_answer(answer) == normalize_answer(expected))


def token_f1(answer: str, expected: str) -> float:
    a, e = normalize_answer(answer).split(), normalize_answer(expected).split()
    if not a or not e:
        return float(a == e)
    overlap = sum((Counter(a) & Counter(e)).values())
    if not overlap:
        return 0.0
    precision, recall = overlap / len(a), overlap / len(e)
    return 2 * precision * recall / (precision + recall)


_SCALES = {"thousand": 1e3, "million": 1e6, "billion": 1e9, "trillion": 1e12}


def parse_numbers(text: str) -> list[float]:
    text = re.sub(r"(?<=\d),(?=\d{3})", "", unicodedata.normalize("NFKC", text).replace("\u2212", "-"))
    out = []
    pattern = r"(?<![\w.])(-?\d+(?:\.\d+)?)(?:\s*(thousand|million|billion|trillion))?"
    for number, scale in re.findall(pattern, text, re.IGNORECASE):
        out.append(float(number) * _SCALES.get(scale.lower(), 1))
    return out


def numeric_correct(answer: str, expected: str) -> float | None:
    """All numbers of the expected answer must appear in the answer. None when it contains no number."""
    wanted = parse_numbers(expected)
    if not wanted:
        return None
    found = parse_numbers(digits_for_words(answer))
    return float(all(any(math.isclose(w, f, rel_tol=1e-6, abs_tol=1e-9) for f in found) for w in wanted))


def contains_required(answer: str, must_include: list[str]) -> float | None:
    """Each entry must appear in the answer; "a|b" accepts either wording."""
    if not must_include:
        return None
    haystack = f" {normalize_answer(answer)} "
    return float(
        all(
            any(f" {normalize_answer(option)} " in haystack for option in entry.split("|"))
            for entry in must_include
        )
    )


def answer_metrics(case: dict[str, Any], answer: str, abstained: bool) -> dict[str, float | None]:
    """`answer_correct` is the headline number. In order of preference it is decided by: abstention for
    unanswerable cases, required phrases, numeric match, then exact match or token F1 >= 0.6."""
    scores: dict[str, float | None] = {
        "abstention_correct": float(abstained != case["answerable"]),
        "exact_match": None,
        "token_f1": None,
        "numeric_correct": None,
        "required_phrases": None,
    }
    if not case["answerable"]:
        scores["answer_correct"] = float(abstained)
        return scores
    text = "" if abstained else answer
    expected = case["expected_answer"]
    scores["exact_match"] = exact_match(text, expected)
    scores["token_f1"] = token_f1(text, expected)
    scores["required_phrases"] = contains_required(text, case.get("must_include") or [])
    if case.get("answer_type") == "numeric":
        scores["numeric_correct"] = numeric_correct(text, expected)
    if scores["required_phrases"] is not None:
        correct = scores["required_phrases"]
    elif scores["numeric_correct"] is not None:
        correct = scores["numeric_correct"]
    else:
        correct = float(bool(scores["exact_match"]) or (scores["token_f1"] or 0) >= 0.6)
    scores["answer_correct"] = correct
    return scores


def support_score(answer: str, evidence: list[str], question: str = "") -> float | None:
    """Lexical heuristic: share of the answer's content words found in the cited text, or 0 when any
    number in the answer is missing from it. Numbers repeated from the question, such as a year, are not
    claims. It cannot detect negation, paraphrase or wrong attribution."""
    words = [w for w in normalize_answer(answer).split() if w not in _STOPWORDS]
    if not words or not evidence:
        return None
    joined = " ".join(evidence)
    numbers = parse_numbers(digits_for_words(joined)) + parse_numbers(question)
    if any(all(not math.isclose(n, e, rel_tol=1e-6) for e in numbers) for n in parse_numbers(answer)):
        return 0.0
    # Compare by prefix so that simple inflections (report / reported) match.
    stems = {w[:6] for w in normalize_answer(joined).split()}
    return sum(w[:6] in stems for w in words) / len(words)


def citation_metrics(
    cited: list[PageRef],
    invalid_count: int,
    needs: list[Need],
    quotes_verified: list[bool],
    answer: str,
    evidence: list[str],
    question: str = "",
) -> dict[str, float | None]:
    emitted = len(cited) + invalid_count
    pages = set(cited)
    relevant = {ref for n in needs for ref in n.pages}
    expected_docs = {doc for doc, _ in relevant}
    in_expected_doc = [ref for ref in pages if ref[0] in expected_docs]
    scoreable = bool(relevant) and bool(cited)
    return {
        # Does the identifier exist? Says nothing about whether the source supports the answer.
        "citation_validity": len(cited) / emitted if emitted else None,
        "citation_precision": len(pages & relevant) / len(pages) if scoreable else None,
        "citation_recall": _covered(needs, pages) if scoreable else None,
        # Given the right document was cited, was it the right page?
        "page_accuracy": (
            sum(ref in relevant for ref in in_expected_doc) / len(in_expected_doc)
            if scoreable and in_expected_doc
            else None
        ),
        "quote_verified": sum(quotes_verified) / len(quotes_verified) if quotes_verified else None,
        "support_heuristic": support_score(answer, evidence, question) if cited else None,
    }


def classify_failure(
    case: dict[str, Any], scores: dict[str, float | None], answer: dict[str, Any] | None, error: str | None
) -> str | None:
    """First matching rule wins, following the pipeline from retrieval to citation."""
    if error:
        return "provider_error"
    recall = scores.get("recall_at_k")
    first = scores.get("first_relevant_rank")
    if answer is None:  # Retrieval-only run.
        if recall is None or (recall == 1 and first and first <= RANKING_CUTOFF):
            return None
        if recall == 0:
            return "retrieval_miss"
        return "insufficient_context" if recall < 1 else "incorrect_ranking"
    reason = answer["abstention_reason"]
    if reason == "no_valid_citation":
        return "invalid_citation"
    if not case["answerable"]:
        return None if reason else "incorrect_abstention"
    if not scores.get("answer_correct"):
        if recall == 0:
            return "retrieval_miss"
        if recall is not None and recall < 1:
            return "insufficient_context"
        if first and first > RANKING_CUTOFF:
            return "incorrect_ranking"
        return "incorrect_abstention" if reason else "incorrect_answer"
    if answer["invalid_citations"] or scores.get("citation_precision") == 0:
        return "invalid_citation"
    support = scores.get("support_heuristic")
    if support is not None and support < SUPPORT_THRESHOLD:
        return "unsupported_claim"
    return None


def percentile(values: list[float], q: float) -> float | None:
    """Linear interpolation between closest ranks (numpy's default)."""
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * q
    low = math.floor(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


SCORE_NAMES = [
    "recall_at_k",
    "precision_at_k",
    "mrr",
    "ndcg_at_k",
    "answer_correct",
    "exact_match",
    "token_f1",
    "numeric_correct",
    "abstention_correct",
    "citation_validity",
    "citation_precision",
    "citation_recall",
    "page_accuracy",
    "quote_verified",
    "support_heuristic",
]


def _latency(values: list[float]) -> dict[str, float | int | None]:
    return {
        "n": len(values),
        "mean": sum(values) / len(values) if values else None,
        "p50": percentile(values, 0.5),
        "p95": percentile(values, 0.95),
    }


def aggregate(results: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate per-question rows. Every mean carries the number of cases it covers, because many
    metrics do not apply to every case."""
    scores: dict[str, dict[str, float | int | None]] = {}
    ok = [r for r in results if not r["error"]]
    for name in SCORE_NAMES:
        values = [r["scores"][name] for r in ok if r["scores"].get(name) is not None]
        scores[name] = {"mean": sum(values) / len(values) if values else None, "n": len(values)}
    # A failed call is a wrong answer as far as users are concerned, so the headline includes errors.
    answered = [r for r in results if r["error"] or r["scores"].get("answer_correct") is not None]
    if any(not r["error"] for r in answered):
        total = sum(r["scores"].get("answer_correct") or 0 for r in answered)
        scores["answer_correct"] = {"mean": total / len(answered), "n": len(answered)}
    judged: dict[str, dict[str, float | int]] = {}
    for name in ("correctness", "groundedness"):
        values = [r["scores"]["judge"][name] for r in ok if r["scores"].get("judge")]
        if values:
            judged[name] = {"mean": sum(values) / len(values), "n": len(values)}
    answers = [r["answer"] for r in ok if r["answer"]]
    # Cached generations are left out of generation and end-to-end latency.
    live = [r for r in ok if r["answer"] and not r["answer"]["cached"]]
    failures = Counter(r["failure_override"] or r["failure"] for r in results)
    failures.pop(None, None)
    failures.pop("none", None)
    by_category: dict[str, list[float]] = {}
    for r in ok:
        value = r["scores"].get("answer_correct")
        if value is None:
            value = r["scores"].get("recall_at_k")
        if value is not None:
            by_category.setdefault(r["category"], []).append(value)
    return {
        "count": len(results),
        "error_count": len(results) - len(ok),
        "error_rate": (len(results) - len(ok)) / len(results) if results else None,
        "deterministic": scores,
        "judged": judged,
        "latency_ms": {
            "retrieval": _latency([r["retrieval"]["timings_ms"]["total"] for r in ok]),
            "generation": _latency([r["answer"]["generation_ms"] for r in live]),
            "end_to_end": _latency(
                [r["retrieval"]["timings_ms"]["total"] + r["answer"]["generation_ms"] for r in live]
            ),
            "cached_generations": sum(a["cached"] for a in answers),
        },
        "input_tokens": sum(a["input_tokens"] for a in answers),
        "output_tokens": sum(a["output_tokens"] for a in answers),
        # What the run would cost without a cache, and what was actually spent.
        "estimated_cost_usd": sum(a["cost_usd"] for a in answers),
        "spent_usd": sum(a["cost_usd"] for a in answers if not a["cached"]),
        "failures": dict(failures),
        "by_category": {k: {"mean": sum(v) / len(v), "n": len(v)} for k, v in sorted(by_category.items())},
    }
