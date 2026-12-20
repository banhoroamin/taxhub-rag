"""Run dense retrieval over the golden dataset, for ``rag.eval.retrieval`` to score.

Writes ``dense-text`` and ``dense-header`` to ``eval/runs/``: the same model on the section alone,
and on the section preceded by its citation and title. Each case is searched as its audience
(ADR 0006). The vectors are read from the repository, so neither the model nor a graphics card is
needed (``make embed`` computes them).

Usage:
    python -m rag.eval.run_dense [--out-dir ...]
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np

from rag.domain import VISIBLE_TO, active_pack
from rag.embed.inputs import MODEL, VARIANTS, embedded_text, key
from rag.embed.store import StoreError, Vector, Vectors, load_store
from rag.eval.dataset import Case, load_cases
from rag.eval.run_bm25 import corpus_fingerprint
from rag.ingest.chunking import Chunk, chunk_corpus
from rag.ingest.markdown import read_corpus
from rag.retrieval.dense import DenseIndex

REPO_ROOT = Path(__file__).resolve().parents[4]
TOP = 25

DESCRIPTIONS = {"text": "section text alone", "header": "citation and title before the text"}


def _vector(vectors: Vectors, text: str, what: str) -> Vector:
    try:
        return vectors[key(text)]
    except KeyError:
        raise StoreError(f"no vector for {what}: run `make embed`") from None


def dense_run(
    chunks: Sequence[Chunk], cases: Sequence[Case], vectors: Vectors, variant: str
) -> dict[str, Any]:
    rows = [_vector(vectors, embedded_text(c, variant), f"section {c.id}") for c in chunks]
    index = DenseIndex(chunks, np.array(rows))
    results = {
        case.id: [
            {"id": hit.chunk.id, "score": round(hit.score, 4)}
            for hit in index.search(
                _vector(vectors, case.question, f"question {case.id}"),
                VISIBLE_TO[case.audience],
                TOP,
            )
        ]
        for case in cases
    }
    return {
        "system": f"dense-{variant}",
        "description": f"{MODEL}, exact cosine search (rag/retrieval/dense.py), "
        f"{DESCRIPTIONS[variant]}, each case searched as its audience",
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
    chunks = chunk_corpus(read_corpus(pack), pack)
    cases = load_cases(pack.golden_set)
    vectors = load_store(pack.embeddings_dir)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    for variant in VARIANTS:
        run = dense_run(chunks, cases, vectors, variant)
        out = args.out_dir / f"{run['system']}.json"
        out.write_text(json.dumps(run, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"{out.name}: {len(cases)} cases")


if __name__ == "__main__":
    main()
