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
passage matched a paragraph reference of the question, a passage that matches it comes first, the
paragraph itself before a text that only mentions it. Fusion orders the rest.

A passage only one leg found gets nothing from the other. Every hit keeps what each leg said about
it, so an answer can still be traced to matched words and similarity.
"""

from __future__ import annotations

import sys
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
UNCUT = sys.maxsize
"""How many BM25 passages :func:`citing` looks at."""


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
    matches_reference: bool = False
    """First because it matched a paragraph number in the question (:func:`citing`), whatever its
    score."""
    places: tuple[int | None, ...] = ()
    """When rewrites were searched too (:mod:`rag.retrieval.rewriting`): its place in the search for
    the question, then in the one for each rewrite."""


type Fuse = Callable[[Sequence[Hit], Sequence[DenseHit]], list[HybridHit]]
"""BM25's hits and the dense ones, best first. Only the best ``DEPTH`` of each are fused."""


def rrf(lexical: Sequence[Hit], dense: Sequence[DenseHit]) -> list[HybridHit]:
    return _fuse(lexical, dense, _reciprocal_ranks)


def scores(lexical: Sequence[Hit], dense: Sequence[DenseHit]) -> list[HybridHit]:
    return _fuse(lexical, dense, _stretched_scores)


def citing(fuse: Fuse) -> Fuse:
    """``fuse``, but a passage that matches a paragraph reference of the question comes first.

    BM25 says which reference: the one its best passage matched. That passage may only mention it: a
    letter that repeats "§ 14 Abs. 1 UStG" can score higher than § 14 Abs. 1 UStG, and a long Absatz
    lower than its neighbours. So if BM25 found passages whose own citation is the reference, the
    one that matches it most closely goes first, however far down BM25 has it: ``lexical`` is all
    it found, of which only the best ``DEPTH`` are fused.

    Asked for "§ 19 Abs. 3 UStG", that is one passage. Asked for "§ 19 UStG", every Absatz of it
    matches alike and BM25 cannot tell which is meant, so among those of the same document fusion
    chooses.

    A match is a match of tokens, as in BM25: if its best passage for "§ 19 EStG", a law outside the
    corpus, is § 19 UStG, that stays first. Whether a passage answers the question is judged later,
    by the model.
    """

    def fuse_citing(lexical: Sequence[Hit], dense: Sequence[DenseHit]) -> list[HybridHit]:
        hits = fuse(lexical, dense)
        if not lexical or not (wanted := references(lexical[0])):
            return hits
        itself = [hit for hit in lexical if hit.itself >= wanted]
        best = max(itself, key=lambda hit: len(hit.itself), default=lexical[0])
        wanted, document = references(best), best.chunk.document_id
        alike = {
            hit.chunk.id: Leg(rank, hit)
            for rank, hit in enumerate(lexical, 1)
            if hit.chunk.document_id == document and references(hit) == wanted
        }
        # Some of them may be beyond what was fused: say what BM25 found, add one if none is there.
        hits = [replace(hit, lexical=alike.get(hit.chunk.id, hit.lexical)) for hit in hits]
        lowest = min(hit.score for hit in hits)
        first = next(
            (hit for hit in hits if hit.chunk.id in alike),
            HybridHit(best.chunk, lowest, alike[best.chunk.id], None),
        )
        rest = (hit for hit in hits if hit is not first)
        return [replace(first, matches_reference=True), *rest]

    return fuse_citing


def references(hit: Hit) -> set[str]:
    """The paragraph references of the question that a passage matched."""
    return {term for term in hit.terms if term.startswith(REFERENCE)}


def _reciprocal_ranks(hits: Sequence[Hit | DenseHit]) -> list[float]:
    return [1 / (K + rank) for rank in range(1, len(hits) + 1)]


def stretched(values: Sequence[float]) -> list[float]:
    """``values`` on a scale from 0 for the lowest to ``WEIGHT`` for the highest."""
    if not values:
        return []
    highest, lowest = max(values), min(values)
    if highest == lowest:  # nothing tells them apart: all are the best
        return [WEIGHT] * len(values)
    return [WEIGHT * (value - lowest) / (highest - lowest) for value in values]


def _stretched_scores(hits: Sequence[Hit | DenseHit]) -> list[float]:
    return stretched([hit.score for hit in hits])


def _fuse(
    lexical: Sequence[Hit],
    dense: Sequence[DenseHit],
    points: Callable[[Sequence[Hit | DenseHit]], list[float]],
) -> list[HybridHit]:
    lexical, dense = lexical[:DEPTH], dense[:DEPTH]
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
            self._lexical.search(question, visible, UNCUT),
            self._dense.search(vector, visible, DEPTH),
        )[:top]
