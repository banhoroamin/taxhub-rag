"""Run the Python BM25 over the golden dataset, for ``rag.eval.retrieval`` to score.

Writes two runs to ``eval/runs/``:

- ``bm25-py-unfiltered``: every passage is visible to every case, as in the app today. It must
  score like ``bm25-ts``.
- ``bm25-py``: each case is searched as its audience, so a client never sees an internal passage
  (ADR 0006).

Usage:
    python -m rag.eval.run_bm25 [--out-dir ...]
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from rag.domain import VISIBILITIES, VISIBLE_TO, DomainPack, active_pack
from rag.eval.dataset import Case, load_cases
from rag.ingest.chunking import Chunk, chunk_corpus
from rag.ingest.markdown import read_corpus
from rag.retrieval.bm25 import BM25Index
from rag.retrieval.tokenizer import Tokenizer

REPO_ROOT = Path(__file__).resolve().parents[4]
TOP = 25


def build_index(pack: DomainPack) -> tuple[BM25Index, list[Chunk]]:
    if pack.tokenizer is None:
        raise SystemExit(f"pack {pack.name} has no [tokenizer], which BM25 needs")
    chunks = chunk_corpus(read_corpus(pack), pack)
    return BM25Index(chunks, Tokenizer(pack.tokenizer)), chunks


def corpus_fingerprint(chunks: Sequence[Chunk]) -> str:
    """Changes with anything that can change a ranking: the chunks, the fields BM25 reads, and who
    may see them."""
    content = json.dumps(
        [[c.id, c.text, c.title, c.citation, c.work, c.aliases, c.visibility] for c in chunks]
    )
    return hashlib.sha256(content.encode("utf-8")).hexdigest()[:12]


def bm25_run(
    index: BM25Index, chunks: Sequence[Chunk], cases: Sequence[Case], *, by_audience: bool
) -> dict[str, Any]:
    everything = frozenset(VISIBILITIES)
    results = {
        case.id: [
            {"id": hit.chunk.id, "score": round(hit.score, 4)}
            for hit in index.search(
                case.question, VISIBLE_TO[case.audience] if by_audience else everything, TOP
            )
        ]
        for case in cases
    }
    scope = "each case searched as its audience" if by_audience else "no audience filter"
    return {
        "system": "bm25-py" if by_audience else "bm25-py-unfiltered",
        "description": f"Python BM25 (rag/retrieval/bm25.py), port of the app's, {scope}",
        "corpus_version": corpus_fingerprint(chunks),
        "audience_filter": by_audience,
        "results": results,
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--out-dir", type=Path, default=REPO_ROOT / "eval" / "runs")
    args = parser.parse_args(argv)

    pack = active_pack()
    index, chunks = build_index(pack)
    cases = load_cases(pack.golden_set)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    for by_audience in (False, True):
        run = bm25_run(index, chunks, cases, by_audience=by_audience)
        out = args.out_dir / f"{run['system']}.json"
        out.write_text(json.dumps(run, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"{out.name}: {len(cases)} cases")


if __name__ == "__main__":
    main()
