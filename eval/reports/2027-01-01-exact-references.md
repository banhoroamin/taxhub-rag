# Exact references: the paragraph before the texts that cite it

- Date: 2027-01-01
- Ranking: `header-header-averaged-cited` (ADR 0015), before and after a change to `citing()` in
  `rag/retrieval/hybrid.py`
- Golden set: 98 answerable questions; generated questions: "Was regelt <citation>?" for each of the 168 Absätze
  of the corpus (`rag/eval/probe_references.py`)
- Rule, fixed before measuring:
  [design](../../docs/superpowers/specs/2027-01-01-phase-2-exit-design.md)

## Result

| | Before | After |
|---|---:|---:|
| `exact_ref` golden cases, right paragraph first | 4 of 4 | 4 of 4 |
| Generated questions, right document first | 162 of 168 | **168 of 168** |
| Generated questions, right Absatz first | 160 of 168 | **168 of 168** |
| Golden questions naming the section, right paragraph first | 55 of 59 | 55 of 59 |
| Golden, right document first | 88 of 98 | 88 of 98 |
| Golden, right paragraph first | 74 of 98 | 74 of 98 |
| Golden, paragraph MRR | 0.836 | 0.836 |
| Golden, expected paragraphs in the first 12 | 127 of 141 | 127 of 141 |

More references are right and nothing is lower, so the change is kept. The first place moved for 8 questions, all
of them generated ones.

## Reading

- **Six times a letter came before the law it cites.** "Was regelt § 14 Abs. 1 UStG?" put margin number 56 of the
  E-Rechnung letter first: it repeats the reference, and BM25 counts words, not what a text is. Affected were
  § 14 Abs. 1 to 4 UStG and § 147 Abs. 2 and 6 AO, paragraphs these letters explain.
- **Twice a neighbour came before a long Absatz.** § 4 Abs. 5 and § 6 Abs. 1 EStG are very long, and BM25 counts
  length against a passage. This second case was found in the first measurement and added to the rule then.
- **The letters are not lost.** They follow the law: for § 147 Abs. 6 AO, GoBD Rz. 159 is now second.

## What to keep in mind

- The generated questions are not real ones and were used to find the fault, so 168 of 168 says the fault is
  repaired, not that every reference people write will work. They use one spelling ("Abs. 1").
- On real questions the change is not visible: no first place of the golden set moved.
- Someone who asks for a letter *about* a paragraph ("Was sagt die GoBD zu § 147 Abs. 6 AO?") may now get the
  paragraph first and the letter after it. No golden question does this.
- BM25 alone, which the app still uses, is unchanged and keeps the fault.

To check: `uv run pytest tests/test_exact_references.py` in `services/rag` asks all of them.
