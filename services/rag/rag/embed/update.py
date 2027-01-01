"""Compute the vectors that are missing, and only those, on the machine that can.

The model runs on the compute machine (:mod:`rag.compute`). Its vectors are then committed, so
searching and measuring need neither the machine nor the model.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import numpy as np

from rag.compute import ComputeError, run_on
from rag.embed.inputs import DIMENSIONS, MAX_TOKENS, MODEL, REVISION
from rag.embed.store import Vector, load_store, save_store

type Compute = Callable[[dict[str, str]], Mapping[str, Vector]]
"""Texts by key in, vectors by the same keys out."""

WORKER = Path(__file__).with_name("worker.py")
REMOTE_DIR = "taxhub-embed"
"""Folder in the home directory of the compute machine."""


def update(directory: Path, needed: dict[str, str], compute: Compute) -> tuple[int, int]:
    """Bring the store in line with ``needed`` (key → text); return how many vectors were added and
    removed. The files are only replaced once the whole answer has been checked."""
    stored = load_store(directory)
    missing = {k: text for k, text in needed.items() if k not in stored}
    unused = stored.keys() - needed.keys()
    if not missing and not unused:
        return 0, 0
    computed = compute(missing) if missing else {}
    _check(computed, missing)
    save_store(directory, {k: v for k, v in stored.items() if k in needed} | dict(computed))
    return len(missing), len(unused)


def _check(computed: Mapping[str, Vector], asked: Mapping[str, str]) -> None:
    if computed.keys() != asked.keys():
        raise ComputeError(
            f"{len(asked.keys() - computed.keys())} vectors missing from the answer, "
            f"{len(computed.keys() - asked.keys())} nobody asked for"
        )
    for k, vector in computed.items():
        if vector.shape != (DIMENSIONS,):
            raise ComputeError(f"vector {k} has shape {vector.shape}, expected ({DIMENSIONS},)")
        # A NaN makes the length NaN, which is not close to 1 either.
        if not abs(float(np.linalg.norm(vector)) - 1) < 1e-2:
            raise ComputeError(f"vector {k} is not a finite vector of length 1")


def compute_on(host: str) -> Compute:
    """Run the worker on ``host`` (:func:`rag.compute.run_on`)."""

    def compute(texts: dict[str, str]) -> dict[str, Vector]:
        return run_on(host, WORKER, _request(texts, []), REMOTE_DIR, _read_answer)

    return compute


def seconds_on(host: str, texts: list[str]) -> tuple[str, list[float]]:
    """The device of ``host``, and how long the vector of each text takes there, one by one."""

    def read(path: Path) -> tuple[str, list[float]]:
        with np.load(path, allow_pickle=False) as answer:
            device, seconds = str(answer["device"]), answer["seconds"].tolist()
        if len(seconds) != len(texts):
            raise ComputeError(f"the answer has {len(seconds)} times for {len(texts)} texts")
        return device, seconds

    return run_on(host, WORKER, _request({}, texts), REMOTE_DIR, read)


def _request(texts: dict[str, str], timing: list[str]) -> dict[str, Any]:
    return {
        "model": MODEL,
        "revision": REVISION,
        "dimensions": DIMENSIONS,
        "max_tokens": MAX_TOKENS,
        "texts": texts,
        "timing": timing,
    }


def _read_answer(path: Path) -> dict[str, Vector]:
    with np.load(path, allow_pickle=False) as answer:
        keys, vectors = answer["keys"], answer["vectors"]
    if len(keys) != len(vectors):
        raise ComputeError(f"the answer has {len(keys)} keys for {len(vectors)} vectors")
    return {str(k): row.astype(np.float32) for k, row in zip(keys, vectors, strict=True)}
