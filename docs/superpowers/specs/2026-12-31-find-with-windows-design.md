# Find with windows, cite with sections

- Date: 2026-12-31
- Roadmap: Phase 2, task 9
- ADRs: 0003 (hits stay explainable), 0006 (visibility before ranking), 0014 and 0015 (the ranking
  this starts from); a new one, 0018, records the result, also if nothing is kept

## Intent

A *section* is what a lawyer cites: "§ 19 Abs. 3 UStG". Sections have very different lengths, from one
line to 15,662 characters. A *window* is a piece of fixed size, cut without regard to meaning. The
chunking comparison (`eval/reports/2026-12-05-chunking-comparison.md`) found the right document first more
often with windows (0.811 against 0.743) and the right paragraph more often with sections. So: search in
windows, answer with sections. Does that improve today's ranking?

## What a throwaway trial showed

BM25 only, 98 answerable golden questions, windows of 720 characters. Known when the rule below was
written:

| | Right document first (of 98) |
|---|---:|
| BM25, sections | 72 |
| BM25, windows of 720 | 71 |
| BM25, windows of 400 / 1,000 / 1,400 / 2,000 | 70 / 69 / 68 / 64 |
| Today's ranking, sections | 88 |

*Note, 2026-12-31, after the measurement:* the third row does not show an effect of length.
The trial hid from clients every window that touched an internal section, public neighbours included. Cut
where visibility changes, as in the committed code, the same sizes give 72 / 71 / 72 / 72. See the reading of the
[report](../../../eval/reports/2026-12-31-find-with-windows.md).

- The old gain is gone. On the 75 cases up to q086, windows lead 55 to 52 without the visibility filter,
  and are level, 55 to 55, with it.
- Mixed into today's ranking as a bonus for the document, BM25 windows change nothing (small weight) or
  lose questions (88 → 87 → 76).
- For 10 questions today's first document is wrong. BM25 windows have 4 of them right, and 21 wrong that
  are right today.

So the expected result is negative. Not tried: dense retrieval and reranker on windows. Both are
sensitive to length: dense retrieval prefers longer sections, the reranker too (ADR 0015). Equal lengths
could help exactly there. The owner chose to measure it in full.

## Goals

- Windows measured at every stage: BM25, dense, hybrid, hybrid with reranker.
- Three ways to turn windows into sections, at most one kept, by a rule fixed before the measurement.
- Every hit explained: which window brought the section.

## Non-goals

- Changing the app, the corpus, or what is cited. The model never sees a window.
- Tuning size, overlap or weights on the golden set.
- Parent-child retrieval (measured on 2026-12-05: 8.7 times the text).
- Judging answers (Phase 3).

## Approaches

- **A. Close with the BM25 result.** Small, but leaves the more promising half open.
- **B. Measure the whole pipeline on windows.** More work, and the compute machine is needed.
- **C. Close without code.** Nobody could check the figures.

Picked by the owner: B.

## Cutting windows

- 720 characters, close to the mean section (694), so that length differs and not the amount of text.
  15% overlap, cut at word boundaries, as in the comparison. Windows of 2,000 characters, a common
  default, are measured at every stage too, but are no candidate: more candidates, more luck.
- **A window never crosses a change of visibility.** The old rule made a window internal as soon as it
  touched an internal section. That is safe, but hides 2 public sections from clients completely (10 with
  2,000 characters). Cut separately, nothing leaks and nothing disappears (ADR 0006).
- A window is a `Chunk` with the citation and title of its document, so every index takes it unchanged.
- **A window stands for a section** if at least half of the section lies in it, or if the section fills at
  least half of the window. So every section belongs to at least one window, also the very long ones.

## The search on windows

The same as today (`header-header-averaged-cited`), with windows in place of sections: BM25 and dense
fused, the best 30 read by the reranker with citation and title in front, both scores averaged. Then
back to sections, in one of three ways, from the simplest:

1. **`replace`**: windows decide alone. Each window gives the sections it stands for, in the order today's
   ranking has them; those it does not have follow in the order of the text.
2. **`documents`**: windows choose the document, sections the paragraph. Today's 30 sections, grouped by
   document in the order of the windows, at most 3 per document first, then the rest.
3. **`averaged`**: both decide. A section's score in today's ranking and that of its best window, each
   stretched to the same scale, half each. What only one side found gets nothing from the other.

A section that matches a paragraph cited in the question comes first in all three (ADR 0014), as today.
No section appears twice, and there are at most 30.

## The rule

Against today's ranking, measured in the same run on the 98 answerable golden questions, 168 questions
that ask for a paragraph by its number, and 59 with the section named:

1. **No loss on references:** none of the four reference counts is lower.
2. **Worth a second index and a second reading by the reranker:** the right document first for at least 3
   more questions, or the right paragraph first for at least 3 more. And none of these is lower: right
   documents first, right paragraphs first, paragraph MRR, expected paragraphs among the first 6 and among
   the first 12.
3. **From the simplest:** a later candidate replaces the current choice only with at least 3 more right
   documents first or 3 more right paragraphs first, and with neither of the two lower.
4. **None left:** the search stays on sections.

The bar can be reached: 10 documents and 24 paragraphs are not first today. It is also low: 3 questions
gained and none lost happens by chance in 1 case of 4 (sign test). The report gives that figure for each
candidate, and a candidate that passes is a decision, not a proof.

## Parts

| File | What it does |
|---|---|
| `rag/ingest/windows.py` | cuts windows, says which sections each stands for |
| `rag/retrieval/windows.py` | the three ways back to sections |
| `rag/eval/windows_check.py` | stages, rule, report; `make eval-windows` |
| `rag/embed/`, `rag/rerank/` | take the windows' texts and pairs while a switch, `MEASURED`, is on |

The core stays free of tax knowledge: windows need nothing from the pack.

**Compute machine.** About 770 vectors, and at most 13,400 reranker scores (337 questions with 30
windows of 720, 110 golden questions with 30 of 2,000).

**Report.** `eval/reports/<date>-find-with-windows.md`: the stages for sections, 720 and 2,000; the
candidates; the rule step by step; questions gained and lost; characters among the first 12; the
10 questions whose document is wrong today, one by one. The hand-written reading survives a second run.

**Tests.** Windows cover the text without a gap, never cut a word, never cross visibility; every section
belongs to a window; no internal section for any client question in any candidate; a cited paragraph stays
first; nothing twice, at most 30; each way back on a small example worked out by hand; the rule of
choice; the core works on the minimal pack.

## Consequences to accept

- If a candidate is kept: a second set of vectors, twice the work for the reranker (about a third of a
  second more per question), and a ranking that takes one more step to explain.
- If none is kept: vectors and scores are removed and the switch is off, as in ADR 0016. Code, tests and
  report stay to measure again when the corpus has grown.

## Limits to state

- The BM25 figures were known when the rule was written.
- 98 questions, of which 10 can gain a document. Only a large effect shows.
- One size is a candidate. Another could do better; choosing it on these questions would not show it.
