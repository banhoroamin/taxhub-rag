# /// script
# requires-python = ">=3.12"
# ///
"""Questions in, rewrites out: the only code that talks to the language model.

This file runs alone on the compute machine (``uv run --script worker.py REQUEST.json ANSWER.json``)
and must not import anything from ``rag``. The model runs there in Ollama, reached on this machine
only: no question goes anywhere else.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

SERVER = "http://127.0.0.1:11434"
TIMEOUT = 300
"""Seconds for one answer. The first one also loads the model."""
OPTIONS = {"temperature": 0, "seed": 1, "num_ctx": 4096, "num_predict": 1000}
"""No chance in the choice of words, and an end to an answer that does not end."""


def key(request: Mapping[str, str], model: str, digest: str) -> str:
    """The same formula as ``rag.rewrite.inputs.key``; a test compares them."""
    content = json.dumps(
        [model, digest, request["technique"], request["prompt"], request["question"]]
    )
    return hashlib.sha256(content.encode("utf-8")).hexdigest()[:32]


def check_requests(request: Mapping[str, Any]) -> dict[str, dict[str, str]]:
    """A key is a fingerprint, so it shows whether "§" and "ü" survived the trip."""
    asked: dict[str, dict[str, str]] = request["requests"]
    changed = [k for k, one in asked.items() if key(one, request["model"], request["digest"]) != k]
    if changed:
        raise SystemExit(f"{len(changed)} requests arrived changed, for example {changed[0]}")
    return asked


def call(path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    question = urllib.request.Request(
        SERVER + path, data, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(question, timeout=TIMEOUT) as response:
            answer: dict[str, Any] = json.load(response)
            return answer
    except urllib.error.HTTPError as error:
        raise SystemExit(f"Ollama refused {path}: {error.read().decode()[:300]}") from None
    except OSError as error:
        raise SystemExit(f"Ollama does not answer on {SERVER}: {error}") from None


def check_model(name: str, digest: str) -> None:
    installed = {model["name"]: model["digest"] for model in call("/api/tags")["models"]}
    if name not in installed:
        raise SystemExit(f"{name} is not installed; there are {sorted(installed)}")
    if installed[name] != digest:
        raise SystemExit(f"{name} is version {installed[name]}, expected {digest}")


def rewrite(model: str, one: Mapping[str, str], texts: int) -> str:
    listed = {"type": "array", "items": {"type": "string"}, "minItems": texts, "maxItems": texts}
    answer = call(
        "/api/chat",
        {
            "model": model,
            "messages": [
                {"role": "system", "content": one["prompt"]},
                {"role": "user", "content": one["question"]},
            ],
            "format": {"type": "object", "properties": {"texts": listed}, "required": ["texts"]},
            "options": OPTIONS,
            "think": False,
            "stream": False,
        },
    )
    content: str = answer["message"]["content"]
    return content


def graphics_card() -> str:
    command = ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"]
    try:
        found = subprocess.run(command, capture_output=True, text=True, check=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return "no NVIDIA card found"
    return found.stdout.strip()


def main(arguments: Sequence[str]) -> None:
    request = json.loads(Path(arguments[0]).read_text(encoding="utf-8"))
    asked, model = check_requests(request), request["model"]
    check_model(model, request["digest"])
    raws, seconds = {}, {}
    todo = list(asked.items())
    for i, (k, one) in enumerate(todo[:1] + todo):  # the first run loads the model: not counted
        start = time.perf_counter()
        raws[k] = rewrite(model, one, request["texts"][one["technique"]])
        seconds[k] = time.perf_counter() - start
        if i % 20 == 0:
            print(f"{i} of {len(todo)} rewrites", flush=True)
    # Ollama would keep the model on the card for minutes, where the embeddings need the room next.
    call("/api/generate", {"model": model, "keep_alive": 0})
    answer = {"raws": raws, "seconds": seconds, "device": graphics_card()}
    Path(arguments[1]).write_text(json.dumps(answer), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1:])
