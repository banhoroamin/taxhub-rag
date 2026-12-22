# FAISS Index Benchmark Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Measure recall, speed, build time and memory of FAISS Flat, HNSW and IVF indexes on 475,
5,000 and 50,000 real German statute passages.

**Architecture:** A pack script downloads laws and cuts them into passages; the existing embedding
update computes their vectors on the compute machine into the git-ignored cache; a generic module
benchmarks the indexes and writes a report.

**Tech Stack:** Python 3.12, faiss-cpu 1.16.1, NumPy, stdlib `urllib`/`zipfile`/`ElementTree`.

**Spec:** `docs/superpowers/specs/2026-12-22-faiss-benchmark-design.md`

## Global Constraints

- `faiss-cpu==1.16.1` in the `dev` dependency group only; the application never imports it.
- `rag/` knows nothing of laws and never imports `domains/` (ADR 0007).
- Download: `https://www.gesetze-im-internet.de`, one request at a time, 0.5 s pause, timeout on
  every request, generic client name, 100 MB hard stop, cached files not fetched again.
- Texts and vectors only in `services/rag/.cache/faiss-benchmark/`; never committed.
- Passages: 40 to 8,000 characters, no duplicates, target 50,000. Left-out counts are reported.
- Queries: the 110 golden questions. Recall is measured against Flat at 12 and 25.
- HNSW: M 16, `efConstruction` 100, `efSearch` 50/100/200/400. IVF: round(√n) lists, `nprobe`
  1/4/8/16/32. Three builds each, passages reordered; one thread for queries.
- No machine name in the repository. Code and docs in English.

Seen in the real files (AO, BGB, UStG): one XML per zip; `norm/metadaten/enbez` is "§ 19";
`norm/textdaten/text/Content/P` is one Absatz; list items (`DT`, `DD`) follow each other with no
space, so joining raw text glues words ("Gegenständea)nicht"); norms without `enbez` are headings,
tables of contents and notes.

## Review Focus

- An interrupted download leaves a truncated zip in the cache: it must not be reused. Task 1.
- A law of the list has vanished, or one file is not readable: skip and name it, do not lose the
  run. Task 1.
- `nprobe` above the number of lists, or an index returning fewer than k results (FAISS pads with
  -1): must not count as found nor crash. Task 2.
- Passages arrive grouped by law, so 5,000 would be one law only: shuffle with a fixed seed. Task 3.
- The compute machine is off: a clear error, and the downloaded texts are kept. Task 3.

---

### Task 1: Laws into passages

**Files:** Create `services/rag/domains/steuer/benchmark_laws.py`,
`services/rag/tests/test_benchmark_laws.py`

**Interfaces — Produces:**
- `MAJOR_LAWS: tuple[str, ...]` (the 33 names of the spec, same order)
- `law_order(catalogue: str) -> list[str]`: major laws present in the catalogue first, then the
  others by SHA-256 of their name
- `passages(xml: bytes) -> list[str]`
- `select(texts: Iterable[str], seen: set[str]) -> tuple[list[str], Counter[str]]`: kept texts, and
  counts under `short`, `long`, `duplicate`
- `Fetch = Callable[[str], bytes]`; `collect(fetch, cache: Path, target: int, limit_bytes: int) ->
  Collection` with `texts: list[str]`, `laws: list[LawEntry]`, `skipped: dict[str, str]`,
  `left_out: Counter[str]`; `LawEntry` has `name, sha256, passages`

- [ ] **Step 1: Failing tests**, on a hand-written XML sample and a fake `fetch`:
  - `test_one_passage_per_absatz_with_spaces_between_list_items`: `(1) Wer 1. kauft, 2. verkauft`
  - `test_norms_that_are_not_sections_are_left_out`: only `enbez` starting with `§` or `Art`
  - `test_major_laws_first_then_a_repeatable_order`; a major law missing from the catalogue is
    not returned
  - `test_short_long_and_duplicate_texts_are_counted`: 39 and 8,001 characters out, 40 and 8,000 in
  - `test_collection_stops_at_the_target_and_at_the_size_limit`
  - `test_cached_laws_are_not_fetched_again`; `test_a_truncated_cache_file_is_fetched_again`
  - `test_an_unreadable_law_is_skipped_and_named`
- [ ] **Step 2:** `uv run pytest tests/test_benchmark_laws.py -q` → FAIL, module not found.
- [ ] **Step 3: Implement.** Cache files are written to a temporary name, then renamed. The real
  `fetch` pauses and has a timeout.
- [ ] **Step 4:** file, suite, ruff, mypy → pass. Run them at the same time.
- [ ] **Step 5: Commit** `Benchmark material: German laws cut into passages`.

### Task 2: Index benchmark

**Files:** Create `services/rag/rag/eval/index_benchmark.py`,
`services/rag/tests/test_index_benchmark.py`; modify `services/rag/pyproject.toml`, `uv.lock`

**Interfaces — Produces:**
- `recall(found: NDArray[np.int64], truth: NDArray[np.int64], k: int) -> float`: mean share of the
  true top k present in the found top k; -1 never counts
- `Row` (frozen dataclass): `size: int, index: str, setting: str, recall12: tuple[float, float],
  recall25: tuple[float, float], median_ms: float, p95_ms: float, build_s: float, megabytes: float`;
  recalls are (lowest, highest) over the builds
- `benchmark(vectors, queries, builds: int = 3, seed: int = 0) -> list[Row]`: Flat first
- `render(rows: Sequence[Row], about: str) -> str`

- [ ] **Step 1: Failing tests**, on 400 random unit vectors of 16 numbers:
  - `test_recall_counts_shared_passages_not_their_order` and `test_padding_is_not_a_hit`
  - `test_flat_is_exact`: equals a NumPy brute-force ranking; recall (1.0, 1.0)
  - `test_searching_every_list_is_exact`: IVF with `nprobe` ≥ lists has recall 1.0
  - `test_reordered_builds_report_original_ids`: HNSW `efSearch` 400 recall ≥ 0.99
  - `test_every_setting_has_a_row_with_time_and_size`: 1 + 4 + 5 rows, all positive
- [ ] **Step 2:** run → FAIL, module not found.
- [ ] **Step 3: Implement**, with a docstring explaining the three indexes. Median and p95 are
  taken over all queries of all builds, one at a time, after a warm-up. Size is that of the
  serialized index. The previous thread setting of FAISS is restored after the queries.
- [ ] **Step 4:** checks as in Task 1 → pass.
- [ ] **Step 5: Commit** `Benchmark of FAISS Flat, HNSW and IVF indexes`.

### Task 3: Commands, download, vectors

**Files:** Modify `benchmark_laws.py`, `Makefile`; create `eval/datasets/faiss-benchmark-laws.json`

**Interfaces — Consumes:** Tasks 1 and 2; `update()`, `compute_on()` of `rag/embed/update.py`;
`key()` of `rag/embed/inputs.py`; `load_store()`.
**Produces:** `python domains/steuer/benchmark_laws.py fetch | embed | run`;
`sizes(corpus, laws, targets, seed) -> dict[int, NDArray]`, nested, corpus sections first.

- [ ] **Step 1: Failing tests:** `test_sizes_are_nested_and_start_with_the_corpus`,
  `test_laws_are_shuffled_the_same_way_every_time`,
  `test_embed_without_a_host_says_what_to_set`.
- [ ] **Step 2:** run → FAIL. **Step 3: Implement.** `fetch` writes `passages.json` in the cache and
  the manifest; `embed` calls `update()` on `.cache/faiss-benchmark/vectors/`; `run` benchmarks the
  sizes 475, 5,000, 50,000 and writes the report. `make benchmark-indexes` runs `run`.
- [ ] **Step 4:** checks → pass. **Step 5:** `fetch` for real; expected: 50,000 passages, under
  100 MB, no unexplained skip. Read ten passages by eye.
- [ ] **Step 6: Commit** code and manifest: `Benchmark material: commands and list of laws`.
- [ ] **Step 7: Ask the owner to switch the compute machine on.** Then `embed`, in the background.
  Expected: 50,000 vectors added, a second run adds none.

### Task 4: Report and records

**Files:** Create `eval/reports/<date>-faiss-index-benchmark.md`; modify ADR 0005 (status and
result), `docs/ROADMAP.md`, `CLAUDE.md`, `README.md`, `services/rag/README.md`

- [ ] **Step 1:** `run`. Expected: Flat recall 1.0 at every size. If HNSW stays under 0.95 at
  `efSearch` 400, find out why before writing.
- [ ] **Step 2:** Reading by hand: from what size an index pays off and at what loss, the verdict on
  ADR 0005, limits (one laptop, one model, 110 questions mostly about tax, recall is not answer
  quality).
- [ ] **Step 3:** docs, numbers copied from the report. **Step 4:** full checks and
  `npm --prefix apps/web run test:retrieval` → pass.
- [ ] **Step 5: Commit** `Report: FAISS indexes on 50,000 German law passages`.
- [ ] **Step 6 (not committed):** private notebook, new section and journal entry; compiles.

## Final checks

- `git diff main --stat -- apps/web corpus` is empty; nothing from `.cache/` is tracked.
- No machine name, address or user name in the diff.
