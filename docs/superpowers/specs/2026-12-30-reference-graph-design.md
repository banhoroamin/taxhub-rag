# Reference graph: following the references between paragraphs

- Date: 2026-12-30
- Roadmap: Phase 2, task 7
- ADRs: 0003 (hits stay explainable), 0006 (visibility before ranking), 0007 (core and domain pack),
  0014 and 0015 (the ranking this starts from); a new one, 0017, records the result, also if
  nothing is kept

## Intent

A statute rarely says everything in one place. § 13b Abs. 5 UStG says who owes the tax "in den in
Absatz 2 ... genannten Fällen"; the cases, smartphones among them, are in Abs. 2. A search can find
one and miss the other. The reference between them is written in the text, so it can be followed.

The *reference graph* has a point for every passage and an arrow for every reference. *One hop*
follows one arrow: **forward** to what a passage cites, **backward** to what cites it.

## What a throwaway trial showed

A rough extractor on today's 475 passages, and today's ranking (`header-header-averaged-cited`) on
the 98 answerable golden questions, which expect 141 paragraphs:

- About 790 links between passages. Of the "§" references with a known law, 186 lead to a paragraph
  in the corpus and 405 to one that is not. § 146 AO is missing most often (37 times).
- 14 expected paragraphs are not among the first 12. Upper limits of what can be regained:

| | Regained (of 14) | Passages added per question (mean) |
|---|---:|---:|
| Forward, from the first 3 | 1 | 2.3 |
| Backward, from the first 3 | 3 | 3.5 |
| No graph: 15 passages instead of 12 | 4 | 3 |

So the opponent is not "12 passages" but "15 passages without a graph", and on this corpus the graph
may well lose. That would be written down like any other result.

The golden set is also a weak judge here: 4 of its cases are `multi_hop`.

**Growth**, the reason to build it all the same. Expected, not measured: a passage cites about as
many paragraphs in a corpus of 30 documents as in one of 3,000, but more of them are present. What
cites a central paragraph grows without limit. Reading 15 instead of 12 gets weaker as more passages
resemble each other.

## Goals

- References extracted correctly, with the words that say so, including those whose target is missing.
- Forward and backward links measured apart, against the same number of passages without a graph.
- At most one kept, by a rule fixed before the measurement.
- Every added passage explained: "added because § 13b Abs. 5 UStG refers to it".
- The growth argument checked on real law.

## Non-goals

- Changing the app, or the order of the first 12 passages.
- More than one hop, or a graph database.
- Entities or relations found by a language model.
- Changing the tokenizer or the reference rule of ADR 0014. "§§ 14, 14a" still gives one token there.
- New documents in the corpus. The list of missing paragraphs goes into the report.
- Judging answers (Phase 3).

## Approaches

- **A. Add after ranking.** The first 12 stay, up to 3 linked passages follow. Simple, explainable,
  cannot disturb the ranking. An added passage has no reranker score.
- **B. Add before the reranker.** Linked passages join the 30 candidates. The reranker judges them, at
  a cost that grows with the links. From the first 3 results it could regain at most 2 paragraphs
  that are not among the 30 already.
- **C. Build the graph, leave retrieval alone.** Useful later (looking up a cited paragraph, Phase 4),
  but says nothing about retrieval.

Picked by the owner: A, with forward links first because they should scale best, links without a
target kept, law names in the pack, and the growth checked. If nothing passes, C is what remains.

## Extracting references

Two steps, kept apart so that a new document activates old references to it:

1. **Read** (`rag/ingest/references.py`): one passage in, its references out. Needs nothing but the
   passage. Each has its target as a citation in the pack's own format ("§ 19 Abs. 3 UStG", "GoBD
   Rz. 121") and its place in the text.
2. **Resolve** (`rag/retrieval/graph.py`): targets are looked up among the citations of the indexed
   passages. Found ones become links, the others stay listed as missing.

Like the BM25 index, the graph is built from the chunks when loading. Nothing generated is
committed, so nothing can go stale.

What must be read:

| Written | Target |
|---|---|
| "§ 14 Absatz 4 Satz 1 Nummer 2 UStG" | § 14 Abs. 4 UStG |
| "§ 18 Absatz 4a", in a statute | that Absatz of the same law |
| "Absatz 2", "den Absätzen 1 bis 4", in a statute | those Absätze of the same paragraph |
| "§§ 14, 14a UStG", "§§ 145 bis 147 AO" | each of them |
| "§ 4 Absatz 7 und § 41 EStG" | both in the EStG |
| "§ 149 der Abgabenordnung" | § 149 AO |
| "Rz. 78", "Rzn. 3 bis 5", in a letter | those margin numbers of the same letter |
| "Rn. 48 des BMF-Schreibens vom 15. Oktober 2024" | that letter, not the one it stands in |

What must not become a link: a law we do not know ("§ 18 des Außensteuergesetzes" is not § 18 UStG),
an Artikel or a UStAE Abschnitt with its Absatz, an old version ("a. F."), and in a letter or the
handbook a "§" whose law cannot be told. These are counted by reason. A passage never links to itself.

**A whole paragraph** ("§ 19 UStG" without Absatz) is recorded and counted but not followed: it means
up to 22 passages and does not say which. A document that is a single passage is followed.

**The pack** (`[references]` in `pack.toml`) holds the words: laws with their long names, letters
with the names others use for them. A new law is one line. The core knows no German law.

**Check of quality,** before any question is searched: 60 links drawn at random with a fixed seed
and read against the text, at least 57 correct; and 30 random passages read in full, to count what
was missed. The report gives both. Below 57, the extractor is corrected and a new sample drawn.

## Adding passages

- **From** the first 3 passages of the ranking, one hop.
- **Left out:** what the caller may not see, before anything is chosen (ADR 0006), and what is among
  the first 12 already.
- **Order:** by similarity between question and linked passage, from the vectors that exist
  already (`header`). A passage may cite ten others; the text order says nothing about which the
  question needs.
- **At most 3,** placed 13th to 15th. Free places are filled with the next passages of the ranking, so
  every candidate gives 15.
- **Explained:** each added hit names the passage it came from, the direction, and the words of the
  reference.

3 and 3 are set here and not tuned.

## Questions about linked paragraphs

12 new questions in `eval/datasets/linked.jsonl`, each needing both ends of one link.

- The links are drawn at random with a fixed seed from the links that are followed, public passages
  only: 6 within one document, 6 between two. A link no client would ask about is skipped and listed
  with the reason. A pair that a golden question already expects together is skipped too.
- The questions are written the way a client asks, without paragraph numbers, before any search has
  seen them, and never changed after a result.
- **The owner reviews them before the measurement.** They start with `reviewed: false`; the measuring
  script refuses to run until the owner has accepted them.

They are drawn from links, so they favour the graph by construction. They answer "if an answer spans
a link, is the other end found?", not "how often does that happen?". That is what the golden set is for.

## The rule

The reference is `wider`: the first 15 passages of today's ranking. Candidates from the simplest:
`forward`, `backward`, `both`.

1. **Nothing else changes.** The first 12 passages are the same, and no client question gets an
   internal passage.
2. **No loss on ordinary questions.** At least as many of the 141 expected golden paragraphs among the
   15 as `wider`.
3. **Worth building.** At least 3 more of the 24 expected paragraphs of the linked questions among the
   15 than `wider`.
4. **Simplest first.** A later candidate that passes replaces the current one only with at least 3
   more of the 24, and no fewer of the 141.
5. **None left:** retrieval stays as it is. If one passes 3 but not 2, the report says so: it helps
   linked questions and costs others.

The trial's figures were known when this rule was written. They suggest that condition 2 is hard to
meet. It stands: a paragraph lost on an ordinary question is a real loss.

## Growth check

On the laws downloaded for the index benchmark (about 50,000 passages), without the compute machine.
The cached passages carry no paragraph numbers, so the downloaded law files are read again, and
references are read with the same extractor. For the corpus alone, about 5,000 passages and all,
adding whole laws, count

- references per passage, and the share whose target is present (forward);
- passages that cite each paragraph (backward),

each as median, 95th percentile and maximum, at the level of paragraphs. If the forward count grows or
the backward count does not, the growth argument is wrong, and the report says so.

## Report, tests, records

**Report.** `make eval-graph` writes extraction (links by kind, reasons for no link, most-cited missing
paragraphs, quality check), the comparison, the rule step by step, gained and lost paragraphs by
question, characters sent, and time added per question. The growth check has its own section. The
hand-written reading survives a second run.

**Tests.** Every row of the table above and every case that must not link; ranges and lists; a missing
target becomes a link once its document is added; the core works on the minimal pack without
`[references]`; no internal passage through a link in either direction, for every client question;
first 12 unchanged; never more than 15, never twice the same; the reason names the right words; the
rule of choice; unreviewed questions stop the measurement.

**Compute machine.** Needed once, for vectors and reranker scores of the 12 new questions.

**Records.** ADR 0017, roadmap with the comparison table of the exit criteria extended, `CLAUDE.md`,
READMEs, and the private notebook.

## Consequences to accept

- If a candidate is kept, the model gets 15 passages instead of 12, unless Phase 3 decides otherwise.
- If none is kept, extraction and graph stay, tested, for looking up cited paragraphs in Phase 4 and to
  measure again when the corpus has grown. The questions stay as a record; their vectors and
  scores are removed, as in ADR 0016.

## Limits to state

- 12 questions show a large effect or none. 3 of 24 paragraphs can be chance.
- Questions and extractor have the same author. Random links and the owner's review reduce the bias but do
  not remove it.
- The growth check counts links. It does not show that answers get better in a larger corpus.
