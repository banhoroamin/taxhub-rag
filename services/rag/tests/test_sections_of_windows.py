"""From ranked windows back to sections, on lists small enough to work out by hand.

"A#2" is the second section of document A, "A#w1" its first window.
"""

from __future__ import annotations

import pytest

from rag.domain import PUBLIC
from rag.ingest.chunking import Chunk
from rag.retrieval.hybrid import HybridHit
from rag.retrieval.rerank import RerankedHit
from rag.retrieval.windows import WAYS, Way, averaged, documents, final_scores, replace_windows

EVERY_WAY = pytest.mark.parametrize("way", WAYS.values(), ids=list(WAYS))


def chunk(id: str) -> Chunk:
    return Chunk(
        id=id,
        document_id=id.split("#")[0],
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


def ranked(
    id: str, fused: float = 1.0, read: float | None = 1.0, cited: bool = False
) -> RerankedHit:
    hybrid = HybridHit(chunk(id), fused, None, None, cited)
    return RerankedHit(hybrid.chunk, read, 1, hybrid, cited)


def standing(**windows: str) -> dict[str, list[Chunk]]:
    """``A1="A#1 A#2"``: the window A#w1 stands for these two sections."""
    return {
        f"{name[0]}#w{name[1:]}": [chunk(id) for id in sections.split()]
        for name, sections in windows.items()
    }


def ids(way: Way, today: list[RerankedHit], windows: list[RerankedHit], **of: str) -> list[str]:
    return [hit.chunk.id for hit in way(today, windows, standing(**of))]


def test_the_ways_are_named_from_the_simplest() -> None:
    assert list(WAYS.items()) == [
        ("replace", replace_windows),
        ("documents", documents),
        ("averaged", averaged),
    ]


def test_final_scores_are_what_ordered_the_hits() -> None:
    # Fused, stretched: 0.5, 0.25, 0. Reranker, stretched: 0.5, 0, 0.25.
    hits = [ranked("A#1", 1.0, 3.0), ranked("A#2", 0.5, 1.0), ranked("A#3", 0.0, 2.0)]
    assert final_scores(hits) == [1.0, 0.25, 0.25]


def test_final_scores_without_a_reranker_are_the_hybrids_alone() -> None:
    hits = [ranked("A#1", 1.0, None), ranked("A#2", 0.5, None), ranked("A#3", 0.0, None)]
    assert final_scores(hits) == [0.5, 0.25, 0.0]


def test_replace_gives_the_sections_of_each_window_in_todays_order() -> None:
    today = [ranked("A#2"), ranked("B#1"), ranked("A#1"), ranked("C#1")]
    windows = [ranked("A#w1"), ranked("C#w1")]
    # The first window: what today has, in its order, then A#3 and A#4 in the order of the text.
    # Then the second window's. B#1 no window found: it fills up at the end.
    new = ids(replace_windows, today, windows, A1="A#1 A#2 A#3 A#4", C1="C#1")
    assert new == ["A#2", "A#1", "A#3", "A#4", "C#1", "B#1"]


def test_documents_takes_the_order_of_the_windows_and_three_sections_each_first() -> None:
    order = ["A#1", "A#2", "B#1", "A#3", "C#1", "A#4", "B#2", "D#1", "B#3", "B#4"]
    today = [ranked(id) for id in order]
    windows = [ranked("B#w1"), ranked("Z#w1"), ranked("A#w1")]
    # B and A as the windows have them, C and D as today has them. A#9 and Z#1 are not added.
    new = ids(documents, today, windows, B1="B#2", Z1="Z#1", A1="A#4 A#9")
    assert new == ["B#1", "B#2", "B#3", "A#1", "A#2", "A#3", "C#1", "D#1", "B#4", "A#4"]


def test_averaged_adds_both_scores_on_one_scale() -> None:
    today = [ranked("A#1", 1.0, 10.0), ranked("B#1", 0.5, 5.0), ranked("C#1", 0.0, 0.0)]
    windows = [ranked("C#w1", 1.0, 8.0), ranked("D#w1", 0.5, 4.0), ranked("B#w1", 0.0, 0.0)]
    # Today:   A 0.5,  B 0.25, C 0.  Windows: C 0.5, D 0.25, B 0.
    # Added:   A 0.5,  B 0.25, C 0.5, D 0.25: what only one side found gets nothing from the other.
    # Equals keep today's order, and today's come before the windows'.
    new = ids(averaged, today, windows, C1="C#1", D1="D#1", B1="B#1")
    assert new == ["A#1", "C#1", "B#1", "D#1"]


def test_averaged_takes_the_highest_window_of_a_section() -> None:
    """The reference rule can put a window first that scores lowest."""
    today = [ranked("A#1", 1.0, 1.0), ranked("B#1", 0.0, 0.0)]
    windows = [ranked("B#w1", 0.0, 0.0), ranked("B#w2", 1.0, 10.0), ranked("C#w1", 0.5, 5.0)]
    # Today: A 0.5, B 0. Windows: B 0.5 (its second, not its first), C 0.25.
    new = ids(averaged, today, windows, B1="B#1", B2="B#1", C1="C#1")
    assert new == ["A#1", "B#1", "C#1"]


@EVERY_WAY
def test_a_cited_section_stays_first(way: Way) -> None:
    today = [ranked("A#1", 0.0, 0.0, cited=True), ranked("B#1", 1.0, 10.0), ranked("B#2", 0.5, 5.0)]
    new = ids(way, today, [ranked("B#w1")], B1="B#1 B#2")
    assert new == ["A#1", "B#1", "B#2"]


@EVERY_WAY
def test_without_windows_todays_order_stays(way: Way) -> None:
    """Neither grouped by document nor sorted by score again."""
    today = [ranked("A#1", 0.0, 0.0), ranked("B#1", 1.0, 9.0), ranked("A#2", 0.5, 2.0)]
    assert ids(way, today, []) == ["A#1", "B#1", "A#2"]


@EVERY_WAY
def test_no_section_twice_and_at_most_thirty(way: Way) -> None:
    today = [ranked(f"A#{n}") for n in range(1, 41)]
    first = " ".join(f"A#{n}" for n in range(1, 26))
    second = " ".join(f"A#{n}" for n in range(20, 46))
    new = ids(way, today, [ranked("A#w1"), ranked("A#w2")], A1=first, A2=second)
    assert new == [f"A#{n}" for n in range(1, 31)]


@EVERY_WAY
def test_empty_rankings(way: Way) -> None:
    assert ids(way, [], []) == []
    assert ids(way, [], [ranked("A#w1")], A1="") == []


@EVERY_WAY
def test_each_hit_names_its_window(way: Way) -> None:
    """The first of the windows' ranking that stands for it."""
    today = [ranked("A#1"), ranked("B#1")]
    windows = [ranked("A#w2"), ranked("A#w1")]
    new = way(today, windows, standing(A1="A#1", A2="A#1"))
    assert [(hit.chunk.id, hit.window and hit.window.id) for hit in new] == [
        ("A#1", "A#w2"),
        ("B#1", None),
    ]
