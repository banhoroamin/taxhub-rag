# Find with Windows, Cite with Sections: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Measure whether today's search gets better when it runs on windows of equal size and answers with sections, and keep at most one way of doing it.

**Architecture:** A window is a `Chunk`, so BM25, dense retrieval, fusion and reranker take it unchanged. New are the cutting (`rag/ingest/windows.py`), three ways from ranked windows back to sections (`rag/retrieval/windows.py`), and the measurement (`rag/eval/run_windows.py`, `windows_check.py`). A switch decides whether `make embed` and `make rerank` compute anything for windows.

**Tech Stack:** Python 3.12, numpy, pytest, ruff, mypy strict; `bge-m3` and `bge-reranker-v2-m3` on the compute machine through the existing workers.

**Spec:** docs/superpowers/specs/2026-12-31-find-with-windows-design.md

## Global Constraints

- Windows of 720 characters are the only candidates; 2,000 is measured at the stages only. Overlap 15%, cut at word boundaries.
- A window never crosses a change of visibility. Hidden passages are left out before ranking (ADR 0006); `visible` never gets a default.
- A window stands for a section if at least half of the section lies in it, or the section fills at least half of the window.
- At most 3 sections per document first in `documents`. Half and half in `averaged`. At most 30 sections, none twice.
- The rule of the spec is code before anything is computed on the compute machine, and is not changed afterwards.
- `rag/` never imports `domains/` and holds no tax word (ADR 0007). Readable hand-written code, English, docstrings that say why.
- Nothing in `apps/web` or `corpus/` changes. No machine name or address in the repository.
- No agent sets `reviewed`. No generative API call.
- Before every commit: pytest, `ruff check`, `ruff format --check`, `mypy rag tests domains`.

## Review Focus

1. An internal section between two public ones of the same document: no window holds text of both, and a client finds the public text on both sides. (Task 1)
2. A section far longer than a window (15,662 characters), and one of a single short line at the end of a document: both belong to at least one window. (Task 1)
3. A question that cites a paragraph while the windows prefer another document: the cited section stays first in all three ways. (Task 2)
4. Windows that find nothing, or fewer than 30 sections in all: today's order, no crash, nothing twice. (Task 2)
5. Switch off: `make embed` and `make rerank` need exactly what they need today. (Task 3)

## Files

| File | Responsibility |
|---|---|
| `services/rag/rag/ingest/windows.py` | cut windows; which sections each stands for |
| `services/rag/rag/retrieval/windows.py` | `replace`, `documents`, `averaged` |
| `services/rag/rag/eval/run_windows.py` | the switch, the search on windows, the texts and pairs it needs |
| `services/rag/rag/eval/windows_check.py` | stages, rule, report |
| `services/rag/rag/embed/__main__.py`, `rag/rerank/__main__.py` | add those texts and pairs |
| `services/rag/tests/test_windows.py`, `test_sections_of_windows.py`, `test_run_windows.py`, `test_windows_check.py` | tests |

---

### Task 1: Cut windows

**Files:** Create `rag/ingest/windows.py`, `tests/test_windows.py`

**Interfaces:**
- Consumes: `Document.text`, `Chunk` (`char_span`, `visibility`, `document_id`), `chunk_document(doc, pack)`.
- Produces:
  - `SIZE = 720`, `OVERLAP = 0.15`
  - `cut(document: Document, sections: Sequence[Chunk], size: int = SIZE) -> list[Chunk]`; ids `UStG-19#w1`, `#w2` … through the whole document (the part before `#` is the document, as `collapse_to_documents` expects), `section=None`, citation and title of the document, no sentences, `text` the verbatim slice at `char_span`
  - `cut_corpus(documents, sections, size=SIZE) -> list[Chunk]`
  - `stands_for(window: Chunk, sections: Sequence[Chunk]) -> list[Chunk]`, in text order; sections of other documents are ignored

- [ ] **Step 1: Failing tests,** on documents built in the test:
  - `test_windows_are_at_most_one_word_longer_than_the_size` and end where a word ends
  - `test_neighbours_overlap_and_leave_no_gap`: every character that is not whitespace is in a window
  - `test_a_window_never_crosses_a_change_of_visibility`: public, internal, public; no window text holds words of two of them; all three texts are found again (Review Focus 1)
  - `test_a_window_stands_for_sections_half_inside_it_or_filling_half_of_it`: one example of each and one of neither, with offsets worked out in the test
  - `test_every_section_belongs_to_a_window`: the whole corpus of the tax pack, both sizes (Review Focus 2)
  - `test_it_works_without_a_domain`: the minimal pack
- [ ] **Step 2:** `uv run pytest -q tests/test_windows.py` → FAIL, module missing.
- [ ] **Step 3: Implement.** Neighbouring sections of the same visibility form a run; each run is cut on its own: end at `start + size`, moved right to the end of the word; the next starts 15% of the size before that end, at the start of a word, and always later than the one before. The last window of a run ends with it.
- [ ] **Step 4:** Same command → PASS. Compare the number of windows with the trial's (558 and 204, cut slightly differently): a figure far away is a bug.
- [ ] **Step 5:** The four checks; commit `Windows of equal size, cut at every change of visibility`

### Task 2: From windows back to sections

**Files:** Create `rag/retrieval/windows.py`, `tests/test_sections_of_windows.py`

**Interfaces:**
- Consumes: `RerankedHit` (`chunk`, `score`, `hybrid.score`, `matches_reference`), `stretched`, `DEPTH`, `stands_for`.
- Produces:
  - `@dataclass(frozen=True) SectionHit: chunk: Chunk; window: Chunk | None` (the best window that stands for it; None if no window found it)
  - `type Way = Callable[[Sequence[RerankedHit], Sequence[RerankedHit], Mapping[str, Sequence[Chunk]]], list[SectionHit]]`: today's sections, ranked windows, window id → sections it stands for
  - `replace_windows`, `documents`, `averaged`, and `WAYS: Mapping[str, Way]` with the names `replace`, `documents`, `averaged`, in this order
  - `PER_DOCUMENT = 3`
  - `final_scores(hits: Sequence[RerankedHit]) -> list[float]`: what ordered them, `stretched(hybrid) + stretched(reranker)`

- [ ] **Step 1: Failing tests,** each order worked out by hand in the test:
  - `test_replace_gives_the_sections_of_each_window_in_todays_order`, sections unknown to today after them in text order
  - `test_documents_takes_the_order_of_the_windows_and_three_sections_each_first`; documents no window found follow in today's order; the rest of each document after that, in the same order of documents
  - `test_averaged_adds_both_scores_on_one_scale`, and a section only one side found gets nothing from the other
  - parametrised over `WAYS`: `test_a_cited_section_stays_first` (Review Focus 3), `test_without_windows_todays_order_stays`, `test_no_section_twice_and_at_most_thirty`, `test_empty_rankings` (Review Focus 4), `test_each_hit_names_its_window`
- [ ] **Step 2:** `uv run pytest -q tests/test_sections_of_windows.py` → FAIL.
- [ ] **Step 3: Implement.** One shared last step for all ways: the section today's ranking marks with `matches_reference` first, duplicates out, at most `DEPTH`. `replace` with fewer than 30 sections: the rest of today's follow. `averaged`: a section's window score is that of its best window; both lists are stretched before they are added.
- [ ] **Step 4:** Same command → PASS. **Step 5:** The four checks; commit `Three ways from ranked windows back to sections`

### Task 3: The search on windows, and what it needs computed

**Files:** Create `rag/eval/run_windows.py`, `tests/test_run_windows.py`; modify `rag/embed/__main__.py`, `rag/rerank/__main__.py`

**Interfaces:**
- Consumes: Tasks 1 and 2; `HybridIndex`, `DenseIndex`, `citing(scores)`, `embedded_text(window, "header")`, `rerank`, `citing(averaged)` of `rag.retrieval.rerank`, `reranked_search`.
- Produces:
  - `MEASURED = False`, the switch, with a docstring that says how to measure again
  - `SIZES = (720, 2000)`
  - `window_texts(pack) -> list[str]` and `window_pairs(pack, chunks, asked) -> list[Pair]`; both `[]` when the switch is off
  - `@dataclass(frozen=True) WindowSearch` with `bm25`, `dense`, `hybrid`, `reranked`, each `(question, audience) -> list of hits`, and `load_windows(pack, size, vectors, scores) -> WindowSearch`
  - `section_search(way: str, today: RerankedSearch, windows: WindowSearch) -> Callable[[str, str], list[SectionHit]]`

Pairs: for 720, every question of `asked`; for 2,000, only the golden questions. 30 windows each, reading `header`.

- [ ] **Step 1: Failing tests** with made-up vectors and scores: `test_switched_off_nothing_more_is_needed` (Review Focus 5), `test_switched_on_every_window_needs_one_vector`, `test_pairs_never_join_a_client_question_with_an_internal_window`, `test_large_windows_are_scored_for_golden_questions_only`, `test_the_search_on_windows_is_todays_with_other_passages` (one section per document shorter than a window: windows and sections give the same documents in the same order)
- [ ] **Step 2:** → FAIL. **Step 3: Implement.** Follow `rag/eval/run_rewrite.py`: the switch is read in `needed_questions`' caller and `needed_pairs`.
- [ ] **Step 4:** → PASS; `test_embeddings_current.py` and `test_rerank_current.py` still pass with the switch off.
- [ ] **Step 5:** The four checks; commit `Search on windows, computed only while it is measured`

### Task 4: The rule and the report

**Files:** Create `rag/eval/windows_check.py`, `tests/test_windows_check.py`; modify `Makefile` (`eval-windows`)

**Interfaces:**
- Consumes: `measure`, `Result`, `first_places`, `changes`, `sign_test`, `write_report`, Task 3.
- Produces: `MORE = 3`; `choose(results: Sequence[Result], today: Result) -> tuple[str | None, list[str]]`; report `eval/reports/<date>-find-with-windows.md`

- [ ] **Step 1: Failing tests** for `choose`: a lost reference is out whatever it gains; +3 documents pass; +3 paragraphs pass; +2 and +2 do not; a gain with a lower MRR, fewer documents, fewer paragraphs, or fewer among the first 6 or 12 does not; a later candidate replaces only with 3 more documents or paragraphs and neither lower; none left. And `test_the_check_refuses_to_run_switched_off`, with a message that says what to do.
- [ ] **Step 2:** → FAIL.
- [ ] **Step 3: Implement.** The report has: the stages (BM25, dense, hybrid, reranked) with the right document first for sections, 720 and 2,000; the candidates in the columns of `rewrite_check.table_row`; the rule, sentence by sentence; per candidate the questions gained and lost and the sign test for documents and for paragraphs; for the questions whose document is wrong today, today's first section and each candidate's with the window that brought it. The hybrid with `header` is the one compared, since the reranker starts from it.
- [ ] **Step 4:** → PASS. **Step 5:** The four checks; commit `Windows check: three candidates, one rule fixed in advance`

### Task 5: The measurement

**Files:** Generated: report. `embeddings/` and `rerank/` change locally only.

- [ ] **Step 1:** Switch on; `make embed`, then `make rerank`, in the background. Expected: about 770 vectors and at most 13,400 scores added, none removed; run again, 0 added.
- [ ] **Step 2:** `make eval-windows` twice. Expected: the same report. Today's row equals the committed one: 88, 74, 0.836, 120, 127, 4, 162, 160, 55.
- [ ] **Step 3:** For every client question and every candidate: no internal section. Two gains and two losses read against the texts.
- [ ] **Step 4:** Every sentence planned for the reading that states a cause is checked against the data by a small script first.
- [ ] **Step 5:** The four checks; commit the report `Windows measured at every stage`. Vectors and scores are committed only if a candidate is kept.

### Task 6: The result, written down

**Files:** Create `docs/adr/0018-<result>.md`; modify the report (`## Reading`), `docs/adr/README.md`, `docs/ROADMAP.md`, `CLAUDE.md`, `README.md`, `services/rag/README.md`

- [ ] **Step 1: Reading:** what length does at each stage, the rule, chance, and what was known beforehand.
- [ ] **Step 2: If nothing passed:** switch off, `make embed rerank` (they only remove). `git diff --stat origin/main` shows both stores unchanged.
- [ ] **Step 3:** ADR 0018, roadmap (task 9 ticked, a measured row in the comparison table), `CLAUDE.md`, READMEs.
- [ ] **Step 4: Private notebook** (`learning/`, never committed): windows and sections, why length matters. Compile twice.
- [ ] **Step 5:** The four checks; commit `Report and ADR 0018: windows and sections`

## Closing checks

- `git status --short` is empty; `git diff --stat origin/main -- apps/web corpus` is empty.
- `git grep -nE "192\.168|\.local\b|TAXHUB_COMPUTE_HOST=[a-z]" -- services docs eval` shows no machine name.
- The four checks pass. One fresh review of the whole branch against spec and plan.
