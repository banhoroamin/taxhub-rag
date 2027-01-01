"""Adding up the time of each step per question, on invented times."""

from __future__ import annotations

import pytest

from rag.eval import latency
from rag.eval.latency import Step, per_question, percentiles, report, timed_here, total


def test_the_time_of_a_question_is_the_median_of_its_rounds() -> None:
    first, second, third = [1.0, 5.0], [9.0, 6.0], [2.0, 7.0]
    assert per_question([*first, *second, *third], questions=2) == [2.0, 6.0]


def test_an_answer_with_times_missing_is_an_error() -> None:
    with pytest.raises(ValueError, match="5 times"):
        per_question([1.0] * 5, questions=2)


def test_steps_are_added_per_question_before_the_percentiles() -> None:
    """Each step is slow on another question, so no question is slow twice."""
    a, b = [0.1, 0.1, 0.9], [0.9, 0.1, 0.1]
    assert total([a, b]) == pytest.approx([1.0, 0.2, 1.0])
    assert percentiles(total([a, b]))[0] == pytest.approx(1000)
    assert percentiles(a)[0] + percentiles(b)[0] == pytest.approx(200)


def test_steps_of_different_questions_are_never_added() -> None:
    with pytest.raises(ValueError):
        total([[1.0, 2.0], [1.0]])


def test_every_question_is_searched_once_per_round_after_a_warm_up() -> None:
    asked: list[tuple[str, str]] = []
    questions = [("a", "client"), ("b", "staff")]
    seconds = timed_here(lambda *question: asked.append(question), questions, rounds=3)
    assert asked == [questions[0], *questions * 3]
    assert len(seconds) == 2 and min(seconds) >= 0


def test_the_report_shows_each_way_and_each_step() -> None:
    steps = {
        "here": Step("searching", "the laptop", [0.001, 0.003]),
        "there": Step("reading", "a card", [0.3, 0.5]),
    }
    text = report({"BM25": ["here"], "reranked": ["here", "there"]}, steps, questions=2)
    assert "| BM25 | 2.0 ms | 2.9 ms |" in text
    assert "| reranked | 402 ms | 493 ms |" in text
    assert "| reading | a card | 400 ms | 490 ms |" in text


def test_without_the_dropped_methods_switched_on_there_is_nothing_to_time(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TAXHUB_COMPUTE_HOST", "local")
    with pytest.raises(SystemExit, match="MEASURED"):
        latency.main()


def test_without_a_compute_machine_it_says_what_to_set(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TAXHUB_COMPUTE_HOST", raising=False)
    with pytest.raises(SystemExit, match="TAXHUB_COMPUTE_HOST"):
        latency.main()
