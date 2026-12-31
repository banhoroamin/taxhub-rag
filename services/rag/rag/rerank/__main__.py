"""Bring the reranker's scores in line with the hybrid's best passages (``make rerank``).

Every question that is measured is searched as its audience, with both hybrids of ``STAGES``; each
of their best 30 passages needs a score, in both readings. So do, while they are measured, the best
passages of a search with rewrites (``rag.eval.run_rewrite``), the best windows
(``rag.eval.run_windows``) and the best passages of a search without aliases
(``rag.eval.run_aliases``). The rewrites and vectors must be up to date first (``make rewrite``,
``make embed``).

Usage:
    TAXHUB_COMPUTE_HOST=<ssh name, or local> python -m rag.rerank [--time]

``--time`` also measures how long single questions take. The host is only needed when a pair is new.
"""

from __future__ import annotations

import argparse
import os
from collections.abc import Iterable, Sequence

from rag.compute import HOST_VARIABLE, ComputeError
from rag.domain import VISIBLE_TO, DomainPack, active_pack
from rag.embed.inputs import embedded_text
from rag.embed.store import StoreError, load_store
from rag.eval.dataset import load_cases
from rag.eval.probe_references import name_sections, probe_questions
from rag.eval.run_aliases import alias_pairs, fresh_cases
from rag.eval.run_bm25 import build_index
from rag.eval.run_dense import vector_of
from rag.eval.run_hybrid import hybrid_index
from rag.eval.run_rewrite import maintained_pairs
from rag.eval.run_windows import window_pairs
from rag.ingest.chunking import Chunk
from rag.rerank.inputs import READINGS, STAGES, Pair, key
from rag.rerank.update import Answer, compute_on, update
from rag.retrieval.rerank import DEPTH


def asked_questions(pack: DomainPack, chunks: Sequence[Chunk]) -> list[tuple[str, str]]:
    """Question and audience, for everything that is measured."""
    cases = load_cases(pack.golden_set)
    linked = load_cases(pack.linked_set) if pack.linked_set else []
    return [
        *((case.question, case.audience) for case in cases),
        *((question, "client") for _, question in probe_questions(chunks)),
        *((question, case.audience) for case, question in name_sections(cases, chunks)),
        *((case.question, case.audience) for case in linked),
        *((case.question, case.audience) for case in fresh_cases(pack)),
    ]


def question_pairs(
    pack: DomainPack,
    chunks: Sequence[Chunk],
    asked: Iterable[tuple[str, str]],
    stage: str,
    readings: Sequence[str] = READINGS,
) -> list[list[Pair]]:
    """For each question, its pairs with the best passages of one hybrid. The hybrid leaves out
    what an audience may not see, so an internal passage is never paired with a client's question
    (ADR 0006)."""
    if pack.embeddings_dir is None:
        raise SystemExit(f"pack {pack.name} has no [embeddings]")
    vectors = load_store(pack.embeddings_dir)
    index = hybrid_index(STAGES[stage], build_index(pack)[0], chunks, vectors)
    return [
        [
            Pair(question, embedded_text(hit.chunk, reading))
            for hit in index.search(
                question,
                vector_of(vectors, question, f"question {question!r}"),
                VISIBLE_TO[audience],
                DEPTH,
            )
            for reading in readings
        ]
        for question, audience in asked
    ]


def needed_pairs(
    pack: DomainPack, chunks: Sequence[Chunk], asked: Iterable[tuple[str, str]]
) -> dict[str, Pair]:
    """Every pair that needs a score, by key."""
    asked = list(asked)
    pairs = [
        pair
        for stage in STAGES
        for of_question in question_pairs(pack, chunks, asked, stage)
        for pair in of_question
    ]
    pairs += maintained_pairs(pack, chunks, asked)
    pairs += window_pairs(pack, chunks, asked)
    pairs += alias_pairs(pack, chunks, asked)
    return {key(pair.question, pair.text): pair for pair in pairs}


def timed_questions(pack: DomainPack, chunks: Sequence[Chunk]) -> list[list[Pair]]:
    """The golden questions, each with its passages, in the longer reading."""
    asked = [(case.question, case.audience) for case in load_cases(pack.golden_set)]
    return question_pairs(pack, chunks, asked, "text", ["header"])


def run(pack: DomainPack, host: str | None, time_it: bool) -> None:
    if pack.rerank_dir is None:
        raise SystemExit(f"pack {pack.name} has no [rerank]")
    _, chunks = build_index(pack)

    def compute(pairs: dict[str, Pair], timed: list[list[Pair]]) -> Answer:
        if not host:
            raise SystemExit(
                f"{len(pairs)} pairs need a score. Set {HOST_VARIABLE} to the ssh name of the "
                "compute machine, or to local to use this one (downloads PyTorch and a model of "
                "2.3 GB the first time)."
            )
        print(f"{len(pairs)} pairs to score on {host}", flush=True)
        return compute_on(host)(pairs, timed)

    try:
        needed = needed_pairs(pack, chunks, asked_questions(pack, chunks))
        timed = timed_questions(pack, chunks) if time_it else []
        added, removed = update(pack.rerank_dir, needed, timed, compute)
    except (StoreError, ComputeError) as error:
        raise SystemExit(f"{error}. The stored scores were not changed.") from None
    print(f"{len(needed)} scores needed: {added} added, {removed} removed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Compute the reranker's missing scores.")
    parser.add_argument("--time", action="store_true", help="also time single questions")
    run(active_pack(), os.environ.get(HOST_VARIABLE), parser.parse_args().time)
