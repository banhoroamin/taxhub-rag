# 0004. Local embedding model (`BAAI/bge-m3`)

- Status: Accepted, to be confirmed by the Phase 2 benchmark
- Date: 2026-12-03
- Roadmap: D2

## Context

Phase 2 adds dense retrieval, which needs an embedding model: a model that turns a text into a
vector so that texts with similar meaning get nearby vectors. Two families exist:

- hosted APIs (Voyage, OpenAI, Cohere): strong quality, no infrastructure, but every chunk *and every
  client question* is sent to a third party;
- open models run locally: no data leaves the machine, more setup, possibly lower quality.

TaxHub targets German tax firms. Client requests can contain personal and financial data protected by
professional secrecy (§ 203 StGB) and the GDPR. Sending them to an external API is a legal question
for the firm, not only a cost question. `CLAUDE.md` rule 6 requires such transfers to be deliberate
and documented.

## Decision

- Use **`BAAI/bge-m3`** locally: multilingual with good German performance, long input window
  (8,192 tokens), and it produces dense and sparse representations from one model.
- In the Phase 2 eval, benchmark one hosted API model against it on the same golden set, so the
  quality cost of staying local is a number, not an assumption.
- The generation model (Claude) remains an external API for now; that is a separate, documented
  decision to be revisited together with PII masking in Phase 5.

## Alternatives considered

- **Hosted embedding API.** Possibly better quality and zero setup; rejected as the default because
  every client question would leave the firm. Kept as the benchmark comparison.
- **Smaller local models** (e.g. multilingual MiniLM). Faster, weaker on German legal vocabulary;
  may be revisited if latency is a problem.

## Consequences

- Model download (~2 GB) and CPU/GPU cost; CI must cache it or use a stub.
- Indexing time grows with the corpus; incremental re-indexing (Phase 1) matters more.
- If the benchmark shows a large quality gap, this ADR is superseded, with the numbers.
