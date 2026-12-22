"""The vector store: two generated files, committed so that nobody needs the model to search.

- ``vectors.npy``: one row per vector, as 16-bit floats. Half the size of 32-bit ones, and the
  rounding is far smaller than the differences between two texts.
- ``index.json``: the key of each row, the model, and a hash of the keys and ``vectors.npy``
  together, so that keys and rows from different runs (a bad merge) are an error and not a wrong
  ranking.
"""

from __future__ import annotations

import hashlib
import io
import json
from collections.abc import Mapping, Sequence
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from rag.embed.inputs import DIMENSIONS, MODEL, REVISION

type Vector = NDArray[np.float32]
type Vectors = Mapping[str, Vector]

VECTORS = "vectors.npy"
INDEX = "index.json"


class StoreError(ValueError):
    pass


def _fingerprint(keys: Sequence[str], content: bytes) -> str:
    """Covers the keys too: git can merge their lines while the rows stay those of one branch."""
    return hashlib.sha256("\n".join(keys).encode("utf-8") + b"\n\n" + content).hexdigest()


def load_store(directory: Path) -> dict[str, Vector]:
    """All stored vectors by key, each of length 1. Empty when there is no store yet."""
    vectors_path, index_path = directory / VECTORS, directory / INDEX
    missing = [p for p in (vectors_path, index_path) if not p.is_file()]
    if len(missing) == 2:
        return {}
    if missing:
        raise StoreError(f"{missing[0]} is missing: restore it from git")

    index = json.loads(index_path.read_text(encoding="utf-8"))
    for field, expected in (("model", MODEL), ("revision", REVISION)):
        if index[field] != expected:
            raise StoreError(
                f"{index_path}: {field} is {index[field]}, expected {expected}. "
                "To switch models, delete the folder and compute every vector again"
            )
    content = vectors_path.read_bytes()
    if _fingerprint(index["keys"], content) != index["sha256"]:
        raise StoreError(
            f"{VECTORS} and {INDEX} in {directory} do not belong together. After a merge, take "
            "both files from one side, then run `make embed`"
        )

    # allow_pickle=False: a .npy file could otherwise run code when it is read.
    rows = np.load(io.BytesIO(content), allow_pickle=False).astype(np.float32)
    if rows.shape != (len(index["keys"]), DIMENSIONS):
        raise StoreError(f"{vectors_path}: unexpected shape {rows.shape}")
    # Rounding to 16 bits changed the lengths a little; make them 1 again.
    rows /= np.linalg.norm(rows, axis=1, keepdims=True)
    return dict(zip(index["keys"], rows, strict=True))


def save_store(directory: Path, vectors: Vectors) -> None:
    """Replace the store. Rows are sorted by key, so the same vectors give the same files."""
    keys = sorted(vectors)
    rows = np.array([vectors[k] for k in keys], dtype=np.float16).reshape(len(keys), DIMENSIONS)
    buffer = io.BytesIO()
    np.save(buffer, rows, allow_pickle=False)
    content = buffer.getvalue()
    index = {
        "model": MODEL,
        "revision": REVISION,
        "sha256": _fingerprint(keys, content),
        "keys": keys,
    }
    directory.mkdir(parents=True, exist_ok=True)
    replace_file(directory / VECTORS, content)
    replace_file(directory / INDEX, (json.dumps(index, indent=1) + "\n").encode("utf-8"))


def replace_file(path: Path, content: bytes) -> None:
    """Write next to the file, then rename: an interrupted write cannot leave half a file."""
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(content)
    temporary.replace(path)
