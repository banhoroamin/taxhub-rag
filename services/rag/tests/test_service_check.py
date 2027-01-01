"""What counts as the same ranking, and what the report says."""

from __future__ import annotations

from rag.eval.service_check import Difference, Measured, differences, report


def test_the_first_six_must_be_the_same_in_the_same_order() -> None:
    expected = {"q1": list("abcdefg"), "q2": list("abcdefg"), "q3": list("abcdefg")}
    got = {"q1": list("abcdefX"), "q2": list("bacdefg"), "q3": list("abcdeg")}
    assert differences(expected, got) == [
        Difference("q2", list("abcdef"), list("bacdef")),
        Difference("q3", list("abcdef"), list("abcdeg")),
    ]


def test_a_question_without_an_answer_is_a_difference() -> None:
    assert [d.case for d in differences({"q1": ["a"]}, {})] == ["q1"]


def measured(**changes: object) -> Measured:
    values: dict[str, object] = {
        "questions": 2,
        "differences": [],
        "seconds": [0.1, 0.3],
        "parts": {"embed": [30.0, 40.0]},
        "internal": {"full": 0, "bm25": 0},
        "wrong_mode": {"full": [], "bm25": []},
        "seconds_down": [0.01, 0.02],
        "seconds_to_return": 21.0,
        "device": "a card",
        "most_memory_mib": 2866,
    }
    return Measured(**(values | changes))  # type: ignore[arg-type]


def test_the_report_says_passed_only_if_everything_is() -> None:
    assert measured().passed and "**Passed**" in report(measured())
    for changes in (
        {"differences": [Difference("q9", ["a"], ["b"])]},
        {"internal": {"full": 0, "bm25": 1}},
        {"wrong_mode": {"full": ["q7"], "bm25": []}},
        {"seconds_to_return": None},
    ):
        failed = measured(**changes)
        assert not failed.passed and "**Failed**" in report(failed)
    assert "q9" in report(measured(differences=[Difference("q9", ["a"], ["b"])]))
