RAG := services/rag

.PHONY: eval-retrieval test-rag lint-rag

# Export the app's current BM25 rankings and score them against the golden dataset.
eval-retrieval:
	npm run -s ingest
	npm run -s eval:export
	cd $(RAG) && uv run python -m rag.eval.retrieval ../../eval/runs/bm25-ts.json

test-rag:
	cd $(RAG) && uv run pytest -q

lint-rag:
	cd $(RAG) && uv run ruff check . && uv run ruff format --check . && uv run mypy rag tests
