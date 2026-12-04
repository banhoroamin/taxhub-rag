# taxhub-rag

Python core for TaxHub: retrieval, generation and evaluation. See [`docs/ROADMAP.md`](../../docs/ROADMAP.md).

Today: the evaluation harness (`rag/eval/`), domain packs (`rag/domain.py`, ADR 0007) and the
first ingestion step (`rag/ingest/`: source files → validated `Document`s).

```bash
uv sync                                   # install
uv run pytest                             # tests
uv run ruff check . && uv run mypy rag    # lint + types
uv run python -m rag.ingest               # validate the corpus of the active pack
uv run python -m rag.eval.retrieval ../../eval/runs/bm25-ts.json
```

From the repository root, `make eval-retrieval` exports the current BM25 rankings from the
TypeScript app and scores them.
