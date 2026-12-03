# 0001. Record decisions as ADRs; revise project rules for the portfolio phase

- Status: Accepted
- Date: 2026-12-03
- Roadmap: D5

## Context

TaxHub started as a 2-hour case-study MVP. Its `CLAUDE.md` encoded rules that were right for that
setting, notably "no vector database, no embeddings": with 8 documents and a 2-hour budget, a
deterministic BM25 index was the honest choice. The project is now a long-running portfolio piece
whose plan (`docs/ROADMAP.md`) adds embeddings, a vector store and a Python service. Some old rules
would block that plan; others carry hard-won lessons that must survive.

Decisions also need to be legible to a reader who was not there: a reviewer, a recruiter, or the
owner six months later.

## Decision

1. Every significant technical choice gets a short record in `docs/adr/`, numbered, never rewritten;
   a changed decision gets a new record that supersedes the old one.
2. `CLAUDE.md` is revised:
   - **Replaced:** "no vector DB / no embeddings" becomes "BM25 stays a first-class retrieval leg;
     dense retrieval is added as a hybrid, never as a replacement" (see ADR 0003).
   - **Added:** measure before you claim (before/after eval report for every retrieval or generation
     change); client data stays local where possible, and any external API is a documented decision;
     one decision, one ADR.
   - **Kept:** never answer from model knowledge; citations validated server-side; refusal is a
     feature and is *not* a score threshold (now backed by the eval: a threshold would refuse 58% of
     answerable questions); corpus is data; German UI, English code and docs; extractive fallback;
     explicit timeouts.
   - **Removed:** case-study deliverables and reviewer framing.
3. The submitted case-study state is preserved at tag `case-study-v1` and in the original
   `taxhub-mvp` repository; this repository continues from it.

## Alternatives considered

- **Keep decisions in the roadmap only.** Rejected: the roadmap is a plan and changes; decisions need
  a stable, citable record with their reasoning.
- **Start a fresh repository without history.** Rejected: the history shows where the project came
  from and why BM25, aliases and the refusal design exist.

## Consequences

- Small overhead per decision (one page).
- Pull requests can cite ADRs instead of re-arguing choices.
- Rules that would have blocked Phase 2 are gone; the lessons behind them are kept as constraints.
