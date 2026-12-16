# Python port of the German tokenizer — design

- Date: 2026-12-12
- Roadmap: Phase 2, task 1 (first of two PRs; the BM25 index follows in its own PR)
- Branch: `phase-2/tokenizer`
- Amended 2026-12-16: general German (folding, stopwords, suffixes, linking morphemes) is in
  `rag/lang/de.py`, not in the pack, as ADR 0007 point 4 already decided. The pack names its
  language and keeps the tax words. Where the text below says otherwise, this line wins.

## Intent

Phase 2 builds hybrid retrieval (BM25 + dense) in the Python service. BM25 there needs the same
tokens the TypeScript app uses today, or the eval scores one retriever while the app runs
another. This PR ports `apps/web/lib/german.ts` to Python and proves, by a parity test, that both
produce identical tokens. No retrieval behaviour changes; no eval report is needed because no
ranking changes (rule 3 applies to the BM25 PR, which must reproduce the TypeScript report).

## Goals

- `tokenize(text)` in Python returns exactly what `tokenisieren(text)` returns in TypeScript, for
  every golden question and for every text BM25 indexes (chunk text; title + citation + work;
  aliases).
- The cases of `apps/web/scripts/test-german.ts` pass in Python as pytest cases.
- The core stays domain-agnostic (ADR 0007): all German and tax vocabulary lives in
  `services/rag/domains/steuer/pack.toml`.

Non-goals: BM25 itself; changing any tokenizer rule (a defect found by the parity test is
reported and fixed in its own measured change, not here); touching the web app's behaviour.

Anti-goal: a port that is "nearly" equal. One token of difference changes BM25 scores; the
parity test is exact.

## Approach

Picked by the owner: two PRs, tokenizer first, BM25 second.

Considered and dropped for the tokenizer itself:
- *Hard-code the lists in Python*: simplest, but puts tax vocabulary (compound lexicon, law
  abbreviations, "bitte"/"frage" stopwords) into the core, against ADR 0007.
- *Generate Python from TypeScript*: no drift, but unreadable and against the project's
  "hand-written core algorithms" rule.

Chosen: the algorithm in the core, the vocabulary in the pack, mirrored by hand in `german.ts`
(as `MARKER` already is), with drift caught by tests.

## Design

**Core module** `services/rag/rag/retrieval/tokenizer.py`: `fold`, `stem`, `split_compound`,
`references`, `join_amounts`, `tokenize`, each a direct port of its TypeScript twin, configured by
a `TokenizerRules` object built from the pack.

**Pack** (`[tokenizer]` in `pack.toml`), everything language- or domain-specific:
- `folding` (ä→ae, ö→oe, ü→ue, ß→ss)
- `stopwords` (stored as written; folded at load, as in TypeScript)
- `suffixes`: ordered stemming steps, each a minimum length and its suffixes
- `compounds` (today's `BAUSTEINE`) and `linking_morphemes` (`es`, `en`, `s`, `n`)
- `law_abbreviations` for reference tokens (`estg`, `ustg`, `ao`, `hgb`, `gewstg`, `kstg`)
- `amount_blockers`: the words after which a number is a reference, not an amount
  (`absatz`, `abs.`, `satz`, `nummer`, `nr.`, `buchstabe`)

**One known porting trap.** The amount regex uses a variable-width lookbehind
(`(?<!(?:absatz|abs\.|…)\s)`), which Python's `re` rejects. Python finds candidate amounts with
the rest of the pattern and checks the preceding text in code, retrying from the next character
when blocked — the same semantics as JavaScript's regex engine. Digits are matched as `[0-9]`,
not `\d` (Python's `\d` is Unicode), while `\s` keeps its Unicode meaning (JavaScript's `\s`
matches no-break spaces too).

**Parity fixture.** A new script `apps/web/scripts/export-tokens.ts` (`npm run export:tokens`)
writes `services/rag/tests/fixtures/tokens-ts.json`: the tokenizer's vocabulary lists as
TypeScript holds them, and each input text with its tokens. The fixture is committed, like
`corpus.json`. Tests:
- `test_tokenizer_parity.py`: pack lists equal the TypeScript lists; every fixture text gives the
  same tokens in Python.
- `test_tokenizer.py`: the `test-german.ts` cases.
- CI's web job regenerates the fixture and fails on `git diff --exit-code`, so it can never go
  stale.

## Left to the builder

Exact TOML shape of `suffixes`; names of helper functions; whether `TokenizerRules` lives in
`domain.py` (as `SentenceRules` does) — default yes. The learning notebook gets the concepts
(tokenisation, stemming, parity test) after the PR.
