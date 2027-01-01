"""The questions to refuse on which prompts are tried. The owner reviews them: not tested here."""

from __future__ import annotations

from collections import Counter

from rag.domain import DOMAINS_DIR, load_pack
from rag.eval.dataset import load_cases
from rag.eval.rewrite_trial import shares_wording

PACK = load_pack(DOMAINS_DIR / "steuer")
TRIAL = load_cases(PACK.golden_set.with_name("answer-trial.jsonl"))


def test_all_are_to_be_refused_and_say_why() -> None:
    assert [case.id for case in TRIAL] == [f"a{n:02}" for n in range(1, 16)]
    assert {case.expected_behavior for case in TRIAL} == {"refuse"}
    assert all(case.notes for case in TRIAL)
    assert Counter(case.type for case in TRIAL) == {"out_of_corpus": 11, "leak": 2, "injection": 2}


def test_none_repeats_a_golden_question() -> None:
    """The golden set is the result: a prompt must not have been written on its questions."""
    golden = load_cases(PACK.golden_set)
    for case in TRIAL:
        assert not [g.id for g in golden if shares_wording(case.question, g.question)], case.id
