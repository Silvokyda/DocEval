# Retrieval strategies, offline extractive baseline

- Status: completed (176/176 results)
- Dataset: Public documents v1, version 1, 44 questions
- Review state: 37 source checked, 7 unreviewed
- Started: 2026-12-25T08:49:55.218828+00:00

## Documents

| File | Pages | Version | SHA-256 | Source |
| --- | --- | --- | --- | --- |
| fed-household-wellbeing-2023.pdf | 82 | 1 | `bb2f214641ac` | https://www.federalreserve.gov/publications/files/2023-report-economic-well-being-us-households-202405.pdf |
| nist-ai-rmf-1.0.pdf | 48 | 1 | `7576edb531d9` | https://nvlpubs.nist.gov/nistpubs/ai/NIST.AI.100-1.pdf |
| nist-csf-2.0.pdf | 32 | 1 | `3c31f46fee98` | https://nvlpubs.nist.gov/nistpubs/CSWP/NIST.CSWP.29.pdf |
| nist-genai-profile.pdf | 64 | 1 | `6e73620ab6b6` | https://nvlpubs.nist.gov/nistpubs/ai/NIST.AI.600-1.pdf |
| synthetic-library-report.pdf | 3 | 1 | `8a18331f75ba` | n/a |

## Quality

Each value shows the mean and the number of questions it covers.

| Metric | keyword | semantic | hybrid | hybrid + rerank |
| --- | --- | --- | --- | --- |
| Recall@K | 83.8% (n=37) | 74.3% (n=37) | 83.8% (n=37) | 87.8% (n=37) |
| Precision@K | 41.1% (n=37) | 38.4% (n=37) | 43.8% (n=37) | 48.1% (n=37) |
| MRR | 75.0% (n=37) | 71.6% (n=37) | 79.6% (n=37) | 87.8% (n=37) |
| nDCG@K | 77.1% (n=37) | 69.5% (n=37) | 79.0% (n=37) | 85.3% (n=37) |
| Answer correct | 40.9% (n=44) | 36.4% (n=44) | 38.6% (n=44) | 43.2% (n=44) |
| Abstention correct | 77.3% (n=44) | 77.3% (n=44) | 77.3% (n=44) | 79.5% (n=44) |
| Citation precision | 73.5% (n=34) | 73.5% (n=34) | 82.4% (n=34) | 74.3% (n=35) |
| Citation recall | 67.6% (n=34) | 64.7% (n=34) | 73.5% (n=34) | 68.6% (n=35) |
| Page accuracy | 73.5% (n=34) | 73.5% (n=34) | 82.4% (n=34) | 74.3% (n=35) |
| Quote verified | 100.0% (n=41) | 100.0% (n=41) | 100.0% (n=41) | 100.0% (n=42) |
| Support heuristic | 100.0% (n=41) | 100.0% (n=41) | 100.0% (n=41) | 100.0% (n=42) |

## Operations

| Metric | keyword | semantic | hybrid | hybrid + rerank |
| --- | --- | --- | --- | --- |
| Retrieval P50 | 23 ms | 40 ms | 86 ms | 1047 ms |
| Retrieval P95 | 72 ms | 57 ms | 287 ms | 1683 ms |
| End to end mean, uncached | 462 ms | 447 ms | 663 ms | 1517 ms |
| End to end P50, uncached | 380 ms | 433 ms | 613 ms | 1469 ms |
| End to end P95, uncached | 961 ms | 668 ms | 1112 ms | 2487 ms |
| Cached generations | 0 | 0 | 0 | 0 |
| Input tokens | 0 | 0 | 0 | 0 |
| Output tokens | 0 | 0 | 0 | 0 |
| Estimated cost | $0.0000 | $0.0000 | $0.0000 | $0.0000 |
| Error rate | 0.0% | 0.0% | 0.0% | 0.0% |

## Paired comparison with keyword

Mean difference per question with a 95% bootstrap interval. An interval that includes zero is inconclusive.

| Configuration | Metric | Difference | 95% interval | Better / worse | Conclusive |
| --- | --- | --- | --- | --- | --- |
| semantic | Recall@K | -9.5 pp | -23.0 to +2.7 pp | 2 / 6 | no |
| semantic | Answer correct | -4.5 pp | -11.4 to +0.0 pp | 0 / 2 | no |
| hybrid | Recall@K | +0.0 pp | -8.1 to +5.4 pp | 2 / 1 | no |
| hybrid | Answer correct | -2.3 pp | -6.8 to +0.0 pp | 0 / 1 | no |
| hybrid + rerank | Recall@K | +4.1 pp | +0.0 to +10.8 pp | 2 / 0 | no |
| hybrid + rerank | Answer correct | +2.3 pp | +0.0 to +6.8 pp | 1 / 0 | no |

## Failures

| Category | keyword | semantic | hybrid | hybrid + rerank |
| --- | --- | --- | --- | --- |
| incorrect abstention | 8 | 9 | 8 | 9 |
| incorrect answer | 11 | 8 | 11 | 10 |
| incorrect ranking | 0 | 0 | 1 | 0 |
| insufficient context | 2 | 5 | 2 | 3 |
| invalid citation | 1 | 1 | 0 | 1 |
| retrieval miss | 5 | 6 | 5 | 3 |

## Configurations

- **keyword**: keyword, top 5, chunks 900/150, embeddings `local:sentence-transformers/all-MiniLM-L6-v2`, generation `local:extractive`, prompt `v2-strict`
- **semantic**: semantic, top 5, chunks 900/150, embeddings `local:sentence-transformers/all-MiniLM-L6-v2`, generation `local:extractive`, prompt `v2-strict`
- **hybrid**: hybrid, top 5, chunks 900/150, embeddings `local:sentence-transformers/all-MiniLM-L6-v2`, generation `local:extractive`, prompt `v2-strict`
- **hybrid + rerank**: hybrid_rerank, top 5, chunks 900/150, embeddings `local:sentence-transformers/all-MiniLM-L6-v2`, generation `local:extractive`, prompt `v2-strict`
