"""The rule that decides whether and how to rerank, on made-up results."""

from __future__ import annotations

from dataclasses import replace

import pytest

from rag.eval.measure import Result
from rag.eval.rerank_check import choose

HYBRID = Result("hybrid", 4, 162, 160, paragraphs=65, mrr=0.77, named=50, recall6=0.85)
SIMPLE = replace(HYBRID, name="simple", paragraphs=70, mrr=0.80)


def pick(*results: Result) -> str | None:
    choice, reasons = choose(results, HYBRID)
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
        ("named", "section named 49 instead of 50"),
    ],
)
def test_a_lost_reference_puts_a_candidate_out(field: str, words: str) -> None:
    lost = replace(SIMPLE, paragraphs=98, mrr=1.0, **{field: getattr(HYBRID, field) - 1})
    choice, reasons = choose([lost], HYBRID)
    assert choice is None
    assert words in reasons[0]


def test_a_second_model_must_be_worth_it() -> None:
    assert pick(replace(SIMPLE, paragraphs=67)) is None
    assert pick(replace(SIMPLE, paragraphs=68)) == "simple"
    assert pick(replace(SIMPLE, paragraphs=68, mrr=0.769)) is None
    assert pick(replace(SIMPLE, paragraphs=68, recall6=0.849)) is None
    assert pick(replace(SIMPLE, paragraphs=68, mrr=0.77, recall6=0.85)) == "simple"


def test_a_later_candidate_needs_three_more_than_the_current_choice() -> None:
    second = replace(SIMPLE, name="second", paragraphs=73)
    assert pick(SIMPLE, replace(second, paragraphs=72)) == "simple"
    assert pick(SIMPLE, second) == "second"
    assert pick(SIMPLE, replace(second, mrr=0.79)) == "simple"
    # 5 above the first, 2 above the second.
    assert pick(SIMPLE, second, replace(second, name="third", paragraphs=75)) == "second"


def test_a_candidate_that_is_out_is_not_compared_with() -> None:
    out = replace(SIMPLE, name="out", paragraphs=90, exact_ref=3)
    assert pick(out, SIMPLE) == "simple"
    assert pick(out, replace(out, name="also")) is None
