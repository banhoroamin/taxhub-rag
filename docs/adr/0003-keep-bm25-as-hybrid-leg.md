# 0003. Keep BM25 as a first-class leg of hybrid retrieval

- Status: Accepted
- Date: 2026-12-03
- Roadmap: D4

## Context

The current retriever is BM25 with a German tokenizer (umlaut folding, light stemming, compound
splitting, `§`-reference tokens) and hand-written aliases. The Phase 0 baseline
(`eval/reports/2026-12-03-retrieval-bm25-ts.md`) shows:

- Hit@1 0.764 and MRR 0.852 overall, against 0.148 Hit@1 for random ranking;
- 100% Hit@1 on exact-reference and formal, statute-worded questions;
- all 13 first-place misses are colloquial phrasings whose vocabulary differs from the statute
  (e.g. "Smartphones" vs "Mobilfunkgeräte").

Dense retrieval (embeddings) is expected to fix the paraphrase misses, but is known to be weak on
exact identifiers such as "§ 13b Abs. 2 Nr. 10" or "25.000 Euro", which are central in tax law.

## Decision

- BM25 is kept and ported to Python (tokenizer ported with a parity test against `lib/german.ts`).
- Dense retrieval is added next to it, and results are combined with rank fusion (RRF), followed by
  a reranker. BM25 is never removed on the grounds that "embeddings understand meaning".
- Every retriever must be explainable: the trace shows, per retrieved chunk, which leg found it and
  why (matched terms for BM25, similarity for dense).
- Aliases stay until an eval shows dense retrieval makes them redundant.

## Alternatives considered

- **Replace BM25 with dense retrieval.** Simpler, but expected to regress exact-reference questions,
  which are 100% today. Whether that regression actually happens is measured in Phase 2: the eval
  report will include BM25-only, dense-only and hybrid rows.
- **Keep BM25 only and scale aliases.** Hand-written aliases do not scale past a few dozen documents.

## Consequences

- Two indexes to build and keep in sync from the same chunks.
- Extra latency for fusion and reranking, to be measured.
- The Phase 2 report must show per-type results so a gain on paraphrases cannot hide a loss on exact
  references.
