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
"""Texts in, vectors out: the only code that loads the embedding model.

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

# Files of the model repository this script does not need, half of its size: another file format,
# pictures, and the parts for bge-m3's two other kinds of vectors.
UNUSED_FILES = ["onnx/*", "imgs/*", "*.jpg", "colbert_linear.pt", "sparse_linear.pt"]


def key(text: str, model: str, revision: str) -> str:
    """The same formula as ``rag.embed.inputs.key``; a test compares them."""
    content = json.dumps([model, revision, text])
    return hashlib.sha256(content.encode("utf-8")).hexdigest()[:32]


def check_texts(request: Mapping[str, Any]) -> dict[str, str]:
    """A key is the fingerprint of its text, so it shows whether "§" and "ü" survived the trip."""
    texts: dict[str, str] = request["texts"]
    changed = [k for k, t in texts.items() if key(t, request["model"], request["revision"]) != k]
    if changed:
        raise SystemExit(f"{len(changed)} texts arrived changed, for example {changed[0]}")
    return texts


def check_lengths(tokens: Mapping[str, int], limit: int) -> None:
    """The model ignores everything after its limit without a word. Say so instead."""
    if over := {k: n for k, n in tokens.items() if n > limit}:
        raise SystemExit(f"texts longer than {limit} tokens: {over}")


def write_answer(
    path: Path,
    keys: Sequence[str],
    vectors: NDArray[np.float32],
    seconds: Sequence[float] = (),
    device: str = "",
) -> None:
    np.savez(
        path,
        keys=np.array(keys, dtype=str),
        vectors=vectors.astype(np.float32),
        seconds=np.array(seconds, dtype=np.float64),
        device=np.array(device),
    )


def encode(
    request: Mapping[str, Any], texts: Mapping[str, str]
) -> tuple[NDArray[np.float32], list[float], str]:
    import torch
    from huggingface_hub import snapshot_download
    from sentence_transformers import SentenceTransformer

    device = "cuda" if torch.cuda.is_available() else "cpu"
    name = torch.cuda.get_device_name() if device == "cuda" else "no graphics card found"
    print(f"device: {device} ({name})", flush=True)

    folder = snapshot_download(
        request["model"], revision=request["revision"], ignore_patterns=UNUSED_FILES
    )
    # Half precision on a graphics card: half the memory, and the vectors are stored that way.
    dtype = torch.float16 if device == "cuda" else torch.float32
    model = SentenceTransformer(folder, device=device, model_kwargs={"dtype": dtype})
    model.max_seq_length = request["max_tokens"]

    seconds = time_each(model, request.get("timing", []))
    if not texts:
        return np.zeros((0, request["dimensions"]), dtype=np.float32), seconds, name

    tokenize = model.tokenizer
    lengths = {k: len(tokenize(text, truncation=False)["input_ids"]) for k, text in texts.items()}
    check_lengths(lengths, request["max_tokens"])
    print(f"{len(texts)} texts, longest {max(lengths.values())} tokens", flush=True)

    # encode() takes the longest texts first, so a lack of memory shows at once, and returns the
    # vectors in the order of the input.
    vectors: NDArray[np.float32] = model.encode(
        list(texts.values()),
        batch_size=BATCH_SIZE,
        normalize_embeddings=True,
        convert_to_numpy=True,
        show_progress_bar=True,
    ).astype(np.float32)
    return vectors / np.linalg.norm(vectors, axis=1, keepdims=True), seconds, name


def time_each(model: Any, texts: Sequence[str]) -> list[float]:
    """Seconds for the vector of each text, one text at a time, as when somebody asks."""
    seconds = []
    for text in [*texts[:1], *texts]:  # the first run also prepares the card: not counted
        start = time.perf_counter()
        # Returns numbers in main memory: the card has finished.
        model.encode([text], normalize_embeddings=True, convert_to_numpy=True)
        seconds.append(time.perf_counter() - start)
    return seconds[1:]


def main() -> None:
    request_path, answer_path = Path(sys.argv[1]), Path(sys.argv[2])
    request = json.loads(request_path.read_text(encoding="utf-8"))
    texts = check_texts(request)
    vectors, seconds, device = encode(request, texts)
    if vectors.shape != (len(texts), request["dimensions"]):
        raise SystemExit(f"unexpected shape {vectors.shape}")
    write_answer(answer_path, list(texts), vectors, seconds, device)


if __name__ == "__main__":
    main()
