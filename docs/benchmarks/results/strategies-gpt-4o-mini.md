# Retrieval strategies with gpt-4o-mini

- Status: completed (220/220 results)
- Dataset: Public documents v1, version 1, 44 questions
- Review state: 37 source checked, 7 unreviewed
- Started: 2026-12-25T08:52:28.717891+00:00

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

| Metric | keyword | semantic | hybrid | hybrid + rerank | hybrid + rerank, basic prompt |
| --- | --- | --- | --- | --- | --- |
| Recall@K | 83.8% (n=37) | 74.3% (n=37) | 83.8% (n=37) | 87.8% (n=37) | 87.8% (n=37) |
| Precision@K | 41.1% (n=37) | 38.4% (n=37) | 43.8% (n=37) | 48.1% (n=37) | 48.1% (n=37) |
| MRR | 75.0% (n=37) | 71.6% (n=37) | 79.6% (n=37) | 87.8% (n=37) | 87.8% (n=37) |
| nDCG@K | 77.1% (n=37) | 69.5% (n=37) | 79.0% (n=37) | 85.3% (n=37) | 85.3% (n=37) |
| Answer correct | 81.8% (n=44) | 70.5% (n=44) | 79.5% (n=44) | 84.1% (n=44) | 86.4% (n=44) |
| Abstention correct | 90.9% (n=44) | 81.8% (n=44) | 84.1% (n=44) | 93.2% (n=44) | 95.5% (n=44) |
| Citation precision | 89.4% (n=33) | 93.1% (n=29) | 95.0% (n=30) | 88.2% (n=34) | 88.6% (n=35) |
| Citation recall | 89.4% (n=33) | 87.9% (n=29) | 95.0% (n=30) | 88.2% (n=34) | 88.6% (n=35) |
| Page accuracy | 89.4% (n=33) | 93.1% (n=29) | 95.0% (n=30) | 88.2% (n=34) | 88.6% (n=35) |
| Quote verified | 72.7% (n=33) | 69.0% (n=29) | 68.3% (n=30) | 69.1% (n=34) | 58.6% (n=35) |
| Support heuristic | 91.0% (n=33) | 91.5% (n=29) | 95.6% (n=30) | 94.9% (n=34) | 91.1% (n=35) |

## Operations

| Metric | keyword | semantic | hybrid | hybrid + rerank | hybrid + rerank, basic prompt |
| --- | --- | --- | --- | --- | --- |
| Retrieval P50 | 11 ms | 14 ms | 24 ms | 459 ms | 531 ms |
| Retrieval P95 | 29 ms | 17 ms | 35 ms | 685 ms | 847 ms |
| End to end mean, uncached | 2068 ms | 1997 ms | 2197 ms | 2529 ms | 2991 ms |
| End to end P50, uncached | 2135 ms | 1892 ms | 2183 ms | 2444 ms | 2944 ms |
| End to end P95, uncached | 2891 ms | 3396 ms | 3147 ms | 3246 ms | 4186 ms |
| Cached generations | 0 | 0 | 0 | 0 | 0 |
| Input tokens | 44709 | 45405 | 45258 | 45820 | 39226 |
| Output tokens | 2808 | 2370 | 2633 | 2899 | 3262 |
| Estimated cost | $0.0084 | $0.0082 | $0.0084 | $0.0086 | $0.0078 |
| Error rate | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |

## Paired comparison with keyword

Mean difference per question with a 95% bootstrap interval. An interval that includes zero is inconclusive.

| Configuration | Metric | Difference | 95% interval | Better / worse | Conclusive |
| --- | --- | --- | --- | --- | --- |
| semantic | Recall@K | -9.5 pp | -23.0 to +2.7 pp | 2 / 6 | no |
| semantic | Answer correct | -11.4 pp | -22.7 to +0.0 pp | 1 / 6 | no |
| hybrid | Recall@K | +0.0 pp | -8.1 to +5.4 pp | 2 / 1 | no |
| hybrid | Answer correct | -2.3 pp | -9.1 to +4.5 pp | 1 / 2 | no |
| hybrid + rerank | Recall@K | +4.1 pp | +0.0 to +10.8 pp | 2 / 0 | no |
| hybrid + rerank | Answer correct | +2.3 pp | -4.5 to +9.1 pp | 2 / 1 | no |
| hybrid + rerank, basic prompt | Recall@K | +4.1 pp | +0.0 to +10.8 pp | 2 / 0 | no |
| hybrid + rerank, basic prompt | Answer correct | +4.5 pp | -4.5 to +13.6 pp | 3 / 1 | no |

## Failures

| Category | keyword | semantic | hybrid | hybrid + rerank | hybrid + rerank, basic prompt |
| --- | --- | --- | --- | --- | --- |
| incorrect answer | 1 | 1 | 2 | 1 | 1 |
| insufficient context | 2 | 5 | 2 | 3 | 3 |
| invalid citation | 0 | 0 | 0 | 0 | 1 |
| retrieval miss | 5 | 7 | 5 | 3 | 2 |
| unsupported claim | 1 | 0 | 0 | 0 | 0 |

## Configurations

- **keyword**: keyword, top 5, chunks 900/150, embeddings `local:sentence-transformers/all-MiniLM-L6-v2`, generation `openai:gpt-4o-mini`, prompt `v2-strict`
- **semantic**: semantic, top 5, chunks 900/150, embeddings `local:sentence-transformers/all-MiniLM-L6-v2`, generation `openai:gpt-4o-mini`, prompt `v2-strict`
- **hybrid**: hybrid, top 5, chunks 900/150, embeddings `local:sentence-transformers/all-MiniLM-L6-v2`, generation `openai:gpt-4o-mini`, prompt `v2-strict`
- **hybrid + rerank**: hybrid_rerank, top 5, chunks 900/150, embeddings `local:sentence-transformers/all-MiniLM-L6-v2`, generation `openai:gpt-4o-mini`, prompt `v2-strict`
- **hybrid + rerank, basic prompt**: hybrid_rerank, top 5, chunks 900/150, embeddings `local:sentence-transformers/all-MiniLM-L6-v2`, generation `openai:gpt-4o-mini`, prompt `v1-basic`
