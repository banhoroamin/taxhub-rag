# 0018. The search stays on sections, not windows

- Status: Accepted
- Date: 2026-12-31
- Roadmap: Phase 2, task 9

## Context

A *section* is what a lawyer cites: "§ 19 Abs. 3 UStG". Sections have very different lengths, from 17 to 15,662
characters. A *window* is a piece of fixed size, cut without regard to the sections; neighbours share 15% of
their length, the *overlap*. In the [chunking comparison](../../eval/reports/2026-12-05-chunking-comparison.md)
BM25 found the right document first more often with windows, and structure made citations precise. Hence
the idea: search in windows, cite with sections.

A window *stands for* a section if at least half of the section lies in it, or if the section fills at least
half of the window. From ranked windows back to sections there are three ways: the windows decide alone
(`replace`), they choose the document and today's ranking the paragraph (`documents`), or both scores count
half (`averaged`).

## Decision

- **Retrieval stays as it is.** Sections are searched and cited. The ranking of ADR 0015 stays.
- The choice was made by a rule written before the measurement (`rag/eval/windows_check.py`,
  [report](../../eval/reports/2026-12-31-find-with-windows.md)): no loss on references, the right document or
  the right paragraph first for at least 3 more questions, and neither first places, paragraph MRR nor the
  expected paragraphs among the first 6 and 12 lower. No candidate passed.
- **The experiment stays in the code, tested and switched off.** `rag/ingest/windows.py` cuts,
  `rag/retrieval/windows.py` leads back to sections. Nothing calls them when a question is answered. Vectors and
  scores of windows are not kept, so a corpus change never needs them. `MEASURED` in
  `rag/eval/run_windows.py` says how to measure again.
- **A window never crosses a change of visibility** (ADR 0006). Hiding every window that touches an internal
  section is safe too, but also hides the public sections next to it.

## Alternatives considered

Windows of 720 characters, close to the mean section (694):

| | Document first (of 98) | Paragraph first (of 98) | Paragraph MRR | Expected paragraphs in first 6 (of 141) | in first 12 | Characters in 12 |
|---|---:|---:|---:|---:|---:|---:|
| Today, sections | 88 | 74 | 0.836 | 120 | 127 | 15,624 |
| `replace` | 87 | 65 | 0.764 | 114 | 126 | 11,754 |
| `documents` | 87 | 75 | 0.831 | 117 | 124 | 13,571 |
| `averaged` | 87 | 72 | 0.817 | 123 | 130 | 13,505 |

- **Keeping `averaged` for its 3 extra paragraphs in less text.** It loses first places, and the rule was
  about those. To look at again when the generation eval (Phase 3) decides how many passages the model gets.
- **Windows of 2,000 characters.** They put the right document first for 90 questions instead of 88, 5 gained and
  3 lost, which chance does easily (p = 0.73). They were measured to see what length does, not as a
  candidate, and only for documents. One stands for 2.8 sections on average, so the paragraph stays open.
- **Trying more sizes.** On the same 98 questions, the best of many sizes would be partly luck.

## Consequences

- One index, one reading by the reranker, and no extra step between a hit and its citation.
- The size of windows hardly matters to BM25 here: 71 or 72 right documents from 400 to 2,000 characters, 72
  with sections. An earlier trial seemed to show a loss with length; it had hidden public sections from
  clients (see the report).
- The result holds for this corpus and 98 questions. That larger windows find documents better is a hypothesis
  for a larger corpus, to be tested with new questions.
