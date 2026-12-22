"""From the reranker's scores to an order, on lists small enough to work out by hand."""

from __future__ import annotations

import pytest

from rag.domain import PUBLIC
from rag.ingest.chunking import Chunk
from rag.retrieval.bm25 import Hit
from rag.retrieval.dense import DenseHit
from rag.retrieval.hybrid import HybridHit, Leg
from rag.retrieval.rerank import Order, RerankedHit, alone, averaged, citing, rerank

ORDERS = pytest.mark.parametrize("order", [alone, averaged, citing(alone), citing(averaged)])


def hit(
    id: str,
    score: float = 1.0,
    *tokens: str,
    document: str | None = None,
    first: bool = False,
    lexical: bool = True,
) -> HybridHit:
    chunk = Chunk(
        id=id,
        document_id=document or id,
        section=None,
        tier="rule",
        work="",
        citation="",
        title="",
        heading=None,
        source_url="",
        version=None,
        aliases=(),
        text="",
        char_span=(0, 0),
        visibility=PUBLIC,
    )
    leg = Leg(1, Hit(chunk, 1.0, dict.fromkeys(tokens, 1.0))) if lexical else None
    return HybridHit(chunk, score, leg, Leg(1, DenseHit(chunk, 0.5)), first)


def ids(hits: list[RerankedHit]) -> list[str]:
    return [hit.chunk.id for hit in hits]


def test_the_reranker_decides_and_the_old_place_is_kept() -> None:
    hits = [hit("a"), hit("b"), hit("c")]
    new = rerank(hits, [0.1, 5.0, -2.0], alone)
    assert [(h.chunk.id, h.score, h.place) for h in new] == [
        ("b", 5.0, 2),
        ("a", 0.1, 1),
        ("c", -2.0, 3),
    ]
    assert new[0].hybrid == hits[1]


@ORDERS
def test_equal_scores_keep_the_order_of_the_hybrid(order: Order) -> None:
    assert ids(rerank([hit("a"), hit("b"), hit("c")], [1.0, 1.0, 1.0], order)) == ["a", "b", "c"]


def test_averaged_stretches_both_scores_and_takes_the_middle() -> None:
    # Fused: 1, 0.5, 0. Reranker, stretched: 0, 1, 0.5. Averages: 0.5, 0.75, 0.25.
    new = rerank([hit("a", 1.0), hit("b", 0.5), hit("c", 0.0)], [0, 4, 2], averaged)
    assert ids(new) == ["b", "a", "c"]
    assert [h.score for h in new] == [4, 0, 2]  # the reranker's own, not the average


@ORDERS
def test_without_scores_the_hybrid_stays_and_says_so(order: Order) -> None:
    new = rerank([hit("a"), hit("b")], None, order)
    assert [(h.chunk.id, h.score, h.place) for h in new] == [("a", None, 1), ("b", None, 2)]


@pytest.mark.parametrize("scores", [[1.0], [1.0, 2.0, 3.0]])
def test_a_score_for_every_passage_or_an_error(scores: list[float]) -> None:
    with pytest.raises(ValueError):
        rerank([hit("a"), hit("b")], scores, alone)


LAW = [
    hit("19-1", 0.9, "para:19", "a", document="19", first=True),
    hit("19-2", 0.8, "para:19", "b", document="19"),
    hit("20-1", 0.7, "para:19", document="20"),
    hit("19-3", 0.6, "c", document="19"),
    hit("19-4", 0.5, document="19", lexical=False),
]


@pytest.mark.parametrize("order", [alone, averaged])
def test_the_reranker_chooses_among_paragraphs_that_match_a_reference_alike(order: Order) -> None:
    """Neither another document nor a paragraph without the reference may take the place."""
    scores = [0.0, 5.0, 9.0, 8.0, 7.0]
    assert ids(rerank(LAW, scores, order))[0] == "20-1"
    new = rerank(LAW, scores, citing(order))
    assert ids(new)[0] == "19-2"
    assert [h.matches_reference for h in new] == [True, False, False, False, False]
    rest = [id for id in ids(rerank(LAW, scores, order)) if id != "19-2"]
    assert ids(new)[1:] == rest


def test_the_exact_absatz_keeps_the_first_place() -> None:
    exact = [hit("19-3", 0.9, "para:19", "para:19:3", document="19", first=True), *LAW[1:2]]
    assert ids(rerank(exact, [0.0, 9.0], citing(alone))) == ["19-3", "19-2"]


@pytest.mark.parametrize("order", [alone, averaged])
def test_without_a_matched_reference_the_rule_changes_nothing(order: Order) -> None:
    hits = [hit("a", 0.9, "para:19"), hit("b", 0.5, "para:19")]
    assert rerank(hits, [1.0, 2.0], citing(order)) == rerank(hits, [1.0, 2.0], order)


@ORDERS
def test_short_lists_and_a_first_passage_bm25_did_not_find(order: Order) -> None:
    assert rerank([], [], order) == []
    assert rerank([], None, order) == []
    assert ids(rerank([hit("a")], [-3.0], order)) == ["a"]
    assert ids(rerank([hit("a", lexical=False), hit("b", 0.2)], [2.0, 1.0], order)) == ["a", "b"]


@ORDERS
@pytest.mark.parametrize("broken", [float("nan"), float("inf")])
def test_a_score_that_is_not_a_number_is_an_error(order: Order, broken: float) -> None:
    """Sorting with it would silently give a wrong order."""
    with pytest.raises(ValueError, match="not a finite"):
        rerank([hit("a"), hit("b"), hit("c")], [1.0, broken, 3.0], order)
