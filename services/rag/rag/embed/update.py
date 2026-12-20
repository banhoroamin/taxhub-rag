"""Compute the vectors that are missing, and only those, on the machine that can.

The model needs more memory than a small laptop has, so it runs on a *compute machine* reached over
SSH: a PC with a graphics card, or a server. That machine needs ``uv`` and nothing of this
repository; it receives one script and the texts, and returns the vectors. They are then committed,
so searching and measuring need neither the machine nor the model.
"""

from __future__ import annotations

import json
import subprocess
import tempfile
from collections.abc import Callable, Mapping
from pathlib import Path

import numpy as np

from rag.embed.inputs import DIMENSIONS, MAX_TOKENS, MODEL, REVISION
from rag.embed.store import Vector, load_store, save_store

type Compute = Callable[[dict[str, str]], Mapping[str, Vector]]
"""Texts by key in, vectors by the same keys out."""

LOCAL = "local"
WORKER = Path(__file__).with_name("worker.py")
REMOTE_DIR = "taxhub-embed"
"""Folder in the home directory of the compute machine."""
SSH_OPTIONS = ["-o", "ConnectTimeout=15", "-o", "ServerAliveInterval=15"]
"""Give up on a machine that is asleep or has gone, instead of waiting for it without end."""


class UpdateError(RuntimeError):
    pass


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
        raise UpdateError(
            f"{len(asked.keys() - computed.keys())} vectors missing from the answer, "
            f"{len(computed.keys() - asked.keys())} nobody asked for"
        )
    for k, vector in computed.items():
        if vector.shape != (DIMENSIONS,):
            raise UpdateError(f"vector {k} has shape {vector.shape}, expected ({DIMENSIONS},)")
        # A NaN makes the length NaN, which is not close to 1 either.
        if not abs(float(np.linalg.norm(vector)) - 1) < 1e-2:
            raise UpdateError(f"vector {k} is not a finite vector of length 1")


def compute_on(host: str) -> Compute:
    """Run the worker on ``host`` (a name ``ssh`` knows), or here when it is ``"local"``.

    Only ``scp`` and ``ssh`` are used, with no shell syntax: the same commands work whether the
    compute machine runs Windows or Linux.
    """

    def compute(texts: dict[str, str]) -> dict[str, Vector]:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary) / REMOTE_DIR
            folder.mkdir()
            request, answer = folder / "request.json", Path(temporary) / "answer.npz"
            content = {
                "model": MODEL,
                "revision": REVISION,
                "dimensions": DIMENSIONS,
                "max_tokens": MAX_TOKENS,
                "texts": texts,
            }
            request.write_text(json.dumps(content, ensure_ascii=False), encoding="utf-8")
            worker = ["uv", "run", "--script"]
            if host == LOCAL:
                _run("run the worker", [*worker, str(WORKER), str(request), str(answer)])
            else:
                (folder / WORKER.name).write_bytes(WORKER.read_bytes())
                there = [f"{REMOTE_DIR}/{n}" for n in (WORKER.name, request.name, answer.name)]
                _run(
                    f"copy the texts to {host}",
                    ["scp", *SSH_OPTIONS, "-q", "-r", str(folder), f"{host}:."],
                )
                _run(f"run the worker on {host}", ["ssh", *SSH_OPTIONS, host, *worker, *there])
                fetch = ["scp", *SSH_OPTIONS, "-q", f"{host}:{there[-1]}", str(answer)]
                _run(f"fetch the vectors from {host}", fetch)
            return _read_answer(answer)

    return compute


def _run(step: str, command: list[str]) -> None:
    # The output is not captured: a first run downloads for minutes and should show it.
    try:
        code = subprocess.run(command, check=False).returncode
    except FileNotFoundError:
        raise UpdateError(f"could not {step}: {command[0]} is not installed") from None
    if code != 0:
        raise UpdateError(f"could not {step}: {command[0]} ended with code {code}")


def _read_answer(path: Path) -> dict[str, Vector]:
    with np.load(path, allow_pickle=False) as answer:
        keys, vectors = answer["keys"], answer["vectors"]
    if len(keys) != len(vectors):
        raise UpdateError(f"the answer has {len(keys)} keys for {len(vectors)} vectors")
    return {str(k): row.astype(np.float32) for k, row in zip(keys, vectors, strict=True)}
