# 0002. Python service for the RAG core, Next.js for the UI

- Status: Accepted
- Date: 2026-12-03
- Roadmap: D1

## Context

The MVP is a single Next.js application: retrieval (`lib/bm25.ts`, `lib/german.ts`), generation and
citation validation all live in TypeScript API routes. The roadmap adds local embedding models,
vector stores, cross-encoder rerankers, FAISS benchmarks and an evaluation harness. The libraries for
all of these (sentence-transformers, FlagEmbedding, FAISS, Chroma, evaluation tooling) are
Python-first; TypeScript equivalents are missing, thinner, or wrap remote APIs.

The project is also a portfolio: AI-engineering roles overwhelmingly expect Python for this layer.

## Decision

- The RAG core (ingestion, retrieval, generation, grounding, evaluation) moves to a Python 3.12
  service in `services/rag`, exposed with FastAPI in a later phase.
- Next.js remains the user interface and calls the service.
- Tooling: `uv` (environments and lockfile), `ruff` (lint and format), `mypy --strict`, `pytest`;
  all enforced in CI.
- Migration is incremental. Phase 0 starts with the evaluation harness, which measures the existing
  TypeScript retriever through an export (`scripts/export-rankings.ts`) rather than a rewrite.
  Retrieval code is ported with parity tests (for example `zerlegen()` compound splitting) before the
  TypeScript version is retired.

## Alternatives considered

- **Stay in TypeScript.** One language and one deployment, but local models and vector-store
  benchmarks would be second-class or API-bound, which conflicts with ADR 0004 (local embeddings).
- **Python for everything, including the UI** (e.g. Streamlit). Simpler, but discards a working,
  polished German UI and the full-stack signal.

## Consequences

- Two runtimes, two CI jobs, an HTTP boundary between UI and service.
- Timeouts and the extractive fallback must be re-implemented in the service (see `CLAUDE.md`).
- During migration, the same logic may exist in both languages; parity tests are mandatory then.
