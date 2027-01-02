WEB := apps/web
RAG := services/rag

.PHONY: dev models service ingest import-inbox import-sources check-key check-corpus rewrite embed rerank eval-retrieval eval-dense eval-chroma eval-hybrid eval-rerank eval-rewrite eval-graph eval-windows eval-aliases eval-latency eval-service eval-answers eval-chunking benchmark-indexes review-sheet test-rag lint-rag

# The Next.js UI. Reads apps/web/.env.local.
dev:
	npm --prefix $(WEB) run dev

# Keep the embedding model and the reranker loaded on TAXHUB_COMPUTE_HOST, reachable from here through
# an SSH tunnel. Runs until Ctrl+C, which also stops them there. Needs no copy of the repository there.
models:
	cd $(RAG) && uv run python -m rag.models

# The RAG service on http://127.0.0.1:8000 (/search, /answer, /health, /docs). Without `make models` it
# searches with BM25 alone and writes no answers. They are written by Qwen on the compute machine unless
# TAXHUB_WRITER names another provider. TAXHUB_STAFF_KEY makes a caller staff; unset, nobody is. The
# web app needs the same key in apps/web/.env.local. Loading Qwen can take two minutes after the start.
service:
	cd $(RAG) && uv run python -m rag.api

# sources/ → corpus/ (the drop-box, skipped where raw files are absent), then
# corpus/*.md → apps/web/data/corpus.json
ingest: import-inbox
	npm --prefix $(WEB) run -s ingest

# Import every sources/<id>.toml whose raw file is present (ADR 0009). Needs uv.
import-inbox:
	cd $(RAG) && uv run python -m rag.ingest.inbox

# Re-import the statutes listed in services/rag/domains/steuer/import-sources.sh (ADR 0008).
# Aliases written by hand survive. Review the corpus diff before committing.
import-sources:
	$(RAG)/domains/steuer/import-sources.sh

check-key:
	npm --prefix $(WEB) run -s check-key

# Validate the corpus with the Python reader (RAG_DOMAIN selects the pack, default steuer).
check-corpus:
	cd $(RAG) && uv run python -m rag.ingest

# Ask the language model for the missing rewrites of questions, on the same machine (Ollama). Before
# `make embed` and `make rerank`, which need the texts. Only for the experiment of ADR 0016.
rewrite:
	cd $(RAG) && uv run python -m rag.rewrite

# Compute the vectors of new or changed texts (corpus and golden questions) on the machine named by
# TAXHUB_COMPUTE_HOST, an ssh name or "local". Commit the result: CI fails when it is out of date.
embed:
	cd $(RAG) && uv run python -m rag.embed

# Compute the reranker's missing scores, on the same machine. Run `make embed` first: the passages to
# score are the best ones of the hybrid, so any change to corpus, tokenizer or fusion needs this too.
rerank:
	cd $(RAG) && uv run python -m rag.rerank

# Score BM25 against the golden dataset: the Python index, each case searched as its audience, next
# to the app's TypeScript index and to the Python one without the audience filter.
eval-retrieval:
	npm --prefix $(WEB) run -s ingest
	npm --prefix $(WEB) run -s eval:export
	cd $(RAG) && uv run python -m rag.eval.run_bm25
	cd $(RAG) && uv run python -m rag.eval.retrieval ../../eval/runs/bm25-py.json \
		--baseline ../../eval/runs/bm25-ts.json \
		--baseline ../../eval/runs/bm25-py-unfiltered.json

# Dense retrieval next to BM25, on the stored vectors (no model needed). The first baseline is the one
# the report compares question by question.
eval-dense:
	npm --prefix $(WEB) run -s ingest
	cd $(RAG) && uv run python -m rag.eval.run_bm25
	cd $(RAG) && uv run python -m rag.eval.run_dense
	cd $(RAG) && uv run python -m rag.eval.retrieval ../../eval/runs/dense-text.json \
		--baseline ../../eval/runs/bm25-py.json \
		--baseline ../../eval/runs/dense-header.json

# The same dense search through Chroma (ADR 0013), scored next to the exact search, then compared
# with it question by question and timed. The collection is rebuilt in services/rag/.cache/.
eval-chroma:
	npm --prefix $(WEB) run -s ingest
	cd $(RAG) && uv run python -m rag.eval.run_bm25
	cd $(RAG) && uv run python -m rag.eval.run_dense
	cd $(RAG) && uv run python -m rag.eval.run_dense --store chroma
	cd $(RAG) && uv run python -m rag.eval.retrieval ../../eval/runs/dense-text-chroma.json \
		--baseline ../../eval/runs/dense-text.json \
		--baseline ../../eval/runs/bm25-py.json
	cd $(RAG) && uv run python -m rag.eval.chroma_check

# BM25 and dense retrieval fused in four ways, one of them picked by a rule fixed in advance
# (rag/eval/fusion_check.py). No model needed: the vectors are committed.
eval-hybrid:
	npm --prefix $(WEB) run -s ingest
	cd $(RAG) && uv run python -m rag.eval.run_bm25
	cd $(RAG) && uv run python -m rag.eval.run_dense
	cd $(RAG) && uv run python -m rag.eval.run_hybrid
	cd $(RAG) && uv run python -m rag.eval.fusion_check
	cd $(RAG) && uv run python -m rag.eval.retrieval ../../eval/runs/hybrid-scores-text-cited.json \
		--baseline ../../eval/runs/bm25-py.json \
		--baseline ../../eval/runs/dense-text.json \
		--baseline ../../eval/runs/hybrid-scores-header-cited.json

# Questions rewritten by a small local model before the search; whether and how is decided by a rule
# fixed in advance (rag/eval/rewrite_check.py). Dropped (ADR 0016): MAINTAINED in rag/rewrite/inputs.py
# says how to measure it again.
eval-rewrite:
	npm --prefix $(WEB) run -s ingest
	cd $(RAG) && uv run python -m rag.eval.run_rewrite
	cd $(RAG) && uv run python -m rag.eval.rewrite_check

# Following references from the best passages, against simply reading more, by a fixed rule
# (rag/eval/graph_check.py). Needs `linked_set` in pack.toml. No model needed.
eval-graph:
	cd $(RAG) && uv run python -m rag.eval.graph_check

# Searching windows of equal size and citing sections, against today's ranking, by a fixed rule
# (rag/eval/windows_check.py). First switch on MEASURED in rag/eval/run_windows.py, then `make embed`
# and `make rerank`. No model needed after that.
eval-windows:
	cd $(RAG) && uv run python -m rag.eval.windows_check

# Today's ranking with and without the hand-written aliases, on the golden set and on fresh questions,
# by a fixed rule (rag/eval/aliases_check.py). Needs `fresh_set` in pack.toml, every case reviewed,
# then `make embed` and `make rerank`. No model needed after that.
eval-aliases:
	cd $(RAG) && uv run python -m rag.eval.aliases_check

# Median and 95th percentile of the time for one question, for every way of searching
# (rag/eval/latency.py). The models run on TAXHUB_COMPUTE_HOST. First switch on the two dropped ways:
# MAINTAINED in rag/rewrite/inputs.py, MEASURED in rag/eval/run_windows.py, `make embed rerank`.
eval-latency:
	cd $(RAG) && uv run python -m rag.eval.latency

# The whole chain live: service, tunnel, model server, every golden question over HTTP, then with the
# models stopped (rag/eval/service_check.py). Starts and stops both itself, on TAXHUB_COMPUTE_HOST.
eval-service:
	cd $(RAG) && uv run python -m rag.eval.service_check

# Written answers, judged by code alone (rag/eval/run_answers.py). `trial` compares local models and
# is where prompts are changed; `golden` is the result. Local models cost nothing; a hosted one
# (TAXHUB_WRITER) is paid. Example: make eval-answers ARGS="trial --local ministral-3:8b --local qwen3.5:9B"
eval-answers:
	cd $(RAG) && uv run python -m rag.eval.run_answers $(ARGS)

# The hybrid's best 30 reordered by a reranker; whether and how is decided by a rule fixed in advance
# (rag/eval/rerank_check.py). No model needed: the scores are committed.
eval-rerank:
	npm --prefix $(WEB) run -s ingest
	cd $(RAG) && uv run python -m rag.eval.run_bm25
	cd $(RAG) && uv run python -m rag.eval.run_dense
	cd $(RAG) && uv run python -m rag.eval.run_hybrid
	cd $(RAG) && uv run python -m rag.eval.run_rerank
	cd $(RAG) && uv run python -m rag.eval.rerank_check
	cd $(RAG) && uv run python -m rag.eval.retrieval \
		../../eval/runs/rerank-header-header-averaged-cited.json \
		--baseline ../../eval/runs/hybrid-scores-text-cited.json \
		--baseline ../../eval/runs/bm25-py.json \
		--baseline ../../eval/runs/dense-text.json

# FAISS index types on 50,000 passages of German law (ADR 0005). Needs the vectors computed first:
# see services/rag/domains/steuer/benchmark_laws.py.
benchmark-indexes:
	cd $(RAG) && uv run python -m domains.steuer.benchmark_laws run

# Chunking benchmark (ROADMAP Phase 1): the same BM25 over five ways of cutting the corpus and two combinations, scored
# side by side in one report (eval/reports/<date>-retrieval-chunk-structural.md; the committed
# analysis is eval/reports/2026-12-05-chunking-comparison.md).
eval-chunking:
	npm --prefix $(WEB) run -s ingest
	npm --prefix $(WEB) run -s eval:chunking
	cd $(RAG) && uv run python -m rag.eval.retrieval ../../eval/runs/chunk-structural.json \
		--baseline ../../eval/runs/chunk-document.json \
		--baseline ../../eval/runs/chunk-fixed-2000.json \
		--baseline ../../eval/runs/chunk-fixed-720.json \
		--baseline ../../eval/runs/chunk-parent-child.json \
		--baseline ../../eval/runs/chunk-neighbours.json \
		--baseline ../../eval/runs/chunk-windows-then-sections.json

# Human-readable sheet of the golden set next to the cited corpus passages.
review-sheet:
	cd $(RAG) && uv run python -m rag.eval.review_sheet

test-rag:
	cd $(RAG) && uv run pytest -q

lint-rag:
	cd $(RAG) && uv run ruff check . && uv run ruff format --check . && uv run mypy rag tests
