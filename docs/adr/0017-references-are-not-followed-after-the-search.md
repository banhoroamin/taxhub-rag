# 0017. References are not followed after the search

- Status: Accepted
- Date: 2026-12-31
- Roadmap: Phase 2, task 7

## Context

Paragraphs of law point to each other: § 13b Abs. 5 UStG says who owes the tax "in den in Absatz 2
genannten Fällen". The idea of the *reference graph* is to take the best passages of the search and
add those they point to (`forward`), those that point to them (`backward`), or `both`.

Added passages cost places and characters. So the fair opponent is not today's 12 passages, but the
first 15 of the same ranking (`wider`): whoever adds three could also just read three more.

## Decision

- **Retrieval stays as it is.** No linked passages are added. The ranking of ADR 0015 stays.
- The choice was made by a rule written before the measurement (`rag/eval/graph_check.py`,
  [report](../../eval/reports/2026-12-31-reference-graph.md)): against `wider`, at least 3 more of the 24
  paragraphs of the linked questions and no golden one lost. No candidate passed.
- **The graph stays in the code, tested.** `rag/ingest/references.py` reads references,
  `rag/retrieval/graph.py` links the passages. Nothing calls them when a question is answered. They are meant for
  looking up a cited paragraph (Phase 4), and to measure again.
- **The 12 linked questions stay as a record.** Their vectors and scores do not, so a corpus change
  never needs them. `linked_set` in `pack.toml` says how to measure again.
- **References have two readers, on purpose.** The tokenizer's makes tokens for matching and has to equal
  the app's TypeScript; the graph's resolves "Absatz 2" or "der Abgabenordnung" to one passage.

## Alternatives considered

15 passages each, except today's 12:

| | Golden paragraphs (of 141) | Linked paragraphs (of 24) | Characters |
|---|---:|---:|---:|
| Today, 12 passages | 127 | 20 | 15,624 |
| `wider` | 131 | 21 | 18,632 |
| `forward` | 128 | 21 | 19,087 |
| `backward` | 132 | 21 | 18,641 |
| `both` | 131 | 22 | 18,796 |

- **Keeping `backward` or `both` for their one extra paragraph.** One paragraph can be chance, the
  links that brought it have little to do with the question, and backward links multiply with every law
  added ([growth report](../../eval/reports/2026-12-30-reference-growth.md)).
- **Following more than the first 3, or more than one step.** Not tried after seeing the result.
- **A graph written by a language model (GraphRAG).** The law already writes its links down; reading them
  needs no model and can be checked.

## Consequences

- Nothing is added to the request: no passage without a rank that explains it.
- The rule left little room: `wider` already finds 21 of the 24 paragraphs. The result says that the
  graph is rarely needed on this corpus, not that it never helps. Measure again when the corpus grows.
- A new law in the corpus needs its line under `[references]` in `pack.toml`, or its references are
  counted as unknown.
- The graph also counts what is cited but not in the corpus. § 146 AO comes first, cited by 27
  passages: a list of what to add next.
