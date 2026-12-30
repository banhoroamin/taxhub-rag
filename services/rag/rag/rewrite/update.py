"""Ask for the rewrites that are missing, and only those, on the compute machine."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from rag.compute import ComputeError, run_on
from rag.rewrite.inputs import TECHNIQUES, Model, Request
from rag.rewrite.store import Rewrite, Stored, Timing, load_rewrites, save_rewrites

WORKER = Path(__file__).with_name("worker.py")
REMOTE_DIR = "taxhub-rewrite"
"""Folder in the home directory of the compute machine."""
MIN_TIMED = 20
"""Fewer new questions than this say nothing about the time: the measured one is kept."""


@dataclass(frozen=True)
class Answer:
    raws: dict[str, str]
    seconds: dict[str, float]
    device: str


type Compute = Callable[[dict[str, Request]], Answer]
"""Requests by key in, answers by the same keys out."""


def update(
    directory: Path, model: Model, needed: dict[str, Request], compute: Compute
) -> tuple[int, int]:
    """Bring the store in line with ``needed``; return how many texts were added and removed. The
    file is only replaced once the whole answer has been checked. A key covers the model, so a
    store never mixes the texts of two."""
    stored = load_rewrites(directory)
    missing = {k: request for k, request in needed.items() if k not in stored.rewrites}
    unused = stored.rewrites.keys() - needed.keys()
    if not missing and not unused:
        return 0, 0
    answer = compute(missing) if missing else Answer({}, {}, "")
    if answer.raws.keys() != missing.keys() or answer.seconds.keys() != missing.keys():
        raise ComputeError(
            f"{len(missing.keys() - answer.raws.keys())} rewrites missing from the answer, "
            f"{len(answer.raws.keys() - missing.keys())} nobody asked for"
        )
    new = {k: Rewrite(r.question, r.technique, answer.raws[k]) for k, r in missing.items()}
    kept = {k: rewrite for k, rewrite in stored.rewrites.items() if k in needed}
    timing = dict(stored.timing) if stored.model == model else {}
    save_rewrites(directory, Stored(model, kept | new, timing | _timing(answer, missing)))
    return len(missing), len(unused)


def _timing(answer: Answer, asked: dict[str, Request]) -> dict[str, Timing]:
    timing = {}
    for technique in TECHNIQUES:
        ms = [answer.seconds[k] * 1000 for k, r in asked.items() if r.technique == technique]
        if len(ms) >= MIN_TIMED:
            median, p95 = np.percentile(ms, [50, 95])
            timing[technique] = Timing(
                answer.device, len(ms), round(float(median), 1), round(float(p95), 1)
            )
    return timing


def compute_on(host: str, model: Model) -> Compute:
    """Run the worker on ``host`` (:func:`rag.compute.run_on`)."""

    def compute(asked: dict[str, Request]) -> Answer:
        request = {
            "model": model.name,
            "digest": model.digest,
            "requests": {k: asdict(one) for k, one in asked.items()},
            "texts": TECHNIQUES,
        }
        return run_on(host, WORKER, request, REMOTE_DIR, _read_answer, answer_name="answer.json")

    return compute


def _read_answer(path: Path) -> Answer:
    return Answer(**json.loads(path.read_text(encoding="utf-8")))
