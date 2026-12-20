# Dense Retrieval (exact search) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rank the corpus by meaning with bge-m3 vectors computed on another machine, and measure it
next to BM25.

**Architecture:** `python -m rag.embed` finds the texts without a stored vector, has a standalone
worker compute them (over SSH or locally) and adds them to a committed vector store. `DenseIndex`
compares a question vector with every visible chunk. `rag.eval.run_dense` writes runs in the
existing format, so the model is never needed to measure.

**Tech Stack:** Python 3.12, NumPy, uv, pytest, ruff, mypy strict. Worker only: PyTorch 2.16.0
(`cu132` wheels on Windows), sentence-transformers 6.3.0.

**Spec:** `docs/superpowers/specs/2026-12-20-dense-retrieval-design.md`

## Global Constraints

- Model `BAAI/bge-m3`, revision `5617a9f61b028005a4858fdac845db406aefb181`, 1,024 dimensions,
  8,192 tokens at most. A longer text is refused, never cut.
- The service gains NumPy only. Nothing under `rag/` imports torch or sentence-transformers at
  module level; only `worker.py` imports them, inside a function.
- `visible` has no default; hidden chunks are removed before any score is computed (ADR 0006).
- Aliases are never embedded.
- No address, host name or user name in the code or docs. The host is `TAXHUB_COMPUTE_HOST`.
- `rag/` never imports `domains/` (ADR 0007). The app does not change.
- No test needs the model, a GPU, SSH or the network.
- Code, docs and commit messages in English; commits end with
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Before each commit, in `services/rag`: `uv run ruff check . && uv run ruff format --check . &&
  uv run mypy rag tests && uv run pytest -q`.

## Review Focus

1. **Vectors returned in another order, or an old answer file:** each vector must reach its own
   text. → answers are matched by key, never by position (Task 3).
2. **Connection lost or worker crash:** the store stays as it was, the error says which step
   failed. → Task 3.
3. **Store files that do not belong together** (a bad merge of one of the two): an error, not wrong
   rankings. → the JSON holds the hash of the vector file (Task 1).
4. **Umlauts and "§" through Windows:** same characters on both sides. → files are read and written
   as UTF-8 explicitly, and the worker checks each key against its text (Task 3).
5. **A question without a stored vector:** an error naming `make embed`, not an empty ranking. →
   Task 4.

## Files

| File (under `services/rag/`) | Responsibility |
|---|---|
| `rag/embed/inputs.py` | model constants, the text embedded for a chunk, keys |
| `rag/embed/store.py` | read and write the vector store |
| `rag/embed/worker.py` | standalone: texts in, vectors out, on any machine |
| `rag/embed/update.py`, `rag/embed/__main__.py` | find missing texts, run the worker, check, save |
| `rag/retrieval/dense.py` | exact cosine search |
| `rag/eval/run_dense.py` | runs `dense-text` and `dense-header` |
| `domains/steuer/embeddings/{vectors.npy,index.json}` | the store (generated, committed) |

---

### Task 1: What is embedded, and where vectors are kept

**Files:**
- Create: `rag/embed/__init__.py`, `rag/embed/inputs.py`, `rag/embed/store.py`,
  `tests/test_embed_store.py`
- Modify: `pyproject.toml` (`numpy>=2.5`), `rag/domain.py`, `domains/steuer/pack.toml`

**Interfaces — produces:**
- `inputs.py`: `MODEL`, `REVISION`, `DIMENSIONS = 1024`, `MAX_TOKENS = 8192`,
  `VARIANTS = ("text", "header")`, `embedded_text(chunk: Chunk, variant: str) -> str`,
  `key(text: str, model: str = MODEL, revision: str = REVISION) -> str`,
  `needed_texts(chunks: Sequence[Chunk], questions: Iterable[str]) -> dict[str, str]` (key → text)
- `store.py`: `Vectors = Mapping[str, NDArray[np.float32]]`, `StoreError(ValueError)`,
  `load_store(directory: Path) -> dict[str, NDArray[np.float32]]` ({} when there is none),
  `save_store(directory: Path, vectors: Vectors) -> None`
- `DomainPack.embeddings_dir: Path | None`, from `[embeddings] dir = "embeddings"`

- [ ] **Step 1: Write failing tests**
  - `embedded_text(c, "text") == c.text`;
    `embedded_text(c, "header") == f"{c.citation}: {c.title}\n{c.text}"`; an alias appears in
    neither; an unknown variant raises `ValueError`.
  - `key` is stable, and changes with the text, the model and the revision. Moving a character from
    the model name to the revision changes it too (fields are separated, not glued).
  - `needed_texts` has both variants of each chunk and every question; a repeated text once.
  - Save then load gives the same keys, `float32`, length 1 within 1e-6, values within 1e-3.
  - Saving the same vectors in another insertion order writes identical bytes.
  - `load_store` raises `StoreError` when `vectors.npy` was changed after saving, when `index.json`
    names another model or revision, and when only one of the two files exists.
- [ ] **Step 2: Run** `uv run pytest tests/test_embed_store.py -q` — Expected: import error.
- [ ] **Step 3: Implement.** `key`: first 32 hex characters of the SHA-256 of
  `json.dumps([model, revision, text])`. `vectors.npy`: `float16`, rows sorted by key, loaded with
  `allow_pickle=False` and scaled back to length 1. `index.json`: `model`, `revision`,
  `sha256` (of keys and vectors), `keys`. Each file is written under a temporary name, then renamed. An unknown
  key in `[embeddings]` is a `PackError`, as in the other pack sections.
- [ ] **Step 4: Run the tests** — Expected: pass. Then all checks of Global Constraints.
- [ ] **Step 5: Commit** "Embeddings: texts, keys and vector store".

### Task 2: Exact search

**Files:** Create `rag/retrieval/dense.py`, `tests/test_dense.py`

**Interfaces — produces:**
- `DenseHit(chunk: Chunk, score: float)`, frozen
- `DenseIndex(chunks: Sequence[Chunk], vectors: NDArray[np.float32])`, row i belongs to chunk i
- `DenseIndex.search(question: NDArray[np.float32], visible: Set[str], top: int = 25) -> list[DenseHit]`

- [ ] **Step 1: Write failing tests** with 2-dimensional vectors: chunks a (1, 0), b (0.6, 0.8),
  c (0, 1).
  - Question (1, 0): order a, b, c; scores 1, 0.6, 0.
  - Question (2, 0): the same scores (length does not count).
  - b internal, client search: a, c. The scores of a and c equal those of an index without b.
  - Two equal vectors keep corpus order; `top=1` returns one hit.
  - Empty `visible` and an empty index return `[]`; `visible={"secret"}` raises `ValueError`.
  - A negative similarity is returned: dense search ranks everything.
  - Row count different from chunk count, wrong question size, or a zero vector: `ValueError`.
- [ ] **Step 2: Run** `uv run pytest tests/test_dense.py -q` — Expected: import error.
- [ ] **Step 3: Implement.** Select visible rows first, then one matrix product, then a stable sort.
  The module docstring explains vector, cosine and why exact search is enough here, in the style of
  `bm25.py`.
- [ ] **Step 4: Run the tests and all checks** — Expected: pass.
- [ ] **Step 5: Commit** "Dense retrieval: exact cosine search, filtered before ranking".

### Task 3: Worker and `make embed`

**Files:**
- Create: `rag/embed/worker.py`, `rag/embed/update.py`, `rag/embed/__main__.py`,
  `tests/test_embed_update.py`
- Modify: `Makefile` (`embed`), `pyproject.toml` (mypy override for torch, huggingface_hub and
  sentence_transformers)

**Interfaces:**
- Consumes: Task 1.
- Produces: `Compute = Callable[[dict[str, str]], Mapping[str, NDArray[np.float32]]]`;
  `update(directory: Path, needed: dict[str, str], compute: Compute) -> tuple[int, int]` (added,
  removed); `compute_on(host: str) -> Compute`; `UpdateError(RuntimeError)`
- Worker: `uv run --script worker.py REQUEST.json ANSWER.npz`. Request:
  `{"model", "revision", "dimensions", "max_tokens", "texts": {key: text}}`. Answer: arrays `keys`
  (unicode) and `vectors` (`float32`).

- [ ] **Step 1: Write failing tests** for `update` with a fake `compute`:
  - an empty store sends every text; a second call never calls `compute` and returns `(0, 0)`;
  - one edited text sends one text and removes its old key; only removals also skip `compute`;
  - an answer in reverse order still gives each key its own vector;
  - a missing key, an extra key, a wrong size, a NaN, a length of 2, or `compute` raising: an error,
    and both store files keep their bytes.

  And for `compute_on`, with `subprocess.run` replaced: the host `local` runs no `ssh` or `scp`; a
  failing command raises `UpdateError` naming the step; a request containing "§ 19 Umsätze" reads
  back unchanged as UTF-8. `main()` without `TAXHUB_COMPUTE_HOST` and with missing texts exits with
  a message naming the variable and the 2.3 GB download; with nothing missing it succeeds.
- [ ] **Step 2: Run** `uv run pytest tests/test_embed_update.py -q` — Expected: import error.
- [ ] **Step 3: Implement `update` and `compute_on`.** Remote: copy a folder `taxhub-embed` (worker
  and request) to the remote home with `scp -r`, run the worker with `ssh`, copy the answer back.
  This needs no shell syntax that differs between Windows and Linux.
- [ ] **Step 4: Implement `worker.py`**, importing nothing from `rag`. Inline metadata (PEP 723):
  `torch==2.16.0`, `sentence-transformers==6.3.0`, and the index
  `https://download.pytorch.org/whl/cu132` for torch on Windows only. It
  - recomputes every key from its text and stops on a difference (damaged characters);
  - downloads the pinned revision without `onnx/`, `imgs/` and the colbert and sparse heads, about
    2.3 GB instead of 4.6;
  - counts tokens first and stops with the keys that are over the limit;
  - encodes longest first, batch size 8, 16-bit on a GPU, normalised, and prints the device used.

  The key formula exists twice, so a test imports `worker.py` and compares it with `inputs.key`.
- [ ] **Step 5: Run the tests and all checks** — Expected: pass.
- [ ] **Step 6: Commit** "Embeddings: compute only what is missing, on a machine of choice".

### Task 4: Evaluation runs and report

**Files:**
- Create: `rag/eval/run_dense.py`, `tests/test_run_dense.py`
- Modify: `rag/eval/retrieval.py`, `tests/test_retrieval.py`, `Makefile` (`eval-dense`)

**Interfaces:**
- Consumes: Tasks 1 and 2, `corpus_fingerprint` from `run_bm25`.
- Produces: `dense_run(chunks, cases, vectors: Vectors, variant: str) -> dict[str, Any]`, with
  `system` = `dense-<variant>` and `audience_filter: True`;
  in `retrieval.py`, `comparison_by_type(columns: dict[str, list[Scored]]) -> str` and
  `first_place_differences(a: tuple[str, list[Scored]], b: tuple[str, list[Scored]]) -> str`

- [ ] **Step 1: Write failing tests**
  - `dense_run` on the fixture pack with made-up vectors: a result for every case, accepted by
    `evaluate`, no internal chunk for a client case; a question without a vector raises `StoreError`
    naming `make embed`.
  - `comparison_by_type`: one row per type with its number of cases, Hit@1 and MRR per run.
  - `first_place_differences`: lists the cases only a puts first and those only b does, with the
    question; a case both or neither find is absent.
  - A report without baselines is unchanged.
- [ ] **Step 2: Run** both test files — Expected: the new tests fail.
- [ ] **Step 3: Implement.** The two sections follow "By case type" and appear only with baselines;
  differences are shown against the first baseline.
- [ ] **Step 4: Run the tests and all checks** — Expected: pass.
- [ ] **Step 5: Commit** "Eval: dense runs, comparison by question type".

### Task 5: Compute the vectors

**Files:** Create `domains/steuer/embeddings/*`, `tests/test_embeddings_current.py`; modify
`.github/workflows/ci.yml`

- [ ] **Step 1: Write the failing test:** the store's keys equal
  `needed_texts(chunks, questions)` exactly; the message on failure names `make embed`. Also on the
  real corpus: no client case of either run has an internal chunk. Run — Expected: FAIL, no store.
- [ ] **Step 2: Prepare the compute machine** (approved by the owner with the spec). Check free space
  (stop under 15 GB), install uv for the current user, check `uv --version` in a new SSH session.
- [ ] **Step 3: Run** `TAXHUB_COMPUTE_HOST=<ssh name> make embed` — Expected: 1,060 vectors added (fewer
  only if texts repeat), device `cuda`.
- [ ] **Step 4: Run it again** — Expected: 0 added, 0 removed, no connection made.
- [ ] **Step 5: Check the vectors mean something**, before any score: "Kleinunternehmer" questions
  q001 to q003 have § 19 UStG among their first 5 documents in at least one variant. If not, look for
  a defect before going on.
- [ ] **Step 6: Run the tests** — Expected: pass. Add `run_dense` and its scoring to the CI eval step.
- [ ] **Step 7: Commit** "Embeddings of the corpus and the golden questions (bge-m3)".

### Task 6: Report and documentation

**Files:**
- Create: `eval/reports/<date>-retrieval-dense-<variant>.md`,
  `docs/adr/0012-vectors-computed-elsewhere-and-committed.md`
- Modify: `CLAUDE.md`, `docs/ROADMAP.md`, `docs/adr/README.md`, `services/rag/README.md`
- Private, never committed: `learning/carnet-apprentissage.tex`

- [ ] **Step 1: Run** `make eval-dense`, baselines `bm25-py` and the other variant.
- [ ] **Step 2: Apply the header rule fixed in the spec:** keep it if document MRR rises and span MRR
  does not fall; otherwise report both and leave it open. Do not change the rule after seeing the
  numbers. Two or three cases of difference are called noise.
- [ ] **Step 3: Write "Reading" in the report by hand:** what dense finds and BM25 misses, the
  reverse, results by type, what was not measured (live latency, exact-reference probe).
- [ ] **Step 4: Write ADR 0012** and update the documents: the commands, "stale vectors fail CI", the
  Phase 1 criterion "0 embeddings" and task 8 ticked, task 2 half done.
- [ ] **Step 5: Run all checks**, `npm --prefix apps/web run test:retrieval`, and
  `git diff origin/main --stat -- apps/web corpus` — Expected: pass, and no change listed.
- [ ] **Step 6: Commit** "Report: dense retrieval next to BM25", then update the notebook.
