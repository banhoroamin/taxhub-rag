# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = [
#     "huggingface-hub",
#     "numpy",
#     "sentence-transformers==6.3.0",
#     "torch==2.16.0",
# ]
#
# # On Windows, PyPI's PyTorch cannot use the graphics card; PyTorch's own index has one that can.
# [tool.uv.sources]
# torch = [{ index = "pytorch", marker = "sys_platform == 'win32'" }]
#
# [[tool.uv.index]]
# name = "pytorch"
# url = "https://download.pytorch.org/whl/cu132"
# explicit = true
# ///
"""Question and passage pairs in, one score per pair out: the only code that loads the reranker.

This file runs alone on the compute machine (``uv run --script worker.py REQUEST.json ANSWER.npz``),
with the dependencies listed above. It must not import anything from ``rag``.
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

BATCH_SIZE = 8

UNUSED_FILES = ["assets/*"]


def key(question: str, text: str, model: str, revision: str) -> str:
    """The same formula as ``rag.rerank.inputs.key``; a test compares them."""
    content = json.dumps([model, revision, question, text])
    return hashlib.sha256(content.encode("utf-8")).hexdigest()[:32]


def check_pairs(request: Mapping[str, Any]) -> dict[str, tuple[str, str]]:
    """A key is the fingerprint of its pair, so it shows whether "§" and "ü" survived the trip."""
    questions, texts = request["questions"], request["texts"]
    pairs = {k: (questions[q], texts[t]) for k, (q, t) in request["pairs"].items()}
    model, revision = request["model"], request["revision"]
    changed = [k for k, (q, t) in pairs.items() if key(q, t, model, revision) != k]
    if changed:
        raise SystemExit(f"{len(changed)} pairs arrived changed, for example {changed[0]}")
    return pairs


def check_lengths(tokens: Mapping[str, int], limit: int) -> None:
    """The model ignores everything after its limit without a word. Say so instead."""
    if over := {k: n for k, n in tokens.items() if n > limit}:
        raise SystemExit(f"pairs longer than {limit} tokens: {over}")


def write_answer(
    path: Path,
    keys: Sequence[str],
    scores: NDArray[np.float32],
    seconds: Sequence[float],
    device: str,
) -> None:
    np.savez(
        path,
        keys=np.array(keys, dtype=str),
        scores=scores.astype(np.float32),
        seconds=np.array(seconds, dtype=np.float64),
        device=np.array(device),
    )


def score(
    request: Mapping[str, Any], pairs: Mapping[str, tuple[str, str]]
) -> tuple[NDArray[np.float32], list[float], str]:
    import torch
    from huggingface_hub import snapshot_download
    from sentence_transformers import CrossEncoder

    device = "cuda" if torch.cuda.is_available() else "cpu"
    name = torch.cuda.get_device_name() if device == "cuda" else "CPU"
    print(f"device: {device} ({name})", flush=True)

    folder = snapshot_download(
        request["model"], revision=request["revision"], ignore_patterns=UNUSED_FILES
    )
    # Half precision on a graphics card: half the memory.
    dtype = torch.float16 if device == "cuda" else torch.float32
    model = CrossEncoder(
        folder,
        device=device,
        max_length=request["max_tokens"],
        model_kwargs={"dtype": dtype},
        # Raw scores. The default squeezes them between 0 and 1, where clear matches look the same.
        activation_fn=torch.nn.Identity(),
    )

    def predict(some: Sequence[tuple[str, str]], bar: bool) -> NDArray[np.float32]:
        scores: NDArray[np.float32] = model.predict(
            list(some), batch_size=BATCH_SIZE, show_progress_bar=bar
        )
        return scores.astype(np.float32)

    scores = np.zeros(0, dtype=np.float32)
    if pairs:
        tokenize = model.tokenizer
        lengths = {
            k: len(tokenize(q, t, truncation=False)["input_ids"]) for k, (q, t) in pairs.items()
        }
        check_lengths(lengths, request["max_tokens"])
        print(f"{len(pairs)} pairs, longest {max(lengths.values())} tokens", flush=True)
        scores = predict(list(pairs.values()), bar=True)

    questions, texts = request["questions"], request["texts"]
    timed = [[(questions[q], texts[t]) for q, t in asked] for asked in request["timing"]]
    seconds = []
    for asked in timed[:1] + timed:  # the first run also prepares the card: not counted
        start = time.perf_counter()
        predict(asked, bar=False)  # returns numbers in main memory: the card has finished
        seconds.append(time.perf_counter() - start)
    return scores, seconds[1:], name


def main() -> None:
    request_path, answer_path = Path(sys.argv[1]), Path(sys.argv[2])
    request = json.loads(request_path.read_text(encoding="utf-8"))
    pairs = check_pairs(request)
    scores, seconds, device = score(request, pairs)
    if scores.shape != (len(pairs),):
        raise SystemExit(f"unexpected shape {scores.shape}")
    write_answer(answer_path, list(pairs), scores, seconds, device)


if __name__ == "__main__":
    main()
