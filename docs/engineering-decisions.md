# Engineering decisions

Each entry gives the choice, the reason and what it costs.

## Chunks never cross a page

Every chunk belongs to one page, so every citation resolves to one page, and changing chunk size does not
change the ground truth. The cost is that a sentence split over two pages is split in the index. The
multi-page cases measure what that costs.

## Simple tables become labelled rows, unclear ones stay plain

Plain extraction separates the numbers in a table from their headings. Numeric tables are therefore rewritten
as one line per row, `Table row: Account: Bank; Closing: 12.00`, and chunks end between rows where they can.
A wrong heading would be worse than a missing one, so a table is only rewritten when its grid has no gaps,
and only when the page still contains exactly the same characters. Everything else keeps its plain text. None
of the benchmark PDFs has a table that passes, so their text is unchanged. Headings are copied as printed,
including ones the PDF itself cuts short.

The cost is time: finding tables takes roughly 1 to 2 seconds for each page with numbers. After
`TABLE_DETECTION_SECONDS` (200) the remaining pages keep their plain text and the log says how many. Because
headings are added to each row, "Quote found on page" for a row means that it matches the extracted text; the
page shows the heading once.

## PostgreSQL does keyword search, vector search and storage

One database holds documents, text search, pgvector embeddings, experiments and job state. There is nothing
to keep in sync, and deleting a document removes its index in the same transaction. A separate search engine
would give better keyword ranking (BM25) and more scale, neither of which this corpus needs.

## Exact vector search, no approximate index

An approximate index would add its own recall loss, and an evaluation tool could not tell that apart from a
weak embedding model. Exact search takes a few milliseconds at this size. Past roughly 100,000 chunks an
HNSW index would be worth its error, and that error should be measured first.

## Several indexes side by side

Chunk size, overlap and embedding model define an index. Several can exist for the same documents, so an
experiment can compare them without rebuilding. The cost is storage.

## Small ONNX models instead of PyTorch

Embeddings (all-MiniLM-L6-v2) and reranking (ms-marco-MiniLM-L-6-v2) run through `fastembed`. This keeps
the install small and needs no GPU or API key. Larger models would probably retrieve better. The embedding
model is a setting, so that can be tested.

## Rank fusion instead of score mixing

Keyword and cosine scores have different scales, so hybrid search combines ranks. Weights are configurable
and default to equal.

## The model never sees real identifiers

Sources are labelled S1 to Sn inside blocks with a random boundary. The server maps labels back to pages, so
an invented label cannot become a plausible link. An answer without a valid citation is withheld.

## Documents are treated as hostile

Text in a PDF can try to instruct the model. The prompt marks sources as data, document text cannot close
its own block, and the model has no tools or secrets to give away. This lowers the risk and does not remove
it. The dataset includes four injection cases to keep measuring it.

## An offline baseline that is not an LLM

`local:extractive` returns the best-matching sentence or declines. It makes the whole pipeline testable
without a key, and gives a floor that an LLM has to beat. Its threshold (0.5) was fixed before any results
were seen.

## Background threads, no Redis

Jobs run in a small thread pool in the API process, with all state in PostgreSQL. Interrupted jobs are marked
at startup and can be resumed. This removes a service, at the cost of running exactly one API process. A
queue such as Celery or RQ is the next step when one machine is not enough. The rate limiter has the same
limit.

## Experiments store a snapshot

A run keeps the cases, document checksums, configurations, prompt hash and library versions it used. Later
edits do not change old results, and the exported JSON is enough to recompute every metric.

## Admin key instead of accounts

One key protects uploads, edits, experiments and paid models. Visitors can read results and use the free
models. Real user accounts would be needed for a shared deployment. The key is held in `sessionStorage`,
which a script injected into the page could read; the app renders no HTML from documents or models.

## Spending limits on the server

There is a daily limit and a ceiling per experiment, and the interface cannot raise either. Models missing
from the price table are charged at a high fallback price, so an unknown model stops early rather than late.

## Bugs that measuring found

- The first LLM run marked "Sixty-three percent" wrong because the key said "63". Number words are now
  normalized.
- The support check flagged correct answers that repeated the year from the question. Numbers from the
  question no longer count as claims.
- The generative AI profile loses the letters "ti" in its text layer ("Confabulaton"). The text is kept as
  extracted, because that is what a real pipeline would index. It hurts keyword search for those words.
