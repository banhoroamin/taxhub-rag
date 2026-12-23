"""The questions the rewriting model is chosen on, apart from the golden set."""

from __future__ import annotations

from rag.domain import DOMAINS_DIR, load_pack
from rag.eval.dataset import load_cases
from rag.eval.rewrite_trial import TRIAL_SET, load_trial, shares_wording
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
