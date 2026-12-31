"""The rule that decides whether questions are rewritten, on made-up results."""

from __future__ import annotations

from dataclasses import replace

import pytest

from rag.eval.measure import Result
from rag.eval.rewrite_check import choose, lower, sign_test

TODAY = Result("today", 4, 162, 160, paragraphs=74, mrr=0.836, named=55, found6=120, found12=127)
LEGAL = replace(TODAY, name="legal", paragraphs=77)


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
    lost = replace(LEGAL, paragraphs=98, **{field: getattr(TODAY, field) - 1})
    choice, reasons = choose([lost], TODAY)
    assert choice is None
    assert words in reasons[0]


def test_three_more_first_are_enough() -> None:
    assert pick(LEGAL) == "legal"
    assert pick(replace(LEGAL, paragraphs=76, found12=131)) is None


def test_five_more_among_the_first_twelve_are_enough() -> None:
    assert pick(replace(TODAY, name="legal", found12=132)) == "legal"
    assert pick(replace(TODAY, name="legal", found12=131)) is None


@pytest.mark.parametrize(
    "worse", [{"mrr": 0.835}, {"found6": 119}, {"found12": 126}], ids=lambda w: next(iter(w))
)
def test_a_gain_does_not_pay_for_a_loss(worse: dict[str, float]) -> None:
    assert pick(replace(LEGAL, paragraphs=90, **worse)) is None  # type: ignore[arg-type]


def test_more_found_does_not_pay_for_fewer_first() -> None:
    assert pick(replace(TODAY, name="legal", paragraphs=73, found12=141)) is None


def test_a_later_candidate_needs_three_more_first() -> None:
    hyde = replace(LEGAL, name="hyde", paragraphs=80)
    assert pick(LEGAL, hyde) == "hyde"
    assert pick(LEGAL, replace(hyde, paragraphs=79, found12=141)) == "legal"
    assert pick(replace(LEGAL, mrr=0.9), hyde) == "legal"


def test_nobody_passes() -> None:
    assert pick(TODAY, replace(TODAY, name="hyde")) is None


def test_a_lower_number_never_looks_the_same() -> None:
    def shown(new: float, old: float) -> list[str]:
        return lower(replace(TODAY, mrr=new), replace(TODAY, mrr=old), mrr="MRR")

    assert shown(0.8361, 0.8364) == ["MRR 0.8361 instead of 0.8364"]
    assert shown(0.836111, 0.836114) == ["MRR 0.836111 instead of 0.836114"]
    assert shown(0.8354, 0.8364) == ["MRR 0.835 instead of 0.836"]
    assert shown(0.8364, 0.8364) == []


def test_the_sign_test() -> None:
    assert sign_test(13, 4) == pytest.approx(0.049, abs=0.0005)
    assert sign_test(4, 13) == sign_test(13, 4)
    assert sign_test(0, 0) == sign_test(5, 5) == 1
