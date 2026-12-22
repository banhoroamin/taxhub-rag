"""Evaluation runs of dense retrieval, with made-up vectors: no model needed."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from rag.domain import load_pack
from rag.embed.inputs import DIMENSIONS, VARIANTS, embedded_text, key
from rag.embed.store import StoreError, Vector
from rag.eval.dataset import load_cases
from rag.eval.retrieval import evaluate, is_filtered
from rag.eval.run_dense import dense_run
from rag.ingest.chunking import chunk_corpus
from rag.ingest.markdown import read_corpus

PACK = load_pack(Path(__file__).resolve().parent / "fixtures" / "minimal_pack")
CHUNKS = chunk_corpus(read_corpus(PACK), PACK)
CLIENT = load_cases(PACK.golden_set)
CASES = [*CLIENT, *(replace(c, id=f"{c.id}-staff", audience="staff") for c in CLIENT)]


def axis(position: int) -> Vector:
    vector = np.zeros(DIMENSIONS, dtype=np.float32)
    vector[position] = 1
    return vector


def vectors(variant: str) -> dict[str, Vector]:
    """Chunk i points along axis i in the tested variant; every question is closest to the last."""
    chunks = {key(embedded_text(c, variant)): axis(i) for i, c in enumerate(CHUNKS)}
    question = axis(0) + 2 * axis(len(CHUNKS) - 1)
    return chunks | {key(c.question): question for c in CASES}


@pytest.mark.parametrize("variant", VARIANTS)
def test_a_run_searches_each_case_as_its_audience(variant: str) -> None:
    run = dense_run(CHUNKS, CASES, vectors(variant), variant)
    assert run["system"] == f"dense-{variant}"
    assert is_filtered(run)
    evaluate(CASES, run)  # the format the report reads, with a result for every case

    internal = {c.id for c in CHUNKS if c.visibility == "internal"}
    for case in CASES:
        found = {hit["id"] for hit in run["results"][case.id]}
        assert bool(found & internal) is (case.audience == "staff")


def test_the_closest_chunk_comes_first() -> None:
    staff = CASES[-1]
    run = dense_run(CHUNKS, [staff], vectors("text"), "text")
    assert run["results"][staff.id][0]["id"] == CHUNKS[-1].id


@pytest.mark.parametrize(
    "text", [CASES[0].question, embedded_text(CHUNKS[0], "text")], ids=["question", "chunk"]
)
def test_a_missing_vector_says_what_to_run(text: str) -> None:
    incomplete = vectors("text")
    del incomplete[key(text)]
    with pytest.raises(StoreError, match="make embed"):
        dense_run(CHUNKS, CASES, incomplete, "text")


@pytest.mark.parametrize("variant", VARIANTS)
def test_chroma_run_matches_exact_run(variant: str, tmp_path: Path) -> None:
    exact = dense_run(CHUNKS, CASES, vectors(variant), variant)
    chroma = dense_run(CHUNKS, CASES, vectors(variant), variant, chroma_dir=tmp_path)
    assert chroma["system"] == f"dense-{variant}-chroma"
    assert is_filtered(chroma)
    for case in CASES:
        assert [h["id"] for h in chroma["results"][case.id]] == [
            h["id"] for h in exact["results"][case.id]
        ]
