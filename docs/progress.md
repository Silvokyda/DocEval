# Progress

Last updated 25 December 2026.

| Phase | State | Checked by |
| --- | --- | --- |
| Document processing | Done | Tests, and an upload through the web app |
| Retrieval strategies | Done | Tests and benchmark |
| Answers with citations | Done | Tests, a real OpenAI call, and opening citations in the web app |
| Datasets and review | Done | Tests and the web app |
| Experiments, comparison, reports | Done | Tests, the web app and the benchmark |
| Failure explorer | Done | Tests and the web app |
| MCP server | Done | Tests, and a client over stdio |
| Security controls | Done | Tests |
| Benchmark | Done | [Report](benchmark-report.md) and raw results |
| Docker and CI | Written, never run | Needs Docker, or a push to GitHub |
| Deployment | Not started | Needs hosting accounts, see [deployment](deployment.md) |

## Next

1. **Review the 44 cases by hand.** Until then every score rests on an unreviewed answer key. Use the Review
   button on the Datasets page.
2. Push, and fix whatever CI finds in the Docker build.
3. Grow the dataset. About 150 to 200 cases would be needed to confirm the differences seen so far.
4. Compare a larger embedding model, and chunks that carry their section heading.
5. Try the Gemini and Anthropic providers with real calls. Only OpenAI has been used for real so far.
6. Deploy.
