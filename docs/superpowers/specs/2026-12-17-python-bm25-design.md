# BM25 in Python — design

- Date: 2026-12-17
- Roadmap: Phase 2, task 1 (second of two PRs; the tokenizer was the first)
- Branch: `phase-2/bm25`
- Corrected after review, 2026-12-19: the cost of approach 1 was understated here. Internal
  documents can also change the order of public passages, not only their scores. Measured in
  `eval/reports/2026-12-19-retrieval-bm25-py.md`.

## Intent

The Python service scores rankings today but cannot produce any. Hybrid retrieval (task 4) fuses a
BM25 ranking with a dense one, so the service needs its own BM25. This PR ports
`apps/web/lib/bm25.ts` and proves it ranks the golden questions exactly as the app does. It then
adds what the TypeScript version lacks: the visibility filter (ADR 0006) and an explanation of each
score (ADR 0003).

## Goals

- Unfiltered, Python returns the same chunk ids in the same order as TypeScript for every golden
  question (top 25), with scores equal to within 1e-9.
- A client search returns no internal passage, on the whole golden set (Phase 2 exit criterion, for
  this leg).
- Every hit says which query tokens matched and how much each contributed; the contributions add up
  to the score.
- A committed report compares the app's BM25 with the filtered Python one (rule 3).

Non-goals: changing any weight or rule ("§ 19 Absatz 3 UStG" gets its own PR); changing the app,
which keeps its TypeScript BM25, unfiltered, until the service replaces it; an HTTP API; the app's
`normalisieren()`, which only its route uses.

## Approaches

How a client search is kept away from internal passages:

1. **Skip hidden chunks before scoring, one index** (proposed). Word statistics (IDF, average
   length) come from all chunks. Scores stay those of the app, so the effect of the filter can be
   measured on its own. Cost: an internal document slightly shifts the scores of public passages. No
   text, id or citation crosses over, only that shift.
2. **One index per audience.** No influence at all from internal documents. Cost: two indexes to
   keep in sync, and client scores that differ from the app's for two reasons at once.
3. **Rank everything, then drop hidden passages.** Rejected by ADR 0006, and internal passages
   would use up places in the top 25.

Should the filter wait for a PR of its own? Proposed: no. A search function that can be called
without saying who is asking is the mistake ADR 0006 wants to rule out, so it is part of the
interface from the start. The two effects stay separate because they are two runs: parity first,
then the filter.

## Design

**Core module** `services/rag/rag/retrieval/bm25.py`, hand-written and commented, formula included:

- `BM25Index(chunks, tokenizer)`, built from the Python chunker (already parity-tested), not from
  `corpus.json`.
- `search(question, visible, top=25) -> list[Hit]`. `visible` is the set of visibilities the caller
  may see. It has no default, and an empty set returns nothing.
- `Hit`: the chunk, its score, and the contribution of each matched token.
- Constants as in TypeScript: k1 = 1.4, b = 0.72, title × 2, aliases × 3. They stay in the core;
  the pack gets a setting only when it needs one (ADR 0007).

**Porting traps**
- Python's `sum()` on floats corrects rounding errors since 3.12; JavaScript's `+=` does not. Scores
  are added in a plain loop, in the same order.
- A word repeated in the question counts each time, as in TypeScript.
- Equal scores keep corpus order: both sorts are stable.

**Parity fixture.** `npm run export:parity` replaces `export:tokens` and writes both fixtures:
`tokens-ts.json` and the new `rankings-ts.json` (top 25 per golden question, unrounded scores). One
command to run after a corpus or tokenizer change; CI checks both files are current.

**Eval.** `python -m rag.eval.run_bm25` writes two runs in the existing format:
- `bm25-py-unfiltered`: every visibility, for comparison with `bm25-ts`;
- `bm25-py`: each case searched as its `audience` (client: public; staff: public and internal).

`make eval-retrieval` and CI score `bm25-py` with the other two as baselines. The report's fixed
sentences saying that nothing filters by audience yet are corrected.

**Tests**
- `test_bm25_parity.py`: ids, order and scores against the fixture.
- `test_bm25.py`, on small hand-made chunks: one score worked out by hand, a rare word outweighs a
  common one, aliases and titles count more than text, contributions add up to the score, empty
  question, empty index, hidden chunks never returned.
- On the real corpus: no client case of the golden set gets an internal chunk.

## Left to the builder

Names of helpers; the JSON layout of the fixture. `CLAUDE.md`, the roadmap and the learning
notebook are updated at the end.
