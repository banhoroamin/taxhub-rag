"""Run every fusion candidate over the golden dataset, for ``rag.eval.retrieval`` to score.

Writes ``hybrid-<candidate>`` to ``eval/runs/``: two ways to fuse BM25 with dense retrieval
(:mod:`rag.retrieval.hybrid`), each on the two variants of what is embedded, and the same four with
the rule that a passage matching a cited paragraph comes first (``-cited``). Each case is searched
as its audience (ADR 0006). ``rag.eval.fusion_check`` picks one by a rule fixed in advance.

Usage:
    python -m rag.eval.run_hybrid [--out-dir ...]
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np

from rag.domain import VISIBLE_TO, active_pack
from rag.embed.inputs import MODEL, embedded_text
from rag.embed.store import Vectors, load_store
from rag.eval.dataset import Case, load_cases
from rag.eval.run_bm25 import build_index, corpus_fingerprint
from rag.eval.run_dense import DESCRIPTIONS, vector_of
from rag.ingest.chunking import Chunk
from rag.retrieval.bm25 import BM25Index
from rag.retrieval.dense import DenseIndex
from rag.retrieval.hybrid import DEPTH, Fuse, HybridIndex, citing, rrf, scores

REPO_ROOT = Path(__file__).resolve().parents[4]
TOP = 25

PLAIN: dict[str, tuple[Fuse, str]] = {
    "rrf-text": (rrf, "text"),
    "rrf-header": (rrf, "header"),
    "scores-text": (scores, "text"),
    "scores-header": (scores, "header"),
}
"""From the simplest: fusion method and embedded variant."""
CITED = {f"{name}-cited": (citing(fuse), variant) for name, (fuse, variant) in PLAIN.items()}
"""The same with one more rule, only considered if every plain one loses references."""
CANDIDATES = PLAIN | CITED


def hybrid_index(
    name: str, lexical: BM25Index, chunks: Sequence[Chunk], vectors: Vectors
) -> HybridIndex:
    fuse, variant = CANDIDATES[name]
    rows = [vector_of(vectors, embedded_text(c, variant), f"section {c.id}") for c in chunks]
    return HybridIndex(lexical, DenseIndex(chunks, np.array(rows)), fuse)


def hybrid_run(
    name: str,
    index: HybridIndex,
    chunks: Sequence[Chunk],
    cases: Sequence[Case],
    vectors: Vectors,
) -> dict[str, Any]:
    variant = CANDIDATES[name][1]
    results = {
        case.id: [
            {"id": hit.chunk.id, "score": round(hit.score, 4)}
            for hit in index.search(
                case.question,
                vector_of(vectors, case.question, f"question {case.id}"),
                VISIBLE_TO[case.audience],
                TOP,
            )
        ]
        for case in cases
    }
    return {
        "system": f"hybrid-{name}",
        "description": f"BM25 and {MODEL} ({DESCRIPTIONS[variant]}), {DEPTH} passages each, fused "
        f"as {name} (rag/retrieval/hybrid.py), each case searched as its audience",
        "corpus_version": corpus_fingerprint(chunks),
        "audience_filter": True,
        "results": results,
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--out-dir", type=Path, default=REPO_ROOT / "eval" / "runs")
    args = parser.parse_args(argv)

    pack = active_pack()
    if pack.embeddings_dir is None:
        raise SystemExit(f"pack {pack.name} has no [embeddings]")
    lexical, chunks = build_index(pack)
    cases, vectors = load_cases(pack.golden_set), load_store(pack.embeddings_dir)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    for name in CANDIDATES:
        index = hybrid_index(name, lexical, chunks, vectors)
        run = hybrid_run(name, index, chunks, cases, vectors)
        out = args.out_dir / f"{run['system']}.json"
        out.write_text(json.dumps(run, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"{out.name}: {len(cases)} cases")


if __name__ == "__main__":
    main()
