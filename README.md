# DocEval

DocEval measures how well a document question-answering system works. You upload PDFs, write questions with
known answers and pages, run several retrieval and generation setups over the same questions, and see which
one is better, how sure you can be, and why each failure happened.

It is an independent portfolio project and is not affiliated with any company.

- **Documents:** page-by-page PDF extraction, chunking, and detection of pages that need OCR
- **Retrieval:** keyword, semantic, hybrid, and hybrid with reranking, compared side by side
- **Answers:** structured output, citations that open the PDF at the cited passage, and refusal when the
  evidence is missing
- **Evaluation:** versioned datasets, deterministic metrics, paired confidence intervals, latency, tokens and
  cost
- **Failures:** eight categories, source evidence, human overrides and notes
- **MCP server:** five tools for use from an AI assistant

## Results so far

44 questions over four US government reports and one synthetic document, answered by `gpt-4o-mini`:

| | Keyword | Semantic | Hybrid | Hybrid + rerank |
| --- | --- | --- | --- | --- |
| Recall@5 | 83.8% | 74.3% | 83.8% | 87.8% |
| Answer correct | 81.8% | 70.5% | 79.5% | 84.1% |
| Citation precision | 89.4% | 93.1% | 95.0% | 88.2% |
| Mean latency | 2.1 s | 2.0 s | 2.2 s | 2.5 s |

**None of these beats keyword search conclusively**: with 44 questions, every 95% interval includes zero. The
answer key also still needs human review. The [benchmark report](docs/benchmark-report.md) has the failures,
costs and limits.

## Architecture

```mermaid
flowchart LR
  web["Web app<br/>Next.js"] -->|REST| api["API<br/>FastAPI"]
  client["MCP client"] -->|stdio| mcp["MCP server"]
  api --> services
  mcp --> services
  subgraph services["Shared services"]
    docs["Documents"] --- ret["Retrieval"] --- gen["Generation"] --- exp["Experiments"]
  end
  services --> pg[("PostgreSQL<br/>pgvector and text search")]
  services --> files[("PDF files")]
  services --> onnx["Local ONNX models<br/>embeddings, reranker"]
  services -.->|optional| llm["OpenAI, Gemini<br/>or Anthropic"]
```

| Folder | Contents |
| --- | --- |
| `apps/api` | API, evaluation engine, command line and MCP server (Python 3.12) |
| `apps/web` | Web app (Next.js, TypeScript, Tailwind, shadcn-style components on Radix) |
| `datasets` | Public PDFs, evaluation cases and benchmark definitions |
| `docs` | Methodology, decisions, benchmark report and raw results |
| `infrastructure` | Dockerfiles |
| `scripts` | Builds the synthetic test document |
| `tests` | API, evaluation, security and MCP tests |

The reasons behind the main choices are in [engineering decisions](docs/engineering-decisions.md).

## Setup

You need Python 3.12 and Node.js 22. Docker is optional, because the API can start its own private
PostgreSQL. No API key is needed for retrieval or the offline baseline.

```bash
cp .env.example .env

cd apps/api
python -m venv .venv
.venv/bin/pip install -c requirements.lock -e ".[embedded,dev]"    # Windows: .venv\Scripts\pip
.venv/bin/doceval migrate
.venv/bin/doceval seed      # loads the PDFs and dataset; downloads about 175 MB of models once
.venv/bin/doceval serve     # http://localhost:8000
```

In a second terminal:

```bash
cd apps/web
npm ci
npm run dev                 # http://localhost:3000
```

The private PostgreSQL keeps running after the API stops, so that the command line and MCP server can share
it. Its files are in `storage/pg`.

### With Docker

```bash
docker compose up --build
docker compose exec api doceval seed
```

The Docker files were written on a machine without Docker. CI is set up to build them, but they have not been
built or run yet.

### Environment variables

[`.env.example`](.env.example) lists them with comments. The important ones:

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | `embedded`, or a PostgreSQL address with pgvector available |
| `ADMIN_API_KEY` | Protects uploads, edits, experiments and paid models. Required in production |
| `OPENAI_API_KEY`, `GEMINI_API_KEY`, `ANTHROPIC_API_KEY` | Optional answer models |
| `DAILY_COST_LIMIT_USD`, `MAX_EXPERIMENT_COST_USD` | Spending limits the interface cannot raise |
| `NEXT_PUBLIC_API_URL` | API address for the web app (`apps/web/.env.local`) |

If you set `ADMIN_API_KEY`, enter it on the Settings page. It stays in that browser tab only.

### Migrations

`doceval migrate` creates or upgrades the schema. After changing `models.py`, run
`alembic revision --autogenerate -m "what changed"` in `apps/api` and read the result before using it.

## API

Interactive documentation is at `http://localhost:8000/docs`. Routes marked * need the admin key when one is
set, sent as `Authorization: Bearer <key>`.

| Route | Purpose |
| --- | --- |
| `GET /api/documents`, `POST`*, `DELETE /{id}`*, `POST /{id}/reprocess`* | Manage PDFs |
| `GET /api/documents/{id}/file`, `/pages/{n}` | The PDF and its extracted text |
| `POST /api/retrieve` | Run a question through up to six retrieval setups |
| `POST /api/ask` | Answer with citations (paid models*) |
| `/api/datasets`, `/{id}/cases`, `/import`*, `/export`, `/check-sources`* | Datasets and cases |
| `/api/experiments`, `/{id}/cancel`*, `/retry`*, `/results`, `/report` | Runs and reports |
| `PUT /api/results/{id}/review`* | Human review of a result |
| `GET /api/settings`, `PUT`* | Defaults, limits and provider status |

Creating, editing and deleting datasets, cases and experiments also needs the key.

## MCP

```bash
apps/api/.venv/bin/doceval mcp
```

Client configuration, the tools and security notes are in [docs/mcp.md](docs/mcp.md).

## Evaluation

[docs/evaluation.md](docs/evaluation.md) defines every metric, failure category and review state.

To reproduce the benchmark after `doceval seed`:

```bash
cd apps/api
.venv/bin/doceval benchmark ../../datasets/benchmarks/local.json --output ../../docs/benchmarks/results
.venv/bin/doceval benchmark ../../datasets/benchmarks/openai.json --output ../../docs/benchmarks/results
```

The first command is free and offline. The second needs `OPENAI_API_KEY`, stops at $0.25, and cost an
estimated $0.04. Retrieval scores should match closely. LLM answers and latency will vary.

## Tests

```bash
cd apps/api
.venv/bin/ruff check . ../../tests ../../scripts
.venv/bin/mypy doceval
.venv/bin/pytest -q -n 4

cd ../web
npm run lint && npm run typecheck && npm test && npm run build
```

API tests use a real PostgreSQL and fake models, and cannot reach a paid provider. To test one real call, set
`DOCEVAL_REAL_PROVIDER_MODEL=openai:gpt-4o-mini` and run `pytest -m real_provider`.

## Security

- PDFs are checked by content, size and page count, and stored under generated names. Extraction runs with a
  time limit.
- Provider keys are read from the server environment and never returned or logged. Logs contain no document
  text or questions.
- With an admin key set, anonymous visitors cannot change data, build indexes or use paid models. Requests
  are rate limited.
- Document text is treated as untrusted when it reaches a model, and invented citations are rejected.

Known gaps: there is one shared admin key rather than user accounts, uploads are not scanned for malware, and
prompt injection is reduced, not solved.

## Limitations

- The dataset is small, was drafted by an AI assistant, and **has not been reviewed by a person yet**.
- There is no OCR. Scanned pages are reported and skipped.
- Only simple numeric tables keep their column headings. Tables beside other text, with merged cells or with
  section titles are read as plain text. A document keeps its old text until it is reprocessed.
- Keyword search assumes English.
- The API must run as a single process.

## More

- [Benchmark report](docs/benchmark-report.md)
- [Demo walkthrough](docs/demo-walkthrough.md)
- [Deployment](docs/deployment.md)
- [Progress](docs/progress.md)

The code is under the [MIT licence](LICENSE). The PDFs in `datasets/documents` are US government publications,
listed with their sources in [`manifest.json`](datasets/documents/manifest.json), plus one synthetic document.
