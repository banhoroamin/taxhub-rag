# Chroma as the vector store, checked against exact search

- Date: 2026-12-21
- Roadmap: Phase 2, task 2 (second of two PRs; the first gave embeddings and exact search)
- ADRs: 0005 (Chroma in the app, FAISS as a benchmark), 0006 (visibility before ranking),
  0007 (core and domain pack), 0012 (vectors computed elsewhere and committed)

## Intent

ADR 0005 chose Chroma as the store the application searches: persistence and metadata filters
(visibility, tier, legal version). The exact search of `rag/retrieval/dense.py` is the reference.
This PR puts the committed vectors into Chroma, searches them with the same visibility rule, and
measures how far Chroma's approximate search (HNSW) is from the exact one. At 475 sections the
expected answer is "not at all, and no faster": the report says so if it is true, and says what
differs if it is not.

## Goals

- One small interface for dense search, implemented by the exact index and by Chroma, so the rest of
  the code does not know which store it uses (ADR 0005).
- Chroma built from `domains/steuer/embeddings/`, never from the model: no graphics card needed.
- Visibility filtered inside Chroma before ranking (`where` on metadata), never after (ADR 0006).
- A report: per golden question, does Chroma return the same top 1, 5, 12 and 25 as exact search,
  in the same order, with the same scores (to 4 decimals)? Plus the usual metrics, and query time
  for both (median and slowest, over the golden questions).

## Non-goals

- Chroma as a separate server (option B). Kept for Phase 6, when the service is deployed: a thin
  `chromadb-client` talks to it, and "vector store down → BM25 only" becomes testable. Recorded in
  the roadmap.
- Filters on tier or legal version: the metadata is stored, no search uses it yet.
- Hybrid fusion, FAISS benchmark, reranker: next tasks.
- Any change to the web app.

## Anti-goals

- A hidden chunk reaching a client because a filter ran after the top 25 was cut.
- Anything leaving the machine: Chroma's anonymous telemetry is switched off in code (rule 6).
- A committed Chroma database: it is a generated index (rule 5), rebuilt from the committed vectors.

## Constraints found

- Chroma 1.x needs `onnxruntime`, which has no wheel for Python 3.15; without a pin `uv` picks 3.15
  and falls back to Chroma 0.3 with PyTorch. The project is pinned to Python 3.12 (as in CI):
  `.python-version` and `requires-python = ">=3.12,<3.15"`. Lifted when onnxruntime ships for 3.15.
- Chroma brings about 84 packages (onnxruntime, gRPC, a Kubernetes client), for an embedding
  function we do not use: we give it our own vectors.

## Approaches

- **A. Embedded Chroma, Python pinned to 3.12** (picked by the owner). In-process, a folder on disk,
  works offline and in CI with nothing else running. Cost: no Python 3.15 for now.
- **B. Chroma as a server, thin client.** Closer to production, no Python pin, but the MSI or Docker
  must run for every test and in CI. Kept for Phase 6 (above).
- **C. A lighter store (sqlite-vec, LanceDB).** Rejected: it reverses ADR 0005, and the learning goal
  names Chroma.

## Design

- `rag/retrieval/dense.py`: a `VectorSearch` protocol, `search(question, visible, top) ->
  list[DenseHit]`, which `DenseIndex` already satisfies.
- `rag/retrieval/chroma.py`: `ChromaIndex`, built from chunks and their vectors into a folder the
  caller names (the core does not know the pack). Cosine space; one record per chunk with id
  `chunk.id` and metadata `visibility`, `tier`, `document_id` and `version` where present. Search
  passes `where={"visibility": {"$in": [...]}}`; score = 1 − Chroma's cosine distance. Same
  argument checks as `DenseIndex` (unknown visibility, wrong vector length). Telemetry off.
- Staleness: the collection records the fingerprint of the chunks and of the vector store. Opening
  a folder whose fingerprint differs rebuilds it; a test checks this.
- Location: `services/rag/.cache/chroma/<pack>/`, git-ignored.
- Eval: `run_dense` takes `--store exact|chroma` and writes `dense-text-chroma` /
  `dense-header-chroma`. A small module compares two runs question by question (same ids at k, same
  order, largest score gap). `make eval-chroma` and a CI step. Report
  `eval/reports/2026-12-21-retrieval-dense-chroma.md`, with a hand-written reading.
- Tests: a client never gets an internal chunk, and still gets `top` results when enough are
  visible; results equal the exact index on a small synthetic set; an empty `visible` returns
  nothing; a rebuild happens when vectors change and not otherwise.
- Docs: a short ADR 0013 (embedded Chroma, rebuilt from committed vectors, telemetry off, Python
  pin, server mode for Phase 6), ROADMAP, CLAUDE.md, README of the service.

## Left to the builder

HNSW parameters stay at Chroma's defaults unless the comparison shows a difference; then the report
says which and why. Batch size of the inserts. Exact wording of the report's reading, from the
numbers.
