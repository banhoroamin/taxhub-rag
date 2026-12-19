# taxhub-rag

Python core for TaxHub: retrieval, generation and evaluation. See [`docs/ROADMAP.md`](../../docs/ROADMAP.md).

Today: the evaluation harness (`rag/eval/`), domain packs (`rag/domain.py`, ADR 0007) and the
ingestion (`rag/ingest/`: source files → validated documents → chunks) and BM25 (`rag/retrieval/`).

```bash
uv sync                                   # install
uv run pytest                             # tests
uv run ruff check . && uv run mypy rag    # lint + types
uv run python -m rag.ingest               # validate the corpus of the active pack
uv run python -m rag.eval.run_bm25        # rank the golden questions → eval/runs/
uv run python -m rag.eval.retrieval ../../eval/runs/bm25-py.json
```

From the repository root, `make eval-retrieval` scores this BM25 next to the app's
TypeScript one.
