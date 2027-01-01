"""Compute the scores that are missing, and only those, on the compute machine."""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from rag.compute import ComputeError, run_on
from rag.rerank.inputs import MAX_TOKENS, MODEL, REVISION, Pair
from rag.rerank.store import Stored, Timing, load_scores, save_scores

WORKER = Path(__file__).with_name("worker.py")
REMOTE_DIR = "taxhub-rerank"
"""Folder in the home directory of the compute machine."""


@dataclass(frozen=True)
class Answer:
    scores: dict[str, float]
    timing: Timing | None
    seconds: tuple[float, ...] = ()
    """For each timed question."""


type Compute = Callable[[dict[str, Pair], list[list[Pair]]], Answer]
"""Pairs by key in, scores by the same keys out. The second argument holds the pairs of each
question to be timed on its own."""


def update(
    directory: Path, needed: dict[str, Pair], timed: list[list[Pair]], compute: Compute
) -> tuple[int, int]:
    """Bring the store in line with ``needed``; return how many scores were added and removed. The
    file is only replaced once the whole answer has been checked."""
    stored = load_scores(directory)
    missing = {k: pair for k, pair in needed.items() if k not in stored.scores}
    unused = stored.scores.keys() - needed.keys()
    if not missing and not unused and not timed:
        return 0, 0
    answer = compute(missing, timed) if missing or timed else Answer({}, None)
    _check(answer.scores, missing)
    kept = {k: score for k, score in stored.scores.items() if k in needed}
    save_scores(directory, Stored(kept | answer.scores, answer.timing or stored.timing))
    return len(missing), len(unused)


def _check(scores: Mapping[str, float], asked: Mapping[str, Pair]) -> None:
    if scores.keys() != asked.keys():
        raise ComputeError(
            f"{len(asked.keys() - scores.keys())} scores missing from the answer, "
            f"{len(scores.keys() - asked.keys())} nobody asked for"
        )
    if broken := [k for k, score in scores.items() if not math.isfinite(score)]:
        raise ComputeError(f"{len(broken)} scores are not numbers, for example {broken[0]}")


def compute_on(host: str) -> Compute:
    """Run the worker on ``host`` (:func:`rag.compute.run_on`)."""

    def compute(asked: dict[str, Pair], timed: list[list[Pair]]) -> Answer:
        # Each question and each text is sent once; pairs refer to them by position.
        everything = [*asked.values(), *(pair for question in timed for pair in question)]
        questions = {q: i for i, q in enumerate(dict.fromkeys(p.question for p in everything))}
        texts = {t: i for i, t in enumerate(dict.fromkeys(p.text for p in everything))}

        def positions(pair: Pair) -> list[int]:
            return [questions[pair.question], texts[pair.text]]

        request = {
            "model": MODEL,
            "revision": REVISION,
            "max_tokens": MAX_TOKENS,
            "questions": list(questions),
            "texts": list(texts),
            "pairs": {k: positions(pair) for k, pair in asked.items()},
            "timing": [[positions(pair) for pair in question] for question in timed],
        }
        return run_on(host, WORKER, request, REMOTE_DIR, lambda path: _read_answer(path, timed))

    return compute


def _read_answer(path: Path, timed: list[list[Pair]]) -> Answer:
    with np.load(path, allow_pickle=False) as answer:
        keys, scores, seconds = answer["keys"], answer["scores"], answer["seconds"]
        device = str(answer["device"])
    if len(keys) != len(scores) or len(seconds) != len(timed):
        raise ComputeError(
            f"the answer has {len(keys)} keys for {len(scores)} scores, and {len(seconds)} times "
            f"for {len(timed)} questions"
        )
    timing = None
    if timed:
        timing = Timing(
            device,
            len(timed),
            max(len(pairs) for pairs in timed),
            round(float(np.median(seconds)) * 1000, 1),
            round(float(np.percentile(seconds, 95)) * 1000, 1),
        )
    found = {str(k): float(s) for k, s in zip(keys, scores, strict=True)}
    return Answer(found, timing, tuple(seconds.tolist()))
