"""Run dense retrieval over the golden dataset, for ``rag.eval.retrieval`` to score.

Writes ``dense-text`` and ``dense-header`` to ``eval/runs/`` (``-chroma`` after them with
``--store chroma``, the collection kept in ``services/rag/.cache/chroma/``): the same model on
the section alone, and on the section preceded by its citation and title. Each case is searched
as its audience (ADR 0006). The vectors are read from the repository, so neither the model nor a
graphics card is needed (``make embed`` computes them).

Usage:
    python -m rag.eval.run_dense [--store exact|chroma] [--out-dir ...]
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import chromadb
import numpy as np

from rag.domain import VISIBLE_TO, active_pack
from rag.embed.inputs import MODEL, VARIANTS, embedded_text, key
from rag.embed.store import StoreError, Vector, Vectors, load_store
from rag.eval.dataset import Case, load_cases
from rag.eval.run_bm25 import corpus_fingerprint
from rag.ingest.chunking import Chunk, chunk_corpus
from rag.ingest.markdown import read_corpus
from rag.retrieval.chroma import SEARCH_EF, ChromaIndex
from rag.retrieval.dense import DenseIndex, VectorSearch

REPO_ROOT = Path(__file__).resolve().parents[4]
TOP = 25
CHROMA_DIR = REPO_ROOT / "services" / "rag" / ".cache" / "chroma"

EXACT = "exact cosine search (rag/retrieval/dense.py)"
CHROMA = f"Chroma {chromadb.__version__}, HNSW ef_search={SEARCH_EF} (rag/retrieval/chroma.py)"
DESCRIPTIONS = {"text": "section text alone", "header": "citation and title before the text"}


def vector_of(vectors: Vectors, text: str, what: str) -> Vector:
    try:
        return vectors[key(text)]
    except KeyError:
        raise StoreError(f"no vector for {what}: run `make embed`") from None


def dense_run(
    chunks: Sequence[Chunk],
    cases: Sequence[Case],
    vectors: Vectors,
    variant: str,
    *,
    chroma_dir: Path | None = None,
) -> dict[str, Any]:
    """Exact search, or Chroma kept in ``chroma_dir`` (rebuilt there when stale)."""
    rows = np.array(
        [vector_of(vectors, embedded_text(c, variant), f"section {c.id}") for c in chunks]
    )
    index: VectorSearch
    if chroma_dir is None:
        index, system, store = DenseIndex(chunks, rows), f"dense-{variant}", EXACT
    else:
        index = ChromaIndex(chroma_dir, f"sections-{variant}", chunks, rows)
        system, store = f"dense-{variant}-chroma", CHROMA
    results = {
        case.id: [
            {"id": hit.chunk.id, "score": round(hit.score, 4)}
            for hit in index.search(
                vector_of(vectors, case.question, f"question {case.id}"),
                VISIBLE_TO[case.audience],
                TOP,
            )
        ]
        for case in cases
    }
    return {
        "system": system,
        "description": f"{MODEL}, {store}, {DESCRIPTIONS[variant]}, "
        "each case searched as its audience",
        "corpus_version": corpus_fingerprint(chunks),
        "audience_filter": True,
        "results": results,
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--out-dir", type=Path, default=REPO_ROOT / "eval" / "runs")
    parser.add_argument("--store", choices=["exact", "chroma"], default="exact")
    args = parser.parse_args(argv)

    pack = active_pack()
    if pack.embeddings_dir is None:
        raise SystemExit(f"pack {pack.name} has no [embeddings]")
    chunks = chunk_corpus(read_corpus(pack), pack)
    cases = load_cases(pack.golden_set)
    vectors = load_store(pack.embeddings_dir)
    chroma_dir = CHROMA_DIR / pack.name if args.store == "chroma" else None
    args.out_dir.mkdir(parents=True, exist_ok=True)
    for variant in VARIANTS:
        run = dense_run(chunks, cases, vectors, variant, chroma_dir=chroma_dir)
        out = args.out_dir / f"{run['system']}.json"
        out.write_text(json.dumps(run, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"{out.name}: {len(cases)} cases")


if __name__ == "__main__":
    main()
