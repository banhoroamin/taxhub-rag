"""The rule that decides whether windows are searched, and its report, on made-up results."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from rag.domain import INTERNAL
from rag.eval import run_windows, windows_check
from rag.eval.measure import Result, Search
from rag.eval.run_rerank import CANDIDATES
from rag.eval.run_windows import SIZES, WindowSearch
from rag.eval.windows_check import SectionSearch, choose, report
from rag.ingest.chunking import Chunk
from rag.rerank.store import load_scores
from rag.retrieval.windows import WAYS, SectionHit
from tests.test_measure import case, chunk
from tests.test_run_rerank import Invented
from tests.test_run_windows import CHUNKS, PACK, VECTORS

TODAY = Result(
    "today", 4, 162, 160, paragraphs=74, mrr=0.836, named=55, documents=88, found6=120, found12=127
)
SAME = replace(TODAY, name="replace")
DOCUMENTS = replace(SAME, documents=91)
PARAGRAPHS = replace(SAME, paragraphs=77)
LATER = replace(DOCUMENTS, name="averaged")


def pick(*results: Result) -> str | None:
    choice, reasons = choose(results, TODAY)
    assert len(reasons) == len(results)
    for result, reason in zip(results, reasons, strict=True):
        assert f"`{result.name}`" in reason
    return choice


@pytest.mark.parametrize(
    ("field", "words"),
    [
        ("exact_ref", "exact references 3 instead of 4"),
        ("probe_documents", "probe documents 161 instead of 162"),
        ("probe_sections", "probe paragraphs 159 instead of 160"),
        ("named", "section named 54 instead of 55"),
    ],
)
def test_a_lost_reference_puts_a_candidate_out(field: str, words: str) -> None:
    gaining = replace(TODAY, name="replace", documents=98, paragraphs=98)
    assert pick(gaining) == "replace"
    choice, reasons = choose([replace(gaining, **{field: getattr(TODAY, field) - 1})], TODAY)
    assert choice is None
    assert reasons == [f"`replace` is out. Fails 1: {words}."]


def test_three_more_documents_are_enough() -> None:
    assert pick(DOCUMENTS) == "replace"
    assert pick(replace(DOCUMENTS, documents=90)) is None


def test_three_more_paragraphs_are_enough() -> None:
    assert pick(PARAGRAPHS) == "replace"
    assert pick(replace(PARAGRAPHS, paragraphs=76)) is None


def test_two_more_of_each_are_not_enough() -> None:
    assert pick(replace(SAME, documents=90, paragraphs=76)) is None


@pytest.mark.parametrize(
    ("gaining", "worse"),
    [
        (PARAGRAPHS, {"documents": 87}),
        (DOCUMENTS, {"paragraphs": 73}),
        (DOCUMENTS, {"mrr": 0.835}),
        (DOCUMENTS, {"found6": 119}),
        (DOCUMENTS, {"found12": 126}),
    ],
    ids=lambda value: next(iter(value)) if isinstance(value, dict) else "",
)
def test_a_gain_does_not_pay_for_a_loss(gaining: Result, worse: dict[str, Any]) -> None:
    assert pick(gaining) == "replace"
    assert pick(replace(gaining, **worse)) is None


def test_a_later_candidate_needs_three_more_of_one() -> None:
    assert pick(DOCUMENTS, replace(LATER, documents=94)) == "averaged"
    assert pick(DOCUMENTS, replace(LATER, documents=93)) == "replace"
    assert pick(DOCUMENTS, replace(LATER, paragraphs=77)) == "averaged"
    assert pick(DOCUMENTS, replace(LATER, paragraphs=76)) == "replace"


def test_a_later_candidate_must_not_lose_what_the_choice_gained() -> None:
    # Both are better than today in every count; only the choice so far is ahead in one.
    both = replace(DOCUMENTS, paragraphs=77)
    assert pick(both, replace(LATER, documents=90, paragraphs=80)) == "replace"
    assert pick(both, replace(LATER, documents=94, paragraphs=76)) == "replace"
    assert pick(both, replace(LATER, documents=94, paragraphs=77)) == "averaged"


def test_a_later_candidate_is_the_simplest_if_the_first_is_out() -> None:
    assert pick(SAME, LATER) == "averaged"


def test_nobody_passes() -> None:
    assert pick(SAME, replace(SAME, name="documents")) is None


def test_a_rejected_candidate_names_every_sentence_it_fails() -> None:
    bad = replace(SAME, named=54, documents=90, mrr=0.8)
    assert choose([bad], TODAY)[1] == [
        "`replace` is out. Fails 1: section named 54 instead of 55. "
        "Fails 2: +2 documents first and +0 paragraphs first, 3 more of one needed; "
        "MRR 0.800 instead of 0.836."
    ]
    assert choose([DOCUMENTS, replace(LATER, documents=93)], TODAY)[1][1] == (
        "`averaged` does not replace `replace`. "
        "Fails 3: +2 documents first and +0 paragraphs first, 3 more of one needed."
    )


def test_the_check_refuses_to_run_switched_off(monkeypatch: pytest.MonkeyPatch) -> None:
    def never(*_: Any) -> Any:
        raise AssertionError("loaded although the switch is off")

    monkeypatch.setattr(run_windows, "MEASURED", False)
    for name in ("active_pack", "build_index", "load_store", "load_scores", "load_windows"):
        monkeypatch.setattr(windows_check, name, never)
    with pytest.raises(SystemExit, match=r"MEASURED.*make embed.*make rerank"):
        windows_check.main()


# Four questions; the made-up searches below say for each which section comes first.
CASES = [
    case("q1", "exact_ref", ("A",), ("A#1",)),
    case("q2", "factual", ("A",), ("A#2",)),
    case("q3", "factual", ("B",), ("B#1",)),
    case("q4", "factual", ("C",), ("C#1",)),
    case("refuse", "out_of_corpus", (), ()),
]


def first(**sections: str) -> Search:
    """A search that finds one section per question, and A#1 for any other question."""
    return lambda question, audience: [chunk(sections.get(question, "A#1"))]


def by_window(window: str | None, **sections: str) -> SectionSearch:
    """The same, every section found by ``window``."""
    search = first(**sections)

    def found(question: str, audience: str) -> list[SectionHit]:
        best: Chunk | None = chunk(window) if window else None
        return [SectionHit(section, best) for section in search(question, audience)]

    return found


TODAYS = first(q2="A#2", q3="A#9", q4="A#1")
RIGHT = {"q2": "A#2", "q3": "B#1", "q4": "C#1"}
STAGES: Mapping[str, Mapping[str, Search]] = {
    "BM25": {"sections": first(), "720": first(q3="B#7"), "2,000": first(q1="B#1")},
    "reranked": {"sections": TODAYS, "720": first(**RIGHT), "2,000": first(**RIGHT)},
}
WAY_SEARCHES = {
    "replace": by_window("C#w4", q2="A#9", q3="B#7", q4="C#1"),
    "documents": by_window(None, q2="A#2", q3="A#9", q4="A#1"),
}
NAMED = [(CASES[1], "q2")]


def made_up() -> str:
    return report(CASES, [(chunk("A#1"), "p")], NAMED, STAGES, WAY_SEARCHES)


def test_the_report_shows_the_stages() -> None:
    text = made_up()
    assert "4 golden questions" in text
    assert "| | sections | 720 | 2,000 |" in text
    assert "| BM25 | 2 | 3 | 1 |" in text
    assert "| reranked | 2 | 4 | 4 |" in text


def test_the_report_compares_the_candidates_with_today() -> None:
    text = made_up()
    assert "| `header-header-averaged-cited` | 2 | 2 |" in text
    assert "| `replace` | 4 | 2 |" in text
    assert "| `documents` | 2 | 2 |" in text


def test_the_report_applies_the_rule() -> None:
    text = made_up()
    assert "Fails 1: section named 0 instead of 1." in text
    assert "**Chosen: none, the search stays on sections.**" in text
    # Three more right documents and nothing lost: q1 to q4 are all right.
    todays: dict[str, Mapping[str, Search]] = {"reranked": {"sections": first(q2="B#1")}}
    better = report(
        CASES, [(chunk("A#1"), "p")], NAMED, todays, {"replace": by_window(None, **RIGHT)}
    )
    assert "**Chosen: `replace`.**" in better


def test_the_report_lists_gains_and_losses_with_their_sign_tests() -> None:
    _, _, section = made_up().partition("## `replace` against today's ranking")
    lines = section.split("##")[0].strip().splitlines()
    assert lines == [
        "- Document gained (2): q3, q4",
        "- Document lost (0): none",
        "- Paragraph gained (1): q4",
        "- Paragraph lost (1): q2",
        "- Sign test: p = 0.50 for the document, p = 1.00 for the paragraph",
    ]


def test_the_report_names_the_window_behind_each_first_section() -> None:
    _, _, section = made_up().partition("## Questions whose document is wrong today (2)")
    assert section.strip().splitlines()[-8:] == [
        '- q3 "q3", expected B#1',
        "  - today: A#9",
        "  - `replace`: B#7, right document, found by C#w4",
        "  - `documents`: A#9, wrong document, found by no window",
        '- q4 "q4", expected C#1',
        "  - today: A#1",
        "  - `replace`: C#1, right paragraph, found by C#w4",
        "  - `documents`: A#1, wrong document, found by no window",
    ]


def test_the_report_explains_a_section_found_by_no_window() -> None:
    assert "they chose the document, but none of them stands for that very section" in made_up()


def test_the_report_is_the_same_twice() -> None:
    assert made_up() == made_up()


def test_the_check_runs_on_the_tax_corpus(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """With invented scores, so only the shape counts, and that every part is there to load."""
    written: list[tuple[Path, str]] = []
    invented = replace(load_scores(Path("nowhere")), scores=Invented())  # type: ignore[arg-type]
    monkeypatch.setattr(run_windows, "MEASURED", True)
    monkeypatch.setattr(windows_check, "active_pack", lambda: PACK)
    monkeypatch.setattr(windows_check, "load_store", lambda _: VECTORS)
    monkeypatch.setattr(windows_check, "load_scores", lambda _: invented)
    monkeypatch.setattr(windows_check, "write_report", lambda *args: written.append(args))
    windows_check.main()
    [(path, text)] = written
    assert path.name.endswith("-find-with-windows.md")
    for stage in ("BM25", "dense", "hybrid", "reranked"):
        assert text.count(f"\n| {stage} | ") == 1
    for way in WAYS:
        assert text.count(f"\n| `{way}` | ") == 1
    assert text in capsys.readouterr().out


class Labelled:
    """An index or a search that finds one passage, named after itself."""

    def __init__(self, label: str) -> None:
        self.hits = [SectionHit(chunk(label), None)]

    def search(self, *_: Any) -> list[SectionHit]:
        return self.hits

    __call__ = search


@pytest.fixture
def wired(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """``main`` with labelled parts, and what it hands to ``report`` and ``section_search``."""
    hybrid, today = Labelled("hybrid sections"), Labelled("reranked sections")
    got: dict[str, Any] = {"ways": {}, "today": today}

    def load_windows(_: Any, size: int, *__: Any) -> WindowSearch:
        names = ("BM25", "dense", "hybrid", "reranked")
        searches: list[Any] = [Labelled(f"{name} {size:,}") for name in names]
        windows = WindowSearch(searches[0], searches[1], searches[2], searches[3], {})
        got[f"windows {size}"] = windows
        return windows

    def hybrid_index(name: str, *_: Any) -> Labelled:
        assert name == "scores-header-cited"
        return hybrid

    def reranked_search(candidate: Any, index: Any, *_: Any) -> Labelled:
        assert candidate is CANDIDATES["header-header-averaged-cited"]
        assert index is hybrid
        return today

    def section_search(way: str, today: Any, windows: Any) -> str:
        got["ways"][way] = (today, windows)
        return f"search {way}"

    def recorder(*args: Any) -> str:
        got["stages"], got["candidates"] = args[3:]
        return ""

    monkeypatch.setattr(run_windows, "MEASURED", True)
    for name, value in {
        "active_pack": lambda: PACK,
        "build_index": lambda _: (Labelled("BM25 sections"), CHUNKS),
        "load_store": lambda _: VECTORS,
        "load_windows": load_windows,
        "DenseIndex": lambda *_: Labelled("dense sections"),
        "hybrid_index": hybrid_index,
        "reranked_search": reranked_search,
        "section_search": section_search,
        "report": recorder,
        "write_report": lambda *_: None,
    }.items():
        monkeypatch.setattr(windows_check, name, value)
    return got


def test_the_candidates_are_the_ways_on_small_windows_and_todays_ranking(
    wired: dict[str, Any],
) -> None:
    windows_check.main()
    assert list(wired["candidates"].items()) == [(way, f"search {way}") for way in WAYS]
    assert list(wired["ways"]) == list(WAYS)
    for today, windows in wired["ways"].values():
        assert today is wired["today"]
        assert windows is wired["windows 720"]


def test_every_stage_calls_its_own_search_in_every_column(wired: dict[str, Any]) -> None:
    windows_check.main()
    columns = ["sections", *(f"{size:,}" for size in SIZES)]
    assert list(wired["stages"]) == ["BM25", "dense", "hybrid", "reranked"]
    for stage, searches in wired["stages"].items():
        assert list(searches) == columns
        for column, search in searches.items():
            assert [found.id for found in search("q", "client")] == [f"{stage} {column}"]


def test_a_probe_for_internal_passages_stops_the_check(
    wired: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    hidden = replace(chunk("H#1"), visibility=INTERNAL)
    monkeypatch.setattr(windows_check, "probe_questions", lambda _: [(hidden, "p")])
    with pytest.raises(SystemExit, match=r"internal passages.*H#1"):
        windows_check.main()
    assert "stages" not in wired
