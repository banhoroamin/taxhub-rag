# taxhub-rag

Python core for TaxHub: retrieval, generation and evaluation. See [`docs/ROADMAP.md`](../../docs/ROADMAP.md).

Today: the evaluation harness (`rag/eval/`), domain packs (`rag/domain.py`, ADR 0007) and the
ingestion (`rag/ingest/`: source files → validated documents → chunks), BM25, exact dense search and
Chroma (`rag/retrieval/`, ADR 0013), their fusion (`hybrid.py`, ADR 0014), the reranker (`rerank.py`, scores in `rag/rerank/`, ADR 0015), and the embeddings (`rag/embed/`, ADR 0012). Rewriting the question (`rag/rewrite/`) was measured and dropped (ADR 0016), and so was following references between passages (`rag/ingest/references.py`, `rag/retrieval/graph.py`, ADR 0017); its code stays for Phase 4. Searching windows of equal size and citing sections (`rag/ingest/windows.py`, `rag/retrieval/windows.py`) was measured and dropped too (ADR 0018). BM25 without the hand-written aliases (`rag/eval/run_aliases.py`) was measured and is worse, so they stay (ADR 0019). Python is pinned
to 3.12: Chroma needs `onnxruntime`, which has no wheel for 3.15 yet.

```bash
uv sync                                   # install
uv run pytest                             # tests
uv run ruff check . && uv run mypy rag    # lint + types
uv run python -m rag.api                  # the service: /search, /answer, /documents, /health, /docs (ADR 0020–0023)
uv run python -m rag.models               # its models (needs TAXHUB_COMPUTE_HOST); without: BM25 alone
uv run python -m rag.eval.service_check   # the whole chain live → eval/reports/
uv run python -m rag.eval.run_answers golden   # written answers, judged → eval/reports/ (ADR 0022)
uv run python -m rag.ingest               # validate the corpus of the active pack
uv run python -m rag.eval.run_bm25        # rank the golden questions → eval/runs/
uv run python -m rag.eval.retrieval ../../eval/runs/bm25-py.json
uv run python -m rag.embed                # vectors of new texts (needs TAXHUB_COMPUTE_HOST)
uv run python -m rag.eval.run_dense       # dense retrieval, from the committed vectors
uv run python -m rag.eval.run_dense --store chroma   # the same through Chroma (.cache/chroma/)
uv run python -m rag.eval.chroma_check    # Chroma against exact search, and timing
uv run python -m rag.eval.run_hybrid      # BM25 and dense fused, every candidate
uv run python -m rag.eval.run_rerank      # the hybrid reranked, every candidate, from stored scores
uv run python -m rag.eval.fusion_check    # picks one by a fixed rule → eval/reports/

# FAISS index types on 50,000 passages of German law (ADR 0005). Texts and vectors stay in .cache/.
uv run python -m domains.steuer.benchmark_laws fetch   # download the laws (about 30 MB, 7 min)
uv run python -m domains.steuer.benchmark_laws embed   # their vectors (needs TAXHUB_COMPUTE_HOST)
uv run python -m domains.steuer.benchmark_laws run     # measure → eval/reports/
```

From the repository root, `make eval-retrieval` scores this BM25 next to the app's
TypeScript one.
