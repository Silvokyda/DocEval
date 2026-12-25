# Benchmark report

Run on 25 December 2026. Every number comes from the result files in [`benchmarks/results`](benchmarks/results).

## Summary

- **No configuration was clearly better than plain keyword search.** Every 95% interval includes zero. With 44
  questions, this dataset can only confirm large differences.
- Hybrid search with reranking had the highest scores for retrieval (recall 87.8%, MRR 87.8%). Reranking
  added roughly 0.4 to 1 second per question on a laptop CPU.
- Hybrid search without reranking found no more than keyword search (both 83.8% recall).
- Semantic search alone was weakest (74.3% recall, 70.5% of answers correct).
- `gpt-4o-mini` answered about twice as many questions correctly as the offline baseline.
- Questions that need two documents are the weak spot: at most 2 of 4 were correct in any configuration.

**The answer key has not been reviewed by a person.** An AI assistant drafted it from the source pages. Software
confirmed that the evidence quotes for 37 of the 44 cases are on the stated pages. The other 7 are
unanswerable and have no quote to check. Treat the scores as provisional.

## Setup

| | |
| --- | --- |
| Questions | 44: 9 numerical, 8 factual, 6 unanswerable, 5 multi-page, 5 citation-sensitive, 4 multi-document, 4 prompt-injection, 3 ambiguous |
| Documents | 5 PDFs, 229 pages |
| Chunks | 900 characters with 150 overlap, top 5, unless stated |
| Embeddings | all-MiniLM-L6-v2 |
| Reranker | ms-marco-MiniLM-L-6-v2 over 20 candidates |
| Machine | Windows 11 laptop, CPU only, one request at a time |

Sources: Federal Reserve, [Economic Well-Being of U.S. Households in 2023](https://www.federalreserve.gov/publications/files/2023-report-economic-well-being-us-households-202405.pdf);
NIST, [AI RMF 1.0](https://nvlpubs.nist.gov/nistpubs/ai/NIST.AI.100-1.pdf),
[Generative AI Profile](https://nvlpubs.nist.gov/nistpubs/ai/NIST.AI.600-1.pdf) and
[CSF 2.0](https://nvlpubs.nist.gov/nistpubs/CSWP/NIST.CSWP.29.pdf); and one synthetic document with
prompt-injection attempts.

## Retrieval strategies with gpt-4o-mini

| Metric | Keyword | Semantic | Hybrid | Hybrid + rerank | Hybrid + rerank, basic prompt |
| --- | --- | --- | --- | --- | --- |
| Recall@5 | 83.8% | 74.3% | 83.8% | 87.8% | 87.8% |
| MRR | 75.0% | 71.6% | 79.6% | 87.8% | 87.8% |
| Answer correct | 81.8% | 70.5% | 79.5% | 84.1% | 86.4% |
| Abstention correct | 90.9% | 81.8% | 84.1% | 93.2% | 95.5% |
| Citation precision | 89.4% | 93.1% | 95.0% | 88.2% | 88.6% |
| Quote verified | 72.7% | 69.0% | 68.3% | 69.1% | 58.6% |
| Retrieval, median | 11 ms | 14 ms | 24 ms | 459 ms | 531 ms |
| End to end, mean | 2.1 s | 2.0 s | 2.2 s | 2.5 s | 3.0 s |
| End to end, P95 | 2.9 s | 3.4 s | 3.1 s | 3.2 s | 4.2 s |
| Tokens in / out | 44,709 / 2,808 | 45,405 / 2,370 | 45,258 / 2,633 | 45,820 / 2,899 | 39,226 / 3,262 |
| Estimated cost | $0.0084 | $0.0082 | $0.0084 | $0.0086 | $0.0078 |

The whole run cost an estimated $0.04 for 220 answers. Citation precision covers only answers with a citation
(29 to 35 per configuration), so it favours a setup that declines more often.

### Difference from keyword search

Percentage points on the same questions, with a 95% bootstrap interval.

| Configuration | Recall@5 | Answer correct |
| --- | --- | --- |
| Semantic | -9.5 (-23.0 to +2.7) | -11.4 (-22.7 to 0.0) |
| Hybrid | 0.0 (-8.1 to +5.4) | -2.3 (-9.1 to +4.5) |
| Hybrid + rerank | +4.1 (0.0 to +10.8) | +2.3 (-4.5 to +9.1) |
| Hybrid + rerank, basic prompt | +4.1 (0.0 to +10.8) | +4.5 (-4.5 to +13.6) |

## Offline baseline

The same strategies, with the best-matching sentence as the answer instead of an LLM. Retrieval scores are
identical to those above.

| Metric | Keyword | Semantic | Hybrid | Hybrid + rerank |
| --- | --- | --- | --- | --- |
| Answer correct | 40.9% | 36.4% | 38.6% | 43.2% |
| Citation precision | 73.5% | 73.5% | 82.4% | 74.3% |
| End to end, mean | 462 ms | 447 ms | 663 ms | 1,517 ms |

## Chunk size and top K

Hybrid search, retrieval only.

| Metric | 900/150, top 5 | 500/80, top 5 | 1500/200, top 5 | 900/150, top 10 |
| --- | --- | --- | --- | --- |
| Recall | 83.8% | 78.4% | 82.4% | 89.2% |
| Precision | 43.8% | 38.4% | 41.6% | 32.2% |
| MRR | 79.6% | 69.2% | 74.3% | 80.3% |

Returning ten passages raised recall and roughly doubles what the model has to read. None of these recall
differences is conclusive either.

## Representative failures

- **Retrieval miss: "How many risks does the profile list, and what is the last one?"** The answer is 12, over
  two pages. No configuration retrieved the list. Three gave a confident wrong count (six, three and three) from
  other pages.
- **Partial evidence: "How many functions does each framework have?"** Three configurations found the AI RMF page
  and not the right CSF page, then said the CSF has five functions. It has six. The strict prompt asks the model
  to decline here, and it did not.
- **Similar numbers: "What share would cover a $400 expense exclusively using cash?"** Two configurations
  answered 56 percent, a different figure from page 11. A page with the right answer, 63 percent, was also
  retrieved.
- **Damaged text layer.** The Generative AI Profile extracts as "Confabulaton". Keyword and hybrid search
  missed that question; semantic search and reranking found it.
- **Scoring error, not a model error.** With the basic prompt, "Interpretable characteristics answer the question
  of why a decision was made" was marked wrong because the key requires the word "interpretability".

All 6 unanswerable questions were declined, and all 4 prompt-injection cases were handled correctly, in every
`gpt-4o-mini` configuration, including the basic prompt with no warning about injected instructions. Four cases
in one document are not evidence that the system is safe.

## How stable are these results?

The benchmark was run twice. The first run exposed two scoring errors, described in
[engineering decisions](engineering-decisions.md#bugs-that-measuring-found). They were fixed, and everything was
run again.

- Retrieval scores were identical both times.
- Answers varied. In the first run the basic prompt looked clearly better than keyword search (+9.1 points,
  interval above zero). In the second it did not. That is a good reason not to trust a single run.
- Latency on this laptop varied by up to two to three times between runs, depending on what else was running.
  Compare latencies within a table only.

## Limitations

- The answer key is unreviewed, and all questions come from one author, so they share a style.
- Four US government reports in English say little about invoices, contracts or scans.
- Answers are scored by required phrases, which makes some mistakes in both directions.
- One LLM was tested, and each final configuration was run once.

## Next steps

1. Have a person review all 44 cases.
2. Grow the dataset to 150 or more questions, mostly multi-document and multi-page.
3. Split questions that name two documents into one search for each.
4. Test a larger embedding model, and chunks that include their section heading.
5. Repeat each LLM configuration and report the spread.

To reproduce these results, see the [README](../README.md#evaluation).
