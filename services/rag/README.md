# taxhub-rag

Python core for TaxHub: retrieval, generation and evaluation. See [`docs/ROADMAP.md`](../../docs/ROADMAP.md).

Today: the evaluation harness (`rag/eval/`), domain packs (`rag/domain.py`, ADR 0007) and the
ingestion (`rag/ingest/`: source files → validated documents → chunks), BM25 and exact dense search
(`rag/retrieval/`), and the embeddings (`rag/embed/`, ADR 0012).

```bash
uv sync                                   # install
uv run pytest                             # tests
uv run ruff check . && uv run mypy rag    # lint + types
uv run python -m rag.ingest               # validate the corpus of the active pack
uv run python -m rag.eval.run_bm25        # rank the golden questions → eval/runs/
uv run python -m rag.eval.retrieval ../../eval/runs/bm25-py.json
uv run python -m rag.embed                # vectors of new texts (needs TAXHUB_COMPUTE_HOST)
uv run python -m rag.eval.run_dense       # dense retrieval, from the committed vectors
```

From the repository root, `make eval-retrieval` scores this BM25 next to the app's
TypeScript one.
