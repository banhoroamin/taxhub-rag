"""Binary-relevance IR metrics.

All functions take a ranked list of document ids (best first) and the set of relevant ids. They are
written out by hand rather than imported so each formula can be read and checked in one place.
"""

from __future__ import annotations

import math
from collections.abc import Sequence, Set


def hit_at_k(ranking: Sequence[str], relevant: Set[str], k: int) -> float:
    """1.0 if at least one relevant document is in the top k, else 0.0."""
    return 1.0 if any(doc in relevant for doc in ranking[:k]) else 0.0


def recall_at_k(ranking: Sequence[str], relevant: Set[str], k: int) -> float:
    """Share of the relevant documents that appear in the top k."""
    if not relevant:
        raise ValueError("recall is undefined without relevant documents")
    return len(relevant & set(ranking[:k])) / len(relevant)


def reciprocal_rank(ranking: Sequence[str], relevant: Set[str]) -> float:
    """1 / rank of the first relevant document; 0.0 if none was retrieved."""
    for position, doc in enumerate(ranking, start=1):
        if doc in relevant:
            return 1.0 / position
    return 0.0


def ndcg_at_k(ranking: Sequence[str], relevant: Set[str], k: int) -> float:
    """Normalised discounted cumulative gain with binary gains."""
    if not relevant:
        raise ValueError("nDCG is undefined without relevant documents")
    dcg = sum(
        1.0 / math.log2(position + 1)
        for position, doc in enumerate(ranking[:k], start=1)
        if doc in relevant
    )
    ideal = sum(1.0 / math.log2(position + 1) for position in range(1, min(len(relevant), k) + 1))
    return dcg / ideal


def random_hit_at_k(corpus_size: int, n_relevant: int, k: int) -> float:
    """Expected Hit@k of a uniformly random ranking: 1 - C(N-r, k) / C(N, k).

    On a small corpus Hit@k is easy to reach by chance; this is the floor a retriever must beat.
    """
    k = min(k, corpus_size)
    return 1.0 - math.comb(corpus_size - n_relevant, k) / math.comb(corpus_size, k)


def collapse_to_documents(chunk_ranking: Sequence[str]) -> list[str]:
    """Reduce a ranking of chunk ids ("UStG-19#abs3") to document ids, keeping first occurrence.

    Relevance is labelled at document level so that the metrics stay comparable when the chunking
    strategy changes between runs.
    """
    seen: set[str] = set()
    documents: list[str] = []
    for chunk_id in chunk_ranking:
        doc_id = chunk_id.split("#", 1)[0]
        if doc_id not in seen:
            seen.add(doc_id)
            documents.append(doc_id)
    return documents
