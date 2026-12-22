# Hybrid retrieval: fusing BM25 and dense rankings

- Date: 2026-12-22
- Roadmap: Phase 2, task 4
- ADRs: 0003 (BM25 stays, hits stay explainable), 0006 (visibility before ranking), 0007 (core and
  domain pack), 0012 (vectors computed elsewhere); a new one, 0014, records the choice made here

## Intent

BM25 and dense retrieval put the right document first about equally often (72 and 70 of 98), but not
for the same questions: 19 only BM25, 17 only dense. Dense finds the right paragraph far more often
(59 against 34); BM25 finds exact references. One ranking should keep the strengths of both.

## Goals

- One search that returns a single ranking from both legs, for a given audience.
- Every hit says which leg found it, at which rank, with which score, and BM25's matched words.
- Two fusion methods, written by hand, and one chosen by a rule fixed before the measurement.

## Non-goals

- Changing the app, which keeps its TypeScript BM25 until the Python service exists.
- Reranking, query rewriting, alias retirement: later tasks of Phase 2.
- Tuning. The constants below are fixed; a grid over 98 questions would fit them to the questions.
- The time to embed a live question, which needs the service.

## Approaches

- **A. Reciprocal Rank Fusion.** Each leg gives a passage `1 / (60 + rank)`; the sum decides. Scores
  are ignored, so their different scales do not matter. Nearly nothing to set. A clear win of one
  leg counts no more than a narrow one.
- **B. Score fusion.** Each leg's scores are stretched to 0 to 1, then averaged with equal weight.
  Keeps how clear a win was; the scaling depends on the list, and the weight invites tuning.
- **C. A or B plus a reference rule.** When the question cites a paragraph, BM25 decides the first
  place. Protects references at the price of one more rule.

Picked by the owner: build A and B, choose by the rule below, add C only if needed.

## What a throwaway trial already showed

About thirty settings were tried on the golden set before this design, 50 passages per leg:

| 98 questions | Document first | Paragraph first | `exact_ref` first (of 4) |
|---|---:|---:|---:|
| BM25 | 72 | 34 | 4 |
| Dense, text | 70 | 59 | 2 |
| A, text | 78 | 61 | 2 |
| A, header | 79 | 58 | 3 |
| B, text | 80 | 64 | 2 |
| B, header | 80 | 63 | 4 |

So the golden set is no longer unseen: step 1 of the rule already leaves only B with headers. What
remains open, and could still overturn it, is the reference probe, which no fusion has been run on.
The report must say this.

## The rule

Four candidates, from the simplest: A text, A header, B text, B header.

1. **No loss on references.** Document first on all 4 `exact_ref` cases; and on the 168 probe
   questions ("Was regelt § 19 Abs. 3 UStG?"), at least as many right documents first (162) and
   right paragraphs first (160) as BM25. A candidate that fails is out.
2. **Best paragraphs.** Among the others, start with the simplest. A later one replaces it only if it
   puts the right paragraph first for at least 3 more questions, without a lower span MRR.
3. **If none passes step 1,** add C to all four and apply the rule again.
4. **If none passes even then,** nothing is merged as the default; the report says why.

## Design

**Fusion** (`rag/retrieval/hybrid.py`, domain-neutral). Two functions over the two ranked lists, and
a `HybridIndex` that takes a `BM25Index` and any `VectorSearch` (exact or Chroma) and offers
`search(question, vector, visible, top=25)`.

- Each leg contributes its best 50 passages. `visible` has no default and goes to both legs, which
  filter before ranking; fusion never sees a hidden passage.
- A: `1 / (60 + rank)`, ranks from 1. A passage missing from a leg gets nothing from it.
- B: `(score - lowest) / (highest - lowest)` within the leg's list, times 0.5. All scores equal: 1.
  Missing from a leg: 0.
- Equal fused scores keep a fixed order: BM25's list first, then the dense one.
- One empty leg leaves the other's order unchanged. BM25 returns nothing when no word matches, and
  the service must later fall back to BM25 alone when the vector store is down.

**Result.** `HybridHit`: chunk, fused score, and per leg the rank and the original hit (or none).

**Reference probe.** `probe_references.py` learns to ask the 168 "Abs. 3" questions of the hybrid as
well. Their vectors join the committed ones (about 0.35 MB), so the check can be repeated without
the compute machine. The other four spellings stay BM25-only. `make embed` computes them, once, on
the compute machine: the only step that needs it.

**Runs and report.** `rag/eval/run_hybrid.py` writes one run per candidate to `eval/runs/`;
`make eval-hybrid` scores them next to BM25 and dense. The report has the tables, the rule applied
step by step, the questions gained and lost against BM25, the size of the context sent to the model,
and the demo questions 1 and 2.

**Tests.** Each formula on a small example worked out by hand; order and ties; an empty leg; a
passage found by one leg only; both legs explained in the hit; no internal passage for any client
question of the golden set, for every candidate; the committed vectors cover the probe.

**Records.** ADR 0014 (method, constants, rule, result), roadmap, `CLAUDE.md`, READMEs.

## Limits to state

98 questions and one corpus; a difference of one or two questions is noise. The probe is generated
from the citations, so it measures references, not quality.
