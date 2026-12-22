# 0005. Chroma in the app, FAISS as a benchmark

- Status: Accepted, confirmed by the Phase 2 benchmark (see Result). How Chroma runs: [ADR 0013](0013-embedded-chroma-rebuilt-from-committed-vectors.md)
- Date: 2026-12-03
- Roadmap: D3

## Context

Dense retrieval needs a vector store: a structure that stores the vectors and finds the nearest ones
to a query vector quickly. Options differ in what they are:

- **FAISS**: a library of index algorithms (exact flat search, HNSW graphs, IVF clustering), very fast,
  but no persistence model, no metadata, no filtering out of the box;
- **Chroma**: an embedded database with persistence and metadata filtering, using approximate search
  internally;
- **pgvector / Qdrant**: server-based, production-grade, more operational overhead.

The application needs to filter by metadata (source tier `gesetz` / `kanzlei`, legal version `stand`)
and persist the index. The learning goal explicitly names FAISS and Chroma; understanding the
recall/latency trade-offs of index types is part of it.

## Decision

- **Chroma** is the vector store used by the application (persistence, metadata filters).
- **FAISS** is used in a benchmark script that compares Flat (exact), HNSW and IVF indexes on the same
  embeddings: recall against exact search, query latency, build time and memory.
- Retrieval code accesses the store through a small interface, so the store can be swapped if a later
  ADR decides so.

## Alternatives considered

- **FAISS only.** Fastest, but persistence and metadata filtering would be hand-built.
- **pgvector or Qdrant.** Better fit for multi-tenant production; needs a running server, which is
  overhead for a corpus of hundreds of chunks. Revisit in Phase 6 if deployment requires it.
- **NumPy brute force.** Perfectly adequate at this corpus size; it will appear in the benchmark as
  the exact-search reference.

## Consequences

- At the current corpus size, any store is fast; the benchmark will likely show no practical
  difference, and the report should say so rather than overstate it.
- Two dependencies to maintain, one of them only for benchmarking.

## Result (2026-12-22)

Measured on 475, 5,000 and 50,000 passages of German law
([report](../../eval/reports/2026-12-22-faiss-index-benchmark.md)). Confirmed:

- at the size of the corpus the exact search takes about 0.05 ms and no index does better without
  missing passages;
- at 50,000 passages HNSW answers in 1.2 ms instead of 4.5 and returns at least 99.2% of the exact
  top 25: a real gain, and a small one next to the seconds of the language model;
- Chroma therefore earns its place by filters and persistence, not by speed. The same search
  setting misses more as the collection grows, so it is measured again with the corpus.
