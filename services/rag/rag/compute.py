"""Run a worker script on the machine that can.

The models need more memory than a small laptop has, so they run on a *compute machine* reached
over SSH: a PC with a graphics card, or a server (ADR 0012). That machine needs ``uv`` and nothing
of this repository; it receives one script and a request, and returns one file.
"""

from __future__ import annotations

import json
import subprocess
import tempfile
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

HOST_VARIABLE = "TAXHUB_COMPUTE_HOST"
LOCAL = "local"
SSH_OPTIONS = ["-o", "ConnectTimeout=15", "-o", "ServerAliveInterval=15"]
"""Give up on a machine that is asleep or has gone, instead of waiting for it without end."""


class ComputeError(RuntimeError):
    pass


def run_on[T](
    host: str,
    worker: Path,
    request: Mapping[str, Any],
    folder: str,
    read: Callable[[Path], T],
    answer_name: str = "answer.npz",
) -> T:
    """Run ``worker`` on ``host`` (a name ``ssh`` knows), or here when it is ``"local"``, and
    ``read`` the file it answers with. ``folder`` is created in the home directory over there.

    Only ``scp`` and ``ssh`` are used, with no shell syntax: the same commands work whether the
    compute machine runs Windows or Linux.
    """
    with tempfile.TemporaryDirectory() as temporary:
        package = Path(temporary) / folder
        package.mkdir()
        question, answer = package / "request.json", Path(temporary) / answer_name
        question.write_text(json.dumps(request, ensure_ascii=False), encoding="utf-8")
        script = ["uv", "run", "--script"]
        if host == LOCAL:
            run_step("run the worker", [*script, str(worker), str(question), str(answer)])
        else:
            (package / worker.name).write_bytes(worker.read_bytes())
            there = [f"{folder}/{name}" for name in (worker.name, question.name, answer.name)]
            run_step(
                f"copy the request to {host}",
                ["scp", *SSH_OPTIONS, "-q", "-r", str(package), f"{host}:."],
            )
            run_step(f"run the worker on {host}", ["ssh", *SSH_OPTIONS, host, *script, *there])
            fetch = ["scp", *SSH_OPTIONS, "-q", f"{host}:{there[-1]}", str(answer)]
            run_step(f"fetch the answer from {host}", fetch)
        return read(answer)


def run_step(step: str, command: list[str]) -> None:
    # The output is not captured: a first run downloads for minutes and should show it.
    try:
        code = subprocess.run(command, check=False).returncode
    except FileNotFoundError:
        raise ComputeError(f"could not {step}: {command[0]} is not installed") from None
    if code != 0:
        raise ComputeError(f"could not {step}: {command[0]} ended with code {code}")
