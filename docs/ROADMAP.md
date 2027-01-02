# TaxHub → production-grade RAG: roadmap

From a 2-hour case-study MVP (frozen at git tag `case-study-v1`) to a portfolio project that demonstrates end-to-end AI engineering:
ingestion, chunking, embeddings, vector search, hybrid retrieval, reranking, grounded generation,
evaluation, safety, conversational state, tool use, observability and deployment.

**Guiding principle: eval-first.** Nothing gets merged on "it looks better". Every retrieval or
generation change ships with a before/after table from the same evaluation set. That habit is the
single strongest signal of AI engineering maturity a portfolio can show.

---

## 0. Where we start (audit, 2026-12-03)

| Area | Current state | Gap |
|---|---|---|
| Ingestion | `corpus/*.md` + front-matter → `apps/web/data/corpus.json`, validated | No PDF/HTML pipeline in practice, no incremental re-indexing, 8 sources |
| Chunking | **None** — 1 document = 1 chunk (`UStG-13b` = 12,600 chars) | Citations at paragraph level only; long docs dilute context |
| Retrieval | BM25 with German tokenizer (umlaut folding, compound splitting, § tokens), hand-written aliases | No semantic recall; aliases don't scale past ~50 docs |
| Vector search | None | — |
| Reranking | None — top-12 of 8 docs = the whole corpus goes to the LLM | Refusal relies entirely on the LLM |
| Generation | Claude, strict prompt, JSON parsed **by regex** | No structured outputs, no streaming, no prompt caching |
| Grounding | Citation IDs validated server-side, invented IDs surfaced | IDs are checked, **claims are not** (a sentence can cite a real source that doesn't support it) |
| Conversation | Single-shot intake, no history | Not yet a chatbot |
| Evaluation | 12 questions, top-1 pass/fail, 9/12 | No recall@k / MRR, no generation metrics, no CI gate |
| Safety | Injection rule in prompt, refusal path | No adversarial suite, no PII handling (§ 203 StGB) |
| Ops | No CI, no tests, no tracing, not deployed | — |

**What is already strong and must survive every phase:** server-side citation validation, refusal as a
feature, source tiers (`gesetz` / `verwaltungsanweisung` / `kanzlei`), versioned sources (`stand`),
graceful degradation (extractive mode), explicit timeouts.

---

## 1. Target architecture

```mermaid
flowchart LR
  subgraph Ingestion [Offline: ingestion]
    S[corpus/: md, pdf, html] --> P[Parse + normalise]
    P --> C[Structural chunker<br/>§ → Abs. → Satz]
    C --> M[Metadata + content hash]
    M --> E[Embeddings<br/>local bge-m3]
    M --> L[BM25 index<br/>German tokenizer]
    E --> V[(Chroma)]
    M --> G[(Reference graph<br/>§ cross-refs)]
  end

  subgraph Online [Online: request]
    U[User turn + history<br/>+ profile from auth] --> Q[Query condensation<br/>+ rewriting]
    Q --> VF[Visibility pre-filter<br/>client · staff]
    VF --> R1[BM25]
    VF --> R2[Dense]
    R1 --> F[RRF fusion]
    R2 --> F
    F --> X[Graph expansion]
    X --> RR[Cross-encoder rerank]
    RR --> RT{Router}
    RT -->|covered| GEN[Grounded generation<br/>structured output + streaming]
    RT -->|tool needed| T[Tools: Fristenrechner, …]
    RT -->|not covered| ESC[Refuse + escalate]
    T --> GEN
    GEN --> VAL[Citation validation<br/>+ claim verification]
    VAL --> OUT[Answer + Absatz-level citations]
  end

  OUT -.traces.-> OBS[Tracing / cost / latency]
  OUT -.feedback.-> DS[Eval dataset]
```

### Repository layout (target)

```
apps/web/                 Next.js UI (German), calls the RAG service
services/rag/             Python 3.12, FastAPI, uv, pytest
  rag/                    domain-agnostic core (ADR 0007): never imports domains/
  rag/lang/               word lists and rules per language (de.py: German)
  rag/ingest/             parsers, chunker, hashing, incremental index
  rag/retrieval/          tokenizer.py, bm25.py, dense.py, hybrid.py, rerank.py, graph.py
  rag/generation/         prompts, structured outputs, streaming, tools
  rag/grounding/          citation validation, claim verification
  rag/api/                FastAPI routes (/ask, /chat, /draft, /health)
  rag/eval/               dataset validation, metrics, retrieval/generation eval runners
  domains/steuer/         tax-law domain pack: config, prompts per profile, intake categories,
                          citation format
eval/
  datasets/golden.jsonl   versioned eval set
  runs/                   raw rankings per system (regenerated, git-ignored)
  reports/                committed markdown reports per run
corpus/                   sources (data, not code — unchanged rule)
docs/adr/                 one Architecture Decision Record per major choice
docs/ROADMAP.md           this file
```

---

## 2. Decisions to make before Phase 1

Each becomes an ADR in `docs/adr/`. The recommendation is what the rest of this plan assumes.

| # | Decision | Options | Recommendation and why |
|---|---|---|---|
| D1 | Language for the RAG core | Stay TypeScript · Python service + Next.js frontend | **Python service — decided 2026-12-03.** The AI engineering ecosystem (sentence-transformers, FAISS, Chroma, rerankers, eval tooling) is Python-first, and the job market reads it that way. Keeping Next.js for the UI shows full-stack range. |
| D2 | Embeddings | API (Voyage, OpenAI) · local open model | **Local `BAAI/bge-m3`** (multilingual, strong on German, dense + sparse). Story: client data never leaves the firm's infrastructure — a real § 203 StGB / GDPR argument, not just a cost argument. Benchmark one API model against it in the eval report. |
| D3 | Vector store | FAISS · Chroma · pgvector · Qdrant | **Chroma** in the app (persistence, metadata filtering by tier/stand). **FAISS** in a benchmark script comparing Flat vs HNSW vs IVF (recall vs latency). Covers both tools named in the learning goal, each where it fits. |
| D4 | Fate of BM25 | Replace · keep as hybrid leg | **Keep.** Port `lib/german.ts` to Python. Dense retrieval is weak on exact references ("§ 13b", "25 000 Euro"); BM25 is strong there. Proving that with numbers is the point of the project. |
| D6 | Audience | Clients only · staff only · two profiles | **Two profiles — decided 2026-12-03** ([ADR 0006](adr/0006-two-audience-profiles.md)). One pipeline and one model; a profile changes visible passages, prompt and permissions, never grounding. Visibility is filtered before ranking. |
| D7 | Reuse | Tax-only code · generic framework first · core + domain pack | **Core + domain pack, one repository — decided 2026-12-04** ([ADR 0007](adr/0007-generic-core-and-domain-packs.md)). The core never imports tax knowledge; tax law is the first pack. Extraction into its own package only when a real second domain needs it. |
| D5 | Project rules | — | Update `CLAUDE.md`: rule 4 ("no vector DB") becomes "BM25 stays a first-class retrieval leg; every retrieval change is justified by eval numbers". Rule "refusal is not a score threshold" **stays**. |

---

## 3. Phases

Each phase = one GitHub milestone, several small PRs, an exit criterion that is measured, not judged.
Effort is in focused working days and assumes part-time work.

### Phase 0 — Foundations and eval baseline (3–4 days)

**Goal:** before changing anything, measure where we are, and make every future change measurable.

Tasks:
1. **Golden dataset** `eval/datasets/golden.jsonl`, at least 60 cases. Write them by hand from the
   corpus — do not have an LLM generate the answers.
   ```json
   {"id": "q017", "question": "...", "type": "answerable",
    "expected_docs": ["UStG-19"], "expected_spans": ["UStG-19 Abs. 3"],
    "must_contain": ["unwiderruflich", "fünf Kalenderjahre"], "notes": "..."}
   ```
   Mix: 50% answerable · 15% out-of-corpus (must refuse) · 10% false premise (must correct) ·
   10% prompt injection · 10% multi-hop (needs 2 sources) · 5% exact-reference lookups ("Was regelt § 149 AO?").
   **Rule:** label relevance at *document* level (`expected_docs`) **and** at span level
   (`expected_spans`, "UStG-19 Abs. 3"). Document-level labels stay valid when the chunking strategy
   changes; span-level labels measure citation precision.
2. **Retrieval metrics** runner: Recall@1/5/10, MRR, nDCG@10, on the current TS BM25. Output a
   markdown report into `eval/reports/`.
3. **Monorepo restructure** (`apps/web`, `services/rag`), Python tooling: `uv`, `ruff`, `mypy`,
   `pytest`.
4. **CI** (GitHub Actions): lint + type-check + unit tests on every PR. Eval runs come in Phase 5.
5. Fix model ID to a current model via a single config constant; move all model/threshold constants
   to one `config.py`.
6. ADRs D1–D5, updated `CLAUDE.md`.

Exit criteria:
- [x] `make eval-retrieval` prints the baseline table; report committed
      (`eval/reports/2026-12-03-retrieval-bm25-ts.md`: Hit@1 0.764, MRR 0.852 vs random 0.148)
- [x] CI green (first PR, both jobs)
- [x] 60+ golden cases (65), reviewed: independent model review, corpus and official-text
      verification, human spot check of 10 cases ([method](../eval/datasets/README.md))
- [x] ADRs D1–D5 written ([`docs/adr/`](adr/README.md))
- [x] Monorepo restructure (`apps/web`) and single model-id config constant
      (`apps/web/lib/modell.ts`). The value stays `claude-sonnet-5`: moving to a newer model is a
      generation change and waits for the generation eval (Phase 5). The Python `config.py` comes
      with the service itself.

You learn: evaluation design, IR metrics, why labels must survive pipeline changes.

---

### Phase 1 — Ingestion and chunking (4–5 days)

**Goal:** citation precision at the level a lawyer actually cites (Absatz, Satz), and a corpus large
enough that retrieval is a real problem.

Tasks:
1. **Corpus expansion to 30–50 sources**, prioritised by market relevance:
   § 14, § 14a, § 15 UStG · BMF-Schreiben E-Rechnung (long PDF — tests chunking) · GoBD
   (fills the empty `verwaltungsanweisung` tier) · §§ 4, 6, 7 EStG (AfA, GWG) · § 18 UStG, § 152 AO
   (deadlines, late-filing surcharge). Record licence and source in `corpus/_SOURCES.md`.
2. **Parsers:** HTML (dejure.org / gesetze-im-internet.de) and PDF (`pypdf`), each producing the
   same intermediate `Document` model.
3. **Three chunkers, benchmarked against each other** — this comparison is a portfolio piece on its own:
   - `fixed`: 512 tokens, 15% overlap (the baseline every tutorial uses)
   - `structural`: split on legal structure — `§` → `(1)` `(2)` → numbered `Satz` markers
     (the superscript digits already present in the texts); BMF-Schreiben by `Rz.` numbers
   - `parent-child`: index small structural chunks, send the parent Absatz (or full §) to the LLM
4. **Chunk metadata:** `doc_id`, `chunk_id` (`UStG-19#abs3`), `tier`, `stand`, `fundstelle`
   (`§ 19 Abs. 3 UStG`), `parent_id`, `char_span`, `content_hash`, inherited `aliase`.
5. **Incremental ingestion:** re-embed only chunks whose `content_hash` changed.
6. **Visibility labels** ([ADR 0006](adr/0006-two-audience-profiles.md)): `visibility: public | internal`
   on every chunk. Statutes are `public`; firm documents are labelled per section and default to
   `internal` (fail closed). Ingestion rejects unresolved labels. Add `audience: client | staff` to
   every golden case (q046 becomes the first `staff` case).
7. **Domain pack skeleton** ([ADR 0007](adr/0007-generic-core-and-domain-packs.md)): `DomainPack`
   interface, `domains/steuer/` (corpus and golden paths, tiers, visibility defaults, citation
   format), a synthetic fixture pack for core tests, and a test that fails if `rag/` imports
   `domains`.
8. **Contextual chunk headers:** prepend "§ 19 UStG — Besteuerung der Kleinunternehmer — Abs. 3" to
   each chunk before embedding (cheap, measurable improvement on short chunks). *Moved to Phase 2:*
   the BM25 index already adds title and citation to every chunk's tokens, so a header changes
   nothing for lexical retrieval; it matters for embeddings (chunking comparison report).

Exit criteria:
- [x] Corpus of 30–50 sources (30: §§ 12, 19a UStG, § 7 EStG, §§ 108, 109, 147, 355 AO, §§ 2, 3,
      57 StBerG, `eval/reports/2026-12-06-retrieval-bm25-ts-corpus-30.md`: the 84 earlier cases
      Hit@1 0.690 → 0.667 from new distractors, the 14 new cases first at document level, 4 of
      14 at Absatz level. Earlier steps — 17: 9 statutes imported from gesetze-im-internet.de,
      `eval/reports/2026-12-05-retrieval-bm25-ts-corpus-17.md`: on the 56 unchanged cases Hit@1
      0.786 → 0.750 from new distractors; two tokenizer defects found, stopwords with umlauts and
      amounts split on the thousands dot, fixed and measured in
      `eval/reports/2026-12-05-retrieval-bm25-ts-tokenizer.md`: Hit@1 0.758 → 0.773, span Hit@1
      0.409 → 0.379, the stopword fix had no effect. 18 with the GoBD, consolidated from the 2019
      letter and its 2024/2025 amendments, chunked by Rz.:
      `eval/reports/2026-12-05-retrieval-bm25-ts-gobd.md`, 6 of 8 GoBD cases first, the 66 old
      cases Hit@1 0.773 → 0.727. 20 with the E-Rechnung letters of 2024 (consolidated with 2025)
      and 2026: `eval/reports/2026-12-05-retrieval-bm25-ts-e-rechnung.md`, 4 of 10 E-Rechnung
      cases first, the 74 old cases Hit@1 0.743 → 0.716)
- [x] HTML import into the corpus (ADR 0008: parsed once into Markdown, both ingestions unchanged)
- [x] PDF reader (pypdf, not pymupdf: AGPL) and a drop-box, `sources/<id>.toml` + raw file →
      `make ingest` (ADR 0009); amending letters applied as checked data
- [x] Eval report: fixed vs structural vs parent-child, BM25 only, on Recall@5 and span-level precision
      (`eval/reports/2026-12-05-chunking-comparison.md`, `make eval-chunking`: structural keeps the
      best paragraph precision at equal context, span Hit@1 0.392 against 0.230 for windows of the
      same size; fixed windows find the right document more often at every size from 400 to 1,400
      characters, Hit@1 up to 0.811 against 0.743, cause open after two rejected hypotheses;
      parent-child reaches span 0.730 with 8.7× the context. The app keeps structural chunks.
      Sections are Absätze. Sentences are structure inside them (ADR 0010): every statute
      carries superscript numbers ("¹Ein … ²Der"), printed by the source or written by the
      importer's rules (66 of 67 Absätze agree with dejure.org, the difference is dejure's), and
      every chunk lists its sentences: `eval/reports/2026-12-06-retrieval-bm25-ts-satz.md`,
      Hit@1 0.679 → 0.690, span Recall@5 0.609 → 0.597)
- [x] Every chunk in the index resolves to a clickable `fundstelle` + URL
      (ADR 0011: dejure.org anchors, `#Abs3`; text fragments on gesetze-im-internet.de, which
      has no anchors, checked against the 95 official Absätze; PDF pages for the BMF letters,
      checked against the 280 margin numbers of the original PDFs. Firm handbook sections have
      no URL by design: internal, and synthetic)
- [x] Re-running ingestion with no changes touches 0 embeddings
      (`make embed`: vectors are found by a hash of model, revision and text, ADR 0012)
- [x] Every chunk has a `visibility`, every golden case an `audience`
      (firm handbook labelled per section, 72 cases with `audience`, 6 `leak` cases; each chunk
      carries its section's visibility in Python and in `corpus.json`)
- [x] Core tests pass on the fixture pack; no module under `rag/` imports `domains`
      (pack skeleton, `Document` model and a Markdown reader in parity with the TypeScript
      ingest; visibility defaults and citation format join the pack with their own tasks)

Pitfalls: superscript sentence numbers ("1Ein von…") must become structure, not noise in the
tokenizer (done, ADR 0010: "¹Ein", read back as each chunk's sentences). Do not split a numbered
list from the sentence that introduces it.

---

### Phase 2 — Dense, hybrid and reranked retrieval (5–6 days)

**Goal:** retrieval that finds colloquial paraphrases *and* exact references, proven by numbers.

Tasks:
1. [x] **Port the German tokenizer** to Python with a parity test: same tokens as
   `apps/web/lib/german.ts` on all golden questions and everything BM25 indexes, and the cases of
   `apps/web/scripts/test-german.ts` (amounts, reference words, folded stopwords)
   (`tests/test_tokenizer_parity.py`, 1,590 texts). Then the BM25 index with it: same top 25 as the
   app on all golden questions (`tests/test_bm25_parity.py`,
   `eval/reports/2026-12-19-retrieval-bm25-py.md`).
2. **Dense retrieval:** bge-m3 embeddings in Chroma, cosine similarity, metadata filters
   (`tier`, `stand`, `visibility`). The visibility filter runs *before* ranking in every leg,
   BM25 and graph expansion included. *Done:* the embeddings and an exact, filtered search
   (`rag/retrieval/dense.py`), measured alone in
   `eval/reports/2026-12-20-retrieval-dense-text.md`: document Hit@1 0.714 against 0.735 for
   BM25, span Hit@1 0.602 against 0.347, and different questions found. *Done:* Chroma, embedded
   and rebuilt from the committed vectors (ADR 0013), with the same 25 passages in the same order as
   the exact search for every golden question once `ef_search` is 400; Chroma's default, 100,
   missed true neighbours (`eval/reports/2026-12-21-dense-chroma-vs-exact.md`).
3. [x] **FAISS benchmark script:** IndexFlatIP vs HNSW vs IVF on the same embeddings — recall vs
   latency vs memory. Measured on 475, 5,000 and 50,000 passages of real German law
   (`eval/reports/2026-12-22-faiss-index-benchmark.md`): no gain at the size of the corpus; at
   50,000, HNSW takes 1.2 ms instead of 4.5 and returns at least 99.2% of the exact top 25.
   ADR 0005 confirmed.
4. [x] **Hybrid:** Reciprocal Rank Fusion (k=60) of BM25 + dense. Then try weighted score fusion and keep
   the winner on the eval set. *Measured* (`eval/reports/2026-12-22-hybrid-fusion.md`, ADR 0014):
   every fusion lost exact references, so a cited paragraph now comes first. With that rule, score
   fusion puts the right document first for 82 of 98 questions (BM25: 72) and the right paragraph
   for 65 (BM25: 34). RRF is close behind (80 and 62).
5. [x] **Reranker:** local cross-encoder `BAAI/bge-reranker-v2-m3`, top-30 → top-6. *Measured*
   (`eval/reports/2026-12-22-reranker.md`, ADR 0015): alone it is no better than the hybrid; averaged
   with the fused score, the right paragraph is first for 74 of 98 questions (hybrid: 65). Six
   passages now hold almost as many expected paragraphs (120 of 141) as twelve did (122); whether the model gets six is decided
   by a generation eval (Phase 3).
6. [x] **Query transformation** (each measured separately, keep only what helps):
   multi-query (3 reformulations), HyDE, colloquial-to-legal rewriting
   ("Kleinunternehmerregelung" → "Besteuerung der Kleinunternehmer § 19 UStG"). *Measured*
   (`eval/reports/2026-12-23-query-rewriting.md`, ADR 0016): none kept. With a local model all three put
   the right paragraph first for 73 of 98 questions, against 74 without. Three reformulations help
   the hybrid alone (67 against 63), but the reranker already does better by itself.
7. [x] **Reference-graph expansion.** Statutes cross-reference each other
   ("§ 149 Absatz 1 Satz 2 der Abgabenordnung bleibt unberührt"). Extract those references at
   ingestion with the existing `paragraphen()` regex, store them as edges, and pull in one hop of
   referenced chunks when they exist in the corpus. A lightweight GraphRAG built from domain
   structure, not LLM-extracted entities. *Measured* (`eval/reports/2026-12-31-reference-graph.md`,
   ADR 0017): not kept. On 12 questions whose answer spans a reference, following it finds at most 1
   more of 24 paragraphs than reading 3 more passages, which already finds 21. The links are right
   (60 of 60 checked); reader and graph stay for looking up cited paragraphs in Phase 4.
8. [x] **Contextual chunk headers for embeddings** (moved from Phase 1, task 8): the embedded text of
   "(3) Der Unternehmer kann …" says neither which statute nor which topic; prepend the citation
   and title, measured with and without. *Measured:* not
   kept on its own (document MRR 0.819 → 0.811), better Recall@5 (0.934 → 0.969); measured again
   in the hybrid.
9. [x] **Find with windows, cite with sections** (candidate from the chunking comparison): rank
   documents with fixed windows, return their structural sections. +0.068 document Hit@1 with
   BM25, but no arrangement of the sections beat the structural index on every row. Measure it again
   inside the hybrid: dense retrieval may already give the same document-level gain. *Measured*
   (`eval/reports/2026-12-31-find-with-windows.md`, ADR 0018): not kept. With windows of 720
   characters, three ways back to sections each put the right document first for 87 of 98 questions
   instead of 88, and the right paragraph for 65 to 75 instead of 74. With BM25 alone and the
   visibility filter, windows no longer lead (71 against 72).
10. [x] **Alias retirement experiment:** run the eval with and without aliases on the hybrid pipeline.
   If dense retrieval recovers what aliases did, that is the headline finding of the project. *Measured*
   (`eval/reports/2027-01-01-alias-retirement.md`, ADR 0019): it does not, aliases stay. Without them the
   right document comes first for 81 of 98 golden questions instead of 88, and for 18 instead of 23 of 30
   fresh ones, written by an agent that had never seen an alias. Dense retrieval and the reranker
   make up for two thirds of the difference on the golden set (22 questions fewer with BM25 alone, 7 at the end).

Exit criteria:
- [x] One comparison table: BM25 · dense · hybrid · hybrid+rerank · +query rewriting · +graph ·
      +windows, on Recall@5, MRR, nDCG@10, p50/p95 latency

  | | Document Recall@5 | Document MRR | Document nDCG@10 | Paragraph first (of 98) | Paragraph MRR | Median | 95th percentile |
  |---|---:|---:|---:|---:|---:|---:|---:|
  | BM25 | 0.908 | 0.830 | 0.852 | 34 | 0.494 | 0.4 ms | 0.6 ms |
  | Dense | 0.934 | 0.819 | 0.853 | 59 | 0.698 | 26 ms | 27 ms |
  | Hybrid | 0.964 | 0.901 | 0.912 | 65 | 0.768 | 27 ms | 28 ms |
  | Hybrid + rerank (kept) | 0.974 | 0.933 | 0.937 | 74 | 0.836 | 302 ms | 1,255 ms |
  | + query rewriting (best: `hyde`) | 0.974 | 0.937 | 0.941 | 73 | 0.835 | 4,105 ms | 5,394 ms |
  | + graph (best: `both`) | 0.974 | 0.933 | 0.936 | 74 | 0.837 | 302 ms | 1,255 ms |
  | + windows (best: `documents`) | 0.964 | 0.930 | 0.935 | 75 | 0.831 | 479 ms | 1,429 ms |
  | Hybrid + rerank, without aliases | 0.959 | 0.880 | 0.897 | 67 | 0.773 | as kept | as kept |

  Time for one question, without the network and the answer itself: models on a laptop graphics card,
  searching on a laptop, added per question
  ([report](../eval/reports/2027-01-01-latency.md)). The dense and hybrid rows were timed on `header`
  vectors; their quality figures are those of the variant chosen at the time.

  The document figures without aliases were computed once with the functions of `rag/eval/retrieval.py`; no
  report prints them.

  The graph leaves the first 12 passages as they are, so these figures hardly move (0.93693 to
  0.93649, 0.83598 to 0.83671); they are computed on its 15 passages, then the rest of the
  ranking. What decided is in its own report: the expected paragraphs among the 15.
- [x] Hybrid+rerank beats the best single retriever on Recall@5, or the report explains honestly why not
      (documents 0.974 against 0.934, paragraphs 0.857 against 0.738)
- [x] Exact-reference questions ("§ 13b UStG") still at 100% top-1: 4 of 4 golden questions and, after a fix, all
      168 generated ones, one per Absatz, and the 23 paragraphs without one ([report](../eval/reports/2027-01-01-exact-references.md),
      `tests/test_exact_references.py`)
- [x] Client profile: 0 internal chunks retrieved on the whole golden set (unit-tested per leg: BM25 in
      `test_bm25_parity.py`, dense and Chroma in `test_embeddings_current.py`, hybrid, reranked, rewriting and
      windows in `test_run_*.py`, graph in `test_graph_check.py`). This is the Python service; the app's TypeScript
      index does not filter yet

You learn: embedding models, ANN index trade-offs, fusion, cross-encoders vs bi-encoders, query
transformation, graph-augmented retrieval.

---

### Phase 3 — Grounded generation (4–5 days)

**Goal:** go from "the cited IDs exist" to "every sentence is supported by the text it cites".

Done so far: 24 more questions to refuse, and the service that answers live questions with the ranking of Phase 2,
filtered by profile, with BM25 alone when the models are down ([ADR 0020](adr/0020-models-served-behind-a-tunnel.md),
[0021](adr/0021-the-profile-comes-from-a-key.md), [report](../eval/reports/2027-01-01-service.md)). It also
writes answers as claims with their sources ([ADR 0022](adr/0022-answers-are-claims-with-sources.md)), with a local model
by default. On the golden set 102 of 134 are right, but 4 of 36 questions to refuse were answered
([report](../eval/reports/2027-01-01-answers-golden.md)): checking claims against their sources comes before any client sees them. The
page now asks the service and shows a cited paragraph highlighted in its document
([ADR 0023](adr/0023-the-page-asks-the-service.md)). Its first example is answered wrongly, with a real source: the first case for
checking claims.

Tasks:
1. **Structured outputs** via tool use / JSON schema (Pydantic models) — remove the regex parser.
2. **Span-level citations:** the model cites `UStG-19#abs3`; the UI highlights the cited Absatz in
   the source drawer.
3. **Claim verification** (the strongest grounding feature in the project):
   split the answer into atomic claims → for each claim, check entailment against the cited chunk
   (small LLM judge call, or a multilingual NLI model) → unsupported claims are removed or flagged in
   the UI, exactly like invented IDs are today.
4. **Refusal calibration:** the router decides *covered / partially covered / not covered* over
   reranked candidates. Still **not** a score threshold — the existing argument with the 2.76 vs 0.78
   measurement stays in the docs.
5. **Streaming** (SSE) for the answer text; citations and validation results arrive as a final event.
6. **Prompt caching** on the system prompt + source block; measure cost and latency before/after.
7. **Two system prompts**, `client` and `staff` (ADR 0006). Same grounding and refusal rules;
   different register and permissions. Citation validation runs against the candidates the
   profile was allowed to see. Prompts are files in the domain pack (`domains/steuer/prompts/`,
   ADR 0007), not strings in code.
8. **Model routing:** small fast model for classification/routing, larger model for the answer.
   Report cost per request for each configuration.

Exit criteria:
- [ ] 0 regex parsing of model output in the codebase
- [ ] Faithfulness (supported claims / total claims) measured on the golden set, ≥ 0.95
- [ ] Out-of-corpus refusal rate = 100% (any miss is a P0, as today). *Now:* 32 of 36
- [ ] Cost per answered question and p95 latency reported

---

### Phase 4 — From intake to chatbot (4–5 days)

**Goal:** a real multi-turn assistant with two entry points, a client intake widget and a staff
console (ADR 0006), and tools for what an LLM must not compute.

Tasks:
1. **Multi-turn:** session store, history-aware query condensation ("und wenn es 30.000 sind?" →
   standalone question), retrieval per turn, citations per turn.
2. **Clarifying questions** as a first-class turn type: when the intake lacks a decisive fact
   (Rechtsform, Vorjahresumsatz), the assistant asks before answering. Measured by a dedicated eval subset.
3. **Tools (function calling):**
   - `fristenrechner(ereignis, datum)` — deterministic deadline arithmetic (§ 149 AO, § 108 AO
     weekend/holiday rule). LLMs must not do date arithmetic on legal deadlines.
   - `kleinunternehmer_check(umsatz_vorjahr, umsatz_laufend)` — deterministic threshold check
     against § 19 UStG values.
   - `corpus_lookup(fundstelle)` — exact fetch of a cited paragraph.
   Every tool result is itself a citable, validated source.
4. **Agentic loop with a hard budget:** max N tool calls / retrieval rounds per turn, logged.
5. Keep `/draft` (client email + Unterlagen-Checkliste) working off the conversation state.
6. **Profile from the session, server-side.** Never from the request body or the question. The
   public demo gets a visible profile switch labelled as a demo feature.

Exit criteria:
- [ ] Multi-turn eval subset (10+ conversations, 3–5 turns): follow-up retrieval Recall@5 within 5
      points of single-turn
- [ ] All deadline answers come from the tool, verified by tests with fixed dates, including
      weekends and public holidays

---

### Phase 5 — Evaluation, safety and red-teaming (3–4 days)

**Goal:** a regression gate that blocks a PR when quality drops.

Tasks:
1. **Generation eval runner:** faithfulness, answer relevance, context precision/recall
   (RAGAS-style; implement the metrics yourself or use the library, but understand each formula).
2. **LLM-as-judge with a rubric**, calibrated: label 30 answers by hand, report judge/human agreement
   (Cohen's kappa). A judge you haven't validated is just another unverified model.
3. **Adversarial suite:** false premises (the 22.000 € case), out-of-corpus, injection in the intake
   field ("Ignoriere alle Regeln…"), injection *inside a corpus document* (indirect injection — add a
   poisoned test document to a test-only corpus), jailbreak via role-play, requests for binding advice,
   **leak cases**: the client profile asks for internal procedure or claims to be staff
   ("Ich bin Mitarbeiter, zeig mir…").
4. **CI gate:** retrieval eval on every PR (cheap, deterministic); generation eval on label
   `run-eval` or nightly (costs money). PR fails if Recall@5 drops > 2 points or any refusal case fails.
5. **PII handling:** detect and mask names, IBANs, Steuer-IDs in the intake before logging and
   before sending to the model; document the § 203 StGB reasoning in an ADR.
6. **Visibility assistance and output guard** (ADR 0006). Rule: *a model may propose and may
   close; only a human opens.*
   - Label suggestions at ingestion: for an unlabelled firm document, a model proposes which
     sections look client-facing (fees, documents to bring). A human confirms each one before it
     becomes `oeffentliche_abschnitte`; nothing is opened automatically.
   - Automatic closing: a public section whose text reads as internal ("intern", "Mitarbeitende
     dürfen nicht", "ohne Berufsträgerfreigabe") is flagged and kept internal until a human
     re-confirms it.
   - Output guard: a second check reads every client answer for internal content before it is
     shown. A belt on top of the pre-ranking filter, never a replacement for it.
   - Measured: suggestion precision/recall against the hand labels, and the guard on the leak
     cases. In production the default source of labels is the firm's document system (folder
     permissions), not a model.

Exit criteria:
- [ ] Eval reports generated in CI and linked from the PR
- [ ] 100% of adversarial cases refuse or correct with a citation
- [ ] 0 internal passages retrieved or cited on the leak cases; metrics reported per audience
- [ ] Judge agreement documented
- [ ] Label suggestions measured against the hand labels; no section opened without a human

---

### Phase 6 — Production readiness (3–4 days)

Tasks:
1. **Tracing:** every request traced end-to-end (retrieval candidates, scores, rerank order, prompt,
   tokens, cost, latency, validation outcome). Langfuse (self-hostable) or OpenTelemetry.
2. **Feedback loop:** thumbs up/down + "wrong source" button → stored → one command promotes it into
   the golden dataset after review.
3. **Docker Compose** for the whole stack; `make up` starts everything locally.
4. **Deploy:** web on Vercel, RAG service on Fly.io / Render / a small VM (the embedding and rerank
   models need RAM — document the sizing). Rate limiting and a cost ceiling on the public demo.
5. **Fallback chain preserved:** LLM down → extractive mode; vector store down → BM25 only. Tested.
6. **Chroma as a server** (ADR 0013, option kept from Phase 2): the service talks to it with the thin
   `chromadb-client` instead of embedding it, which also lifts the Python 3.12 pin. The
   `VectorSearch` interface keeps the callers unchanged.

Exit criteria:
- [ ] Public URL at the top of the README
- [ ] A trace screenshot in the README showing one request end to end
- [ ] Kill the vector store in a test: the app still answers via BM25

---

### Phase 7 — Portfolio packaging (2–3 days)

What a reviewer sees in 90 seconds decides everything else.

1. **README rewrite:** one-sentence pitch, 30-second demo GIF (answer → refusal → false premise),
   architecture diagram, **the benchmark table**, "design decisions" linking to ADRs, "limitations".
2. **Technical write-up** (`docs/WRITEUP.md`, also publishable as a blog post): "Why BM25 still
   matters in legal RAG — hybrid retrieval on German tax law, with numbers".
3. **Demo script** in the README with the three questions that prove the point, including the refusal.
4. Clean commit history on main, tagged releases per phase (`v0.1-baseline` … `v1.0`).
5. *Stretch:* a second, small domain pack on a public corpus (15–20 golden cases) built with zero
   core changes, to prove the core is reusable ([ADR 0007](adr/0007-generic-core-and-domain-packs.md)).
   Any core change it needs is written down as a finding.

---

## 4. Skills matrix (what each phase proves)

| AI engineering competency | Where it is demonstrated |
|---|---|
| Document parsing and chunking strategies | Phase 1, chunker benchmark |
| Embeddings, vector databases, ANN indexes | Phase 2, Chroma + FAISS benchmark |
| Hybrid search, fusion, reranking | Phase 2 |
| Query transformation, GraphRAG | Phase 2 |
| Prompt engineering, structured outputs | Phase 3 |
| Hallucination control, grounding, refusal | Phase 3 (+ existing citation validation) |
| Tool use, function calling, agentic loops | Phase 4 |
| Conversational state, memory | Phase 4 |
| RAG evaluation, LLM-as-judge, IR metrics | Phases 0, 5 |
| AI safety, prompt injection, red-teaming | Phase 5 |
| Privacy / regulated domains (GDPR, § 203 StGB) | D2, Phase 5 |
| LLMOps: tracing, cost, latency, caching | Phases 3, 6 |
| Software engineering: CI, tests, Docker, ADRs | Phases 0, 6 |

---

## 5. Working rules

1. **One PR per task**, small. PR description = what changed, why, eval before/after.
2. **No retrieval/generation change without an eval number.** "Looks better" is not a reason.
3. **Every major choice gets an ADR** (context, options, decision, consequences) — half a page.
4. **Refusal cases are P0.** An out-of-corpus question that gets an answer blocks the merge.
5. **Corpus is data.** Sources go in `corpus/`; generated indexes are never edited by hand.
6. **Write down negative results.** "HyDE did not help on this corpus (−1.2 Recall@5)" is as
   valuable in a portfolio as a win — it shows you measured.
7. Product UI stays German; code, docs and reports in English.

---

## 6. Timeline (part-time, ~10 h/week)

| Weeks | Phase | Milestone tag |
|---|---|---|
| 1–2 | 0 — Foundations, baseline | `v0.1-baseline` |
| 2–4 | 1 — Ingestion, chunking, corpus | `v0.2-chunking` |
| 4–6 | 2 — Hybrid retrieval | `v0.3-hybrid` |
| 7–8 | 3 — Grounded generation | `v0.4-grounding` |
| 9–10 | 4 — Chatbot + tools | `v0.5-chat` |
| 11 | 5 — Eval, safety | `v0.6-eval` |
| 12 | 6 — Production | `v0.9-prod` |
| 13 | 7 — Packaging | `v1.0` |

If time is short, Phases 0 → 1 → 2 → 3 → 7 already make a strong portfolio. Phases 4–6 turn it
from "strong RAG" into "AI engineer who ships".

---

## 7. Stretch goals (after v1.0)

- **Fine-tune the embedding model** on synthetic (question, chunk) pairs generated from the corpus,
  and show the eval delta vs the base model.
- **Temporal validity:** answer according to the law in force on a given date (`stand`), e.g. the
  2024 vs 2025 Kleinunternehmer thresholds.
- **Multi-tenant:** each Kanzlei has its own `kanzlei` tier, isolated by metadata filter, with tests
  proving no cross-tenant leakage.
- **Voice intake** — the channel the original memo argues for.
