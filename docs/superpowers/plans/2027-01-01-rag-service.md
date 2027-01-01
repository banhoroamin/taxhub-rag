# RAG Service Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. The owner approved the design and asked to
> start; it is carried out task by task in one session, test first. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Answer a live question with today's ranking over HTTP, filtered by profile, and keep answering when the models are down.

**Architecture:** `rag/models/server.py` runs alone on the compute machine and keeps both models loaded; `python -m rag.models`
starts it behind an SSH tunnel. `rag/retrieval/live.py` runs the ranking in use on whatever implements two small interfaces
and falls back mode by mode. `rag/api/` puts FastAPI, the profile and the settings around it.

**Tech Stack:** Python 3.12, FastAPI, uvicorn, httpx; the model server uses only the standard library, PyTorch and sentence-transformers.

**Spec:** `docs/superpowers/specs/2027-01-01-rag-service-design.md`

## Global Constraints

- The ranking is `header-header-averaged-cited`; the reranker reads the hybrid's best **30**.
- Modes `full`, `hybrid`, `bm25`. A model that failed is left alone for **30** seconds.
- Models and revisions are those of `rag/embed/inputs.py` and `rag/rerank/inputs.py`; a text over 8192 tokens is an error, never cut.
- `rag/` never imports `domains/`; `server.py` never imports `rag`. No machine name, address or key in the repository.
- The text of a question is never logged. No generative call. `apps/web` and `corpus/` do not change.
- From `services/rag`: `uv run pytest -q`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy rag tests`.

## Review Focus

- One caller's over-long question: that answer falls back, but the model is not switched off for everybody else (Tasks 1, 2).
- The server answers with another model or revision than the stored vectors: treated as down, never a silent wrong order (Task 1).
- A client claims to be staff in the question, in the body or with a wrong key: still client, or refused (Task 3).
- The connection hangs instead of failing: one question waits for the timeout, the next ones do not (Tasks 1, 2).
- The command that started the model server is killed or the network drops: the server stops too and frees the card (Task 4).

---

### Task 1: The models behind two interfaces

**Files:** Create `rag/models/__init__.py`, `rag/models/remote.py`; Test `tests/test_models_remote.py`

**Interfaces, produced:**
- `Embedder(Protocol)`: `embed(question: str) -> Vector`, `ready() -> bool`
- `Reranker(Protocol)`: `score(question: str, texts: Sequence[str]) -> list[float]`, `ready() -> bool`
- `ModelError(RuntimeError)`; `InputRefused(ModelError)`: the text is at fault, not the model
- `RemoteEmbedder(client: httpx.Client)`, `RemoteReranker(client: httpx.Client)`, `connect(url: str) -> httpx.Client`

- [x] Failing tests with `httpx.MockTransport`: right vector and scores; wrong model or revision, wrong size, a number that is not
  finite, status 500, refused connection and timeout all give `ModelError`; status 413 gives `InputRefused`.
- [x] Implement. Timeouts: 2 s to connect, 5 s for a vector, 10 s for 30 scores (measured: 27 ms and 1.2 s at the 95th percentile).

### Task 2: The live search and its modes

**Files:** Create `rag/retrieval/live.py`; Test `tests/test_live.py`

**Interfaces, produced:**
- `Found(mode: Mode, hits: list[RerankedHit], milliseconds: dict[str, float])`
- `LiveSearch(lexical: BM25Index, dense: VectorSearch | None, embedder: Embedder, reranker: Reranker, clock=time.monotonic)`
  with `search(question: str, audience: str) -> Found` and `state() -> dict[str, bool]`
- `load_search(pack: DomainPack, embedder, reranker, chroma_dir: Path) -> LiveSearch`

- [x] Failing tests: with stored vectors and scores, the same ids in the same order as `reranked_search` for all golden questions, on
  exact search and on Chroma; each failure gives its mode; a failed model is not called again before 30 s and is after; `InputRefused`
  does not start the pause; no internal chunk for a client in any mode, on every golden question; nothing internal is sent to the reranker.
- [x] Implement.

### Task 3: FastAPI, the profile and the settings

**Files:** Create `rag/api/__init__.py`, `settings.py`, `auth.py`, `app.py`, `__main__.py`; Modify `pyproject.toml`, `Makefile`; Test `tests/test_api.py`

**Interfaces, produced:**
- `Settings(models_url: str, staff_key: str | None, port: int)`, `load_settings(env: Mapping[str, str]) -> Settings`
- `audience_of(authorization: str | None, staff_key: str | None) -> str`, raises `NotAllowed`
- `create_app(search: LiveSearch, settings: Settings) -> FastAPI`
- `TAXHUB_MODELS_URL` (default `http://127.0.0.1:8077`), `TAXHUB_STAFF_KEY` (16 characters or more), `TAXHUB_PORT` (default 8000)

- [x] Failing tests: the profile table of the spec; an unknown field in the body, a blank question, one over 4,000 characters are 422;
  every passage says why it is there; `/health` in the three modes; the question is in no log line; an unexpected error is a JSON 500;
  a setting that is wrong names itself and never prints the key; plain `http` to another machine is refused.
- [x] Implement. `make service`.

### Task 4: The model server and its tunnel

**Files:** Create `rag/models/server.py`, `rag/models/__main__.py`; Modify `tests/test_core_boundary.py`, `Makefile`; Test `tests/test_model_server.py`

**Interfaces:** `/embed` `{"text"}` → `{"model", "vector"}`; `/score` `{"question", "texts"}` → `{"model", "scores"}`; `/health` →
`{"models": [...], "device"}`. `"model"` is `name@revision`.

- [x] Failing tests with fake models on a free port: the real client against the real server; 413 over the limit, 400 on a broken body,
  500 as JSON on a failure; listens on `127.0.0.1` only; stops when its input closes; names and revisions equal the core's; the ssh command.
- [x] Implement. `make models`.

### Task 5: Live measurement, report, records

**Files:** Create `rag/eval/service_check.py`, `eval/reports/<date>-service.md`, `docs/adr/0020-*.md`, `0021-*.md`; Modify `docs/adr/README.md`,
`docs/ROADMAP.md`, `CLAUDE.md`, `services/rag/README.md`; Test `tests/test_service_check.py`

- [x] `compare(expected: Mapping[str, Sequence[str]], got: ...) -> list[Difference]` on the first 6, tested.
- [x] `make eval-service` runs the four checks of the spec against a service and a model server it starts and stops itself.
- [x] Memory of the card, with Ministral too, measured by hand and written into the report.
