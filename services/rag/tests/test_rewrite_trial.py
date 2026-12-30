"""The questions the rewriting model is chosen on, apart from the golden set."""

from __future__ import annotations

from dataclasses import replace

from rag.domain import DOMAINS_DIR, load_pack
from rag.eval.dataset import load_cases
from rag.eval.rewrite_trial import TRIAL_SET, TrialResult, load_trial, pick, shares_wording
from rag.eval.run_bm25 import build_index
from rag.retrieval.tokenizer import REFERENCE, Tokenizer

PACK = load_pack(DOMAINS_DIR / "steuer")


def test_five_words_in_a_row_are_shared_wording() -> None:
    a = "Wie lange muss ich Belege aufbewahren?"
    assert shares_wording(a, "Sag mir: wie lange muss ich, Belege und so")
    assert not shares_wording(a, "Wie lange muss ich warten?")
    assert not shares_wording("Zu kurz", "Zu kurz")


def test_the_trial_is_twelve_answerable_questions_away_from_the_golden_set() -> None:
    trial = load_trial(TRIAL_SET)
    assert len({case.id for case in trial}) == len(trial) == 12
    public = {chunk.id for chunk in build_index(PACK)[1] if chunk.visibility == "public"}
    assert PACK.tokenizer is not None
    tokenizer = Tokenizer(PACK.tokenizer)
    golden = [case.question for case in load_cases(PACK.golden_set)]
    for case in trial:
        assert case.expected_spans and set(case.expected_spans) <= public, case.id
        assert not any(t.startswith(REFERENCE) for t in tokenizer.tokenize(case.question)), case.id
        assert not [q for q in golden if shares_wording(case.question, q)], case.id


def result(model: str, mrr: float, unusable: int = 0) -> TrialResult:
    return TrialResult(model, unusable, 0, {"legal": mrr - 0.1, "hyde": mrr, "multi": mrr + 0.1})


def test_the_preferred_model_wins_unless_the_other_is_clearly_better() -> None:
    preferred = result("preferred", 0.5)
    assert pick(preferred, result("other", 0.55))[0] == "preferred"
    assert pick(preferred, result("other", 0.56))[0] == "other"
    assert pick(preferred, result("other", 0.3))[0] == "preferred"


def test_a_model_that_does_not_do_as_told_is_out() -> None:
    preferred = result("preferred", 0.9, unusable=2)
    assert pick(preferred, result("other", 0.1, unusable=1))[0] == "other"
    assert pick(replace(preferred, unusable=1, not_german=1), result("other", 0.1))[0] == "other"
    assert pick(preferred, result("other", 0.9, unusable=2))[0] is None
    assert pick(result("preferred", 0.1), result("other", 0.9, unusable=2))[0] == "preferred"
