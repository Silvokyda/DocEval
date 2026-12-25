# Chunk size and top K, retrieval only

- Status: completed (176/176 results)
- Dataset: Public documents v1, version 1, 44 questions
- Review state: 37 source checked, 7 unreviewed
- Started: 2026-12-25T08:52:18.067804+00:00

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

| Metric | 900/150 top 5 | 500/80 top 5 | 1500/200 top 5 | 900/150 top 10 |
| --- | --- | --- | --- | --- |
| Recall@K | 83.8% (n=37) | 78.4% (n=37) | 82.4% (n=37) | 89.2% (n=37) |
| Precision@K | 43.8% (n=37) | 38.4% (n=37) | 41.6% (n=37) | 32.2% (n=37) |
| MRR | 79.6% (n=37) | 69.2% (n=37) | 74.3% (n=37) | 80.3% (n=37) |
| nDCG@K | 79.0% (n=37) | 70.4% (n=37) | 74.8% (n=37) | 80.8% (n=37) |
| Answer correct | n/a (n=0) | n/a (n=0) | n/a (n=0) | n/a (n=0) |
| Abstention correct | n/a (n=0) | n/a (n=0) | n/a (n=0) | n/a (n=0) |
| Citation precision | n/a (n=0) | n/a (n=0) | n/a (n=0) | n/a (n=0) |
| Citation recall | n/a (n=0) | n/a (n=0) | n/a (n=0) | n/a (n=0) |
| Page accuracy | n/a (n=0) | n/a (n=0) | n/a (n=0) | n/a (n=0) |
| Quote verified | n/a (n=0) | n/a (n=0) | n/a (n=0) | n/a (n=0) |
| Support heuristic | n/a (n=0) | n/a (n=0) | n/a (n=0) | n/a (n=0) |

## Operations

| Metric | 900/150 top 5 | 500/80 top 5 | 1500/200 top 5 | 900/150 top 10 |
| --- | --- | --- | --- | --- |
| Retrieval P50 | 35 ms | 43 ms | 31 ms | 38 ms |
| Retrieval P95 | 54 ms | 72 ms | 48 ms | 60 ms |
| End to end mean, uncached | n/a | n/a | n/a | n/a |
| End to end P50, uncached | n/a | n/a | n/a | n/a |
| End to end P95, uncached | n/a | n/a | n/a | n/a |
| Cached generations | 0 | 0 | 0 | 0 |
| Input tokens | 0 | 0 | 0 | 0 |
| Output tokens | 0 | 0 | 0 | 0 |
| Estimated cost | $0.0000 | $0.0000 | $0.0000 | $0.0000 |
| Error rate | 0.0% | 0.0% | 0.0% | 0.0% |

## Paired comparison with 900/150 top 5

Mean difference per question with a 95% bootstrap interval. An interval that includes zero is inconclusive.

| Configuration | Metric | Difference | 95% interval | Better / worse | Conclusive |
| --- | --- | --- | --- | --- | --- |
| 500/80 top 5 | Recall@K | -5.4 pp | -16.2 to +5.4 pp | 1 / 4 | no |
| 1500/200 top 5 | Recall@K | -1.4 pp | -8.1 to +4.1 pp | 1 / 1 | no |
| 900/150 top 10 | Recall@K | +5.4 pp | +0.0 to +13.5 pp | 2 / 0 | no |

## Failures

| Category | 900/150 top 5 | 500/80 top 5 | 1500/200 top 5 | 900/150 top 10 |
| --- | --- | --- | --- | --- |
| incorrect ranking | 1 | 2 | 0 | 3 |
| insufficient context | 2 | 2 | 1 | 2 |
| retrieval miss | 5 | 7 | 6 | 3 |

## Configurations

- **900/150 top 5**: hybrid, top 5, chunks 900/150, embeddings `local:sentence-transformers/all-MiniLM-L6-v2`, generation `none`, prompt `v2-strict`
- **500/80 top 5**: hybrid, top 5, chunks 500/80, embeddings `local:sentence-transformers/all-MiniLM-L6-v2`, generation `none`, prompt `v2-strict`
- **1500/200 top 5**: hybrid, top 5, chunks 1500/200, embeddings `local:sentence-transformers/all-MiniLM-L6-v2`, generation `none`, prompt `v2-strict`
- **900/150 top 10**: hybrid, top 10, chunks 900/150, embeddings `local:sentence-transformers/all-MiniLM-L6-v2`, generation `none`, prompt `v2-strict`
