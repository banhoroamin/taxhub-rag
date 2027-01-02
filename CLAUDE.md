# TaxHub — context for Claude Code

Read this before changing anything. It captures decisions that are not obvious from the code and
that took real work to arrive at.

## What this is

A portfolio project demonstrating production-grade RAG (retrieval-augmented generation) and AI
engineering, applied to a real, hard domain: German tax law for Steuerkanzleien.

The assistant captures an inbound client request, classifies it, answers **only** from a corpus of
real German statute, tax-authority guidance and the firm's internal rules — with resolvable
citations — and **refuses and escalates** when the question is not covered.

**History.** It started as a 2-hour company-building case study (investment memo + one-pager + live
MVP). That submitted state is frozen at git tag `case-study-v1` and must not be rewritten. The plan
from here is `docs/ROADMAP.md`; work through it phase by phase.

**The owner is learning AI engineering through this project.** When you build something, explain
the concepts behind it (what it is, why it matters, how it works) in plain French, define technical
terms the first time they appear, and prefer readable, hand-written implementations of core
algorithms over opaque library calls when the point is understanding them.

## Non-negotiable design rules

1. **Never answer from model knowledge.** The system prompt forbids it, and every citation is
   validated server-side against the retrieved candidates. Invented citations are stripped *and
   surfaced in the UI*. Do not soften this — it is the core claim of the project.
2. **Refusal is a feature, not a failure.** German tax advice is regulated (§ 203 StGB, StBerG). An
   assistant that improvises is a liability. The escalation path must stay visible and demoable.
3. **Measure before you claim.** No retrieval or generation change is merged without a before/after
   report from `eval/datasets/golden.jsonl`. Negative results are written down, not dropped.
4. **BM25 stays a first-class retrieval leg.** Embeddings and a vector store are added (Phase 2) as a
   *hybrid* with BM25, not a replacement: dense retrieval is weak on exact references ("§ 13b",
   "25 000 Euro"). Every retriever must remain explainable — for any answer, the trace shows why each
   chunk was retrieved.
5. **The corpus is data, not code.** Add sources as files in `corpus/`, never by editing generated
   indexes (`apps/web/data/corpus.json`, vector stores).
6. **Client data stays local where possible.** Prefer local embedding/rerank models; anything sent
   to an external API is a deliberate, documented decision (ADR), because of § 203 StGB and GDPR.
7. **Product UI in German. Code, docs, reports and commit messages in English** (public portfolio).
8. **Two audiences, one pipeline** (ADR 0006). `client` and `staff` profiles share the model and
   the grounding rules. The profile comes from the authenticated session, never from the question,
   and internal passages are filtered *before* ranking. A prompt instruction is not access control.
9. **One decision, one ADR.** Significant technical choices get a short record in `docs/adr/`.
10. **Core and domain pack** (ADR 0007). Code under `services/rag/rag/` is domain-agnostic and never
    imports `domains/`. Tax knowledge (prompts, categories, citation format) goes in
    `domains/steuer/`. Guarantees (citation validation, refusal, visibility filter, fallback) are
    core behaviour a pack can configure but not disable. Add a configuration point only when the
    tax pack needs it.

## Architecture (current → target)

Current (Phase 3): the page asks the Python service (ADR 0023); only the e-mail draft still calls Claude from the app.
Target: Python RAG service (FastAPI) owning ingestion, retrieval, generation and grounding; Next.js
becomes the UI only. See the diagram in `docs/ROADMAP.md`.

```
apps/web/                 Next.js app (own package.json, .env.local lives here)
  app/                    UI (German) and API routes (/api/ask, /api/dokument, /api/draft)
  components/             Antwort.tsx: claims with their sources; Quellenfenster.tsx: the cited section highlighted
  lib/dienst.ts           client of the RAG service, checks the form of every answer; server side only
  lib/antworten.ts        what the page gets: the service's answer, or the fallback
  lib/einordnung.ts       subject and urgency by keywords
  lib/modell.ts           The one Claude model id, for /api/draft only. Changing it needs a generation eval
  lib/german.ts           German tokenising: umlaut folding, light stemming,
                          compound splitting, § -reference tokens
  lib/bm25.ts             BM25 index. Aliases weighted 3×, titles 2×
  lib/corpus.ts           Loads data/corpus.json, memoises the index (hot-reload in dev)
  lib/extraktiv.ts        Passages without a model or service (see below)
  scripts/test-dienst.ts  the app with the service and without it, against the service's own examples
  scripts/pfade.ts        Repo-root paths for scripts (corpus/, eval/), never cwd-relative strings
  scripts/ingest.ts       corpus/*.md → sections → apps/web/data/corpus.json, with validation
  scripts/export-rankings.ts  BM25 rankings for every golden question → eval/runs/
  scripts/export-parity.ts    tokens and rankings of the TypeScript code → Python parity fixtures
services/rag/             Python core (uv, ruff, mypy strict, pytest)
  rag/domain.py           loads a domain pack (pack.toml) as data; the core never imports one
  rag/ingest/             Document model, Markdown reader, structural chunker
                          (parity-tested against ingest.ts), HTML reader and importer
                          (official page → corpus/<id>.md, ADR 0008), PDF reader,
                          amendments engine and drop-box (inbox.py, ADR 0009)
                          sentence numbers (sentences.py, ADR 0010), section links
                          (links.py: anchor, text fragment or PDF page, ADR 0011),
                          references.py: which passage a text refers to,
                          windows.py: pieces of equal size (ADR 0018, measured and dropped)
  rag/lang/               languages: de.py holds general German (umlauts, endings, stopwords)
  rag/retrieval/          tokenizer.py and bm25.py, ports of lib/german.ts and lib/bm25.ts
                          (parity-tested); bm25.py also filters by visibility, explains scores;
                          dense.py: exact cosine search over stored vectors, and VectorSearch,
                          the interface every dense store satisfies; chroma.py: the same search
                          through embedded Chroma (ADR 0013); hybrid.py: BM25 and dense fused
                          (ADR 0014); rerank.py: the best 30 reordered (ADR 0015);
                          rewriting.py: searches for a question and its rewrites merged (ADR 0016,
                          measured and dropped); graph.py: which passage points to which
                          (ADR 0017: not used when answering, kept for Phase 4); windows.py:
                          from ranked windows back to sections (ADR 0018, dropped)
  rag/embed/              what is embedded, the vector store, worker.py (the only code that loads
                          the model, runs alone on the compute machine, ADR 0012)
  rag/rerank/             the reranker's scores: pairs, store, and its own worker.py; both workers
                          are sent and started by rag/compute.py
  rag/rewrite/            rewrites by a local model in Ollama: requests, store, own worker.py.
                          Dropped (ADR 0016), kept to measure again
  rag/models/writer.py    the language model behind one interface: Ollama, Anthropic, OpenAI format
  rag/models/             the live models: server.py (runs alone on the compute machine, keeps both
                          loaded), __main__.py (starts it behind an SSH tunnel), remote.py (the
                          Embedder and Reranker interfaces and their client), ADR 0020
  rag/retrieval/live.py   today's ranking for a live question, and its modes full, hybrid, bm25
  rag/generate/answer.py  question and passages → claims with their sources, or a refusal (ADR 0022)
  rag/api/                FastAPI: app.py (/search, /answer, /documents, /health), documents.py, auth.py (profile from the staff key,
                          ADR 0021), settings.py (environment, checked at start)
  rag/eval/               golden-set validation, metrics, reports; chroma_check.py compares
                          Chroma with the exact search and times both; index_benchmark.py compares
                          FAISS index types (development dependency, never used by the app);
                          fusion_check.py picks the fusion method by a rule fixed in advance,
                          rerank_check.py whether and how to rerank; both measure with measure.py;
                          latency.py: time per question, added step by step;
                          answers.py judges written answers, run_answers.py has them written;
                          run_windows.py (switch `MEASURED`) and windows_check.py: the dropped
                          search on windows; run_aliases.py (switch `fresh_set`) and
                          aliases_check.py: the ranking without aliases; fresh_sample.py: passages
                          drawn by chance, and folders for agents that must not see aliases
  domains/steuer/         tax-law pack: corpus and golden paths, tiers, front-matter field names,
                          visibility defaults, section markers, tax words of the tokenizer,
                          embeddings/ and rerank/ (generated, committed); benchmark_laws.py: laws
                          downloaded for the FAISS benchmark only, never part of the corpus
  tests/fixtures/minimal_pack/  domain-neutral pack the core is tested on
corpus/                   source documents, shared by web and Python
sources/                  drop-box: <id>.toml descriptions (committed) + raw PDF/HTML (not)
eval/datasets/            golden.jsonl — the evaluation set; fresh.jsonl — 30 frozen questions (ADR 0019);
                          answer-trial.jsonl — 15 to refuse, for trying prompts (ADR 0022)
eval/reports/             committed eval reports, one per run
docs/                     ROADMAP.md, adr/
```

## Things that will bite you

**German tokenises badly.** Compound nouns ("Umsatzsteuervoranmeldungsfrist") break lexical
retrieval without compound splitting. That is what `zerlegen()` in `apps/web/lib/german.ts` is for, and
`split_compound()` in `services/rag/rag/retrieval/tokenizer.py`.

**Two tokenizers, two BM25, one behaviour.** The app's fallback ranks with `lib/german.ts`, the Python service with
`rag/retrieval/tokenizer.py`; the word lists are constants in the first; for the second, general
German is in `rag/lang/de.py` and tax words in `[tokenizer]` of `pack.toml` (ADR 0007, point 4),
mirrored by hand. After any change run
`npm --prefix apps/web run export:parity` and commit both files in `tests/fixtures/`:
`tests/test_tokenizer_parity.py` compares the lists and the tokens of every indexed text exactly,
`tests/test_bm25_parity.py` compares the top 25 of every golden question, and CI fails on a stale
fixture. A corpus or golden-set change makes them stale too. Scores are added in a loop, not with
`sum()`, which rounds differently from JavaScript. Python's `\s`,
`\d` and case folding differ from JavaScript's; the module docstring says how.

**References are exact tokens.** "§ 14 Absatz 1 Satz 8 UStG" gives `para:14`, `para:14:ustg`,
`para:14:1` and `para:14:ustg:1`: any chain of `GLIEDERUNG` words (`subdivisions` in `pack.toml`) with
their numbers may stand between the paragraph and its law, and the number after an `ABSATZWOERTER` word
(`section_words`) goes into the token. Lists and ranges ("§§ 14, 14a", "Absatz 3 und 4") give only
their first number. The golden set hardly cites laws: check changes with
`python -m rag.eval.probe_references` (`eval/reports/2026-12-20-retrieval-bm25-py-absatz-token.md`).

**Fusion alone loses exact references** (ADR 0014). Dense retrieval on section text finds a
paragraph asked for by its number once in 168, and drags every fusion down; one candidate passed all
4 `exact_ref` golden cases and still found only 120 of the paragraphs, BM25 160. `citing()` in
`rag/retrieval/hybrid.py` puts a passage first that matches the same `para:` tokens as BM25's best
one; if several of its document do ("§ 19 UStG" without an Absatz), fusion chooses among them. A passage that
*is* the paragraph (`Hit.itself`: its own citation, and the question names its law) goes before a letter
that cites it, however far down BM25 has it; BM25 alone does not do this. So "Was sagt die GoBD zu § 147 Abs. 6 AO?" gives the law first, on purpose.
`tests/test_exact_references.py` asks for all 168 Absätze and 23 paragraphs.
Check any change to ranking with `python -m rag.eval.fusion_check`, not the golden set alone. A fused
score is relative to its question: never compare it between questions, never use it as a threshold.

**Vectors are committed, and go stale.** Changing a corpus text, title or citation, a golden question,
or adding an Absatz (its reference question in `rag/eval/probe_references.py`), needs new vectors:
run `make embed` with `TAXHUB_COMPUTE_HOST` set and commit
`services/rag/domains/steuer/embeddings/`. `tests/test_embeddings_current.py` fails otherwise. Only
new texts are computed. After a merge conflict there, take both files from one side and run it
again. `worker.py` runs without this repository: it must not import `rag`, and its
key formula is a copy of the one in `rag/embed/inputs.py` (a test compares them). Aliases are not
embedded, on purpose (ADR 0019). No machine name belongs in the code.

**Rerank scores are committed too, and go stale more easily** (ADR 0015). They cover the
hybrid's best 30 passages of every measured question, so any change to corpus, tokenizer, BM25 or
fusion moves some passages in or out: run `make embed`, then `make rerank`, and commit
`services/rag/domains/steuer/rerank/`. `tests/test_rerank_current.py` fails otherwise. The reranker
alone is no better than the hybrid and prefers long sections; its gain comes from averaging. It needs
citation and title in front of the text. Scores are raw: `CrossEncoder` squeezes them to 0 to 1
by default, where clear matches look the same.

**Questions are not rewritten, on purpose** (ADR 0016). `legal`, `hyde` and `multi` with a local 8B
model put no more right paragraphs first than the reranker alone. `rewrites.json` is a record, not
maintained: a changed golden question does not need `make rewrite`. To measure again (better model,
other weights), fill `MAINTAINED` in `rag/rewrite/inputs.py`, then `make rewrite embed rerank`, and
empty it again if nothing passes and run `make embed rerank`, which then remove what was added. Never tune the prompts on the golden set; that is what
`eval/datasets/rewrite-trial.jsonl` is for.

**References are not followed after the search, on purpose** (ADR 0017). On 12 questions whose answer
spans a reference, adding linked passages found at most 1 more of 24 paragraphs than reading 3 more
passages, which already finds 21: rarely needed here, not proven useless. To measure again (larger corpus), set `linked_set` in `pack.toml`, then `make embed rerank
eval-graph`; take it out again and run `make embed rerank`, which removes what was added. A new law in
the corpus needs its line in `[references.laws]` of `pack.toml`, or references to it count as unknown.
Two readers of references exist: the tokenizer's makes tokens for matching and must equal the
app's; `rag/ingest/references.py` resolves "Absatz 2" or "der Abgabenordnung" to a passage. Do not merge them.

**Sections are searched, not windows, on purpose** (ADR 0018). Three ways to search pieces of 720
characters and cite sections each put the right document first for 87 of 98 questions, today's ranking 88.
To measure again (larger corpus), set `MEASURED = True` in `rag/eval/run_windows.py`, then `make embed
rerank eval-windows`; set it back to `False` and run `make embed rerank`, which removes what was added. A
window never crosses a change of visibility: a mixed one would either leak internal text or, hidden, take
the public sections next to it away from clients.

**The live service is a second way to the same ranking** (ADR 0020). `rag/retrieval/live.py` names the
ranking in use (`READING`, `FUSE`, `ORDER`); `tests/test_live.py` compares it with
`header-header-averaged-cited` on every golden question, so a new ranking is changed in both. Live
scores differ slightly from the committed ones, by 0.016 at most (half precision, other groups of
passages), so two nearly equal passages can swap places: run `make eval-service` after touching
`rag/models/` or `live.py`, and explain every difference. `server.py` must not import `rag`. Never log
a question or put it into an error message. Other programs use the same graphics card: look at
`ollama ps` there before trusting a time or a memory figure.

**Written answers: the form is checked, the truth is not yet** (ADR 0022). `rag/generate/answer.py` removes sources the model was
not given; a real id under a false sentence passes. The prompt is `domains/steuer/prompts/answer.md`: change it on the trial only
(`make eval-answers ARGS="trial --local …"`: `fresh`, `linked`, `answer-trial`), never on golden questions. Three
versions were measured; a stricter one refuses everything it should and a quarter of what it should not
(`eval/reports/2027-01-01-answers-trial.md`). `SCHEMA` must not list the allowed ids: an invention would then look like a real
source. Ollama cuts a long text silently unless told `truncate: false`. `reason` is never shown to a caller. With
all three models loaded an 8 GB card is full, and the reranker can time out.

**Judged right is not true.** The evaluation by code counts an answer as right if the paragraph and the numbers are; "20.000 Euro
liegt über 25.000 Euro" passes. The first example on the page gets that answer every time (ADR 0023): the first case for step 5. Do not
replace the example to hide it.

**The local model is loaded before it is asked** (ADR 0023). Ollama gives up loading when the caller hangs up, and next to the search
models loading took 115 s: a question with a timeout of 45 s kept the model from ever being ready. `LoadedFirst` in
`rag/models/writer.py` loads in a thread and answers `StillLoading` meanwhile, which starts no pause.

**The page and the service share examples.** `services/rag/tests/fixtures/service-answers.json` is checked by `tests/test_api.py`
against the real answers and read by `npm run test:dienst`. Change a field of the API in both, and in `lib/dienst.ts`.

**Chroma is rebuilt, never committed, and approximate** (ADR 0013). `services/rag/.cache/chroma/`
is built from the committed vectors and rebuilt when its fingerprint (chunks, metadata, vectors,
settings) or its record count differs; delete it freely. Its HNSW search can miss true neighbours:
at Chroma's default `ef_search` (100) it did, differently on every build, so `SEARCH_EF` in
`rag/retrieval/chroma.py` is 400. Re-measure with `python -m rag.eval.chroma_check` when the corpus
grows: the same setting misses more in a larger collection
(`eval/reports/2026-12-22-faiss-index-benchmark.md`). Telemetry is off in code. Chroma 1.x needs
`onnxruntime`, which has no Python 3.15 wheel:
the service is pinned to Python 3.12 (`services/rag/.python-version`, `requires-python <3.15`);
unpinned, `uv` resolves Chroma 0.3 with PyTorch.

**Amounts are one token.** `betraegeZusammenfassen()` in `lib/german.ts` joins "40.000" and
"25 000" into "40000"/"25000", except after a reference word ("Absatz 2 200 000 Euro" is Absatz 2
and 200000). The stopword list is folded like the words it is checked against. Both rules are in
`npm run test:german` (CI) and, case for case, in `tests/test_tokenizer.py`. Matching words cannot tell
that 22 000 is below 25 000: threshold questions are a known BM25 weakness, measured in
`eval/reports/2026-12-05-retrieval-bm25-ts-tokenizer.md`.

**`aliase` stay, and a new document needs them** (ADR 0019), unless it has very many sections (ADR 0009). § 19 UStG never contains the word
"Kleinunternehmerregelung". Dense retrieval and the reranker do only part of their work: without aliases the
right document comes first for 81 of 98 golden questions instead of 88, and for 18 instead of 23 of the 30 in
`eval/datasets/fresh.jsonl`, written by agents that had seen no alias. To measure again, set `fresh_set` in
`pack.toml`, then `make embed rerank eval-aliases`; take it out and run `make embed rerank`, which removes what
was added. Whoever has read the aliases must not write the questions that test them: draw passages with
`rag/eval/fresh_sample.py` and use agents that do not receive this file (type `Explore`). The questions of
`fresh.jsonl` are frozen, and have been seen: a new decision needs new ones.

**The refusal gate is not a score threshold, deliberately.** Measured on the golden set
(`eval/reports/2026-12-03-retrieval-bm25-ts.md`): a threshold strict enough to refuse every
out-of-corpus question would also refuse 58% of answerable ones. Coverage is judged by the model over
retrieved candidates, then verified server-side. Do not "simplify" this into a threshold, for BM25
or for vector similarity.

**On a small corpus, Hit@3 and Recall@5 are nearly free.** The eval report prints a random-ranking
row; compare against it. Hit@1 and MRR are the meaningful numbers until the corpus grows.

**Relevance labels are document-level on purpose.** `expected_docs` survives any chunking change;
`expected_spans` (`UStG-19#abs3`) measures citation precision. Rankings of chunk ids are collapsed
to documents for the document metrics; the span rows score the chunk ids directly. Every expected
span must be a chunk id of the current index (`load_cases(known_span_ids=…)`): a chunking change
that renames sections breaks the golden set loudly, not the scores quietly.

**Timeouts exist for a reason.** The Anthropic client of `/api/draft` has `timeout: 45_000, maxRetries: 1`, the app waits 50 s for
the service, and the browser fetch has a 55s AbortController. Without them a stalled request hung the dev server so hard
that Ctrl+C stopped responding. Keep equivalent timeouts in the Python service.

**`pdf-parse` is imported via a runtime-built specifier** in `apps/web/scripts/ingest.ts` so TypeScript does
not resolve it at compile time. It is optional; a static import breaks the build.

**Two corpus readers, one behaviour.** Until the Python service builds the index, both
`apps/web/scripts/ingest.ts` and `services/rag/rag/ingest/` read and chunk `corpus/`. The section
rules live in `pack.toml` (`[[chunking.markers]]`) and are mirrored by hand in `MARKER` in
`ingest.ts`. `tests/test_ingest_parity.py` compares every chunk (id, citation, text, offsets,
visibility, hash, sentences, url) and fails if they disagree. The sentence reader is
`lib/saetze.ts` in TypeScript, `spans()` in `rag/ingest/sentences.py`; section links are
`lib/abschnittslink.ts` and `rag/ingest/links.py`, with the `[[links]]` rules of `pack.toml`
mirrored in `REGELN`. Change one, change the other.

**Chunk ids contain `#` and `.`** (`UStG-19#abs3`, `KANZLEI-FRIST-01#2.2`). The model cites them
inline as `[ID]`; the pattern that extracts them is `ZITAT_ID` in `apps/web/lib/types.ts`. A
pattern without `#` silently strips every valid citation as "invented". The model sees and cites
sections, not documents: a bare `[UStG-19]` is not in the candidate set and is stripped.

**Visibility fails closed** (ADR 0006). `BM25Index.search()` has no default for `visible`: every
retriever must be told what the caller may see, and filters before scoring. Word statistics
come from the whole index, so internal chunks slightly influence the order of public ones (measured,
`eval/reports/2026-12-19-retrieval-bm25-py.md`). The app's TypeScript index ranks everything; `fundstellen()` in
`lib/extraktiv.ts` drops hidden passages before it cuts the list. Every tier needs a default in `pack.toml`; firm documents
are internal except sections listed in `oeffentliche_abschnitte`. A listed section that does not
exist in the text is an ingestion error. Client golden cases may only expect public passages
(`test_client_cases_expect_only_public_passages`).

**BMF-Schreiben are consolidated versions, built from data** (ADR 0009). `corpus/GoBD.md` and
`corpus/E-Rechnung-2024.md` are generated from a PDF and the amendments in `sources/<id>.toml`;
never edit the corpus file by hand, add or fix an `[[amendment]]` and re-import. A letter that
inserts margin numbers ("6a") gets `rz = "6a"`; one that supplements without amending
(E-Rechnung-2026) is a document of its own. Every old wording is checked to occur exactly
as often as expected, and every item of a letter must be applied or skipped with a reason. The
PDFs are not in git; without them `make ingest` keeps the committed corpus file. Document-level
aliases are indexed with every section, so a 185-section document has none (measured).

**npm symlinks fail on some mounted filesystems.** If `node_modules/.bin` comes out empty,
`rm -rf node_modules && npm install` on a local (non-mounted) path. `tsc --noEmit` can also be very
slow there; CI runs it on Linux.

## Commands

Run from the repository root (`make` wraps `npm --prefix apps/web`), or `npm run …` inside
`apps/web`.

```bash
make dev                # localhost:3000
make models             # embedding model and reranker on TAXHUB_COMPUTE_HOST, through a tunnel
make service            # RAG service on 127.0.0.1:8000; TAXHUB_STAFF_KEY makes a caller staff
make ingest             # sources/ → corpus/ (skipped without raw files), then corpus.json
make check-key          # diagnose the API key without printing it
make check-corpus       # validate corpus/ with the Python reader
npm --prefix apps/web run build   # runs ingest first via prebuild
make eval-retrieval     # Python BM25, filtered, next to the app's → eval/reports/ (needs uv)
make embed              # vectors of new texts, on TAXHUB_COMPUTE_HOST (ssh name or "local")
make rerank             # missing reranker scores, same machine, after make embed
make eval-dense         # dense retrieval next to BM25, from the committed vectors
make eval-chroma        # the same through Chroma, checked against exact search and timed
make benchmark-indexes  # FAISS Flat, HNSW, IVF on 50,000 passages (fetch and embed them first)
make eval-hybrid        # BM25 and dense fused, candidates judged by a fixed rule
make eval-rerank        # the hybrid's best 30 reranked, judged by a fixed rule
make eval-rewrite       # the dropped rewriting experiment; first fill MAINTAINED (ADR 0016)
make eval-graph         # following references, dropped; first set linked_set (ADR 0017)
make eval-windows       # searching windows, dropped; first switch on MEASURED (ADR 0018)
make eval-aliases       # today's ranking with and without aliases; first set fresh_set (ADR 0019)
make eval-latency       # time per question of every way of searching, models on TAXHUB_COMPUTE_HOST
make eval-service       # the whole chain live: ranking, leaks, fallback, time (ADR 0020)
make eval-answers       # ARGS="golden" or "trial --local <model>": answers written and judged (ADR 0022)
make eval-chunking      # same BM25 over structural / fixed / parent-child / document cuts
make test-rag           # Python tests
make lint-rag           # ruff + mypy
```

`apps/web/.env.local` needs `TAXHUB_STAFF_KEY`, the same value as the service, and only for e-mail drafts
`ANTHROPIC_API_KEY=sk-ant-...` (no quotes, no trailing space). Next.js reads env
only at startup — restart after changing it. Never commit it; the repo is public.

## Evaluation

`eval/datasets/golden.jsonl` is the source of truth for quality. `reviewed: true` means the case went
through the review process described in `eval/datasets/README.md` and the owner accepted it. New
cases start at `reviewed: false`; never flip that flag yourself. When the
corpus grows, out-of-corpus cases that become answerable (e.g. q057, q058) are updated, not deleted.

## Fallback behaviour

Service: language model down or loading → passages (`status: "passages"`); reranker down → hybrid; vectors or vector store
down → BM25 only. Service off, slow, refusing the key or answering in another form → `apps/web/lib/extraktiv.ts` finds passages in the
app's own corpus. The page shows both as `status: "fundstellen"` under an orange banner with the reason. **It never asserts an answer in
this mode**, never shows a broken page, and never falls back to a paid model. Internal passages in the fallback need the staff key
(`darfInternes()` in `lib/antworten.ts`).

## Corpus

23 statutes (public domain under § 5 UrhG), 3 BMF-Schreiben, plus 4 synthetic firm-handbook documents **clearly
labelled as synthetic** in data and UI. § 19, § 13b UStG, § 257 HGB, § 149 AO were taken from
dejure.org and verified by hand. Every statute carries its sentence numbers as superscripts
glued to the first word ("(3) ¹Ein … ²Der Verzicht", ADR 0010): printed by the source where it
prints them, written by the importer's rules (`rag/ingest/sentences.py`) elsewhere. Chunks stay
Absätze and list their sentences (`saetze`); numbers that do not run 1, 2, 3 fail ingestion.
§§ 12, 14, 14a, 15, 18, 19a UStG, §§ 108, 109, 147, 152, 233a, 355 AO, §§ 4, 6, 7, 7g EStG and
§§ 2, 3, 57 StBerG are imported from gesetze-im-internet.de (ADR 0008): `make import-sources` re-fetches them, keeps hand-written
aliases, and never touches the four dejure files. A new statute goes into
`services/rag/domains/steuer/import-sources.sh`, then gets its aliases by hand. The BMF-Schreiben
(tier `verwaltungsanweisung`, chunked by margin number: `GoBD#rz121`, "GoBD Rz. 121") come
through the drop-box (ADR 0009): the GoBD and the E-Rechnung letter of 2024 as consolidated
reading versions, the E-Rechnung letter of 2026 as published. Citations say "Rz." even where a
letter says "Rn." (same numbers, one citation format per tier). A PDF or another raw file
goes into `sources/` with a `<id>.toml` description, never into `corpus/`. Next additions are
listed in Phase 1 of `docs/ROADMAP.md` and `corpus/_SOURCES.md`.

## Demo script

1. *"Ich habe letztes Jahr 20.000 Euro Umsatz gemacht…"* → answers from § 19 UStG
2. *"Stimmt es, dass die Kleinunternehmergrenze bei 22.000 Euro liegt?"* → corrects the false premise
3. *"Wie lange ist die Kündigungsfrist in meinem Arbeitsvertrag?"* → **refuses and escalates**

Planned (Phase 4): the same internal question asked as client and as staff, showing the client
gets an escalation and no internal passage.

Number 3 is the point. Most demos answer everything. If it ever produces an answer, that is a P0 bug.
`npm run test:retrieval` (CI) checks that questions 1 and 2 keep their document first; question 3
is judged by the model, never by a retrieval score.
