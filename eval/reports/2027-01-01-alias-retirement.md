# Can hand-written aliases retire? 2027-01-01

Aliases are words written by hand into a document because people use them and the text may not. `with`: today's ranking, `header-header-averaged-cited`. BM25, which counts an alias 3 times, and dense retrieval are fused, and a reranker reorders the best 30. `without`: the same on a BM25 that leaves aliases out of its scores and of its word statistics; the reranker reads the best 30 found that way. Aliases were never embedded and the reranker never reads them, so nothing else differs. 98 golden and 30 fresh answerable questions; the author of the fresh ones never saw an alias. References are asked for as well: 168 generated questions that ask for a paragraph by its number, and 59 golden questions with the section named. Produced by `make eval-aliases`.

## The stages

Answerable questions with the right document first, and with the right paragraph first; in brackets, how many there are. The golden set is also split at q097: from there on, one session wrote both the questions and the aliases.

| Questions | Stage | Document, `with` | `without` | Paragraph, `with` | `without` |
|---|---|---:|---:|---:|---:|
| golden (98) | BM25 | 72 | 50 | 34 | 30 |
| golden (98) | dense | 67 | 67 | 56 | 56 |
| golden (98) | hybrid | 80 | 71 | 63 | 53 |
| golden (98) | reranked | 88 | 81 | 74 | 67 |
| golden before q097 (84) | BM25 | 58 | 45 | 30 | 27 |
| golden before q097 (84) | dense | 57 | 57 | 46 | 46 |
| golden before q097 (84) | hybrid | 66 | 63 | 49 | 47 |
| golden before q097 (84) | reranked | 74 | 69 | 60 | 55 |
| golden from q097 on (14) | BM25 | 14 | 5 | 4 | 3 |
| golden from q097 on (14) | dense | 10 | 10 | 10 | 10 |
| golden from q097 on (14) | hybrid | 14 | 8 | 14 | 6 |
| golden from q097 on (14) | reranked | 14 | 12 | 14 | 12 |
| fresh (30) | BM25 | 16 | 12 | 9 | 8 |
| fresh (30) | dense | 21 | 21 | 18 | 18 |
| fresh (30) | hybrid | 21 | 14 | 18 | 13 |
| fresh (30) | reranked | 23 | 18 | 19 | 17 |

## Words that only an alias supplies

Answerable questions with a word that stands in the aliases of a right document and nowhere in its text, title or citation. Words are compared as BM25 compares them, by stem and by the parts of a compound.

- golden: 48 of 98
- golden before q097: 37 of 84
- golden from q097 on: 11 of 14
- fresh: 18 of 30

## The reranked rankings

Counts are questions with the right one first, unless the column says otherwise.

Golden questions and references:

| | Document (of 98) | Paragraph (of 98) | Paragraph MRR | Expected paragraphs in first 6 (of 141) | in first 12 | `exact_ref` (of 4) | Probe document (of 168) | Probe paragraph (of 168) | Section named, paragraph (of 59) | Characters in 6 | in 12 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `with` | 88 | 74 | 0.836 | 120 | 127 | 4 | 162 | 160 | 55 | 8,657 | 15,624 |
| `without` | 81 | 67 | 0.773 | 110 | 122 | 4 | 163 | 159 | 54 | 9,022 | 16,138 |

Fresh questions:

| | Document (of 30) | Paragraph (of 30) | Paragraph MRR | Expected paragraphs in first 6 (of 49) | in first 12 | Characters in 6 | in 12 |
|---|---:|---:|---:|---:|---:|---:|---:|
| `with` | 23 | 19 | 0.759 | 36 | 39 | 10,303 | 17,244 |
| `without` | 18 | 17 | 0.712 | 35 | 40 | 11,464 | 18,714 |

## The rule, applied

Fixed before the fresh questions existed. Already known, with and without aliases: how often BM25 and the hybrid put the right document and the right paragraph first on the golden set, and the hybrid's reference counts. Two of these were lower by 1 without aliases, so references may lose 1: a rule that is lost before it starts measures nothing.

Aliases retire from the Python search if all of this holds, `without` against `with`:

1. References: none of the four reference counts is lower by more than 1.
2. Fresh questions: the right document first, the right paragraph first, and the expected paragraphs among the first 12 are each lower by at most 1.
3. Golden questions: the same three are each lower by at most 3.
4. Otherwise aliases stay. They cost nothing when a question is answered, so doubt speaks for them.

Each number `with` → `without`:

- References hold: exact references: 4 → 4, probe documents: 162 → 163, probe paragraphs: 160 → 159, section named: 55 → 54. Each may be lower by at most 1.
- Fresh questions fail: documents first: 23 → 18, paragraphs first: 19 → 17, expected paragraphs in first 12: 39 → 40. Each may be lower by at most 1. Lost too much: documents first: 18 instead of 23; paragraphs first: 17 instead of 19.
- Golden questions fail: documents first: 88 → 81, paragraphs first: 74 → 67, expected paragraphs in first 12: 127 → 122. Each may be lower by at most 3. Lost too much: documents first: 81 instead of 88; paragraphs first: 67 instead of 74; expected paragraphs in first 12: 122 instead of 127.
- What the design, written before the measurement, says when the fresh questions fail and the golden ones fail: "aliases do work that dense retrieval and reranker do not".

**Aliases stay.**

## Golden questions gained and lost

Gained: right first `without` aliases and not `with` them. Lost: the other way round. The sign test says how often chance alone would give a difference at least this large, if a changed question were as likely to gain as to lose.

- Document gained (0): none
- Document lost (7): q011, q015, q024, q026, q089, q101, q105
- Paragraph gained (0): none
- Paragraph lost (7): q011, q015, q024, q026, q076, q101, q105
- Sign test: p = 0.02 for the document, p = 0.02 for the paragraph

## Fresh questions gained and lost

Gained: right first `without` aliases and not `with` them. Lost: the other way round. The sign test says how often chance alone would give a difference at least this large, if a changed question were as likely to gain as to lose.

- Document gained (1): f18
- Document lost (6): f02, f05, f07, f13, f21, f24
- Paragraph gained (3): f06, f18, f30
- Paragraph lost (5): f02, f05, f07, f21, f24
- Sign test: p = 0.12 for the document, p = 0.73 for the paragraph
