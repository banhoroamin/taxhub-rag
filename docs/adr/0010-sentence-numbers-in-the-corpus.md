# 0010. Sentence numbers are written into the corpus as superscripts

- Status: Accepted
- Date: 2026-12-06
- Roadmap: Phase 1, task 3 (structural chunking: `§` → `(1)` → `Satz`) and its pitfall
- Extends: [ADR 0008](0008-import-sources-to-markdown.md)

## Context

A lawyer cites a statute down to the sentence: "§ 19 Abs. 3 Satz 2 UStG". The corpus could not.
The four statutes copied from dejure.org printed sentence numbers as plain digits glued to the
first word ("1Ein", "2Der Verzicht"), which the tokenizer indexed as "1ein" and "2der". The nine
statutes imported from gesetze-im-internet.de had none: the official page numbers sentences only
in the EStG and inside list items (`<sup class="Rec">`), and the importer dropped them as noise
(ADR 0008).

Three ways to give every section its sentences:

- **Cut chunks at sentences.** A chunk per Satz. The chunking comparison
  (`eval/reports/2026-12-05-chunking-comparison.md`) already showed that smaller units cost
  document recall, and every golden span (`UStG-19#abs3`) would change.
- **Find sentences at index time.** Both corpus readers (Python and TypeScript) would need the
  same sentence splitter, kept in parity, and the reviewer would never see the result.
- **Write the numbers into the corpus.** The importer numbers sentences once; the corpus file
  shows them; both readers only read them back.

And a question of authority: dejure.org numbers every sentence, the official page does not. Which
one is right where they disagree?

## Decision

Sentence numbers are part of the corpus text, written as printed law writes them: superscript
digits glued to the sentence ("(3) ¹Ein Unternehmer … ²Der Verzicht …"). A paragraph with one
sentence has none. Numbers inside a list item belong to the item ("Nummer 5 Satz 2"); a line that
continues an item after a nested list is indented under it, as in Markdown.

- The HTML importer keeps the numbers the page prints (`sentence_class`) and numbers the rest with
  hand-written rules (`rag/ingest/sentences.py`): abbreviations, ordinals, brackets, lists. The
  language-specific parts (abbreviations, months, reference words) are pack data
  (`[chunking.sentences]`).
- Chunks stay Absätze. Each chunk lists where its sentences sit (`sentences` / `saetze`), read from
  the numbers; numbers that do not run 1, 2, 3 … are an ingestion error, in both readers.
- The official page decides the structure. dejure.org is the reference the rules are measured
  against (`tests/test_sentences.py`), and every disagreement is listed with its reason.

## Consequences

- A passage can be cited and highlighted at sentence level. Phase 3 decides how the model cites
  ("[UStG-19#abs3]" plus "Satz 2", or a sentence id); the data is there.
- Superscripts are not ASCII digits: both tokenizers split on them, so the words of a numbered
  sentence are indexed as they are written. The dejure copies lose their "1ein" tokens.
- A statute from a new source needs either printed numbers or the rules; the reference check
  shows how well the rules do before its numbers enter the corpus. On the six statutes numbered
  by the rules, 66 of 67 Absätze agree with dejure.org; the one difference is dejure's (§ 15
  Abs. 3 UStG, a sentence after a list that dejure counts inside the list).
- Golden key facts are quoted within a sentence and are unaffected. A key fact that spanned two
  sentences would now contain a superscript.
