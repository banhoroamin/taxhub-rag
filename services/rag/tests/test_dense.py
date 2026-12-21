"""Exact dense search on vectors small enough to check by hand."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from numpy.typing import NDArray

from rag.domain import INTERNAL, PUBLIC, load_pack
from rag.ingest.chunking import Chunk, chunk_corpus
from rag.ingest.markdown import read_corpus
from rag.retrieval.dense import DenseHit, DenseIndex, VectorSearch

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "minimal_pack"
EVERYTHING = {PUBLIC, INTERNAL}


def vec(*values: float) -> NDArray[np.float32]:
    return np.array(values, dtype=np.float32)


def index(*entries: tuple[str, NDArray[np.float32], str]) -> DenseIndex:
    pack = load_pack(FIXTURE)
    template = chunk_corpus(read_corpus(pack), pack)[0]
    chunks: list[Chunk] = [replace(template, id=id, visibility=v) for id, _, v in entries]
    rows = np.array([row for _, row, _ in entries], dtype=np.float32).reshape(len(entries), 2)
    return DenseIndex(chunks, rows)


A = ("a", vec(1, 0), PUBLIC)
B = ("b", vec(0.6, 0.8), PUBLIC)
C = ("c", vec(0, 1), PUBLIC)


def ids(hits: list[DenseHit]) -> list[str]:
    return [hit.chunk.id for hit in hits]


@pytest.mark.parametrize("question", [vec(1, 0), vec(2, 0)])
def test_the_closest_direction_comes_first(question: NDArray[np.float32]) -> None:
    hits = index(C, B, A).search(question, EVERYTHING)
    assert ids(hits) == ["a", "b", "c"]
    assert [hit.score for hit in hits] == pytest.approx([1, 0.6, 0])


def test_vectors_of_any_length_are_compared_by_direction() -> None:
    hits = index(("long", vec(3, 4), PUBLIC), A).search(vec(1, 0), EVERYTHING)
    assert ids(hits) == ["a", "long"]
    assert [hit.score for hit in hits] == pytest.approx([1, 0.6])


def test_hidden_chunks_are_not_returned_and_change_nothing() -> None:
    with_hidden = index(A, ("b", vec(0.6, 0.8), INTERNAL), C).search(vec(1, 0), {PUBLIC})
    without = index(A, C).search(vec(1, 0), {PUBLIC})
    assert ids(with_hidden) == ids(without) == ["a", "c"]
    assert [h.score for h in with_hidden] == [h.score for h in without]


def test_hidden_chunks_take_no_place_in_the_top() -> None:
    found = index(("secret", vec(1, 0), INTERNAL), B, C)
    assert ids(found.search(vec(1, 0), {PUBLIC}, top=1)) == ["b"]


def test_equal_scores_keep_the_corpus_order() -> None:
    twins = [(name, vec(0.6, 0.8), PUBLIC) for name in ("z", "a", "m")]
    assert ids(index(*twins).search(vec(1, 0), EVERYTHING)) == ["z", "a", "m"]


def test_opposite_meanings_are_still_ranked() -> None:
    hits = index(("x", vec(-1, 0), PUBLIC)).search(vec(1, 0), EVERYTHING)
    assert hits[0].score == pytest.approx(-1)


def test_nothing_to_search() -> None:
    assert index().search(vec(1, 0), EVERYTHING) == []
    assert index(A).search(vec(1, 0), set()) == []


def test_an_unknown_visibility_is_an_error() -> None:
    with pytest.raises(ValueError, match="secret"):
        index(A).search(vec(1, 0), {"secret"})


def test_vectors_that_cannot_be_compared_are_an_error() -> None:
    with pytest.raises(ValueError, match="one vector per chunk"):
        DenseIndex([], np.ones((1, 2), dtype=np.float32))
    with pytest.raises(ValueError, match="zero"):
        index(("zero", vec(0, 0), PUBLIC))
    with pytest.raises(ValueError, match="zero"):
        index(A).search(vec(0, 0), EVERYTHING)
    with pytest.raises(ValueError, match="3 numbers"):
        index(A).search(vec(1, 0, 0), EVERYTHING)


def test_exact_index_is_a_vector_search() -> None:
    assert isinstance(index(A, B), VectorSearch)
