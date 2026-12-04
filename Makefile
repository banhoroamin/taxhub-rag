WEB := apps/web
RAG := services/rag

.PHONY: dev ingest check-key check-corpus eval-retrieval review-sheet test-rag lint-rag

# The Next.js UI. Reads apps/web/.env.local.
dev:
	npm --prefix $(WEB) run dev

# corpus/*.md → apps/web/data/corpus.json
ingest:
	npm --prefix $(WEB) run -s ingest

check-key:
	npm --prefix $(WEB) run -s check-key

# Validate the corpus with the Python reader (RAG_DOMAIN selects the pack, default steuer).
check-corpus:
	cd $(RAG) && uv run python -m rag.ingest

# Export the app's current BM25 rankings and score them against the golden dataset.
eval-retrieval:
	npm --prefix $(WEB) run -s ingest
	npm --prefix $(WEB) run -s eval:export
	cd $(RAG) && uv run python -m rag.eval.retrieval ../../eval/runs/bm25-ts.json

# Human-readable sheet of the golden set next to the cited corpus passages.
review-sheet:
	cd $(RAG) && uv run python -m rag.eval.review_sheet

test-rag:
	cd $(RAG) && uv run pytest -q

lint-rag:
	cd $(RAG) && uv run ruff check . && uv run ruff format --check . && uv run mypy rag tests
