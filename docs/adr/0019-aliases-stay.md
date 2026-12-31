# 0019. Hand-written aliases stay

- Status: Accepted
- Date: 2027-01-01
- Roadmap: Phase 2, task 10

## Context

An *alias* is a word written by hand into the front-matter of a document because clients use it and the law
does not: § 19 UStG never says "Kleinunternehmerregelung". There are 263, for 27 of 30 documents. Only BM25
reads them, each counted 3 times; they were never embedded, and the reranker never sees them.

They cost work with every new document, and they do not scale. ADR 0003 kept them "until an eval shows dense
retrieval makes them redundant". This is that eval.

The golden set could not decide alone: some of its questions were written by the session that wrote the aliases.
So 30 fresh questions were written by an agent that had seen neither, on passages picked by chance, and labelled
by two others ([how](../../eval/datasets/README.md#the-fresh-questions)). The owner accepted them before any search ran.

## Decision

- **Aliases stay**, in BM25 only, with the same weight. The ranking of ADR 0015 is unchanged.
- **A new document still gets aliases by hand**: the words a client would use and the text does not have. The
  exception is a document with very many sections (ADR 0009).
- The choice was made by a rule written before the fresh questions existed (`rag/eval/aliases_check.py`,
  [report](../../eval/reports/2027-01-01-alias-retirement.md)). Aliases retire only if, without them, no reference count is lower by more
  than 1, on the fresh questions nothing lower by more than 1, on the golden ones by more than 3. References
  hold, both sets of questions fail.
- **The measurement stays in the code, switched off.** Naming `fresh_set` in `pack.toml` switches it on.

## Alternatives considered

Today's ranking, with and without aliases:

| | Document first | Paragraph first | Expected paragraphs in first 12 |
|---|---:|---:|---:|
| Golden, with (98 questions) | 88 | 74 | 127 of 141 |
| Golden, without | 81 | 67 | 122 of 141 |
| Fresh, with (30 questions) | 23 | 19 | 39 of 49 |
| Fresh, without | 18 | 17 | 40 of 49 |

- **Retiring them**, because the first 12 passages hold nearly as many expected paragraphs. First places
  fall in both sets, and on the golden set the first 12 lose 5 expected paragraphs where the rule allows 3. To look at again when the generation eval (Phase 3) shows
  what the order of passages does to answers.
- **Removing only those that did not help here.** That would fit the aliases to 128 questions.
- **Letting a model write them, or embedding them.** Not measured. The first is the obvious next step if the corpus
  grows beyond what can be done by hand.

## Consequences

- The work per document stays. So does the risk ADR 0009 measured: aliases of a long document count for each of
  its sections, so those with many sections get none.
- An alias can hide a gap of the tokenizer: "Rechtsanwalt" and "Rechtsanwälte" have different stems, and only an
  alias joins them for § 3 StBerG.
- Whoever writes aliases must not write the questions that test them. `fresh.jsonl` has now been seen; a new
  decision about aliases needs new questions, made with `rag/eval/fresh_sample.py`.
- The result holds for this corpus, this embedding model and 128 questions. Three fresh questions share their
  subject with golden ones; without them the documents still fail.
