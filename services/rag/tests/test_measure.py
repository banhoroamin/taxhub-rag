"""The numbers two retrievers are compared by, on a corpus of eight passages."""

from __future__ import annotations

import pytest

from rag.domain import PUBLIC
from rag.eval.dataset import Case
from rag.eval.measure import first_places, measure
from rag.ingest.chunking import Chunk


def chunk(id: str) -> Chunk:
    return Chunk(
        id=id,
        document_id=id.split("#")[0],
        section=None,
        tier="rule",
        work="",
        citation=id,
        title="",
        heading=None,
        source_url="",
        version=None,
        aliases=(),
        text="x" * 10,
        char_span=(0, 10),
        visibility=PUBLIC,
    )


def case(id: str, type: str, docs: tuple[str, ...], spans: tuple[str, ...]) -> Case:
    return Case(id, type, "", "client", id, "answer", docs, spans, (), False, "")


CHUNKS = {id: chunk(id) for id in ("A#1", "A#2", "A#3", "B#1", "B#2", "B#3", "B#4", "B#5")}
ORDER = list(CHUNKS)
CASES = [
    # Both paragraphs are among the first six, the first of them second: 1/2.
    case("two", "factual", ("A",), ("A#2", "A#3")),
    # Found only seventh; its document is fourth passage, second document.
    case("late", "exact_ref", ("B",), ("B#4",)),
    case("refuse", "out_of_corpus", (), ()),
]


def search(question: str, audience: str) -> list[Chunk]:
    order = ORDER[::-1] if question == "named" else ORDER
    return [CHUNKS[id] for id in order]


def test_the_numbers() -> None:
    probe = [(CHUNKS["A#1"], "p1"), (CHUNKS["A#2"], "p2"), (CHUNKS["B#1"], "p3")]
    named = [(case("n1", "factual", ("B",), ("B#5",)), "named"), (CASES[0], "other")]
    got = measure("m", search, CASES, probe, named)
    assert (got.exact_ref, got.documents, got.paragraphs) == (0, 1, 0)
    assert (got.probe_documents, got.probe_sections, got.named) == (2, 1, 1)
    assert got.mrr == pytest.approx((1 / 2 + 1 / 7) / 2)
    assert got.recall5 == pytest.approx(0.5)
    assert got.recall6 == pytest.approx(0.5)
    assert got.recall12 == pytest.approx(1.0)
    assert (got.found6, got.found12) == (2, 3)
    assert (got.chars6, got.chars12) == (60, 80)


def test_which_questions_have_the_right_one_first() -> None:
    assert first_places(search, CASES) == {"two": (True, False), "late": (False, False)}
