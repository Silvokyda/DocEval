# Evaluation methodology

How DocEval turns a run into numbers, and what those numbers can and cannot tell you. The code is in
[`metrics.py`](../apps/api/doceval/evaluations/metrics.py), tested against hand-computed results in
[`test_metrics.py`](../tests/api/test_metrics.py).

## Test cases

Each case has a question, an expected answer, a category, a difficulty and one or more expected sources.
A source names a document, physical PDF pages and a quote from those pages.

- **Relevance is judged per page.** A page is what a reader can check, and it does not change when chunk
  size changes, so configurations with different chunking stay comparable.
- **Alternative pages.** Reports repeat facts. Sources that share an `any_of` group are alternatives, and
  finding any one of them is enough.
- **Unanswerable cases** have no source. The right behaviour is to decline.

### Review states

| State | Meaning |
| --- | --- |
| `unreviewed` | Nobody has checked the case. |
| `source_checked` | Software confirmed that the quote is on the page. It does not show that the question or answer is right. |
| `human_reviewed` | A named person approved the case. Only a person can set this, and editing the case clears it. |

## Retrieval metrics

Computed over the top K results, judged by page. Unanswerable cases are left out.

| Metric | Definition |
| --- | --- |
| Recall@K | Share of the needed facts for which an accepted page was retrieved |
| Precision@K | Share of retrieved passages that come from a relevant page |
| MRR | 1 / rank of the first relevant page, or 0 |
| nDCG@K | Discounted gain by rank, divided by the best possible ordering |

Precision@K has a low ceiling here, because often only one or two pages in the corpus hold the answer.

## Answer metrics

`Answer correct` is the headline and is decided by the first rule that applies:

1. Unanswerable case: correct only if the system declined.
2. Required phrases: every phrase must appear in the answer. `a|b` accepts either.
3. Numeric answer: every expected number must appear.
4. Otherwise: exact match, or token F1 of at least 0.6.

Case, punctuation and articles are ignored, and "Sixty-three percent" equals "63%". Phrase rules are
transparent and repeatable, but they can be fooled: they do not notice a correct phrase inside a wrong
sentence. Read the failures, not only the average.

`Abstention correct` is the share of cases where the decision to answer or decline was right.

## Citation metrics

These are kept apart because they answer different questions.

| Metric | Question |
| --- | --- |
| Citation validity | Does the cited source exist among those supplied? |
| Citation precision | Are the cited pages the expected ones? |
| Citation recall | Do the citations cover every needed fact? |
| Page accuracy | When the right document was cited, was the page right? |
| Quote verified | Is the quoted text word for word in the cited passage? |
| Support heuristic | Do the answer's words and numbers appear in the cited passage? |

Citation precision and recall cover only answers that cite something, so a system that often declines is
measured on fewer cases. The count is always shown next to the score.

The support heuristic is lexical. It cannot detect negation, paraphrase or wrong attribution. An optional
judge model scores correctness and groundedness separately. Judge scores are labelled and never replace
the deterministic ones.

## Failure categories

The first matching rule wins, following the pipeline from retrieval to citation. A reviewer can override
the category and leave a note; the automatic value is kept.

| Category | Rule |
| --- | --- |
| Provider error | The model call failed |
| Retrieval miss | Wrong answer, and none of the evidence was retrieved |
| Insufficient context | Wrong answer, and only part of the evidence was retrieved |
| Incorrect ranking | Wrong answer, and the first relevant page ranked below the cutoff |
| Incorrect abstention | Declined with the evidence available, or answered an unanswerable question |
| Incorrect answer | Wrong answer with the evidence available |
| Invalid citation | Cited something that was not supplied, or only wrong pages |
| Unsupported claim | Right answer, but the support heuristic is low |

## Comparing configurations

All configurations in an experiment answer the same questions, so differences are paired by question. Each
gets a 95% bootstrap interval (2,000 resamples, fixed seed). If the interval includes zero, the dataset
cannot separate the two. With several comparisons in one run, expect an occasional "clear" difference by
chance.

## Latency and cost

- Retrieval latency covers the query embedding, search and reranking. Models are warmed up first.
- End-to-end latency is retrieval plus generation. Cached generations are left out and counted separately.
- Provider latency covers the successful attempt, not the backoff before a retry.
- Cost is tokens multiplied by the price table in `usage.py`. It is an estimate, not an invoice.

## Score scales

`min_score` applies to the final score of the chosen strategy, and the scales differ. A threshold that
works for one strategy means nothing for another.

| Strategy | Final score |
| --- | --- |
| Keyword | PostgreSQL text search rank; usually far below 1 |
| Semantic | Cosine similarity |
| Hybrid | Weighted reciprocal rank fusion (k = 60), scaled so that first place in both lists is 1 |
| Hybrid + rerank | Cross-encoder score mapped to 0 to 1 |
