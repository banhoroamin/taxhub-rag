"""Reranking: a second, slower look at the best passages of the hybrid.

BM25 and dense retrieval judge question and passage apart: each passage was turned into words or a
vector before anybody asked anything. A *cross-encoder* reads the question and one passage together,
as one text, so it can see that "Smartphones" in one is meant by "Mobilfunkgeräte" in the other. It
returns one number per pair. That needs a run of the model for every passage, too slow for the
whole corpus, so it only reads the best ``DEPTH`` of the hybrid. What is not among them it cannot
bring back.

This module only turns scores into an order; the model runs elsewhere (:mod:`rag.rerank`). Two
ways, compared by ``rag.eval.rerank_check``:

- :func:`alone`: the reranker's score decides.
- :func:`averaged`: its score and the fused one count the same, each stretched to one scale first.

:func:`citing` adds the reference rule of the hybrid (ADR 0014) to either.

A score is not a measure of coverage: whether the passages answer the question is judged by the
model that answers, never by a threshold on this number.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

from rag.ingest.chunking import Chunk
from rag.retrieval.hybrid import HybridHit, references, stretched

DEPTH = 30


@dataclass(frozen=True)
class RerankedHit:
    chunk: Chunk
    score: float | None
    """The reranker's, with no fixed scale. ``None`` when it did not run."""
    place: int
    """In the hybrid's ranking, from 1."""
    hybrid: HybridHit
    """What BM25 and dense retrieval said."""
    matches_reference: bool = False
    """First because it matched a paragraph number in the question, whatever its score."""


type Order = Callable[[Sequence[HybridHit], Sequence[float]], list[RerankedHit]]


def rerank(
    hits: Sequence[HybridHit], scores: Sequence[float] | None, order: Order
) -> list[RerankedHit]:
    """The hybrid's hits in their new order; ``scores[i]`` belongs to ``hits[i]``.

    Without scores, because the model cannot be reached, the hybrid's order stays.
    """
    if scores is None:
        return [
            RerankedHit(hit.chunk, None, place, hit, hit.matches_reference)
            for place, hit in enumerate(hits, 1)
        ]
    if len(scores) != len(hits):
        raise ValueError(f"{len(scores)} scores for {len(hits)} passages")
    if not all(math.isfinite(score) for score in scores):
        raise ValueError("a score is not a finite number")
    return order(hits, scores)


def alone(hits: Sequence[HybridHit], scores: Sequence[float]) -> list[RerankedHit]:
    return _ordered(hits, scores, scores)


def averaged(hits: Sequence[HybridHit], scores: Sequence[float]) -> list[RerankedHit]:
    return _ordered(hits, scores, added([hit.score for hit in hits], scores))


def added(fused: Sequence[float], read: Sequence[float]) -> list[float]:
    """What :func:`averaged` orders by: the hybrid's score and the reranker's, each stretched to
    the same scale."""
    return [a + b for a, b in zip(stretched(fused), stretched(read), strict=True)]


def citing(order: Order) -> Order:
    """``order``, but a passage that matches a paragraph reference of the question comes first.

    The hybrid says whether there is one: its first passage. If several passages of that document
    match the same reference ("§ 19 UStG" without an Absatz), the reranker chooses among them.
    """

    def order_citing(hits: Sequence[HybridHit], scores: Sequence[float]) -> list[RerankedHit]:
        new = order(hits, scores)
        if not hits or not hits[0].matches_reference:
            return new
        top = hits[0]
        first = next(
            hit
            for hit in new
            if hit.chunk.document_id == top.chunk.document_id
            and _references(hit.hybrid) == _references(top)
        )
        rest = (hit for hit in new if hit is not first)
        return [replace(first, matches_reference=True), *rest]

    return order_citing


def _references(hit: HybridHit) -> set[str]:
    return references(hit.lexical.hit) if hit.lexical else set()


def _ordered(
    hits: Sequence[HybridHit], scores: Sequence[float], by: Sequence[float]
) -> list[RerankedHit]:
    new = [
        RerankedHit(hit.chunk, score, place, hit)
        for place, (hit, score) in enumerate(zip(hits, scores, strict=True), 1)
    ]
    # Python's sort keeps the order of equals: the hybrid's.
    return sorted(new, key=lambda hit: -by[hit.place - 1])
