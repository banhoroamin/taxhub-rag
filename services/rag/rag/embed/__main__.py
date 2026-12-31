"""Bring the vectors in line with the corpus, the golden questions, their rewrites, the reference
probe and, while they are measured, the fresh questions and the windows (``make embed``, after
``make rewrite``).

Usage:
    TAXHUB_COMPUTE_HOST=<ssh name, or local> python -m rag.embed

The host is only needed when a text is new or has changed.
"""

from __future__ import annotations

import os
from collections.abc import Sequence

from rag.compute import HOST_VARIABLE, ComputeError
from rag.domain import DomainPack, active_pack
from rag.embed.inputs import needed_texts
from rag.embed.store import StoreError, Vector
from rag.embed.update import compute_on, update
from rag.eval.dataset import load_cases
from rag.eval.probe_references import name_sections, probe_questions
from rag.eval.run_aliases import fresh_cases
from rag.eval.run_rewrite import maintained_texts
from rag.eval.run_windows import window_texts
from rag.ingest.chunking import Chunk, chunk_corpus
from rag.ingest.markdown import read_corpus


def needed_questions(pack: DomainPack, chunks: Sequence[Chunk]) -> list[str]:
    """Everything that needs a vector next to the sections: the questions, and what the switched
    experiments add (linked and fresh questions, rewrites, windows)."""
    cases = load_cases(pack.golden_set)
    questions = [
        *(case.question for case in cases),
        *(question for _, question in probe_questions(chunks)),
        *(question for _, question in name_sections(cases, chunks)),
        *(case.question for case in (load_cases(pack.linked_set) if pack.linked_set else [])),
        *(case.question for case in fresh_cases(pack)),
    ]
    return questions + maintained_texts(pack, questions) + window_texts(pack)


def run(pack: DomainPack, host: str | None) -> None:
    if pack.embeddings_dir is None:
        raise SystemExit(f"pack {pack.name} has no [embeddings]")
    chunks = chunk_corpus(read_corpus(pack), pack)

    def compute(texts: dict[str, str]) -> dict[str, Vector]:
        if not host:
            raise SystemExit(
                f"{len(texts)} texts need a vector. Set {HOST_VARIABLE} to the ssh name of the "
                "compute machine, or to local to use this one (downloads PyTorch and a model of "
                "2.3 GB the first time)."
            )
        print(f"{len(texts)} texts to embed on {host}", flush=True)
        return dict(compute_on(host)(texts))

    try:
        needed = needed_texts(chunks, needed_questions(pack, chunks))
        added, removed = update(pack.embeddings_dir, needed, compute)
    except (StoreError, ComputeError) as error:
        raise SystemExit(f"{error}. The stored vectors were not changed.") from None
    print(f"{len(needed)} vectors needed: {added} added, {removed} removed")


if __name__ == "__main__":
    run(active_pack(), os.environ.get(HOST_VARIABLE))
