"""Run every way of reranking the hybrid over the golden dataset, for ``rag.eval.retrieval``.

Writes ``rerank-<candidate>`` to ``eval/runs/``. A candidate is named after what was embedded for
the hybrid its 30 passages come from, then after what the reranker reads: the section alone
(``text``) or with its citation and title (``header``). The reranker decides alone, or with the
reference rule (``-cited``), or its score is averaged with the fused one (``-averaged-cited``).
``rag.eval.rerank_check`` picks one by a rule fixed in advance.

The scores were computed before (``make rerank``): no model is needed here.

Usage:
    python -m rag.eval.run_rerank [--out-dir ...]
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from rag.domain import VISIBLE_TO, active_pack
from rag.embed.inputs import embedded_text
from rag.embed.store import Vectors, load_store
from rag.eval.dataset import Case, load_cases
from rag.eval.run_bm25 import build_index, corpus_fingerprint
from rag.eval.run_dense import vector_of
from rag.eval.run_hybrid import hybrid_index
from rag.ingest.chunking import Chunk
from rag.rerank.inputs import MODEL, READINGS, STAGES, Pair
from rag.rerank.store import load_scores, score_of
from rag.retrieval.hybrid import HybridIndex
from rag.retrieval.rerank import DEPTH, Order, RerankedHit, alone, averaged, citing, rerank

REPO_ROOT = Path(__file__).resolve().parents[4]
TOP = 25


@dataclass(frozen=True)
class Candidate:
    stage: str
    reading: str
    order: Order


def _candidates(suffix: str, order: Order) -> dict[str, Candidate]:
    return {
        f"{stage}-{reading}{suffix}": Candidate(stage, reading, order)
        for stage in STAGES
        for reading in READINGS
    }


PLAIN = _candidates("", alone)
"""From the simplest."""
CITED = _candidates("-cited", citing(alone))
"""Only considered if no plain one passes the rule."""
AVERAGED = _candidates("-averaged-cited", citing(averaged))
"""Only considered if none of the others does."""
CANDIDATES = PLAIN | CITED | AVERAGED

type RerankedSearch = Callable[[str, str], list[RerankedHit]]
"""Question and audience in, the hybrid's best 30 out, reordered."""


def reranked_search(
    candidate: Candidate, index: HybridIndex, vectors: Vectors, scores: Mapping[str, float]
) -> RerankedSearch:
    """``index`` must be the hybrid of the candidate's stage."""

    def search(question: str, audience: str) -> list[RerankedHit]:
        vector = vector_of(vectors, question, f"question {question!r}")
        hits = index.search(question, vector, VISIBLE_TO[audience], DEPTH)
        read = [Pair(question, embedded_text(hit.chunk, candidate.reading)) for hit in hits]
        return rerank(hits, [score_of(scores, pair) for pair in read], candidate.order)

    return search


def rerank_run(
    name: str, search: RerankedSearch, chunks: Sequence[Chunk], cases: Sequence[Case]
) -> dict[str, Any]:
    # The score is the reranker's own: with a reference rule or an average, not the order's.
    results = {
        case.id: [
            {"id": hit.chunk.id, "score": hit.score}
            for hit in search(case.question, case.audience)[:TOP]
        ]
        for case in cases
    }
    stage = STAGES[CANDIDATES[name].stage]
    return {
        "system": f"rerank-{name}",
        "description": f"the best {DEPTH} of hybrid-{stage}, reordered with {MODEL} as {name} "
        "(rag/retrieval/rerank.py), each case searched as its audience",
        "corpus_version": corpus_fingerprint(chunks),
        "audience_filter": True,
        "results": results,
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--out-dir", type=Path, default=REPO_ROOT / "eval" / "runs")
    args = parser.parse_args(argv)

    pack = active_pack()
    if pack.embeddings_dir is None or pack.rerank_dir is None:
        raise SystemExit(f"pack {pack.name} needs [embeddings] and [rerank]")
    lexical, chunks = build_index(pack)
    cases, vectors = load_cases(pack.golden_set), load_store(pack.embeddings_dir)
    scores = load_scores(pack.rerank_dir).scores
    args.out_dir.mkdir(parents=True, exist_ok=True)
    for name, candidate in CANDIDATES.items():
        index = hybrid_index(STAGES[candidate.stage], lexical, chunks, vectors)
        run = rerank_run(name, reranked_search(candidate, index, vectors, scores), chunks, cases)
        out = args.out_dir / f"{run['system']}.json"
        out.write_text(json.dumps(run, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"{out.name}: {len(cases)} cases")


if __name__ == "__main__":
    main()
