# Alias Retirement: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Decide, by a rule fixed in advance, whether the Python search still needs hand-written aliases, on the golden set and on 30 questions written by an agent that never saw them.

**Architecture:** `BM25Index` learns to leave aliases out. `run_aliases.py` builds today's ranking on such an index and says which scores it needs; `aliases_check.py` holds the rule and writes the report. `fresh_sample.py` draws the passages and writes folders without aliases for the agents that write and label the questions. Naming `fresh_set` in `pack.toml` is the switch, as `linked_set` was: unnamed, nothing more is computed.

**Tech Stack:** Python 3.12, numpy, pytest, ruff, mypy strict; `bge-m3` and `bge-reranker-v2-m3` on the compute machine through the existing workers.

**Spec:** docs/superpowers/specs/2026-12-31-alias-retirement-design.md

## Global Constraints

- The rule of the spec is code and committed (Task 3) before any fresh question exists (Task 5), and is not changed afterwards.
- One candidate: today's `header-header-averaged-cited` with a BM25 that leaves aliases out of its scores and of its word statistics. No weight is tuned.
- No search, embedding or reranker sees a fresh question before the owner has accepted it. After that no question or label changes.
- `BM25Index` counts aliases by default. The parity tests with the app do not change. Nothing in `apps/web` or `corpus/` changes.
- Hidden passages are left out before ranking (ADR 0006); `visible` never gets a default.
- `rag/` never imports `domains/` and holds no tax word (ADR 0007). Readable hand-written code, English, docstrings that say why.
- No agent sets `reviewed`; only the owner's answer does. No call to a generative API: questions are written by agents of the coding session.
- No machine name or address in the repository. `learning/` is never committed.
- Before every commit, from `services/rag`: `uv run pytest -q`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy rag tests domains`. Called "the four checks" below.

## Review Focus

1. A client question and the ranking without aliases: never an internal passage, neither ranked nor sent to the reranker. (Task 2)
2. `fresh_set` named while a case is unreviewed: `make embed`, `make rerank` and `make eval-aliases` all refuse. (Task 2)
3. `fresh_set` not named: `make embed` and `make rerank` need exactly what they need today. (Task 2)
4. A loss of exactly the allowed size passes, one more fails, in each of the three groups. (Task 3)
5. The folders for the agents: no alias in them, and nothing that says what is measured. (Task 4)

## Files

| File | Responsibility |
|---|---|
| `services/rag/rag/retrieval/bm25.py` | `aliases=False` |
| `services/rag/rag/domain.py`, `domains/steuer/pack.toml` | `fresh_set` under `[eval]` |
| `services/rag/rag/eval/run_aliases.py` | the fresh cases, the ranking without aliases, the pairs it needs |
| `services/rag/rag/embed/__main__.py`, `rag/rerank/__main__.py` | add those questions and pairs |
| `services/rag/rag/eval/aliases_check.py` | rule, report |
| `services/rag/rag/eval/fresh_sample.py` | the draw, the folders for the agents |
| `services/rag/rag/eval/review_sheet.py` | names the set it shows |
| `eval/datasets/fresh.jsonl`, `eval/datasets/README.md` | the questions and how they were made |
| `services/rag/tests/test_bm25.py`, `test_run_aliases.py`, `test_aliases_check.py`, `test_fresh_sample.py`, `test_fresh_set.py` | tests |

---

### Task 1: BM25 without aliases

**Files:** Modify `rag/retrieval/bm25.py`, `tests/test_bm25.py`

**Interfaces:**
- Produces: `BM25Index(chunks: Sequence[Chunk], tokenizer: Tokenizer, *, aliases: bool = True)`. `search` is unchanged.

- [ ] **Step 1: Failing tests:**
  - `test_without_aliases_a_word_only_an_alias_supplies_finds_nothing`: found with the default, `[]` with `aliases=False`
  - `test_without_aliases_the_index_equals_one_of_documents_that_have_none`: on the real corpus, for every golden question, ids and scores of `BM25Index(chunks, t, aliases=False)` equal those of the default index over the same chunks with `aliases=()`. This covers word rarity and average length, not only the counts.
- [ ] **Step 2:** `uv run pytest -q tests/test_bm25.py` → FAIL, unexpected keyword `aliases`.
- [ ] **Step 3: Implement.** The docstring says why the default stays: the app counts them, and both must rank alike.
- [ ] **Step 4:** the same command → PASS; `tests/test_bm25_parity.py` → PASS, unchanged.
- [ ] **Step 5:** The four checks; commit `BM25 can leave aliases out`

### Task 2: The ranking without aliases, and what it needs computed

**Files:** Create `rag/eval/run_aliases.py`, `tests/test_run_aliases.py`; modify `rag/domain.py`, `domains/steuer/pack.toml`, `rag/embed/__main__.py`, `rag/rerank/__main__.py`, `rag/eval/graph_check.py`, `rag/eval/dataset.py`, `tests/test_rerank_scores.py`

**Interfaces:**
- Consumes: Task 1; `hybrid_index(name, lexical, chunks, vectors)`, `reranked_search(candidate, index, vectors, scores)`, `BASE`, `TOP_STAGE`, `READING` (`rag.eval.run_rewrite`), `Pair`, `embedded_text`, `vector_of`, `DEPTH`.
- Produces:
  - `DomainPack.fresh_set: Path | None = None`, read from `[eval] fresh_set` like `linked_set`; in `pack.toml` a commented line with the two commands that add and remove what it needs
  - `accepted(cases)` moves from `graph_check` to `rag/eval/dataset.py`, unchanged; `graph_check` imports it
  - `run_aliases.fresh_cases(pack: DomainPack) -> list[Case]`: `[]` when `fresh_set` is not named; otherwise the cases, after `accepted`
  - `run_aliases.bare_index(pack: DomainPack, chunks: Sequence[Chunk]) -> BM25Index`
  - `run_aliases.alias_pairs(pack, chunks, asked: Sequence[tuple[str, str]]) -> list[Pair]`: `[]` when `fresh_set` is not named; otherwise, for the questions asked and no others, the best `DEPTH` of the hybrid `TOP_STAGE` on `bare_index`, in `READING`

- [ ] **Step 1: Failing tests:**
  - `test_unnamed_nothing_more_is_needed`: `fresh_cases` and `alias_pairs` return `[]` without loading vectors; `needed_questions` equals what it is today
  - `test_unreviewed_questions_stop_every_command`: a file in `tmp_path` with one case `reviewed: false`; `needed_questions`, `asked_questions` and `fresh_cases` each raise `SystemExit` naming its id
  - `test_named_every_fresh_question_needs_a_vector_and_is_asked_as_its_audience`
  - `test_pairs_are_only_for_the_questions_asked`
  - `test_pairs_never_join_a_client_question_with_an_internal_passage`, with a guard that a staff question does get one
  - `test_the_reranker_reads_what_bm25_without_aliases_finds`: some passage is among the pairs that today's hybrid does not have in its best 30
  - in `test_rerank_scores.py` the upper bound allows `DEPTH` more per question while `PACK.fresh_set` is named
- [ ] **Step 2:** `uv run pytest -q tests/test_run_aliases.py` → FAIL, no module `run_aliases`.
- [ ] **Step 3: Implement.** `needed_questions` and `asked_questions` add the fresh cases where they add the linked ones; `needed_pairs` adds `alias_pairs`. Invented vectors in tests: `SomeVector` of `tests/test_run_rewrite.py`.
- [ ] **Step 4:** the same command, then `tests/test_embeddings_current.py tests/test_rerank_current.py tests/test_graph_check.py` → PASS.
- [ ] **Step 5:** The four checks; commit `Today's ranking without aliases, computed only while it is measured`

### Task 3: The rule and the report

**Files:** Create `rag/eval/aliases_check.py`, `tests/test_aliases_check.py`; modify `Makefile`, `CLAUDE.md` (command list)

**Interfaces:**
- Consumes: Task 2; `Result`, `measure`, `first_places` (`rag.eval.measure`); `REFERENCES`, `sign_test` (`rewrite_check`); `comparison`, `passages` (`windows_check`); `probe_questions`, `name_sections`.
- Produces:
  - `MAY_LOSE = {"references": 1, "fresh": 1, "golden": 3}`; `FOUND = {"documents": "documents first", "paragraphs": "paragraphs first", "found12": "expected paragraphs in first 12"}`; `RULE: tuple[str, ...]`, the four sentences of the spec
  - `lost(without: Result, with_: Result, allowed: int, names: Mapping[str, str]) -> list[str]`: in words, every number lower by more than `allowed`
  - `decide(golden: tuple[Result, Result], fresh: tuple[Result, Result]) -> tuple[bool, list[str]]`, each pair `(with, without)`: whether aliases retire, and one sentence per group with the numbers
  - `alias_only(case: Case, chunks: Sequence[Chunk], tokenizer: Tokenizer) -> bool`: a token of the question stands in the aliases of an expected document and in none of its texts, titles and citations
  - `make eval-aliases`

- [ ] **Step 1: Failing tests** for `decide`, one number changed at a time from two equal results: each reference count −1 passes, −2 fails; each of the three numbers on fresh −1 passes, −2 fails; on golden −3 passes, −4 fails; a gain elsewhere never makes up for a loss; the four outcomes of the spec's table each print their reading. For `alias_only`: true for a word only an alias has, false when the text has it too, false for an alias of another document. And `test_the_check_refuses_to_run_without_fresh_questions`, with a message that says what to do.
- [ ] **Step 2:** `uv run pytest -q tests/test_aliases_check.py` → FAIL.
- [ ] **Step 3: Implement.** The report, `eval/reports/<date>-alias-retirement.md`, written with `write_report` so that a hand-written `## Reading` survives, has in this order:
  1. what `with` and `without` mean, and that aliases were never embedded
  2. stages BM25, dense, hybrid, reranked, `with` and `without`, documents and paragraphs first, for each set; the golden set also split into cases before `q097` and from `q097` on, whose questions and aliases one session wrote
  3. for each set the number of questions with `alias_only`
  4. the reranked rows with all numbers of `table_row` for golden; without the reference columns for fresh, whose `measure` gets no probe
  5. the rule and `decide`'s sentences, then `**Aliases retire from the Python search.**` or `**Aliases stay.**`
  6. per set the questions gained and lost, and the sign test (`comparison`)

  Before writing, `main` stops if a client question of either set has an internal passage in either ranking.
- [ ] **Step 4:** the same command → PASS.
- [ ] **Step 5:** The four checks; commit `Alias check: one candidate, the rule fixed before the questions exist`

### Task 4: The draw and the folders for the agents

**Files:** Create `rag/eval/fresh_sample.py`, `tests/test_fresh_sample.py`; modify `rag/eval/review_sheet.py`, `tests/test_review_sheet.py`

**Interfaces:**
- Produces:
  - `drawn(chunks: Sequence[Chunk], seed: int) -> dict[str, list[Chunk]]`: per document, in corpus order, its passages in random order; public ones only, or all of them if the document has no public one
  - `write_passages(folder: Path, passages: Sequence[Chunk]) -> None`: `01.txt` … with citation, title, `Asked by: client` or `staff`, and text
  - `write_corpus(folder: Path, chunks: Sequence[Chunk]) -> None`: one file per document; per passage its id, citation, title, visibility, text
  - commands `python -m rag.eval.fresh_sample draw --seed 1`, `… passages <folder> <id> …`, `… corpus <folder>`; both folder commands refuse a folder that is not empty or lies inside the repository
  - `review_sheet.render(cases, documents, name: str = "golden")`: title, heading and the file to edit follow the name; `main` passes the stem of `--dataset`

- [ ] **Step 1: Failing tests:** the same seed gives the same draw twice, another seed a different one; every document appears once; only a document without public passages gives internal ones; the text files hold no alias that is not also in a text, title or citation (checked over all 263), and none of the words `alias`, `aliase`, `golden`, `BM25`; both refusals; the review sheet of `fresh.jsonl` never says "Golden set", and shows no alias.
- [ ] **Step 2:** `uv run pytest -q tests/test_fresh_sample.py tests/test_review_sheet.py` → FAIL.
- [ ] **Step 3: Implement.** `draw` prints the first five of each document with id and text.
- [ ] **Step 4:** the same command → PASS.
- [ ] **Step 5:** The four checks; commit `Draw passages by chance and hand them over without aliases`

### Task 5: The fresh questions

Done by the session that runs this plan, not by an implementer: the implementers have read `CLAUDE.md` and this plan.

**Files:** Create `eval/datasets/fresh.jsonl`, `tests/test_fresh_set.py`; modify `eval/datasets/README.md`

- [ ] **Step 1: Failing tests** in `test_fresh_set.py`: ids `f01` to `f30`; the first expected span of each case is its drawn passage, and these cover all 30 documents once; every span is a chunk id; every key fact is quoted in a cited passage; `visibility_problems` finds none; no question names a paragraph (as in `test_linked_set.py`); none shares five words in a row with a golden question (`shares_wording`). `reviewed` is not tested. Run → FAIL, no file.
- [ ] **Step 2: Draw** with seed 1. Take the first passage of each document. Skip one only if nobody outside a tax office could need it: it is repealed, only defines a term, only points to another passage, or only addresses authorities. Note each skip with its reason, before any question is written.
- [ ] **Step 3: Neutral agents.** A normal agent receives the project's `CLAUDE.md`, which names aliases and this experiment. Use the agent type `Explore`, which should not receive it, and check first: ask one, with nothing else, to quote any project instructions it was given. If it quotes some, stop and ask the owner how to go on. Its answer goes into the README.
- [ ] **Step 4: Write.** One agent gets the folder of `passages` and the task: for each file one question in German, as a person who has this problem, does not know the law and has not read this text would ask it, or an employee of the firm where it says `staff`; one or two quotes from the text that a right answer must contain; no paragraph numbers. Nothing about measuring, searching, or which words to use or avoid.
- [ ] **Step 5: Label.** A second neutral agent gets the folder of `corpus` and the 30 questions with their audience, not the drawn passages: which passages answer each, with a quote for each; for a client only public ones. The labels are the passages it names whose text, read by the session, does answer. If it does not name the drawn passage, the session reads both: the label is added if the passage answers, otherwise the question goes back to the writing agent once, then the next drawn passage is taken.
- [ ] **Step 6:** Write `fresh.jsonl`, all `reviewed: false`, the drawn passage first; `notes` says what was drawn and why other passages count. Tests → PASS. README section: how the questions were made, skips, questions sent back, what the agents were told word for word, limits.
- [ ] **Step 7:** The four checks; commit `Thirty fresh questions, written without sight of aliases`. Review sheet: `uv run python -m rag.eval.review_sheet --dataset ../../eval/datasets/fresh.jsonl --out ../../eval/runs/fresh-review.html`
- [ ] **Step 8: STOP. The owner reviews.** Show the sheet with a short French explanation of each question. Changes the owner asks for are made now. Only on the owner's yes: `reviewed: true` in all accepted cases; commit `Fresh questions reviewed by the owner`.

### Task 6: The measurement

**Files:** Generated: report. `embeddings/` and `rerank/` change locally only.

- [ ] **Step 1:** Name `fresh_set` in `pack.toml`; `make embed`, then `make rerank`, in the background. Expected: 30 vectors and at most 5,500 scores added, none removed; run again, 0 added.
- [ ] **Step 2:** `make eval-aliases` twice. Expected: the same report. The golden row `with` equals the committed one: 88, 74, 0.836, 120, 127, references 4, 162, 160, 55. BM25 and hybrid `without` equal the trial: 50 and 71 documents, 30 and 53 paragraphs.
- [ ] **Step 3:** Two gains and all losses on the fresh questions read against the texts. Every cause the reading will state is checked by a small script first.
- [ ] **Step 4:** The four checks with `fresh_set` named. Commit only the report: `Aliases measured on golden and fresh questions`

### Task 7: The result, written down

**Files:** Create `docs/adr/0019-<result>.md`; modify the report (`## Reading`), `docs/adr/README.md`, `docs/ROADMAP.md`, `CLAUDE.md`, `README.md`, `services/rag/README.md`, `eval/datasets/README.md`

- [ ] **Step 1: Reading:** which row of the spec's outcome table applies, what the reranker recovers that the hybrid does not, the bias of the golden set, chance, and what was known beforehand.
- [ ] **Step 2, if aliases stay:** take `fresh_set` out, `make embed rerank` (they only remove). `git diff --stat origin/main -- services/rag/domains/steuer/embeddings services/rag/domains/steuer/rerank` is empty.
- [ ] **Step 2, if aliases retire:** first a failing test that the ranking `make rerank` maintains equals `without`. Then `run_hybrid.lexical_index(pack, chunks) -> BM25Index`, without aliases, becomes the BM25 of every caller of `hybrid_index` on sections (`rerank/__main__.py`, `run_hybrid`, `run_rerank`, `run_rewrite`, `rewrite_trial`, `rewrite_check`, `rerank_check`, `fusion_check`, `graph_check`, `windows_check`); `build_index` keeps them, since BM25 alone is compared with the app. Take `fresh_set` out, `make embed rerank`, commit the scores. `aliases_check` keeps its own index for `with`.
- [ ] **Step 3:** ADR 0019, roadmap (task 10 ticked, a measured row in the comparison table), `CLAUDE.md` (the paragraph on `aliase`, how to measure again), READMEs.
- [ ] **Step 4: Private notebook** (`learning/`, never committed): what an alias is, why a test set can favour what it tests, fresh questions. Compile twice.
- [ ] **Step 5:** The four checks; commit `Report and ADR 0019: hand-written aliases`

## Closing checks

- `git status --short` is empty; `git diff --stat origin/main -- apps/web corpus` is empty; `git ls-files learning` is empty.
- `git grep -nE "192\.168|\.local\b|TAXHUB_COMPUTE_HOST=[a-z]" -- services docs eval` shows no machine name.
- The four checks pass. One fresh review of the whole branch against spec and plan.
