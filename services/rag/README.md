# taxhub-rag

Python core for TaxHub: retrieval, generation and evaluation. See [`docs/ROADMAP.md`](../../docs/ROADMAP.md).

Phase 0 contains only the evaluation harness.

```bash
uv sync                                   # install
uv run pytest                             # tests
uv run ruff check . && uv run mypy rag    # lint + types
uv run python -m rag.eval.retrieval ../../eval/runs/bm25-ts.json
```

From the repository root, `make eval-retrieval` exports the current BM25 rankings from the
TypeScript app and scores them.
