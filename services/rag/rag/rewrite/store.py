"""The rewrites: one generated file, committed so that nobody needs the model to measure.

It is meant to be read: question, technique and the model's answer as it came. What is wrong with an
answer is judged when it is used, so the judgement can change without asking again.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from pathlib import Path

from rag.embed.store import StoreError, replace_file
from rag.rewrite.inputs import TECHNIQUES, Model, Request, key

REWRITES = "rewrites.json"


@dataclass(frozen=True)
class Rewrite:
    question: str
    technique: str
    raw: str


@dataclass(frozen=True)
class Timing:
    """How long the model takes for one question, on the compute machine."""

    device: str
    questions: int
    median_ms: float
    p95_ms: float


@dataclass(frozen=True)
class Stored:
    model: Model | None
    rewrites: Mapping[str, Rewrite]
    """By key."""
    timing: Mapping[str, Timing]
    """By technique."""


def load_rewrites(directory: Path) -> Stored:
    """Empty when there is no file yet."""
    path = directory / REWRITES
    if not path.is_file():
        return Stored(None, {}, {})
    content = json.loads(path.read_text(encoding="utf-8"))
    return Stored(
        Model(**content["model"]),
        {row.pop("key"): Rewrite(**row) for row in content["rewrites"]},
        {name: Timing(**timing) for name, timing in content["timing"].items()},
    )


def save_rewrites(directory: Path, stored: Stored) -> None:
    if stored.model is None:
        raise ValueError("rewrites belong to a model")
    order = list(TECHNIQUES)
    rows = [{**asdict(rewrite), "key": k} for k, rewrite in stored.rewrites.items()]
    rows.sort(key=lambda row: (row["question"], order.index(row["technique"])))
    content = {
        "model": asdict(stored.model),
        "timing": {name: asdict(stored.timing[name]) for name in order if name in stored.timing},
        "rewrites": rows,
    }
    directory.mkdir(parents=True, exist_ok=True)
    text = json.dumps(content, indent=1, ensure_ascii=False) + "\n"
    replace_file(directory / REWRITES, text.encode("utf-8"))


def rewrite_of(stored: Stored, request: Request) -> Rewrite:
    if stored.model and (rewrite := stored.rewrites.get(key(request, stored.model))):
        return rewrite
    raise StoreError(
        f"no {request.technique} rewrite of {request.question!r} for this prompt: "
        "run `make rewrite`"
    )
