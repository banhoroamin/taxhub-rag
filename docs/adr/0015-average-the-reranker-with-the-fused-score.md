# 0015. A local reranker reads the best 30 passages, and its score is averaged with the fused one

- Status: Accepted
- Date: 2026-12-22
- Roadmap: Phase 2, task 5

## Context

The hybrid (ADR 0014) puts the right paragraph first for 65 of 98 golden questions, and has it among
its first 30 for 96. A cross-encoder reads question and passage together and can reorder those 30.
How its score should be used was open: alone, or together with what the hybrid already knows.

## Decision

- **Model:** `BAAI/bge-reranker-v2-m3`, run by us on the compute machine (ADR 0012), at a fixed
  revision. It reads the citation, the title and the text of a passage.
- **Its score and the fused score count the same,** each stretched to 0 to 1 within the 30
  (`rag/retrieval/rerank.py`, `averaged`). The reference rule of ADR 0014 stays: a passage matching a
  cited paragraph comes first, and among equals the order decides.
- **The 30 come from the hybrid on `header` vectors** (citation, title and text). This replaces the
  section-text vectors of ADR 0014 wherever the reranker runs.
- **Scores for the measured questions are committed** (`domains/steuer/rerank/scores.json`), so nobody
  needs the model to check a result.
- The choice was made by a rule written before the measurement (`rag/eval/rerank_check.py`,
  [report](../../eval/reports/2026-12-22-reranker.md)).

## Alternatives considered

- **The reranker decides alone.** The plan's first choice, and simpler. No better than the hybrid: 59
  to 65 paragraphs first, and it lost exact references. It also prefers long sections.
- **Alone, with the reference rule.** References are safe, but still at most 65 paragraphs first.
- **Averaged, on section-text vectors or with the text alone to read.** 69 to 71 paragraphs first,
  against 74.
- **No reranker.** Faster and simpler: 65 paragraphs and 82 documents first, against 74 and 88.
- **A hosted reranking API.** Client questions would leave the house (ADR 0004).

## Consequences

- Right paragraph first: 74 of 98, against 65. 13 questions gain, 4 lose. Right document: 88, against
  82.
- A second model to run: a third of a second per question on a laptop graphics card, 1.2 seconds at the
  95th percentile. Whether the service can afford it without a graphics card is still to be measured.
- When the reranker cannot be reached, the hybrid's order is used as it is.
- The app still sends 12 passages. Six reranked ones hold almost as many expected paragraphs (120 of
  141 against 122), but that change needs a generation eval.
- The score is averaged after stretching, so it is relative to its question. Like the fused score, it is
  never a refusal threshold.
- Any change to the corpus, the tokenizer or the fusion changes some of the 30: run `make embed`, then
  `make rerank`.
