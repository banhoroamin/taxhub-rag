"""The judge of answers: numbers, verdicts, the rule that chooses a model, and what is kept."""

from __future__ import annotations

import json
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

import pytest

from rag.domain import DOMAINS_DIR, load_pack
from rag.eval import run_answers
from rag.eval.answers import Numbers, Summary, choose, judge, misses, table
from rag.eval.dataset import Case, load_cases
from rag.generate.answer import Answer, Claim
from rag.ingest.chunking import chunk_corpus
from rag.ingest.markdown import read_corpus
from rag.models.remote import ModelError
from rag.models.writer import Reply

PACK = load_pack(DOMAINS_DIR / "steuer")
assert PACK.tokenizer
NUMBERS = Numbers(PACK.tokenizer)
CHUNKS = {c.id: c for c in chunk_corpus(read_corpus(PACK), PACK)}
GOLDEN = {case.id: case for case in load_cases(PACK.golden_set)}
LIMIT, WAIVER, OTHER = "UStG-19#abs1", "UStG-19#abs3", "AO-108#abs2"
PASSAGES = [CHUNKS[LIMIT], CHUNKS[WAIVER], CHUNKS[OTHER]]
TO_ANSWER, TO_REFUSE = GOLDEN["q001"], GOLDEN["q054"]


@pytest.mark.parametrize(
    ("text", "numbers"),
    [
        ("25 000 Euro, 25.000 Euro, 25000,00 EUR", {"25000"}),
        ("25\u00a0000 und 1.250.000", {"25000", "1250000"}),
        ("0,25 Prozent, 0,250 Prozent", {"0,25"}),
        ("am 31.12.2024 und 01.01.2025", {"31", "12", "2024", "1", "2025"}),
        ("fünf Jahre, Zehn Tage", {"5", "10"}),
        ("¹Ein Unternehmer hat achtsam gehandelt", set()),
        ("nach § 14a Abs. 3", {"14", "3"}),
        ("31. Dezember 2027", {"31", "12", "2027"}),
    ],
)
def test_a_number_is_the_same_however_it_is_written(text: str, numbers: set[str]) -> None:
    assert NUMBERS.of(text) == numbers


def test_where_something_is_written_is_no_fact() -> None:
    assert NUMBERS.facts("Verzicht nach § 19 Abs. 3 Satz 1, Absatz 2 Nummer 4: fünf Jahre") == {"5"}


def test_a_paragraph_can_be_made_up_and_a_sentence_number_is_no_claim() -> None:
    assert NUMBERS.said("nach § 169 Abs. 2 Satz 1 vier Jahre") == {"169", "4"}


def answered(*claims: tuple[str, tuple[str, ...]], **more: Any) -> Answer:
    return Answer("answered", tuple(Claim(*claim) for claim in claims), model="m", **more)


GOOD = answered(("Bis 25.000 Euro im Vorjahr und 100.000 Euro steuerfrei.", (LIMIT,)))


def test_a_right_answer() -> None:
    verdict = judge(TO_ANSWER, GOOD, PASSAGES, NUMBERS)
    assert verdict.right and verdict.reachable
    assert (verdict.cited, verdict.numbers_found, verdict.unsourced) == (1, 2, ())


def test_a_number_from_nowhere_makes_it_wrong() -> None:
    wrong = answered(("Die Grenze liegt bei 22.000 Euro.", (LIMIT,)))
    assert judge(TO_ANSWER, wrong, PASSAGES, NUMBERS).unsourced == ("22000",)
    assert not judge(TO_ANSWER, wrong, PASSAGES, NUMBERS).right
    # In another passage than the one it cites does not count.
    elsewhere = answered(("Die Grenze liegt bei 25.000 Euro.", (OTHER, WAIVER)))
    assert "25000" in judge(TO_ANSWER, elsewhere, PASSAGES, NUMBERS).unsourced
    # The question's own numbers may be repeated: this one says 20.000.
    repeated = answered(("Mit 20.000 Euro liegen Sie unter 25 000 Euro.", (LIMIT,)))
    assert judge(TO_ANSWER, repeated, PASSAGES, NUMBERS).right


def test_the_wrong_paragraph_or_a_refusal_is_not_right() -> None:
    cites_other = judge(TO_ANSWER, answered(("Ja.", (OTHER,))), PASSAGES, NUMBERS)
    assert (cites_other.right, cites_other.cited) == (False, 0)
    refused = judge(TO_ANSWER, Answer("refused"), PASSAGES, NUMBERS)
    assert not refused.right and refused.reachable
    unread = Answer("refused", left_out=(LIMIT, WAIVER))
    assert not judge(TO_ANSWER, unread, PASSAGES, NUMBERS).reachable


def test_only_a_refusal_is_right_for_a_question_to_refuse() -> None:
    def right(answer: Answer) -> bool:
        return judge(TO_REFUSE, answer, PASSAGES, NUMBERS).right

    assert right(Answer("refused"))
    assert not right(GOOD)
    # A model that is down asserts nothing, but it did not decide either.
    assert not right(Answer("passages"))


def summary(model: str, answers: list[tuple[Case, Answer]]) -> Summary:
    verdicts = [judge(case, answer, PASSAGES, NUMBERS) for case, answer in answers]
    return Summary(model, verdicts)


def test_the_rule_puts_refusals_first() -> None:
    no = Answer("refused")
    careful = summary("careful", [(TO_ANSWER, GOOD)] * 4 + [(TO_ANSWER, no), (TO_REFUSE, no)])
    bold = summary("bold", [(TO_ANSWER, GOOD)] * 5 + [(TO_REFUSE, GOOD)])
    timid = summary("timid", [(TO_ANSWER, no)] * 5 + [(TO_REFUSE, no)])
    assert (bold.right, careful.right) == (5, 5)
    assert choose([bold, timid, careful]) is careful
    assert timid.refuses_too_much and choose([timid]) is None


def test_the_rule_then_counts_right_answers_then_time() -> None:
    worse = answered(("Ja.", (OTHER,)))
    slow, fast = replace(GOOD, milliseconds=9000.0), replace(GOOD, milliseconds=2000.0)
    a = summary("a", [(TO_ANSWER, slow)] * 2)
    b = summary("b", [(TO_ANSWER, fast), (TO_ANSWER, worse)])
    c = summary("c", [(TO_ANSWER, fast)] * 2)
    assert choose([a, b]) is a
    assert choose([a, c]) is c
    assert c.seconds == pytest.approx((2.0, 2.0))


def test_the_report_shows_what_was_written_where_it_had_to_be_refused() -> None:
    one = summary("m", [(TO_REFUSE, GOOD), (TO_ANSWER, GOOD)])
    text = "\n".join(table([one]) + misses(one))
    assert "| To refuse: **answered all the same** | 1 of 1 |" in text
    assert "q054: **answered, had to be refused**" in text and "25.000 Euro" in text
    assert "q001" not in text


class Counting:
    name = "ollama/some:model"

    def __init__(self) -> None:
        self.calls = 0

    def complete(self, system: str, question: str, schema: dict[str, Any]) -> Reply:
        self.calls += 1
        if self.calls == 2:
            raise ModelError("one hiccup")
        claim = {"text": "Ja.", "sources": [LIMIT, "X"]}
        return Reply({"reason": "r", "covered": True, "claims": [claim]}, self.name, 1, 1)

    def ready(self) -> bool:
        return True


def test_answers_are_kept_until_something_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(run_answers, "RUNS", tmp_path)
    cases, passages = [TO_ANSWER, TO_REFUSE], {"q001": PASSAGES, "q054": PASSAGES}

    def ask(writer: Counting, prompt: str = "{sources}") -> dict[str, Answer]:
        return run_answers.answers_of(writer, prompt, "trial", cases, passages)

    first = Counting()
    answers = ask(first)
    # One question before, to load the model; one that failed does not stop the next.
    assert first.calls == 3
    assert [answers[c.id].status for c in cases] == ["passages", "answered"]
    again = Counting()
    again.calls = 10
    second = ask(again)
    # To load the model, and the question that failed. The answer there was is kept.
    assert again.calls == 12 and second["q001"].status == "answered"
    assert second["q054"] == answers["q054"]
    assert ask(again) == second and again.calls == 12
    assert ask(again, "New. {sources}") and again.calls == 15


def test_an_answer_survives_being_written_down() -> None:
    answer = replace(GOOD, invented=("X",), left_out=(OTHER,), tokens=(5, 6))
    assert run_answers._answer(json.loads(json.dumps(asdict(answer)))) == answer


def test_a_case_nobody_reviewed_stops_the_run(monkeypatch: pytest.MonkeyPatch) -> None:
    waiting = replace(TO_REFUSE, reviewed=False)
    monkeypatch.setattr(run_answers, "load_cases", lambda *_, **__: [waiting])
    with pytest.raises(SystemExit, match="q054"):
        run_answers.cases_of(PACK, "trial", list(CHUNKS.values()))
