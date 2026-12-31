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

## Reading

Aliases stay. Without them the right document comes first for 18 of 30 fresh questions instead of 23, and
for 81 of 98 golden ones instead of 88. The hope was that dense retrieval, which compares meaning, would do
their work. It does a part of it.

**Which outcome.** The design named four before the measurement. This is the last one: both sets fail, so
"aliases do work that dense retrieval and reranker do not".

**What each stage makes up for**

By how many fewer questions have the right document first without aliases, at the same stage (lost minus gained):

| | BM25 | Hybrid | Reranked |
|---|---:|---:|---:|
| golden (98) | 22 | 9 | 7 |
| fresh (30) | 4 | 7 | 5 |

- **Golden:** dense retrieval and the reranker make up for two thirds of that difference: from 22 questions to 7.
- **Fresh:** the difference is larger in the hybrid than in BM25 alone. BM25 can get worse without losing a first
  place. For f02 the first passage of the right document falls from second to fifth. For f13 it stays first, but its lead shrinks:
  another document comes close, and the passage that answers falls from third to fourteenth. Both times the
  fusion then puts another document first.
- **On the fresh questions, dense retrieval alone (21) does better than the full ranking without aliases (18).**
  With aliases the full ranking leads (23). On the golden set it leads either way (88 and 81 against 67).
- **Dense retrieval was sometimes right by itself.** For 5 of the 13 lost questions it has the right document
  first (f05, f07, f13, q015, q024). In 4 of them, all but f13, BM25 without aliases puts another document first.
  The two scores are averaged, so it pulls the right passage down, and the reranker, averaged as well, does not lift
  it back. There an alias keeps BM25 from voting against a right passage.
- **In the other 8, dense retrieval does not have it first either.** In 7 of them an alias adds something the
  meaning alone did not find; q089 is the exception (see below).

**The words behind the losses**

- **The law avoids the word people use.** § 355 AO speaks of a "Verwaltungsakt", the client of a wrong
  "Steuerbescheid" they want to fight (f07). § 13b UStG never says "Umsatzsteuer" (f24, q024), § 109 AO never "mehr
  Zeit" (f02), § 147 AO never "Betriebsprüfung" (q105), § 7 EStG never "degressiv" (q101).
- **The tokenizer misses a form.** "Rechtsanwalt" and "Rechtsanwälte" have different stems, so § 3 StBerG
  matches the first only through its alias (f21). That is a gap in the tokenizer that an alias hides.
- **Not every loss is about its own aliases.** Neither E-Rechnung letter nor the GoBD has any, and q089 is lost
  between them: without aliases other documents score differently, and with them the scale of the fusion.

**The paragraphs tell a milder story on the fresh questions.** 5 lost, 3 gained. An alias belongs to a
document and counts for each of its paragraphs alike, so it cannot say which one is right. For f06 and f30 the
right document is first either way, and the right paragraph only without aliases.

**What a reader of 12 passages would notice.** Less than the first places suggest. In all 13 lost questions the
right document is still among the first 7 passages. Of the expected paragraphs, the first 12 hold 40 instead
of 39 on the fresh questions and 122 instead of 127 on the golden ones. What this means for answers is for the
generation eval (Phase 3) to say.

**Was the golden set flattering aliases?** It was the reason to write fresh questions. From q097 on, where one
session wrote both, BM25 falls from 14 to 5 of 14 without aliases, against 58 to 45 of 84 before: there it was.
But questions written without sight of any alias lose as well, 5 of 30 against 7 of 98. So the conclusion does not
rest on the golden set's own questions. The two sets do share some subjects (see "What to keep in mind").

**Chance.** On the fresh questions alone, 6 documents lost and 1 gained is not certain (p = 0.12), and 5 paragraphs
lost and 3 gained says nothing (p = 0.73). On the golden
ones, 7 lost and none gained is unlikely to be chance (p = 0.02). Both together, 13 lost and 1 gained, give
p = 0.002; that sum was not planned before the measurement.

**What was known beforehand.** The losses of BM25 and the hybrid on the golden set, and the hybrid's counts of
references. The rule was written with them in view. The reranked figures and everything about the fresh questions
were not known.

What to keep in mind:

- 30 fresh questions are few, and a model wrote them after reading the text. Their words are probably closer to
  the law than a client's, which would make aliases look less useful than they are.
- The fresh questions are not independent of the golden set in content: f07, f18 and f24 ask in other words what
  q106, q035 and q030 ask. It matters most for f07: the aliases of § 355 AO were written together with q106. Without
  these three, documents still fail (21 → 17), but paragraphs would hold (17 → 16). The result stands on the documents.
- "18 of 30 use a word only an alias supplies" counts word stems, among them everyday ones such as "lang", "darf"
  or "brauchen". It says how often an alias can speak, not how often it helps.
- Aliases are written by hand for 27 of 30 documents. That works at this size. Whether a model could write them
  was not measured.
- 30 vectors and 3,203 reranker scores were computed for this measurement and removed again; naming `fresh_set` in
  `pack.toml` and running `make embed rerank eval-aliases` brings them back.
