# Closing Phase 2: exact references, visibility, latency

- Date: 2027-01-01
- Roadmap: Phase 2, exit criteria
- Approved by the owner in conversation (plan, reference fix, latency method A)

## Visibility

Every retriever but one already has a test that no client question of the golden set gets an internal passage:
BM25, dense, hybrid, reranked, rewriting, graph, windows. Chroma was only tested on a small made-up pack; the final review
noticed, and the golden set was added. The criterion is ticked with the names of the tests.

## Exact references

**Today.** All 4 `exact_ref` golden cases have the right paragraph first. Of the 168 generated questions ("Was
regelt § 14 Abs. 1 UStG?"), 6 have a letter of the tax authority first that only cites the paragraph:
§ 14 Abs. 1 to 4 UStG, § 147 Abs. 2 and 6 AO. `citing()` (ADR 0014) follows BM25's best passage, and a letter
that repeats a reference can score higher than the paragraph itself.

**Change.** A passage that *is* the paragraph comes before one that mentions it. "Is" means: the passage's own
citation contains every reference that BM25's best passage matched. If there is such a passage among BM25's
candidates, the best-placed one takes the part BM25's best passage plays today; otherwise nothing changes. The
citation is read by the same tokenizer, so the core learns nothing about tax law.

*Added after the first measurement.* The change above gave 168 documents and 166 Absätze of 168. In the last two
(§ 4 Abs. 5 and § 6 Abs. 1 EStG, very long ones) BM25's best passage is a shorter Absatz of the same paragraph.
So among passages that *are* the paragraph, the one whose citation matches most references of the question is
taken, not the best-placed one. Judged by the same rule.

*Added after the final review.* The rule looks at everything BM25 found, not only at the 50 passages that are fused
("§ 14 UStG" has its own text below them), and a passage is not the paragraph if the question names another law.
Judged by the same rule.

BM25 itself does not change: it must rank like the app's.

**Approaches.** (1) This one. (2) A higher weight for the citation in BM25: changes every score and the app's
ranking too. (3) Prefer the tier `gesetz`: a domain rule in the core, and wrong for a letter asked for by its own
number.

**Rule, fixed before measuring.** On today's ranking (`header-header-averaged-cited`), compared with the figures in
`eval/reports/2027-01-01-alias-retirement.md` (rows `with`), the change is kept if

1. more of the 168 questions have the right document first, and
2. none of these is lower: `exact_ref` cases, right Absatz among the 168, questions naming the section, and on
   the golden set documents first, paragraphs first, expected paragraphs in the first 12.

Otherwise it is taken out and the result written down.

## Latency

**What is measured.** For each golden question, one at a time, after one untimed warm-up, three rounds; the
question's time is the median of its rounds. The language model that rewrites runs once: a round takes minutes.
The report gives median and 95th percentile over the questions.

**Method A, chosen by the owner.** Models are timed on the compute machine, searching on the laptop, and the parts
are added *per question* before taking the percentiles, because percentiles cannot be added. The report names
both machines. Searching takes about a millisecond, the reranker over 300: where it runs hardly changes the sum.
Method B, everything on the compute machine, needs the repository there, which ADR 0012 avoids.

**Rows and their parts.**

| Row | Parts |
|---|---|
| BM25 | search |
| Dense | question to vector, search |
| Hybrid | question to vector, search |
| Hybrid + rerank | hybrid, reranker on 30 passages |
| + query rewriting (`hyde`) | rewrite, two vectors, two searches, reranker on 30 |
| + graph (`both`) | hybrid + rerank, following references |
| + windows (`documents`) | hybrid + rerank, and the same again on windows |

Hybrid + rerank without aliases takes the same steps as with them and gets no row of its own.

Not included: the network, loading the models, the answer itself.

**Also in this session:** document Recall@5, MRR and nDCG@10 with rewriting, missing in the roadmap's table. Rewriting and windows
were dropped, so their vectors and scores are computed again for the measurement and removed afterwards.

Latency decides nothing here. It is a figure to know before Phase 3 adds the language model.
