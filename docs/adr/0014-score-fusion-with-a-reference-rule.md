# 0014. BM25 and dense retrieval are fused by score, and a cited paragraph comes first

- Status: Accepted; with the reranker, on `header` vectors (ADR 0015); reference rule refined on 2027-01-01
- Date: 2026-12-22
- Roadmap: Phase 2, task 4; D4

## Context

BM25 and dense retrieval find different passages (ADR 0003), and their scores have different scales.
Combining them needs a method. The usual one, Reciprocal Rank Fusion (RRF), adds `1 / (60 + rank)`
from each list. The other stretches each list's scores to 0 to 1 and averages them.

Exact references must not suffer: they are central in tax law, and dense retrieval alone (section
text) finds the paragraph asked for by its number once in 168 questions.

## Decision

- **Score fusion with equal weights**, over the best 50 passages of each leg
  (`rag/retrieval/hybrid.py`, `scores`), on vectors of the section text alone.
- **A cited paragraph comes first** (`citing`): when BM25's best passage matched a paragraph reference
  of the question, a passage of that document matching the same reference comes first. If several
  match alike ("§ 19 UStG" without an Absatz), fusion chooses among them. Fusion orders the rest.
  *Refined on 2027-01-01:* if the question names the law, a passage whose own citation is the reference comes
  before one that only mentions it, and the closest such citation before the others. Right Absatz
  first: 168 of 168 generated questions instead of 160; the golden figures did not move. It costs something too:
  who asks for a letter or the handbook *about* a paragraph gets the paragraph first
  ([report](../../eval/reports/2027-01-01-exact-references.md)).
- Both legs filter by audience before ranking (ADR 0006). Every hit keeps the rank and the score each
  leg gave it, and BM25's matched words.
- The choice was made by a rule written before the measurement: no loss on references, then at
  least 3 more questions with the right paragraph first to prefer a less simple method
  (`rag/eval/fusion_check.py`, [report](../../eval/reports/2026-12-22-hybrid-fusion.md)).

## Alternatives considered

- **RRF, or score fusion, without the reference rule.** All four variants lost references: the best
  put the right paragraph first for 120 of 168 instead of 160.
- **BM25's best passage always first.** The first version of the rule. When a question names the
  section without the Absatz, it put the right one first for 16 of 59 questions; letting fusion
  choose among equals gives 50 (49 with real vectors for these questions, ADR 0015).
- **RRF with the reference rule.** Simpler, and close: 62 paragraphs first instead of 65. The rule
  asked for a margin of 3, and it was exactly 3.
- **Vectors of citation, title and text.** Fewer first places, better Recall@5. Measured again with
  the reranker, where they are the better start (ADR 0015).
- **Tuning the weight or the constant.** Not done: 98 questions are too few to fit a setting without
  learning them by heart.

## Consequences

- Right document first: 82 of 98, against 72 for BM25. Right paragraph first: 65, against 34.
- A fused score is relative to its question. It must never be compared between questions or used as a
  refusal threshold.
- The reference rule trusts matched tokens: a law outside the corpus can put the same number of
  another law first. Until the refinement, a letter that mentions the paragraph could come before it, as it
  still can in BM25 alone.
  A hit therefore says `matches_reference`, not that it is the cited paragraph. The model judges
  coverage.
- The committed vectors now include the probe questions; a new Absatz needs `make embed`.
