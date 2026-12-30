"""One ranking out of the searches for a question and its rewrites, worked out by hand."""

from __future__ import annotations

import pytest

from rag.domain import PUBLIC
from rag.ingest.chunking import Chunk
from rag.retrieval.bm25 import Hit
from rag.retrieval.dense import DenseHit
from rag.retrieval.hybrid import HybridHit, Leg
from rag.retrieval.rewriting import combine


def hit(id: str, score: float, rank: int = 1, first: bool = False) -> HybridHit:
    chunk = Chunk(
        id=id,
        document_id=id,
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
    lexical, dense = Leg(rank, Hit(chunk, 1.0, {})), Leg(rank, DenseHit(chunk, 0.5))
    return HybridHit(chunk, score, lexical, dense, first)


def ids(hits: list[HybridHit]) -> list[str]:
    return [hit.chunk.id for hit in hits]


def test_the_question_counts_for_half_and_the_rewrites_share_the_rest() -> None:
    original = [hit("a", 1.0), hit("b", 0.5)]
    rewritten = [[hit("b", 1.0), hit("c", 0.8)], [hit("c", 1.0)]]
    new = combine(original, rewritten)
    # a: 0.5 + 0;  b: 0.25 + 0.5 * (1.0 + 0) / 2;  c: 0 + 0.5 * (0.8 + 1.0) / 2
    assert ids(new) == ["a", "b", "c"]
    assert [h.score for h in new] == pytest.approx([0.5, 0.5, 0.45])
    assert [h.places for h in new] == [(1, None, None), (2, 1, None), (None, 2, 1)]


@pytest.mark.parametrize("copies", [0, 1, 3])
def test_rewrites_equal_to_the_question_change_nothing(copies: int) -> None:
    hits = [hit("a", 0.9), hit("b", 0.7), hit("c", 0.1)]
    new = combine(hits, [hits] * copies)
    assert ids(new) == ["a", "b", "c"]
    assert [h.score for h in new] == pytest.approx([0.9, 0.7, 0.1])


def test_a_passage_keeps_what_the_first_search_that_found_it_said() -> None:
    new = combine([hit("a", 1.0, 4)], [[hit("a", 1.0, 9), hit("b", 0.5, 7)], [hit("b", 1.0, 8)]])
    assert {h.chunk.id: h.lexical and h.lexical.rank for h in new} == {"a": 4, "b": 7}


def test_only_the_question_itself_can_name_a_paragraph() -> None:
    new = combine([hit("a", 1.0, first=True), hit("b", 0.5)], [[hit("b", 1.0, first=True)]])
    assert {h.chunk.id: h.matches_reference for h in new} == {"a": True, "b": False}


def test_nothing_found_for_the_question_leaves_what_the_rewrites_found() -> None:
    assert ids(combine([], [[hit("a", 1.0)]])) == ["a"]
    assert combine([], []) == []


@pytest.mark.parametrize("rewritten", [[], [[hit("a", 1.0)]]])
def test_a_named_paragraph_stays_first_whatever_its_score(rewritten: list[list[HybridHit]]) -> None:
    named = [hit("b", 0.5, first=True), hit("a", 1.0), hit("c", 0.1)]
    assert ids(combine(named, rewritten)) == ["b", "a", "c"]
