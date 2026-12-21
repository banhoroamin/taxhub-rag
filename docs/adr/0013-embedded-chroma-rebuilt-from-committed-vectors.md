# 0013. Chroma runs embedded and is rebuilt from the committed vectors

- Status: Accepted
- Date: 2026-12-21
- Roadmap: Phase 2, task 2

## Context

ADR 0005 chose Chroma as the store the application searches, and left open how it runs. Chroma can
run inside the Python process, with its data in a folder, or as a separate server reached by a thin
client. The vectors are already committed (ADR 0012), so a Chroma database would be a second copy of
the same data, as a binary SQLite file.

Chroma 1.x needs `onnxruntime` (for an embedding function this project does not use: it gives Chroma
its own vectors), and `onnxruntime` publishes no wheel for Python 3.15. Without a pinned version,
`uv` took Python 3.15 and fell back to Chroma 0.3, of 2023, with PyTorch. CI already ran Python 3.12.

Chroma also sends anonymous usage statistics by default.

## Decision

- **Embedded**: `chromadb.PersistentClient` in the RAG process, nothing else to run, in development
  and in CI.
- **Rebuilt, not committed**: the collection is a generated index (`CLAUDE.md`, rule 5), built from
  `domains/<pack>/embeddings/` into `services/rag/.cache/chroma/<pack>/` (git-ignored). It records a
  fingerprint of its chunks, metadata, vectors and settings, and is rebuilt when that or its record
  count differs. A build takes about 0.2 s.
- **The visibility filter is part of the query** (`where`), so hidden passages are left out before
  ranking (ADR 0006).
- **`ef_search` = 400**, not Chroma's default 100: at 100, true neighbours were missing from the
  top 25 of several golden questions, differently from one build to the next; at 400, none in any
  build (`eval/reports/2026-12-21-dense-chroma-vs-exact.md`). Re-measured by
  `python -m rag.eval.chroma_check`, which also runs in CI.
- **Telemetry off** in code (`anonymized_telemetry=False`): nothing leaves the machine (rule 6).
- **Python pinned to 3.12** (`.python-version`, `requires-python = ">=3.12,<3.15"`), lifted when
  `onnxruntime` ships for 3.15.

## Alternatives considered

- **Chroma as a server, `chromadb-client`.** No `onnxruntime`, no pin, closer to a deployment, and
  "vector store down → BM25 only" becomes a real failure to test. But every test and CI run needs a
  server. **Kept for Phase 6**, when the service is deployed; the `VectorSearch` interface
  (`rag/retrieval/dense.py`) means callers do not change.
- **Committing the Chroma folder.** Binary, changes on every build, and a second copy of committed
  data that could disagree with it.
- **A lighter store** (sqlite-vec, LanceDB). Would reverse ADR 0005, whose learning goal names Chroma.

## Consequences

- About 84 packages more in the environment, among them a Kubernetes client and gRPC.
- No Python 3.15 for the RAG service until the pin is lifted.
- At 475 sections Chroma is slower than the exact search (about 1.8 ms against 0.14 ms a question)
  and gives the same results: it earns its place by persistence and metadata filters, and later by
  size, not by speed today.
