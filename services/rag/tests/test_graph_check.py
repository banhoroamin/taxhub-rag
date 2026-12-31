"""The rule that decides whether references are followed, and the search it judges."""

from __future__ import annotations

from dataclasses import replace

import pytest

from rag.domain import INTERNAL
from rag.eval import graph_check
from rag.eval.dataset import accepted, load_cases
from rag.eval.graph_check import CANDIDATES, Found, choose, load_following
from rag.retrieval.graph import KEPT
from tests.test_graph import PACK

WIDER = Found("wider", golden=131, linked=15, chars=20_000.0)
FORWARD = replace(WIDER, name="forward", linked=18)
CASES = load_cases(PACK.golden_set)


def pick(*results: Found) -> str | None:
    choice, reasons = choose(results, WIDER)
    assert len(reasons) == len(results)
    return choice


def test_three_more_linked_paragraphs_are_enough() -> None:
    assert pick(FORWARD) == "forward"
    assert pick(replace(FORWARD, linked=17)) is None


def test_a_loss_on_ordinary_questions_is_not_paid_for() -> None:
    lost = replace(FORWARD, golden=130, linked=24)
    choice, reasons = choose([lost], WIDER)
    assert choice is None
    assert "helps linked questions and costs others" in reasons[0]
    assert "helps" not in choose([replace(lost, linked=17)], WIDER)[1][0]


def test_a_later_one_must_be_clearly_better() -> None:
    backward = replace(FORWARD, name="backward")
    assert pick(FORWARD, replace(backward, linked=20)) == "forward"
    assert pick(FORWARD, replace(backward, linked=21)) == "backward"
    assert pick(replace(FORWARD, golden=133), replace(backward, golden=132, linked=24)) == "forward"
    assert pick(replace(FORWARD, linked=15), backward) == "backward"


def test_unreviewed_questions_stop_the_measurement() -> None:
    case = replace(CASES[0], id="l07", reviewed=False)
    accepted([replace(case, reviewed=True)])
    with pytest.raises(SystemExit, match="l07"):
        accepted([replace(case, id="l01", reviewed=True), case])


def test_without_linked_questions_there_is_nothing_to_measure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(graph_check, "active_pack", lambda: replace(PACK, linked_set=None))
    with pytest.raises(SystemExit, match="linked_set"):
        graph_check.main()


@pytest.mark.parametrize("name", CANDIDATES)
def test_followed_references_leave_the_first_twelve_and_the_audience_alone(name: str) -> None:
    following = load_following(PACK)
    added = 0
    for case in CASES:
        ranking = following.ranking(case.question, case.audience)
        passages = following.passages(name, case.question, case.audience)
        ids = [passage.chunk.id for passage in passages]
        assert ids[:KEPT] == [chunk.id for chunk in ranking[:KEPT]]
        assert len(ids) == len(set(ids)) == 15
        if case.audience == "client":
            assert all(passage.chunk.visibility != INTERNAL for passage in passages), case.id
        added += sum(passage.link is not None for passage in passages)
    assert added > 50
