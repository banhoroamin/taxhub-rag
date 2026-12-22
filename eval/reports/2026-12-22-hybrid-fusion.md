# Fusing BM25 and dense retrieval: 2026-12-22

98 golden questions, and 168 generated ones that ask for a paragraph by its number. Counts are questions with the right one first. Produced by `make eval-hybrid`.

| | Document (of 98) | Paragraph (of 98) | Paragraph MRR | Paragraph Recall@5 | `exact_ref` (of 4) | Probe document (of 168) | Probe paragraph (of 168) | Characters in top 12 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `bm25` | 72 | 34 | 0.494 | 0.637 | 4 | 162 | 160 | 8,608 |
| `dense-text` | 70 | 59 | 0.698 | 0.738 | 2 | 1 | 1 | 15,300 |
| `dense-header` | 67 | 56 | 0.690 | 0.772 | 3 | 75 | 27 | 14,519 |
| `rrf-text` | 78 | 61 | 0.730 | 0.791 | 2 | 35 | 14 | 13,960 |
| `rrf-header` | 79 | 58 | 0.733 | 0.826 | 3 | 144 | 75 | 13,365 |
| `scores-text` | 80 | 64 | 0.761 | 0.813 | 2 | 90 | 88 | 12,374 |
| `scores-header` | 80 | 63 | 0.763 | 0.842 | 4 | 155 | 120 | 11,813 |
| `rrf-text-cited` | 80 | 62 | 0.739 | 0.801 | 4 | 162 | 160 | 13,960 |
| `rrf-header-cited` | 80 | 58 | 0.731 | 0.826 | 4 | 162 | 160 | 13,365 |
| `scores-text-cited` | 82 | 65 | 0.768 | 0.813 | 4 | 162 | 160 | 12,374 |
| `scores-header-cited` | 80 | 62 | 0.758 | 0.842 | 4 | 162 | 160 | 11,813 |

## The rule, applied

- `rrf-text` is out: exact references 2 instead of 4, probe documents 35 instead of 162, probe paragraphs 14 instead of 160.
- `rrf-header` is out: exact references 3 instead of 4, probe documents 144 instead of 162, probe paragraphs 75 instead of 160.
- `scores-text` is out: exact references 2 instead of 4, probe documents 90 instead of 162, probe paragraphs 88 instead of 160.
- `scores-header` is out: probe documents 155 instead of 162, probe paragraphs 120 instead of 160.
- None of these is left.
- `rrf-text-cited` loses no reference and is the simplest left.
- `rrf-header-cited` does not replace `rrf-text-cited`: -4 paragraphs first (3 needed), MRR 0.731 against 0.739.
- `scores-text-cited` replaces `rrf-text-cited`: +3 paragraphs first (3 needed), MRR 0.768 against 0.739.
- `scores-header-cited` does not replace `scores-text-cited`: -3 paragraphs first (3 needed), MRR 0.758 against 0.768.

**Chosen: `scores-text-cited`.**

## Reading

- **Fusing helps.** The chosen fusion puts the right document first for 82 of 98 questions, against 72
  for BM25 and 70 for dense retrieval, and the right paragraph for 65, against 34 and 59. Against BM25,
  32 questions gain the right paragraph in first place and one loses it (q011); for documents, 13
  gain and 3 lose (q006, q036, q059).
- **No fusion was good enough on its own.** On questions that ask for a paragraph by its number, dense
  retrieval alone finds the right one once in 168, and it pulls every fusion down with it. Score
  fusion suffers less than rank fusion, because it keeps how clearly BM25 won. The best candidate
  still lost 40 of the 160 paragraphs.
- **The probe changed the outcome.** `scores-header` was the favourite after a trial on the golden
  set, which has only 4 such questions, and passed all 4. Without the probe it would have been
  chosen.
- **The added rule is simple:** when BM25's best passage matched a paragraph number of the question,
  it comes first and fusion orders the rest. With it, the probe equals BM25 by construction (162 and
  160), so it no longer tells the candidates apart. It also makes headers unnecessary for
  first places: their advantage was on references.
- **Score fusion against rank fusion is a close call.** It wins by exactly the 3 questions the rule
  asks for: 6 gained, 3 lost. That is a decision by a rule set in advance, not evidence that score
  fusion is better in general. Rank fusion with the same rule would be a sound choice too.
- **Headers still find more within the first five** (paragraph Recall@5 0.842 against 0.813) and send
  slightly less text. The reranker (next task) reorders candidates, so what is among them may then
  count more than what is first: measure both variants again there.
- **Demo questions:** 1 puts § 19 Abs. 1 UStG first. 2 puts § 19 UStG first, with Abs. 4 before the
  expected Abs. 1. Question 3 has no answer in the corpus and is left to the model.
- **Not solved:** "Smartphones" for "Mobilfunkgeräte" (q027: § 13b UStG third passage, second
  document) and reverse charge on building cleaning (q026: § 13b is not among the first four
  passages).
- **Cost:** 0.7 ms for a search, against 0.4 for BM25 alone, on this laptop. The question's vector
  comes on top and is not measured yet. The top 12 hold 12,374 characters, against 8,608.
- **No internal passage** for any client question, with any candidate.

What this does not say:

- The golden set was not unseen. About thirty settings were tried on it before the rule was written;
  the constants (60, equal weights, 50 passages) are the usual values and were not adjusted. The
  probe had never been run on a fusion.
- 98 questions, one corpus, one embedding model: a difference of one or two questions is noise.
- The probe questions are generated and all of one form, "Was regelt § 19 Abs. 3 UStG?".
- "§ 19 EStG", a law outside the corpus, puts § 19 UStG first, as BM25 already does: the number
  matches. Coverage is judged by the model, not by the ranking.
