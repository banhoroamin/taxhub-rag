# 0016. Questions are not rewritten before the search

- Status: Accepted
- Date: 2026-12-23
- Roadmap: Phase 2, task 6

## Context

Clients do not speak the language of the law: they say "Smartphones", § 13b UStG says
"Mobilfunkgeräte". A language model can rewrite the question before the search. Three known ways
were compared: the question in legal terms (`legal`), a made-up paragraph that would answer it
(`hyde`), and the question asked in three other ways (`multi`).

Client questions should not leave the house (ADR 0004), so the model has to be a local one that fits
a graphics card with 8 GB.

## Decision

- **The question is searched as it was asked.** The ranking of ADR 0015 stays.
- The choice was made by a rule written before the measurement (`rag/eval/rewrite_check.py`,
  [report](../../eval/reports/2026-12-23-query-rewriting.md)): 3 more right paragraphs first, or 5 more
  expected paragraphs among the first 12, and nothing worse. No technique passed.
- **The experiment stays readable, not maintained.** Code, prompts, the 318 rewrites and the report are
  kept. Their vectors and scores are not, so a change to the corpus never needs them. `MAINTAINED` in
  `rag/rewrite/inputs.py` says how to measure again.

## Alternatives considered

| | Right paragraph first (of 98) | MRR | Expected paragraphs in first 12 (of 141) | Median time |
|---|---:|---:|---:|---:|
| Not rewritten | 74 | 0.836 | 127 | - |
| `legal` | 73 | 0.832 | 127 | 1.4 s |
| `hyde` | 73 | 0.835 | 131 | 3.7 s |
| `multi` | 73 | 0.834 | 131 | 2.3 s |

- **Keeping `multi` for its 4 extra paragraphs.** The rule asked for 5 and for no loss at the top.
  Moving the line after seeing the result would make the rule worthless.
- **Qwen 3.5 (9B) instead of Ministral 3 (8B).** Behind on the 12 trial questions
  ([report](../../eval/reports/2026-12-23-rewrite-model-trial.md)).
- **A larger hosted model.** Might do better, but client questions would leave the house.

## Consequences

- No language model before the search: nothing to wait for, and one thing less that can fail.
- Everyday words stay a known weakness for some questions. "Smartphones" still has § 13b Abs. 2
  third.
- `multi` brings more of the expected paragraphs into the 30 the reranker reads (138 of 141 against
  132), but not to the top. Expanding along the references between paragraphs (roadmap, task 7) aims
  at the same gap without a language model.
- Worth measuring again with a better local model, or if the reranker has to go.
