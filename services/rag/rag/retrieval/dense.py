"""Dense retrieval: rank chunks by how close their meaning is to the question's.

An embedding model has turned every chunk into a vector, a list of 1,024 numbers that can be read
as a direction in space (:mod:`rag.embed`). Texts with similar meaning point in similar directions,
even when they share few words. How well this works is measured, not assumed: the golden question
about "Smartphones" still does not put the statute on "Mobilfunkgeräte" first.

The closeness of two directions is their *cosine similarity*:

    cosine(a, b) = (a1*b1 + a2*b2 + ...) / (length of a * length of b)

It is 1 for the same direction, 0 for unrelated ones, -1 for opposite ones. With every vector scaled
to length 1 beforehand, the division disappears and only the sum is left.

This search is *exact*: it compares the question with every chunk the caller may see. Vector stores
use shortcuts that skip most comparisons and can miss a result, which pays off for millions of
vectors. For a few hundred, comparing them all is instant, and it is the reference such a store is
checked against (ADR 0005).

A dense score cannot be split into words, as a BM25 score can. That two texts are close is all it
says, so a trace shows the similarity next to the words BM25 matched (ADR 0003).
"""

from __future__ import annotations

from collections.abc import Sequence, Set
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

import numpy as np
from numpy.typing import NDArray

from rag.domain import VISIBILITIES
from rag.ingest.chunking import Chunk


@dataclass(frozen=True)
class DenseHit:
    chunk: Chunk
    score: float
    """Cosine similarity with the question, from -1 to 1. Not comparable with a BM25 score."""


@runtime_checkable
class VectorSearch(Protocol):
    """What every dense store offers, so the rest of the code does not know which one it uses.

    The exact search below and Chroma (:mod:`rag.retrieval.chroma`) both satisfy it, and a later
    decision can swap the store without touching its callers (ADR 0005). ``visible`` has no
    default here either (ADR 0006).
    """

    def search(
        self, question: NDArray[np.float32], visible: Set[str], top: int = 25
    ) -> list[DenseHit]: ...


def check_query(question: NDArray[np.float32], visible: Set[str], dimensions: int) -> None:
    """The checks every store makes before searching, with the same messages."""
    if unknown := visible - set(VISIBILITIES):
        raise ValueError(f"unknown visibilities {sorted(unknown)}, expected {VISIBILITIES}")
    if question.shape != (dimensions,):
        raise ValueError(f"the question has {question.size} numbers, chunks {dimensions}")


def _unit(rows: NDArray[np.float32]) -> NDArray[np.float32]:
    lengths = np.linalg.norm(rows, axis=-1, keepdims=True)
    if not np.all(lengths > 0):
        raise ValueError("a zero vector has no direction to compare")
    unit: NDArray[np.float32] = (rows / lengths).astype(np.float32)
    return unit


class DenseIndex:
    def __init__(self, chunks: Sequence[Chunk], vectors: NDArray[np.float32]) -> None:
        """``vectors`` has one row per chunk, in the same order."""
        if vectors.ndim != 2 or len(vectors) != len(chunks):
            raise ValueError(f"expected one vector per chunk, got {vectors.shape}, {len(chunks)}")
        self._chunks = list(chunks)
        self._vectors = _unit(vectors)

    def search(
        self, question: NDArray[np.float32], visible: Set[str], top: int = 25
    ) -> list[DenseHit]:
        """The closest chunks to a question's vector, best first; equal scores keep corpus order.

        ``visible`` is what the caller may see (``rag.domain.VISIBLE_TO``), without a default so it
        cannot be forgotten. Hidden chunks are left out before anything is compared (ADR 0006).
        A similarity depends on the question and one chunk only, so unlike in BM25 they have no
        influence at all on the order of the others.
        """
        check_query(question, visible, self._vectors.shape[1])
        rows = [i for i, chunk in enumerate(self._chunks) if chunk.visibility in visible]
        if not rows:
            return []
        scores = self._vectors[rows] @ _unit(question)
        best = np.argsort(-scores, kind="stable")[:top]
        return [DenseHit(self._chunks[rows[i]], float(scores[i])) for i in best]
