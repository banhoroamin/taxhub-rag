"""Hybrid retrieval: one ranking out of two.

BM25 finds the words of the question, dense retrieval finds its meaning, and each puts first
passages the other misses (ADR 0003). Their scores cannot be added as they are: a BM25 score may be
21.7 where a cosine similarity is 0.58. Two ways around it, compared by ``rag.eval.fusion_check``:

- **Rank fusion** (:func:`rrf`, *Reciprocal Rank Fusion*) forgets the scores and keeps the places.
  A passage earns, from each list it is in,

      1 / (K + rank)

  so being well placed in both lists beats being first in one. ``K`` flattens the differences
  between the top places: with 60, the first earns 1/61 and the tenth 1/70, so one list alone
  cannot decide. How clearly a passage won does not matter.

- **Score fusion** (:func:`scores`) stretches each list to the same scale, 1 for its best passage
  and 0 for its last, and takes the average:

      WEIGHT * (score - lowest) / (highest - lowest)

  How clearly a passage won is kept. The price: the scale depends on which passages are in the list.

Neither protects an exact reference: asked for "§ 19 Abs. 3 UStG", BM25 is sure and dense retrieval
is not, and the sum of both can put another paragraph first (measured in
``eval/reports/2026-12-22-hybrid-fusion.md``). :func:`citing` adds one rule: when BM25's best
passage matched a paragraph the question cites, it stays first. Fusion orders the rest.

A passage only one leg found gets nothing from the other. Every hit keeps what each leg said about
it, so an answer can still be traced to matched words and similarity.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence, Set
from dataclasses import dataclass, replace

import numpy as np
from numpy.typing import NDArray

from rag.ingest.chunking import Chunk
from rag.retrieval.bm25 import BM25Index, Hit
from rag.retrieval.dense import DenseHit, VectorSearch
from rag.retrieval.tokenizer import REFERENCE

K = 60
WEIGHT = 0.5
"""Each leg's share in score fusion."""
DEPTH = 50
"""How many passages each leg contributes: more than are returned, so that a passage in the middle
of both lists can still rise."""


@dataclass(frozen=True)
class Leg[H: (Hit, DenseHit)]:
    rank: int
    """Place in this leg's own ranking, from 1."""
    hit: H


@dataclass(frozen=True)
class HybridHit:
    chunk: Chunk
    score: float
    """Fused. Comparable within one search only."""
    lexical: Leg[Hit] | None
    dense: Leg[DenseHit] | None
    cited: bool = False
    """First because it matched a paragraph number in the question (:func:`citing`), whatever its
    score."""


type Fuse = Callable[[Sequence[Hit], Sequence[DenseHit]], list[HybridHit]]


def rrf(lexical: Sequence[Hit], dense: Sequence[DenseHit]) -> list[HybridHit]:
    return _fuse(lexical, dense, _reciprocal_ranks)


def scores(lexical: Sequence[Hit], dense: Sequence[DenseHit]) -> list[HybridHit]:
    return _fuse(lexical, dense, _stretched)


def citing(fuse: Fuse) -> Fuse:
    """``fuse``, but BM25's best passage comes first if it matched a reference of the question.

    The number alone is enough, as in BM25: "§ 19 EStG", a law outside the corpus, puts § 19 UStG
    first. Whether a passage answers the question is judged later, by the model (ADR 0003).
    """

    def fuse_cited(lexical: Sequence[Hit], dense: Sequence[DenseHit]) -> list[HybridHit]:
        hits = fuse(lexical, dense)
        if not lexical or not any(term.startswith(REFERENCE) for term in lexical[0].terms):
            return hits
        best = lexical[0].chunk.id
        first = next(hit for hit in hits if hit.chunk.id == best)
        return [replace(first, cited=True), *(hit for hit in hits if hit.chunk.id != best)]

    return fuse_cited


def _reciprocal_ranks(hits: Sequence[Hit | DenseHit]) -> list[float]:
    return [1 / (K + rank) for rank in range(1, len(hits) + 1)]


def _stretched(hits: Sequence[Hit | DenseHit]) -> list[float]:
    if not hits:
        return []
    highest = max(hit.score for hit in hits)
    lowest = min(hit.score for hit in hits)
    if highest == lowest:  # nothing tells them apart: all are the best
        return [WEIGHT] * len(hits)
    return [WEIGHT * (hit.score - lowest) / (highest - lowest) for hit in hits]


def _fuse(
    lexical: Sequence[Hit],
    dense: Sequence[DenseHit],
    points: Callable[[Sequence[Hit | DenseHit]], list[float]],
) -> list[HybridHit]:
    in_lexical = {hit.chunk.id: Leg(rank, hit) for rank, hit in enumerate(lexical, 1)}
    in_dense = {hit.chunk.id: Leg(rank, hit) for rank, hit in enumerate(dense, 1)}
    total: dict[str, float] = {}
    chunks: dict[str, Chunk] = {}
    legs: tuple[Sequence[Hit | DenseHit], ...] = (lexical, dense)
    for hits in legs:
        for hit, earned in zip(hits, points(hits), strict=True):
            chunks[hit.chunk.id] = hit.chunk
            total[hit.chunk.id] = total.get(hit.chunk.id, 0.0) + earned
    # Python's sort keeps the order of equals: BM25's list first, then the dense one.
    return [
        HybridHit(chunks[id], total[id], in_lexical.get(id), in_dense.get(id))
        for id in sorted(total, key=lambda id: -total[id])
    ]


class HybridIndex:
    def __init__(self, lexical: BM25Index, dense: VectorSearch, fuse: Fuse) -> None:
        """Both legs must hold the same chunks."""
        self._lexical, self._dense, self._fuse = lexical, dense, fuse

    def search(
        self, question: str, vector: NDArray[np.float32], visible: Set[str], top: int = 25
    ) -> list[HybridHit]:
        """The best chunks for a question and its vector, best first.

        ``visible`` is what the caller may see, without a default so it cannot be forgotten. Each
        leg leaves hidden chunks out before it ranks, so fusion never meets one (ADR 0006).
        """
        return self._fuse(
            self._lexical.search(question, visible, DEPTH),
            self._dense.search(vector, visible, DEPTH),
        )[:top]
