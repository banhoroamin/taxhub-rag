"""An answer, as a list of claims that each name the passages they rest on.

The model proposes, this module decides (docs/superpowers/specs/2027-01-01-answers-design.md):

- a source the model was not given is removed and reported: it is invented;
- a claim left without a source is removed;
- no claim left means no answer: the question is refused and goes to a person;
- no usable draft from the model means its passages are shown and nothing is asserted.

That a source exists does not say that it supports the claim. Checking that is the next step of
Phase 3.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from rag.domain import SOURCES
from rag.ingest.chunking import Chunk
from rag.models.pause import Paused
from rag.models.remote import InputRefused, ModelError
from rag.models.writer import Writer

type Status = Literal["answered", "refused", "passages"]


class _Form(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class ClaimDraft(_Form):
    text: str
    sources: list[str]
    """Free text on purpose. Limited to the ids it was given, a model that invents would have to
    name a real one instead, and nobody would notice."""


class Draft(_Form):
    """What the model fills in, in this order: it says why before it decides."""

    reason: str
    covered: bool
    claims: list[ClaimDraft]


SCHEMA: dict[str, Any] = Draft.model_json_schema()


@dataclass(frozen=True)
class Claim:
    text: str
    sources: tuple[str, ...]
    """Ids of passages the model was given, at least one."""


@dataclass(frozen=True)
class Answer:
    status: Status
    claims: tuple[Claim, ...] = ()
    invented: tuple[str, ...] = ()
    """Sources the model named and was not given."""
    removed: int = 0
    """Claims left out: no valid source, or the model said itself that the passages do not
    answer."""
    left_out: tuple[str, ...] = ()
    """Passages that did not fit into what the model can read."""
    model: str | None = None
    """Who wrote the draft; ``None`` if nobody did."""
    reason: str = ""
    """The model's own words, for the evaluation only. They rest on no source: never show them."""
    milliseconds: float = 0.0
    tokens: tuple[int, int] = (0, 0)
    """Read and written."""


class Answerer:
    def __init__(
        self, writer: Writer, prompt: str, clock: Callable[[], float] = time.monotonic
    ) -> None:
        """``prompt`` holds ``{sources}`` once, where the passages go."""
        self._writer, self._prompt = writer, prompt
        self._writing = Paused("writer", clock)

    def answer(self, question: str, passages: Sequence[Chunk]) -> Answer:
        """``passages``: only what the asker may see, best first. The model sees nothing else."""
        if not passages:
            return Answer("refused")
        start = time.perf_counter()
        written = self._writing.call(lambda: self._write(question, passages))
        taken = round((time.perf_counter() - start) * 1000, 1)
        if written is None:
            return Answer("passages", milliseconds=taken)
        draft, read, model, tokens = written
        claims, invented, removed = checked(draft, {chunk.id for chunk in read})
        return Answer(
            "answered" if claims else "refused",
            claims,
            invented,
            removed,
            tuple(chunk.id for chunk in passages[len(read) :]),
            model,
            draft.reason,
            taken,
            tokens,
        )

    def _write(
        self, question: str, passages: Sequence[Chunk]
    ) -> tuple[Draft, Sequence[Chunk], str, tuple[int, int]]:
        """The draft, and the passages it was written from: the last ones go if all do not fit."""
        read = passages
        while True:
            system = self._prompt.replace(SOURCES, "\n\n".join(map(rendered, read)))
            try:
                reply = self._writer.complete(system, question, SCHEMA)
                break
            except InputRefused:
                if len(read) == 1:
                    raise
                read = read[:-1]
        try:
            draft = Draft.model_validate(reply.data)
        except ValidationError:
            # Its message would repeat what the model wrote.
            raise ModelError("the answer does not have the form asked for") from None
        return draft, read, reply.model, (reply.tokens_read, reply.tokens_written)

    def ready(self) -> bool:
        return self._writer.ready()


def rendered(chunk: Chunk) -> str:
    about = [chunk.tier, chunk.citation, chunk.title, chunk.version]
    return f"--- ID: {chunk.id} | {' | '.join(part for part in about if part)}\n{chunk.text}"


def checked(draft: Draft, given: set[str]) -> tuple[tuple[Claim, ...], tuple[str, ...], int]:
    """The claims that stand, the sources that were invented, how many claims fell."""
    invented = dict.fromkeys(
        source for claim in draft.claims for source in claim.sources if source not in given
    )
    if not draft.covered:
        return (), tuple(invented), len(draft.claims)
    claims = [
        Claim(claim.text.strip(), tuple(dict.fromkeys(s for s in claim.sources if s in given)))
        for claim in draft.claims
    ]
    standing = tuple(claim for claim in claims if claim.text and claim.sources)
    return standing, tuple(invented), len(claims) - len(standing)
