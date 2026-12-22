"""The rule that picks a fusion method, on made-up results."""

from __future__ import annotations

from dataclasses import replace

from rag.eval.fusion_check import choose
from rag.eval.measure import Result

BM25 = Result("bm25", exact_ref=4, probe_documents=162, probe_sections=160, paragraphs=34, mrr=0.5)
SIMPLE = Result("simple", 4, 162, 160, paragraphs=60, mrr=0.7)


def pick(*results: Result) -> str | None:
    choice, reasons = choose(results, BM25)
    for result in results:
        assert any(f"`{result.name}`" in reason for reason in reasons), result.name
    return choice


def test_a_lost_reference_puts_a_candidate_out() -> None:
    better = replace(SIMPLE, name="better", paragraphs=90, mrr=0.9)
    assert pick(SIMPLE, better) == "better"
    assert pick(SIMPLE, replace(better, exact_ref=3)) == "simple"
    assert pick(SIMPLE, replace(better, probe_documents=161)) == "simple"
    assert pick(SIMPLE, replace(better, probe_sections=159)) == "simple"


def test_three_more_paragraphs_replace_the_simpler_one_two_do_not() -> None:
    assert pick(SIMPLE, replace(SIMPLE, name="two", paragraphs=62)) == "simple"
    assert pick(SIMPLE, replace(SIMPLE, name="three", paragraphs=63)) == "three"
    assert pick(SIMPLE, replace(SIMPLE, name="lower", paragraphs=63, mrr=0.69)) == "simple"


def test_each_one_is_compared_with_the_current_choice() -> None:
    second = replace(SIMPLE, name="second", paragraphs=63)
    third = replace(SIMPLE, name="third", paragraphs=65)  # 5 above the first, 2 above the second
    assert pick(SIMPLE, second, third) == "second"


def test_nothing_is_chosen_when_all_lose_references() -> None:
    assert pick(replace(SIMPLE, exact_ref=2), replace(SIMPLE, name="b", probe_sections=0)) is None
