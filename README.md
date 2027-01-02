# TaxHub — a grounded RAG assistant for German tax law

A retrieval-augmented generation (RAG) system for German tax firms (*Steuerkanzleien*). It takes a
client request, retrieves the relevant statute and firm rules, and answers **only** from them — with
citations that are validated server-side — or **refuses and escalates** when the sources do not
cover the question.

This repository is an AI-engineering portfolio project, built in the open and measured at every
step: every retrieval or generation change ships with a before/after evaluation report.

> **Origin.** TaxHub began as a 2-hour company-building case study. That submitted version is
> frozen at tag [`case-study-v1`](https://github.com/banhoroamin/taxhub-rag/tree/case-study-v1), with its live demo at
> <https://taxhub-mvp-sigma.vercel.app> and the original business write-up in
> [banhoroamin/taxhub-mvp](https://github.com/banhoroamin/taxhub-mvp).

---

## Why this domain is a good RAG test

- **Exact references matter.** "§ 13b Abs. 2 Nr. 10 UStG" or "25.000 Euro" must be matched exactly;
  pure semantic search is weak at this.
- **Paraphrase matters too.** Clients say *"Papiere behalten"*, the statute says
  *"Aufbewahrung von Unterlagen"*; pure keyword search misses it.
- **German compounds** (*Umsatzsteuervoranmeldungsfrist*) break naive tokenisation.
- **The law changes.** The small-business threshold moved from €22,000 to €25,000 on 2025-01-01;
  a model answering from memory gets it wrong.
- **Wrong answers are a liability.** Tax advice is regulated, so refusing is a feature (see
  [Berufsrecht](#berufsrecht-why-refusal-is-architecture)).

## What it does today

```mermaid
flowchart LR
    Q[Client request<br/>free German text] --> W[Next.js page]
    W --> S[RAG service: filter by profile,<br/>BM25 + vectors, reranker]
    S -->|best 6 sections| L[Local model:<br/>claims with source ids]
    L --> V{Code checks<br/>the sources}
    V -->|id not given| X[Removed and<br/>shown in the UI]
    V -->|a claim is left| A[Claims, each opens<br/>its paragraph]
    V -->|none left| E[Refusal and<br/>escalation]
    W -.->|service off| F[Passages only,<br/>nothing asserted]
```

1. **Retrieval:** BM25 and local embeddings fused, reordered by a local reranker. The index holds sections: one chunk per
   Absatz of a statute (`UStG-19#abs3`, cited "§ 19 Abs. 3 UStG"). Internal sections are left out before the ranking unless the
   caller has the staff key.
2. **Generation:** a local model (Qwen 3.5 9B through Ollama) fills in a form: claims, each with the ids of its sources.
3. **Citation validation:** a source the model was not given is removed *and surfaced in the UI*; a claim without a source is
   removed too.
4. **Refusal:** no claim left means no answer. The request is escalated.
5. **Source panel:** a click opens the whole paragraph, with the cited Absatz highlighted.
6. **Fallback:** without the reranker, the vectors, the language model or the whole service, what is left still shows passages and
   never asserts an answer.

**Known weakness:** an existing source does not prove a sentence. On the golden set 4 of 36 questions to refuse were answered, and
the first example of the page gets a wrong answer with the right paragraph under it
([ADR 0023](docs/adr/0023-the-page-asks-the-service.md)). The page says so above every answer; checking each claim is the next step.

## Where it is going

The target architecture adds structure-aware chunking, local embeddings, a vector store, hybrid
retrieval with rank fusion, a reranker, claim-level grounding checks, a conversational interface and
LLMOps. The Python service takes over the RAG core; Next.js becomes the UI only.

```mermaid
flowchart LR
    UI[Next.js UI] --> API[FastAPI RAG service]
    API --> BM[BM25]
    API --> DN[Dense: bge-m3<br/>+ Chroma]
    BM --> F[Rank fusion RRF]
    DN --> F
    F --> RR[Cross-encoder<br/>reranker]
    RR --> G[Grounded generation<br/>+ claim verification]
    G --> UI
    EV[Eval harness<br/>golden set, CI] -.-> API
```

Full plan, decisions and exit criteria: [`docs/ROADMAP.md`](docs/ROADMAP.md).

| Phase | Scope | Status |
|---|---|---|
| 0 | Evaluation baseline, Python core skeleton, CI | done |
| 1 | Ingestion and structure-aware chunking | in progress |
| 2 | Dense, hybrid and reranked retrieval | — |
| 3 | Grounded generation and claim verification | — |
| 4 | From intake form to conversational assistant | — |
| 5 | Evaluation, safety and red-teaming | — |
| 6 | Production readiness (observability, cost, deployment) | — |
| 7 | Portfolio packaging | — |

## Evaluation

Quality is measured against a golden set,
[`eval/datasets/golden.jsonl`](eval/datasets/golden.jsonl): 96 questions covering
answerable, exact-reference, multi-hop, false-premise, out-of-corpus, prompt-injection and leak
cases (a client asking for internal firm procedure), labelled at document and paragraph level and
by audience (client or staff). How it was reviewed is written down in
[`eval/datasets/README.md`](eval/datasets/README.md): drafted with AI help, one independent model
review (38 cases corrected), every cited paragraph checked against the corpus and every statute
against the official text, and a human spot check of the 10 riskiest cases. The 18 cases added
with the corpus expansion and the GoBD were reviewed by the owner on a sheet showing each case
next to the passages it cites. The 11 cases added or changed with the E-Rechnung letters were
reviewed the same way.

Current baseline (BM25 over structural chunks, 30 documents and 474 sections, 98 graded
questions, all reviewed, [full report](eval/reports/2026-12-11-retrieval-bm25-ts-labels-147.md)):

| | Hit@1 | Hit@3 | MRR | nDCG@10 |
|---|---|---|---|---|
| BM25 in the app | 0.714 | 0.918 | 0.818 | 0.843 |
| BM25 in Python, filtered by audience | **0.735** | 0.918 | **0.830** | 0.852 |
| Random ranking | 0.039 | 0.115 | — | — |

The Python service now has its own BM25
([report](eval/reports/2026-12-19-retrieval-bm25-py.md)). Unfiltered, it ranks every golden question
exactly as the app does. Searching each question as its audience removes internal firm passages from
client results: 25% of client questions had one among the 12 candidates, now none. The app switches
over when the service replaces its TypeScript index.

The corpus reached 30 sources with ten statutes: tax rates, the EU Kleinunternehmer procedure,
depreciation, deadlines, retention, objections, and the StBerG sections that say who may give
tax advice (the law behind the refusal path). On the 84 earlier questions the new documents
cost two first places net (Hit@1 0.690 → 0.667), the pattern of every expansion so far. The
fourteen new questions all find their document first, but that row is optimistic: the same
session wrote their aliases. The right Absatz is first for only 4 of them.

Every statute now carries its sentence numbers ("§ 19 Abs. 3 ¹Ein … ²Der Verzicht"), so a
passage can be cited as "Satz 2" (ADR 0010). Where the source prints none, hand-written rules
write them; on six statutes they agree with dejure.org on 66 of 67 paragraphs. Small effect on
retrieval (Hit@1 0.679 → 0.690): the four dejure copies lose tokens such as "1gesamtumsatz".

The two BMF-Schreiben on the E-Rechnung (2024 consolidated with its 2025 amendment, and the
supplementary letter of 2026) bring 101 margin numbers and ten questions. BM25 ranks the right
document first for four of them: the two letters share their vocabulary, and § 14 UStG competes
for every question about invoices. The 74 earlier questions lose two first places net (Hit@1
0.743 → 0.716), two of them to "E-Mail" and "PDF" passages of the new letters. Written down as a
negative result, and the case for dense retrieval in Phase 2. Before the E-Rechnung, with the
GoBD: Hit@1 0.743, MRR 0.832 on 74 questions
([report](eval/reports/2026-12-05-retrieval-bm25-ts-gobd.md)).

The GoBD (one BMF-Schreiben, 185 margin-numbered paragraphs, consolidated from three letters)
answer six of eight new questions with the right document first. They also cost the 66 earlier
questions three first places net (Hit@1 0.773 → 0.727). One of the four losses is a label the
GoBD made incomplete. One is a one-word distractor. Two are close ties between statutes that
flipped because a large document changes BM25's collection statistics. The owner then added the
GoBD to the labels of the two cases they answer (q010, q013), which gives the table above.

Growing the corpus from 8 to 17 documents, on the 56 questions graded before and after: Hit@1
0.786 → 0.750, MRR 0.860 → 0.815. Nine questions rank their document lower, none higher: more
documents means more distractors. Two tokenizer fixes followed, each measured on its own
([report](eval/reports/2026-12-05-retrieval-bm25-ts-tokenizer.md)): folding the stopword list
changed nothing (those words already weigh almost nothing in BM25); joining amounts ("40.000",
"25 000") fixed one document ranking and cost two paragraph rankings that had relied on a
coincidence, a shared "000" token that only round amounts produced.

Chunking a document into its paragraphs, measured against the whole-document index it replaced:

| | Whole documents | Paragraphs / sections |
|---|---|---|
| Right document first (Hit@1) | 0.804 | 0.786 |
| Right **paragraph** first (span Hit@1) | — | 0.464 |
| Text sent to the model (top 12) | ~20,700 chars | ~8,700 chars |
| Client questions with an internal passage in the top 5 | 89 % | 30 % |

How to read it:

- With 17 documents Hit@3 is no longer cheap (random ranking: 0.19, it was 0.40 on 8), but Hit@1
  and MRR are still the numbers to watch.
- Paragraph chunks cut the context by 58 % and make paragraph-level citation measurable, at the
  cost of one first-place document hit.
- The [chunking comparison](eval/reports/2026-12-05-chunking-comparison.md) puts structural
  chunks next to fixed-size windows, parent-child and whole documents on the same BM25. Structure
  is what makes citations precise: at equal context, the cited paragraph comes first 1.7 times as
  often as with windows of the same size. Windows find the right *document* more often (Hit@1
  0.811 against 0.743, at every size from 400 to 1,400 characters). Two explanations were tested
  and rejected (BM25 length normalisation, words spread over neighbouring paragraphs), so the
  cause is still open. With today's corpus and the visibility filter the lead is gone (BM25: 71 of 98
  questions with windows of 720 characters, 72 with sections). The app keeps structural
  chunks; "find with windows, cite with sections" went to Phase 2 as a candidate and was measured
  there (below).
- The typical first-place miss is a colloquial phrasing with no word in common with the statute
  (*"Smartphones"* vs *"Mobilfunkgeräte"*), the gap dense retrieval (Phase 2) has to close. First
  measurement: alone, it finds the right paragraph first far more often than BM25 (0.602 against
  0.347), but not for this example
  ([report](eval/reports/2026-12-20-retrieval-dense-text.md)).
- **An approximate vector store, measured against an exact one:** Chroma's HNSW search missed true
  neighbours in the top 25 at its default setting, even on 475 sections, and returns exactly what
  the exact search does once `ef_search` is 400. At this size it is slower, not faster
  ([report](eval/reports/2026-12-21-dense-chroma-vs-exact.md)).
- **Hybrid retrieval beats both of its halves:** the right document comes first for 82 of 98
  questions (BM25 72, dense 70), the right paragraph for 65 (34 and 59). Fusion alone lost exact
  references, which 168 generated questions showed more clearly than the 4 of the golden set, so a
  passage that matches a cited paragraph now comes first ([report](eval/reports/2026-12-22-hybrid-fusion.md)).
- **A reranker helps, but not on its own:** a local model that reads question and passage together
  was no better than the hybrid when it decided alone. Averaged with the hybrid's score, it puts the
  right paragraph first for 74 of 98 questions instead of 65, at a third of a second per question on
  a laptop graphics card ([report](eval/reports/2026-12-22-reranker.md)).
- **Rewriting the question did not help:** legal terms, a made-up paragraph (HyDE) and three
  reformulations, written by a local 8B model, each put the right paragraph first for 73 of 98
  questions instead of 74, and cost 1.4 to 3.7 seconds. Reformulations do help the hybrid alone; the
  reranker already does better. Not kept
  ([report](eval/reports/2026-12-23-query-rewriting.md)).
- **Following references between paragraphs did not help either:** the law says which paragraph points
  to which, so the graph is read from the text, without a model, and 60 of 60 links checked were
  right. But on 12 questions whose answer spans such a link, it found at most 1 more of 24
  paragraphs than simply reading three more passages, which already finds 21: the search mostly
  finds both ends by itself, and little was left to gain.
  Not kept ([report](eval/reports/2026-12-31-reference-graph.md)).
- **Searching windows and citing sections was no better either:** pieces of equal size (720
  characters) were searched instead of paragraphs, with three ways back to the paragraph to cite. Each
  put the right document first for 87 of 98 questions instead of 88. The way with the
  most right paragraphs first (`documents`) had 75 instead of 74, but fewer of the expected ones
  among the first 6 and 12. Not kept ([report](eval/reports/2026-12-31-find-with-windows.md)).
- **Hand-written aliases are still needed:** a law avoids the words clients use, so most documents list some
  by hand. Search by meaning was expected to make them unnecessary. To test that fairly, 30 new
  questions were written by an agent that had never seen an alias, on passages picked by chance. Without
  aliases the right document comes first for 18 of them instead of 23, and for 81 of the 98 older
  questions instead of 88 ([report](eval/reports/2027-01-01-alias-retirement.md)).
- **When an approximate index pays off:** FAISS Flat, HNSW and IVF compared on up to 50,000 passages
  from 438 German laws. At the size of the corpus, comparing everything is as fast; at 50,000, HNSW
  is almost 4 times faster and returns at least 99.2% of the exact top 25
  ([report](eval/reports/2026-12-22-faiss-index-benchmark.md)).
- **Why refusal is not a score threshold:** a cutoff strict enough to refuse every out-of-corpus
  question would also refuse 50% of answerable ones. Coverage is judged by the model over the
  retrieved candidates, then verified server-side.

## Berufsrecht: why refusal is architecture

Under the StBerG, *Hilfeleistung in Steuersachen* to a taxpayer is reserved to licensed advisers,
and client data is protected by § 203 StGB. TaxHub is therefore designed as an **internal tool for
firm staff**: an employee enters what a client said, and the output is a *draft* that a
Berufsträger reviews before anything reaches the client.

This shapes the system rather than its footer:

- when the corpus does not cover a question, no draft exists at all, only an escalation;
- client data is kept local where possible: local embedding and reranking models, and every external
  API call is a documented decision;
- the UI states on the page header that the tool is staff-facing.

## Corpus

| ID | Source | Note |
|---|---|---|
| `UStG-19` | § 19 UStG — Kleinunternehmer | Thresholds €25,000 / €100,000 since 2025-01-01 |
| `UStG-13b` | § 13b UStG — reverse charge | Recipient owes the VAT for listed supplies |
| `HGB-257` | § 257 HGB — retention periods | Accounting vouchers cut from 10 to 8 years on 2025-01-01 |
| `AO-149` | § 149 AO — filing deadlines | Includes the extended deadline for advised taxpayers |
| `UStG-14`, `UStG-14a` | §§ 14, 14a UStG — invoices | E-invoice obligation, mandatory invoice details, cross-border invoices |
| `UStG-15` | § 15 UStG — input VAT deduction | |
| `UStG-18` | § 18 UStG — VAT returns | Voranmeldung due on the 10th |
| `AO-152`, `AO-233a` | §§ 152, 233a AO — late-filing surcharge, interest | |
| `EStG-4`, `EStG-6`, `EStG-7g` | §§ 4, 6, 7g EStG — business expenses, valuation, investment deduction | GWG limit €800, home office, gifts |
| `GoBD` | BMF-Schreiben 28.11.2019 (GoBD) — electronic bookkeeping and retention | Consolidated reading version, amended 11.03.2024 and 14.07.2025 (e-invoices); cited by Rz. |
| `E-Rechnung-2024` | BMF-Schreiben 15.10.2024 — mandatory e-invoicing between domestic businesses | Consolidated with the letter of 15.10.2025 (Rn. 6a, 35a, 51a … inserted); transition rules to 2027 |
| `E-Rechnung-2026` | BMF-Schreiben 15.10.2026 — supplementary rules | Final invoices, construction, gross prices, sanctions; its own Rn. 1–28 |
| `KANZLEI-*` | Firm handbook: intake, deadlines, fees, onboarding | **Synthetic**, labelled as such in data and UI |

Statutes are verbatim from [gesetze-im-internet.de](https://www.gesetze-im-internet.de) (imported
by `make import-sources`, [ADR 0008](docs/adr/0008-import-sources-to-markdown.md)) and, for the
first four, [dejure.org](https://dejure.org); German federal statutes are *amtliche Werke*, free of
copyright under § 5 UrhG. Every chunk carries a `stand` field, so a citation
shows which version of the law it relies on: the amending act of the paragraph for the first four,
the last amendment of the whole statute and the fetch date for the imported ones. The GoBD are
the 2019 BMF-Schreiben with the amending letters of 2024 and 2025 applied by the importer, each
instruction checked against the text and each changed paragraph marked with the letter that
changed it ([ADR 0009](docs/adr/0009-drop-box-and-consolidated-guidance.md)). The BMF publishes no
consolidated version; the corpus calls this one *nichtamtlich*. The E-Rechnung letter of 2024 is
built the same way from the 2025 letter, which restates the margin numbers it changes. Planned additions:
[`corpus/_SOURCES.md`](corpus/_SOURCES.md).

## Try it

| Question | Expected behaviour |
|---|---|
| *"Ich habe letztes Jahr 20.000 € Umsatz gemacht…"* | Answers from **§ 19 UStG** with the current thresholds (the longer example on the page is answered wrongly today) |
| *"Stimmt es, dass die Kleinunternehmergrenze bei 22.000 € liegt?"* | **Corrects the false premise** |
| *"Wie lange ist die Kündigungsfrist in meinem Arbeitsvertrag?"* | **Refuses** and escalates — no answer is generated |

The third one is the point: most demos answer everything.

## Run it

Web app (Node 22):

```bash
cd apps/web
npm install
cp .env.example .env.local     # then set TAXHUB_STAFF_KEY
npm run dev                    # http://localhost:3000
```

Alone, the app shows passages and writes no answer. For answers, start the service with the same key, and the models on a
machine with a graphics card that runs Ollama with `qwen3.5:9B`:

```bash
TAXHUB_COMPUTE_HOST=<ssh name, or local> make models
TAXHUB_STAFF_KEY=<the same key> make service
```

RAG core and evaluation (Python 3.12, [uv](https://docs.astral.sh/uv/)):

```bash
make test-rag         # unit tests
make lint-rag         # ruff + mypy (strict)
make eval-retrieval   # golden-set retrieval eval → eval/reports/
```

## Repository layout

```
apps/web/             Next.js app: UI (German), client of the service, fallback with its own BM25,
                      ingestion and ranking-export scripts
corpus/               source documents (Markdown with front matter)
services/rag/         Python RAG service: ingestion, retrieval, answers, evaluation
eval/                 golden set and committed evaluation reports
docs/                 roadmap and architecture decision records
```

## Engineering principles

- **Never answer from model knowledge**; every citation is verified.
- **Measure before you claim**: no retrieval or generation change without a before/after report;
  negative results are kept.
- **Hybrid, not replacement**: BM25 stays a first-class retrieval leg next to embeddings, and every
  retrieved chunk can be explained.
- **The corpus is data**: sources are files, indexes are generated.
- **One decision, one ADR** in [`docs/adr/`](docs/adr/README.md).
