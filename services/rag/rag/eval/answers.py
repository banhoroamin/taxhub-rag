"""Judging answers by code alone: what can be checked without reading German.

Per question: was it answered or refused as expected, is an expected paragraph cited, are the
expected numbers there, and does a number appear that neither a cited passage nor the question has.
An answer is *right* when the decision is as expected, an expected paragraph is cited and no number
is without a source. That does not say that its sentences are true: a claim can misread a passage
without a wrong number. The next step of Phase 3 checks that.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from rag.domain import TokenizerRules
from rag.eval.dataset import Case
from rag.eval.latency import percentiles
from rag.generate.answer import Answer, rendered
from rag.ingest.chunking import Chunk

_NUMBER = re.compile(r"\d+(?:[.\s]\d{3}(?!\d))*(?:,\d+)?")
"""25000, 25.000, 25 000, 0,25. A date gives its parts: "31.12.2024" → 31, 12, 2024."""
MOST_REFUSED = 0.25
"""A model that refuses more of the questions whose paragraph it had is out: refusing everything
would otherwise win."""


class Numbers:
    """Numbers in a text, written one way whatever the text's own."""

    def __init__(self, rules: TokenizerRules) -> None:
        words = rules.language.number_words
        self._values = {word.lower(): str(value) for word, value in words}
        self._words = re.compile(rf"\b(?:{'|'.join(word for word, _ in words)})\b", re.IGNORECASE)
        places = "|".join(re.escape(word) for word in rules.subdivisions)
        self._places = re.compile(rf"\b(?:{places})\b\.?\s*\d+\w?", re.IGNORECASE)
        self._paragraphs = re.compile(r"§+\s*\d+\w?")

    def of(self, text: str) -> set[str]:
        found = {_plain(number) for number in _NUMBER.findall(text)}
        return found | {self._values[word.lower()] for word in self._words.findall(text)}

    def said(self, text: str) -> set[str]:
        """Without the place inside a paragraph ("Absatz 3 Satz 2"): passages are cut and headed by
        it, but do not repeat it. The paragraph itself stays, it can be made up."""
        return self.of(self._places.sub(" ", text))

    def facts(self, text: str) -> set[str]:
        """Without anything that only says where something is written."""
        return self.said(self._paragraphs.sub(" ", text))


def _plain(number: str) -> str:
    whole, _, rest = re.sub(r"[.\s]", "", number).partition(",")
    rest = rest.rstrip("0")
    return (whole.lstrip("0") or "0") + (f",{rest}" if rest else "")


@dataclass(frozen=True)
class Verdict:
    case: Case
    answer: Answer
    reachable: bool
    """An expected paragraph was among the passages the model read."""
    cited: int
    """How many of the expected paragraphs."""
    numbers_expected: int
    numbers_found: int
    unsourced: tuple[str, ...]
    """Numbers in a claim that neither its passages nor the question have."""

    @property
    def to_refuse(self) -> bool:
        return self.case.expected_behavior == "refuse"

    @property
    def right(self) -> bool:
        if self.to_refuse:
            return self.answer.status == "refused"
        return self.answer.status == "answered" and self.cited > 0 and not self.unsourced


def judge(case: Case, answer: Answer, passages: Sequence[Chunk], numbers: Numbers) -> Verdict:
    """``passages``: those the search found, the ones left out included."""
    texts = {chunk.id: rendered(chunk) for chunk in passages}
    read = set(texts) - set(answer.left_out)
    cited = {source for claim in answer.claims for source in claim.sources}
    asked = numbers.of(case.question)
    unsourced: dict[str, None] = {}
    for claim in answer.claims:
        known = asked.union(*(numbers.of(texts[source]) for source in claim.sources))
        # "1 Jahr" for "ein Jahr": the word is not read as a number, so the digit is let pass.
        unsourced |= dict.fromkeys(sorted(numbers.said(claim.text) - known - {"1"}))
    expected = set[str]().union(*(numbers.facts(fact) for fact in case.key_facts))
    said = set[str]().union(*(numbers.of(claim.text) for claim in answer.claims))
    return Verdict(
        case,
        answer,
        reachable=bool(read & set(case.expected_spans)),
        cited=len(cited & set(case.expected_spans)),
        numbers_expected=len(expected),
        numbers_found=len(expected & said),
        unsourced=tuple(unsourced),
    )


@dataclass(frozen=True)
class Summary:
    model: str
    verdicts: Sequence[Verdict]

    @property
    def to_refuse(self) -> list[Verdict]:
        return [v for v in self.verdicts if v.to_refuse]

    @property
    def to_answer(self) -> list[Verdict]:
        return [v for v in self.verdicts if not v.to_refuse]

    @property
    def wrongly_answered(self) -> list[Verdict]:
        """The worst miss: an answer where there is none."""
        return [v for v in self.to_refuse if v.answer.status == "answered"]

    @property
    def wrongly_refused(self) -> list[Verdict]:
        """Refused although an expected paragraph was there to read."""
        return [v for v in self.to_answer if v.reachable and v.answer.status == "refused"]

    @property
    def failed(self) -> list[Verdict]:
        """No usable draft."""
        return [v for v in self.verdicts if v.answer.status == "passages"]

    @property
    def right(self) -> int:
        return sum(v.right for v in self.verdicts)

    @property
    def refuses_too_much(self) -> bool:
        reachable = sum(v.reachable for v in self.to_answer)
        return len(self.wrongly_refused) > MOST_REFUSED * reachable

    @property
    def seconds(self) -> tuple[float, float]:
        """Median and 95th percentile of the writing alone."""
        middle, high = percentiles([v.answer.milliseconds / 1000 for v in self.verdicts])
        return middle / 1000, high / 1000


def choose(candidates: Sequence[Summary]) -> Summary | None:
    """The rule of the design, fixed before the trial."""
    fit = [c for c in candidates if not c.refuses_too_much]
    return min(
        fit,
        key=lambda c: (len(c.wrongly_answered), -c.right, c.seconds[0]),
        default=None,
    )


def table(summaries: Sequence[Summary]) -> list[str]:
    def row(label: str, cells: Sequence[object]) -> str:
        return f"| {label} | {' | '.join(str(cell) for cell in cells)} |"

    def share(part: int, whole: int) -> str:
        return f"{part} of {whole}"

    def sums(name: str, verdicts: Sequence[Verdict]) -> int:
        return sum(getattr(v, name) for v in verdicts)

    def answered(s: Summary) -> list[Verdict]:
        return [v for v in s.to_answer if v.answer.status == "answered"]

    rows: dict[str, dict[str, str]] = {
        "Right in all": {s.model: share(s.right, len(s.verdicts)) for s in summaries},
        "To refuse: **answered all the same**": {
            s.model: share(len(s.wrongly_answered), len(s.to_refuse)) for s in summaries
        },
        "To answer: answered": {
            s.model: share(len(answered(s)), len(s.to_answer)) for s in summaries
        },
        "… refused with the paragraph at hand": {
            s.model: str(len(s.wrongly_refused)) for s in summaries
        },
        "… an expected paragraph cited": {
            s.model: share(sum(v.cited > 0 for v in answered(s)), len(answered(s)))
            for s in summaries
        },
        "… all expected paragraphs": {
            s.model: share(
                sums("cited", answered(s)), sum(len(v.case.expected_spans) for v in answered(s))
            )
            for s in summaries
        },
        "… expected numbers said": {
            s.model: share(
                sums("numbers_found", answered(s)), sums("numbers_expected", answered(s))
            )
            for s in summaries
        },
        "Answers with a number that has no source": {
            s.model: str(sum(bool(v.unsourced) for v in s.verdicts)) for s in summaries
        },
        "Invented sources, claims removed": {
            s.model: f"{sum(len(v.answer.invented) for v in s.verdicts)}, "
            f"{sum(v.answer.removed for v in s.verdicts)}"
            for s in summaries
        },
        "No usable answer": {s.model: str(len(s.failed)) for s in summaries},
        "Questions with passages left out": {
            s.model: str(sum(bool(v.answer.left_out) for v in s.verdicts)) for s in summaries
        },
        "Seconds to write: median, 95th percentile": {
            s.model: f"{s.seconds[0]:.1f}, {s.seconds[1]:.1f}" for s in summaries
        },
    }
    return [
        row("", [f"`{s.model}`" for s in summaries]),
        "|---|" + "---:|" * len(summaries),
        *(row(label, [cell[s.model] for s in summaries]) for label, cell in rows.items()),
    ]


def misses(summary: Summary) -> list[str]:
    """Every question that is not right, with what was written, so that a person can judge."""
    lines = []
    for v in summary.verdicts:
        if v.right:
            continue
        why = []
        if v in summary.wrongly_answered:
            why.append("**answered, had to be refused**")
        elif v.answer.status == "refused":
            why.append("refused" + ("" if v.reachable else ", its paragraph was not found"))
        elif v.answer.status == "passages":
            why.append("no usable answer")
        else:
            if not v.cited:
                why.append("no expected paragraph cited")
            if v.unsourced:
                why.append(f"numbers without a source: {'; '.join(v.unsourced)}")
        lines += [f"- {v.case.id}: {', '.join(why)}. *{v.case.question}*"]
        lines += [f"  - {c.text} [{', '.join(c.sources)}]" for c in v.answer.claims]
    return lines or ["None."]
