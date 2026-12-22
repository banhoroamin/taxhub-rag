# Reranker: reading question and passage together

- Date: 2026-12-22
- Roadmap: Phase 2, task 5
- ADRs: 0003 (hits stay explainable), 0006 (visibility before ranking), 0007 (core and domain
  pack), 0012 (models run on the compute machine), 0014 (the fusion this starts from, to be measured
  again here); a new one, 0015, records the choice made here

## Intent

The hybrid finds the right paragraph but does not always put it first. BM25 and dense retrieval judge
question and passage separately. A *cross-encoder* reads both together and gives one score: more
precise, too slow for all 475 passages, so it reads only the best 30 of the hybrid.

What it can gain at most (hybrid `scores-text-cited`, 98 answerable golden questions):

| Right paragraph is | Questions |
|---|---:|
| first today | 65 |
| among the first 6 | 89 |
| among the first 12 | 93 |
| among the first 30 | 96 |

For q045 and q091 it is not among the 30: no reordering can help. The two known failures are within
reach (q027 "Smartphones": third; q026 building cleaning: seventh).

## Goals

- The hybrid's best 30 passages, reordered by `BAAI/bge-reranker-v2-m3` (Apache 2.0, run by us).
- One way of using its score, chosen by a rule fixed before the measurement.
- Every hit still shows what BM25 and dense retrieval said, plus the reranker's score and the place
  it had before.
- The measurement can be repeated without the compute machine or the model.

## Non-goals

- Changing the app, or serving live questions: both need the Python service.
- A refusal threshold on the reranker's score. Coverage is judged by the model (ADR 0003, roadmap
  Phase 3), however tempting this score looks.
- Fine-tuning the reranker, comparing several models, or tuning the depth of 30.
- Deciding that the answering model gets 6 passages instead of 12. This task reports what 6 would
  lose; the change needs a generation eval.

## Approaches

- **A. The reranker alone decides the order.** Nothing to set, easy to explain. It may lose exact
  references, as dense retrieval did.
- **B. Its score averaged with the fused one.** More cautious; one more setting, and an order that is
  harder to explain.
- **C. A hosted reranking API.** Nothing to run, but questions leave the house: against ADR 0004.

Picked by the owner: A first, with and without the reference rule of ADR 0014; B only if A fails.

## Candidates

Two choices, so four candidates, from the simplest:

- **Where the 30 come from:** the hybrid on section text (today's choice) or on citation, title and
  text (`header`). Both with the reference rule.
- **What the reranker reads:** the section text, or citation, title and text. "(3) Der Unternehmer
  kann ..." does not say which law it is from.

Order: text/text, text/header, header/text, header/header (30 from / reads).

## The rule

The reference is today's hybrid, `scores-text-cited`, measured in the same run.

1. **No loss on references.** At least as many right ones first as the hybrid on each of these:
   - the 4 `exact_ref` golden cases (document);
   - the 168 probe questions, "Was regelt § 19 Abs. 3 UStG?" (document, and paragraph);
   - the 59 golden questions with the section named and the Absatz left out, "... (§ 19 UStG)"
     (paragraph).
2. **Worth a second model.** The right paragraph first for at least 3 more golden questions than the
   hybrid, and neither span MRR nor the share of expected paragraphs among the first 6 is lower.
3. **Simplest first.** Among those left, a later candidate replaces the current one only with at least
   3 more right paragraphs first, and a span MRR that is not lower.
4. **None left:** the same four with the reference rule, steps 1 to 3 again.
5. **Still none:** the same four with B and the reference rule, steps 1 to 3 again.
6. **Still none:** the hybrid stays as it is, and the report says why.

No reranker has been run on these questions. Only the table above has been looked at.

## Design

**Reranking** (`rag/retrieval/rerank.py`, domain-neutral). Takes the hybrid's hits and one score per
passage, returns them in the new order.

- The hybrid filters by audience before ranking, so an internal passage never reaches the reranker
  on a client's question.
- Equal scores keep the hybrid's order.
- Reference rule: when the hybrid's first passage is there because it matches a cited paragraph, the
  first place goes to a passage of the same document that matches the same reference. If several do,
  the reranker chooses among them.
- B: both scores stretched to 0 to 1 within the 30, as in ADR 0014, then averaged with equal weight.
- Without scores (model not reachable) the hybrid's order is returned unchanged, and says so. The
  service will need it.

**Scores are computed once and committed,** like the vectors (ADR 0012).

- A script that runs alone on the compute machine takes question and passage pairs and returns one
  number each. It reuses the existing connection code.
- The key of a score covers the model, its exact revision, the question and the text read.
- Raw scores are stored. Squeezed into 0 to 1, clear matches would all round to the same number.
- A pair longer than the model's limit of 8,192 tokens is an error, never cut silently: 15 sections
  have more than 2,000 characters, the longest 15,662.
- About 336 questions, their 30 passages from both hybrids, in both readings: some 24,000 pairs and
  about 1 MB in git.
- `make rerank` computes only missing pairs. A test fails when a needed one is missing and names the
  command.

**The 59 section-named questions get real vectors.** So far dense retrieval used the vector of the
original question. The hybrid's 50 of 59 is therefore measured again, and may change.

**Time.** The script also times single questions with their 30 passages on the compute machine, after
a warm-up: median and 95th percentile.

**Report.** `make eval-rerank` writes the comparison, the rule step by step, every question gained
and lost against the hybrid, the share of expected paragraphs in the first 6 against 12, the size of
the text sent, the demo questions and q026/q027, and the time. The hand-written reading survives a
second run. The chosen candidate also gets the standard retrieval report.

**Tests.** Reordering, ties, the reference rule and B on small examples worked out by hand; missing
scores; no internal passage for any client question; the rule of choice, step by step; a changed text
or question asks for a new score; the key formula is the same on both machines.

**Records.** ADR 0015 (model, use of the score, result), ADR 0014 updated, roadmap, `CLAUDE.md`,
READMEs, and the private notebook.

## Consequence to accept

The needed pairs depend on the hybrid's 30. Any change to the corpus, the tokenizer or the fusion moves
some passages in or out of them, so it needs `make rerank` on the compute machine before CI passes,
after `make embed`. For the experiments that follow (query rewriting, aliases) this is one short run
each.

## Limits to state

98 questions and one corpus: one or two questions are noise. The probe and the section-named questions
are generated, so they measure references, not quality. Time on one graphics card says nothing about
the server that will run the service.
