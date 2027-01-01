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
| The 23 numbered paragraphs without an Absatz ("Was regelt § 14 UStG?"), right document first | 21 of 23 | **23 of 23** |
| Golden questions naming the section, right paragraph first | 55 of 59 | 55 of 59 |
| Golden, right document first | 88 of 98 | 88 of 98 |
| Golden, right paragraph first | 74 of 98 | 74 of 98 |
| Golden, paragraph MRR | 0.836 | 0.836 |
| Golden, expected paragraphs in the first 12 | 127 of 141 | 127 of 141 |

More references are right and none of the figures the rule names is lower, so the change is kept. Among the golden,
section-named and 168 generated questions the first place moved for 8, all of them generated.

The 23 questions have no committed vectors and were asked with a meaningless one: which document comes first does not
depend on it, which Absatz does, and is not counted.

## Reading

- **Six times a letter came before the law it cites.** "Was regelt § 14 Abs. 1 UStG?" put margin number 56 of the
  E-Rechnung letter first: it repeats the reference, and BM25 counts words, not what a text is. Affected were
  § 14 Abs. 1 to 4 UStG and § 147 Abs. 2 and 6 AO, paragraphs these letters explain.
- **Twice a neighbour came before a long Absatz.** § 4 Abs. 5 and § 6 Abs. 1 EStG are very long, and BM25 counts
  length against a passage. This second case was found in the first measurement and added to the rule then.
- **The reviews found two more faults, and the rule was corrected and measured again.** "§ 14 UStG" without an
  Absatz still gave a letter: so many cite it that BM25 has its own text at place 60 and below, and the rule only saw
  the first 50. It now sees all. And "§ 4 Nr. 11 UStG", not in the corpus, gave § 4 EStG; "§ 14 BGB" gave § 14 UStG.
  The rule now lifts a passage only if the question names its law. Without a law, or with one the tokenizer does not
  know, the ranking is the one from before.
- **The letters are not lost.** In five of the six cases the one that was first is now second. The sixth, E-Rechnung
  2026 Rz. 15 for § 14 Abs. 4 UStG, is fifth.

## What to keep in mind

- The generated questions are not real ones and were used to find the fault, so 168 of 168 says the fault is
  repaired, not that every reference people write will work. They use one spelling ("Abs. 1"). The review tried
  others: "Absatz 1" and "Abs. 1 Satz 1" work as well, but "§ 19 (3) UStG" is not read as an Absatz at all, before or
  after. That is a gap of the tokenizer, here and in the app.
- **A law outside the corpus can still bring another law's paragraph of the same number first**, as before the change:
  for 60 of 332 made-up pairs of number and law that the corpus does not have. Likewise "§ 14 BGB": the tokenizer
  knows only six laws by their abbreviation, and StBerG is not one of them.
- A question with two references gets only one of them placed first, as before.
- On real questions the change is not visible: no first place of the golden set moved.
- **Who asks for a letter about a paragraph now gets the paragraph first.** "Was sagt die GoBD zu § 147 Abs. 6 AO?"
  gave GoBD Rz. 159 and now gives § 147 Abs. 6 AO, even if the question names the margin number. The same goes for
  the firm handbook ("Was sagt unser Kanzleihandbuch zu § 149 Absatz 3 AO?"). No golden question
  asks this way, so the golden set cannot show the loss.
- BM25 alone, which the app still uses, is unchanged and keeps the fault.

To check: `uv run pytest tests/test_exact_references.py` in `services/rag` asks all of them.
