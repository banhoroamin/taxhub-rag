# Hybrid Fusion Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One retrieval that fuses BM25 and dense rankings, with the fusion method chosen by a rule
fixed before the measurement.

**Architecture:** Two hand-written fusion functions over ranked lists and a `HybridIndex` that calls
both legs. A check runs the four candidates on the golden set and on 168 generated reference
questions, applies the rule in code and writes the report.

**Tech Stack:** Python 3.12, NumPy; no new dependency.

**Spec:** `docs/superpowers/specs/2026-12-22-hybrid-fusion-design.md`

## Global Constraints

- Constants, never tuned: RRF `K = 60`; score fusion weight 0.5 per leg; `DEPTH = 50` passages per
  leg; `top = 25`.
- Candidates, from the simplest: `rrf-text`, `rrf-header`, `scores-text`, `scores-header`.
- Rule: (1) document first on 4 of 4 `exact_ref`; on the 168 probe questions, documents first and
  Absätze first at least as often as BM25 measured in the same run. (2) From the simplest passing one, a later one
  replaces the current choice only with at least 3 more right paragraphs first and a span MRR not
  lower. (3) None passes: add the reference rule to all four, repeat. (4) Still none: no default.
- `visible` has no default and goes to both legs; fusion never sees a hidden passage (ADR 0006).
- `rag/` never imports `domains/` (ADR 0007). No change under `apps/web` or `corpus/`.
- No machine name in the repository. Code, docs and reports in English.

## Review Focus

- A question that shares no word with the corpus: BM25 returns nothing, and the hybrid must return
  the dense ranking unchanged, not fail. Task 1.
- One leg returns a single passage, or all its scores are equal: no division by zero, and the
  passages still count. Task 1.
- A client question whose best passage in one leg is internal: it must appear in no result and
  influence no rank. Task 1 (hand-made), Task 3 (golden set).
- A corpus change adds an Absatz: its probe question has no vector; the error must say
  `make embed`, and the CI test must fail. Task 2.
- The chosen candidate depends on a tie or a margin of exactly 3: the rule in code must do what the
  text says. Task 3.

---

### Task 1: Fusion

**Files:** Create `services/rag/rag/retrieval/hybrid.py`, `services/rag/tests/test_hybrid.py`

**Interfaces — Produces:**
- `Leg(rank: int, hit: Hit | DenseHit)`: frozen; rank from 1
- `HybridHit(chunk: Chunk, score: float, lexical: Leg | None, dense: Leg | None)`: frozen
- `rrf(lexical: Sequence[Hit], dense: Sequence[DenseHit]) -> list[HybridHit]`
- `scores(lexical: Sequence[Hit], dense: Sequence[DenseHit]) -> list[HybridHit]`
- `type Fuse = Callable[[Sequence[Hit], Sequence[DenseHit]], list[HybridHit]]`
- `HybridIndex(lexical: BM25Index, dense: VectorSearch, fuse: Fuse)` with
  `search(question: str, vector: NDArray[np.float32], visible: Set[str], top: int = 25)
  -> list[HybridHit]`

- [ ] **Step 1: Failing tests.** Worked example: BM25 `a 10, b 6, c 2`; dense `c 0.9, a 0.5, d 0.4`.
  - `test_rrf_adds_one_over_sixty_plus_rank`: order `a c b d`; a = 1/61 + 1/62, c = 1/63 + 1/61,
    b = 1/62, d = 1/63.
  - `test_scores_are_stretched_then_averaged`: order `a c b d`; 0.6, 0.5, 0.25, 0.
  - `test_a_hit_says_what_each_leg_found`: a has lexical rank 1 with its `terms` and dense rank 2;
    d has `lexical is None`.
  - for both methods: `test_an_empty_leg_keeps_the_other_order`, `test_both_empty_is_empty`,
    `test_equal_scores_in_a_leg_count_in_full` (`scores` only: one passage gives 0.5),
    `test_ties_keep_bm25_first` (RRF: BM25 `[x]`, dense `[y]` gives `x y`).
  - `test_each_leg_is_asked_for_fifty_and_the_caller_gets_top`: legs that record `top`.
  - `test_hidden_passages_change_nothing`: same ids and scores as an index without the hidden chunk
    (dense and ranks; BM25 word statistics excepted, so the hidden chunk shares no word).
- [ ] **Step 2:** `uv run pytest -q tests/test_hybrid.py` → fails, no module `hybrid`.
- [ ] **Step 3: Implement.** The module docstring explains both methods in words, with the formulas.
- [ ] **Step 4:** same command → pass; `make lint-rag` → clean.
- [ ] **Step 5: Commit** `Hybrid retrieval: rank fusion and score fusion of BM25 and dense`.

### Task 2: Reference probe for vector search

**Files:** Modify `rag/eval/probe_references.py`, `rag/embed/__main__.py`,
`tests/test_embeddings_current.py`; create `tests/test_probe_references.py`; vectors in
`domains/steuer/embeddings/`

**Interfaces — Produces:** `probe_questions(chunks: Sequence[Chunk]) -> list[tuple[Chunk, str]]`,
the "Abs. 3" spelling only; `needed_questions(pack: DomainPack, chunks: Sequence[Chunk])
-> list[str]` in `rag/embed/__main__.py`: golden questions, then probe questions.

- [ ] **Step 1: Failing tests.** `probe_questions` gives "Was regelt § 19 Abs. 3 UStG?" for
  `UStG-19#abs3` and nothing for a margin number; 168 questions for the current corpus.
  `test_every_text_has_its_vector_and_no_vector_is_left_over` uses `needed_questions`.
- [ ] **Step 2:** run them → the first fails on the import, the second says 168 vectors missing.
- [ ] **Step 3: Implement**; `probe_references` prints the same table as before.
- [ ] **Step 4 (compute machine):** `TAXHUB_COMPUTE_HOST=<ssh name> make embed` → `168 added,
  0 removed`. A second run adds none.
- [ ] **Step 5:** `uv run pytest -q` → pass. **Commit** code and vectors together:
  `Reference probe: vectors for the 168 paragraph questions`.

### Task 3: Candidates, rule and report tables

**Files:** Create `rag/eval/run_hybrid.py`, `rag/eval/fusion_check.py`, `tests/test_run_hybrid.py`,
`tests/test_fusion_check.py`; modify `Makefile` (`eval-hybrid`)

**Interfaces:**
- Consumes: Task 1 `rrf`, `scores`, `HybridIndex`; Task 2 `probe_questions`
- Produces: `CANDIDATES: tuple[tuple[str, Fuse, str], ...]` (name, method, variant, in the order of
  the constraints); `hybrid_run(...) -> dict[str, Any]`, system `hybrid-<name>`, same format as
  `dense_run`; `Result(name, exact_ref, probe_documents, probe_sections, spans_first, span_mrr)`;
  `choose(results: Sequence[Result], reference: Result) -> tuple[str | None, list[str]]`, the choice
  and one sentence per decision.

- [ ] **Step 1: Failing tests.** `choose`: a candidate one probe document below BM25 is out; 2 more
  paragraphs do not replace the simplest, 3 do; 3 more with a lower span MRR do not; none passing
  gives `None`; every candidate is named in the sentences. `hybrid_run`: 25 results per golden case;
  no internal passage for any client case, for each of the four candidates.
- [ ] **Step 2:** run them → fail on the import.
- [ ] **Step 3: Implement.** `fusion_check` prints and writes
  `eval/reports/<date>-hybrid-fusion.md`: one row per candidate and per single leg (golden documents
  and paragraphs first, span MRR, Recall@5, `exact_ref`, probe documents and Absätze first,
  characters in the top 12), the sentences of the rule, and questions gained and lost against BM25.
- [ ] **Step 4:** tests, `make lint-rag` → pass. **Commit**
  `Fusion check: four candidates, one rule fixed in advance`.
- [ ] **Step 5:** `make eval-hybrid`. Expected: the golden numbers of the design's trial table are
  reproduced; a difference is explained before going on. If nothing passes step 1 of the rule, add the
  reference rule test-first (`citing(fuse)`: when BM25's first hit matched a token starting with
  `para:`, it takes the first place), and run again.

### Task 4: Report and records

- [ ] **Step 1:** Reading by hand: the rule step by step, what is gained and lost, demo questions 1
  and 2, that the golden set was already seen, the limits of the design. The standard report of the
  chosen run next to BM25 and dense (`rag.eval.retrieval`).
- [ ] **Step 2:** ADR 0014 and its table row, ROADMAP task 4, `CLAUDE.md`, `README.md`,
  `services/rag/README.md`; numbers copied from the report.
- [ ] **Step 3:** full checks in parallel, `npm --prefix apps/web run test:retrieval` → pass.
  **Commit** `Report and ADR 0014: the fusion of BM25 and dense`.
- [ ] **Step 4 (not committed):** private notebook, new section and journal entry; compiles.

## Final checks

- `git diff main --stat -- apps/web corpus` is empty; nothing from `.cache/` or `eval/runs/` tracked.
- No machine name, address or user name in the diff.
