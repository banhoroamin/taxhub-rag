"""Query rewriting: search with more than the words somebody happened to use.

A client says "Smartphones", the statute says "Mobilfunkgeräte". A language model can write the
question again before the search. Three ways, compared by ``rag.eval.rewrite_check``:

- **legal**: the question in the words of the law.
- **multi**: the question asked in three other ways (*multi-query*). What one wording misses,
  another may find.
- **hyde**: a made-up paragraph that would answer it (*hypothetical document embeddings*). A real
  paragraph resembles a made-up one more than it resembles a question. What it says may be wrong, so
  it is only compared by meaning and never shown to anybody.

This module only merges what the searches found; the texts are written elsewhere
(:mod:`rag.rewrite`). A rewrite can miss the point, so the question itself is always searched too
and keeps half the weight:

    1/2 * (score for the question) + 1/2 * (average score over the rewrites)

The hybrid's scores run from 0 to 1 within one search, and a passage a search did not find gets 0
from it. They are not a measure between questions (ADR 0014); here all searches serve one question,
and averaging them is an approximation that is measured like everything else.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace

from rag.retrieval.hybrid import DEPTH, HybridHit

ALL = 2 * DEPTH
"""The most passages one hybrid search returns for a question without a paragraph reference, the
only ones that are rewritten: ``DEPTH`` from each leg."""
ORIGINAL = 0.5
"""The question's own share."""


def combine(
    original: Sequence[HybridHit], rewritten: Sequence[Sequence[HybridHit]]
) -> list[HybridHit]:
    """One ranking out of the hits for the question and for each of its rewrites, best first.

    Without rewrites it is the original one. A hit keeps what the first search that found it said
    about words and similarity; :attr:`HybridHit.places` tells where every search placed it. Only
    the question itself can name a paragraph: the hit it names stays first, and a reference
    matched by a rewrite does not count.
    """
    searches = [original, *rewritten]
    shares = [ORIGINAL, *([(1 - ORIGINAL) / len(rewritten)] * len(rewritten))] if rewritten else [1]
    first: dict[str, HybridHit] = {}
    total: dict[str, float] = {}
    places: dict[str, list[int | None]] = {}
    for i, (hits, share) in enumerate(zip(searches, shares, strict=True)):
        for place, hit in enumerate(hits, 1):
            id = hit.chunk.id
            first.setdefault(id, hit if i == 0 else replace(hit, matches_reference=False))
            total[id] = total.get(id, 0.0) + share * hit.score
            places.setdefault(id, [None] * len(searches))[i] = place
    # A paragraph the question names stays first, whatever its score (ADR 0014). Python's sort keeps
    # the order of equals: the question's hits first, then each rewrite's.
    order = sorted(total, key=lambda id: (not first[id].matches_reference, -total[id]))
    return [replace(first[id], score=total[id], places=tuple(places[id])) for id in order]
