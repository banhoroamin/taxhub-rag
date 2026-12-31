# Can hand-written aliases retire?

- Date: 2026-12-31
- Roadmap: Phase 2, task 10
- ADRs: 0003 (aliases stay until an eval shows them redundant), 0014 and 0015 (the ranking this starts
  from); a new one, 0019, records the result, whatever it is

## Intent

§ 19 UStG never says "Kleinunternehmerregelung". So every law and handbook document carries *aliases*: words
a client would use, written by hand and counted three times by BM25. That does not scale: each new document
needs someone who guesses what clients will say. Dense retrieval and the reranker compare meaning and
never see aliases. Do they make this work unnecessary?

## What a throwaway trial showed

Known when the rule below was written. 98 answerable golden questions; without aliases means that BM25 does
not count them, nothing else changes:

| | Right document first | Right paragraph first |
|---|---:|---:|
| BM25 | 72 → 50 | 34 → 30 |
| Hybrid | 80 → 71 | 63 → 53 |
| Hybrid and reranker (today's ranking) | 88 → not computed | 74 → not computed |

- 27 of 30 documents have aliases, 263 in all. The GoBD and the two E-Rechnung letters have none.
- References, in the hybrid: probe paragraphs 160 → 159, section named 51 → 50, probe documents 162 → 163,
  `exact_ref` 4 → 4.
- **The golden set favours aliases.** In 48 of the 98 questions, a word of the question stands in the aliases of
  a right document and nowhere in its text, title or citation. For q097 to q110, one session wrote both
  the aliases and the questions.

The last line of the table was left out on purpose: the rule comes first.

## Goals

- Today's ranking with and without aliases, on the golden set and on questions that no alias author wrote.
- One decision, by a rule fixed before the measurement.
- An answer to "were the aliases good, or was the exam written for them?"

## Non-goals

- Removing aliases from the app. It ranks with BM25 alone until Phase 3 and would lose 22 of its 72 documents.
- Other weights, aliases per section, or aliases inside the embeddings.
- Aliases written by a model. Worth measuring only if aliases prove useful here.
- Judging answers (Phase 3).

## Approaches

- **A. With and without, on the golden set.** Quick, but a win for aliases could not be told from the bias.
- **B. A, and about 30 new questions written without sight of aliases.** Costs the owner a review.
- **C. B, and aliases written by a local model.** Much longer.

Picked by the owner: B.

## The fresh questions

`eval/datasets/fresh.jsonl`, 30 questions, in the format of the golden set.

1. **Chance picks the passages.** One per document, drawn with a fixed seed, so that nobody picks passages
   aliases are good or bad at. If no client or employee could need a passage, the next one drawn is
   taken; every skip is written down with its reason. A document without public sections gives a `staff` question.
2. **A fresh agent writes the questions.** It gets a folder outside the repository with the 30 passages: text,
   citation, title. No aliases, no golden questions, no code. The task: the question of a person who has this
   problem and does not know the law. It is not told what is measured, nor to use or avoid words of the law:
   either would decide the result. An agent normally receives `CLAUDE.md`, which
   speaks of both, so the agents must be of a kind that does not; this is checked before they start.
3. **A second fresh agent completes the labels.** § 147 AO and § 257 HGB both answer some questions. It gets the
   questions and the whole corpus without aliases, and lists every passage that answers. A question that
   the drawn passage does not answer goes back or is dropped.
4. **Checks by script:** key facts are quoted from the cited passages, client questions expect public passages only,
   no question names a paragraph or shares five words in a row with a golden question.
5. **The owner reviews** them on a review sheet that does not show aliases. The check refuses to run while a
   case is `reviewed: false`.

No search sees the questions before the review is done. After that no question or label changes; if one
turns out wrong, the report says so and gives the result with and without it.

## The two rankings

- **`with`**: today's, `header-header-averaged-cited`.
- **`without`**: the same with a BM25 that leaves aliases out, of its scores and of its word statistics. Its
  own best 30 are read by the reranker. Vectors stay the same, since aliases were never embedded.

There is one candidate, no choice of weights: more candidates, more luck.

## The rule

Aliases retire from the Python search if all of this holds, `without` against `with`:

1. **References:** none of the four reference counts is lower by more than 1.
2. **Fresh questions:** the right document first, the right paragraph first, and the expected paragraphs among the
   first 12 are each lower by at most 1.
3. **Golden questions:** the same three are each lower by at most 3.
4. **Otherwise aliases stay.** They cost nothing when a question is answered, so doubt speaks for them.

Why it is not "nothing may be lost": retiring saves work for every document to come, so a small loss is
acceptable. Why the golden set may lose more: it favours aliases, and it has three times the questions. Why 1 on
references: the trial already shows a loss of 1, and a rule that is lost before it starts measures nothing.
That is stated here because it was known.

## What the outcomes mean

| Fresh | Golden | Decision | Reading |
|---|---|---|---|
| holds | holds | retire | meaning does the work of aliases |
| holds | fails | stay | the golden set may be flattering aliases; more fresh questions needed |
| fails | holds | stay | the golden set hides what aliases do |
| fails | fails | stay | aliases do work that dense retrieval and reranker do not |

## Parts

| File | What it does |
|---|---|
| `rag/eval/fresh_sample.py` | draws the passages, writes the folder for the writing agent |
| `eval/datasets/fresh.jsonl`, its README section | the questions, how they were made, what was skipped |
| `rag/retrieval/bm25.py` | `aliases=False` leaves them out; the default stays, so the app and Python still agree |
| `rag/eval/run_aliases.py` | the ranking without aliases, the pairs it needs |
| `rag/eval/aliases_check.py` | stages, rule, report; `make eval-aliases` |
| `pack.toml` | `fresh_set` under `[eval]`, as `linked_set` was: the switch, unnamed outside the measurement |

**Compute machine.** 30 vectors, and at most about 5,500 reranker scores (938 for the questions there are, up to
150 for each new one, since `make rerank` keeps two hybrids in two readings).

**Report.** `eval/reports/<date>-alias-retirement.md`: BM25, dense, hybrid and reranked, with and without, on both
sets; the golden set also split at q097; the rule step by step; every question gained and lost; how many
questions of each set hold a word that only an alias supplies; and sign tests.

**Tests.** BM25 without aliases equals BM25 on documents that have none; the parity with the app is
untouched; the draw is the same twice; the folder for the agent contains no alias; the checks of step 4;
each sentence of the rule, one number at a time; with `fresh_set` unnamed nothing more is needed.

## Consequences to accept

- **If aliases retire:** the Python search stops counting them and the committed scores change. They stay in the
  corpus files for the app until Phase 3. New documents need none. Earlier reports stay as they are.
- **If they stay:** ADR 0019 says for which questions they are needed, and a local model that writes them
  becomes the next candidate. Vectors and scores of the experiment are removed.

## Limits to state

- 30 questions show a large effect or none. Losing 1 of 30 can hide a true loss of several percent.
- The questions come from a model that plays a client, not from clients. It may know the same colloquial
  words as the author of the aliases, simply because both know German.
- One question per document says nothing about large documents in particular: the GoBD has 185 sections.
- The figures of BM25 and the hybrid were known when the rule was written.
