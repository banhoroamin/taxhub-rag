"""The reranker's scores: one generated file, committed so that nobody needs the model to measure.

One line per score, sorted by key, so that a change shows as the lines that changed.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from pathlib import Path

from rag.embed.store import StoreError, replace_file
from rag.rerank.inputs import MODEL, REVISION, Pair, key

SCORES = "scores.json"


@dataclass(frozen=True)
class Timing:
    """How long one question takes, its passages scored together, on the compute machine."""

    device: str
    questions: int
    passages: int
    """Per question."""
    median_ms: float
    p95_ms: float


@dataclass(frozen=True)
class Stored:
    scores: dict[str, float]
    timing: Timing | None


def load_scores(directory: Path) -> Stored:
    """All stored scores by key. Empty when there is no file yet."""
    path = directory / SCORES
    if not path.is_file():
        return Stored({}, None)
    content = json.loads(path.read_text(encoding="utf-8"))
    for field, expected in (("model", MODEL), ("revision", REVISION)):
        if content[field] != expected:
            raise StoreError(
                f"{path}: {field} is {content[field]}, expected {expected}. "
                "To switch models, delete the file and compute every score again"
            )
    timing = content["timing"]
    return Stored(content["scores"], Timing(**timing) if timing else None)


def save_scores(directory: Path, stored: Stored) -> None:
    content = {
        "model": MODEL,
        "revision": REVISION,
        "timing": asdict(stored.timing) if stored.timing else None,
        # Half precision leaves fewer digits than this.
        "scores": {k: round(stored.scores[k], 4) for k in sorted(stored.scores)},
    }
    directory.mkdir(parents=True, exist_ok=True)
    text = json.dumps(content, indent=1, allow_nan=False) + "\n"
    replace_file(directory / SCORES, text.encode("utf-8"))


def score_of(scores: Mapping[str, float], pair: Pair) -> float:
    try:
        return scores[key(pair.question, pair.text)]
    except KeyError:
        raise StoreError(
            f"no rerank score for {pair.question!r} with {pair.text[:40]!r}: run `make rerank`"
        ) from None
