"""Following references from the best passages of a ranking."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import pytest

from rag.domain import INTERNAL, PUBLIC, VISIBLE_TO
from rag.ingest.chunking import Chunk, chunk_corpus
from rag.ingest.document import Document
from rag.retrieval.graph import (
    BACKWARD,
    FORWARD,
    Link,
    Passage,
    ReferenceGraph,
    with_linked,
)
from tests.test_graph import PACK, statute


def passage(id: str, visibility: str = PUBLIC) -> Chunk:
    tier = "gesetz" if visibility == PUBLIC else "kanzlei"
    base = statute("1", f"Text {id}")
    document = Document(**{**vars(base), "id": id, "tier": tier, "visibility": visibility})
    return chunk_corpus([document], PACK)[0]


RANKED = [passage(f"r{i}") for i in range(1, 21)]
OTHERS = [passage(id) for id in ("a", "b", "c", "d", "e")]
SECRET = passage("secret", INTERNAL)
ALL = {chunk.id: chunk for chunk in [*RANKED, *OTHERS, SECRET]}


def follow(
    links: Sequence[tuple[str, str]],
    directions: Sequence[str] = (FORWARD,),
    similar: Mapping[str, float] | None = None,
    ranking: Sequence[Chunk] = RANKED,
    audience: str = "client",
) -> list[Passage]:
    graph = ReferenceGraph(tuple(Link(a, b, f"{a} nennt {b}") for a, b in links))
    return with_linked(
        ranking,
        graph,
        directions,
        ALL,
        lambda chunk: (similar or {}).get(chunk.id, 0.0),
        VISIBLE_TO[audience],
    )


def ids(passages: Sequence[Passage]) -> list[str]:
    return [passage.chunk.id for passage in passages]


FIRST = [f"r{i}" for i in range(1, 13)]


def test_the_most_similar_linked_passages_follow_the_first_twelve() -> None:
    similar = {"a": 0.1, "b": 0.9, "c": 0.5, "d": 0.7, "e": 0.2}
    found = follow([("r1", id) for id in "abcde"], similar=similar)
    assert ids(found) == [*FIRST, "b", "d", "c"]
    assert found[12].link == Link("r1", "b", "r1 nennt b")
    assert found[12].direction == FORWARD
    assert found[0].link is None and found[0].direction is None


def test_equal_ones_stay_in_the_order_they_were_reached() -> None:
    assert ids(follow([("r2", "a"), ("r1", "c"), ("r1", "b")]))[12:] == ["c", "b", "a"]


def test_free_places_go_to_the_ranking() -> None:
    assert ids(follow([("r1", "a")])) == [*FIRST, "a", "r13", "r14"]
    assert ids(follow([])) == [*FIRST, "r13", "r14", "r15"]
    # r14 is added for its link, and not a second time for its place.
    assert ids(follow([("r1", "r14")])) == [*FIRST, "r14", "r13", "r15"]


def test_a_short_ranking() -> None:
    assert ids(follow([], ranking=RANKED[:5])) == FIRST[:5]
    assert ids(follow([("r1", "a")], ranking=RANKED[:5])) == [*FIRST[:5], "a"]
    assert follow([], ranking=[]) == []


def test_one_hop_from_the_first_three_only() -> None:
    assert ids(follow([("r4", "a"), ("r3", "b"), ("b", "c")]))[12:] == ["b", "r13", "r14"]


def test_what_is_among_the_twelve_is_not_added() -> None:
    assert ids(follow([("r1", "r12"), ("r1", "r2")])) == [*FIRST, "r13", "r14", "r15"]


@pytest.mark.parametrize(
    ("link", "direction"), [(("r1", "secret"), FORWARD), (("secret", "r1"), BACKWARD)]
)
def test_an_internal_passage_is_only_added_for_staff(link: tuple[str, str], direction: str) -> None:
    links = [link, ("r1", "a"), ("r1", "b"), ("r1", "c")]
    if direction == BACKWARD:
        links = [(b, a) for a, b in links[1:]] + [link]
    similar = {"secret": 1.0}
    # It takes no place from the others either.
    assert ids(follow(links, (direction,), similar))[12:] == ["a", "b", "c"]
    assert ids(follow(links, (direction,), similar, audience="staff"))[12] == "secret"


def test_the_reason_is_the_best_placed_one_forward_first() -> None:
    both = (FORWARD, BACKWARD)
    found = follow([("r2", "a"), ("a", "r1"), ("r1", "b"), ("b", "r1")], both)
    reasons = {p.chunk.id: (p.link.source, p.direction) for p in found if p.link}
    assert reasons == {"a": ("a", BACKWARD), "b": ("r1", FORWARD)}
    assert ids(follow([("a", "r1")]))[12] == "r13", "backward was not asked for"
