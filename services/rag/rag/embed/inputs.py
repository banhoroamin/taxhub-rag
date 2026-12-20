"""What is given to the embedding model, and the key its vector is found by.

An *embedding model* turns a text into a vector, a list of numbers, so that texts with similar
meaning get vectors that point in similar directions. The same model and the same text give the same
vector, so a vector never has to be computed twice: its *key* is a fingerprint of both.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Sequence

from rag.ingest.chunking import Chunk

# ADR 0004. The revision is the exact version of the model's files: without it, a later upload
# under the same name would silently give vectors that do not compare with the stored ones.
MODEL = "BAAI/bge-m3"
REVISION = "5617a9f61b028005a4858fdac845db406aefb181"
DIMENSIONS = 1024
MAX_TOKENS = 8192

VARIANTS = ("text", "header")
"""``text``: the section alone. ``header``: preceded by its citation and title, because "(3) Der
Unternehmer kann ..." says neither which law it is from nor what it is about."""


def embedded_text(chunk: Chunk, variant: str) -> str:
    """The text embedded for a chunk. Aliases are left out on purpose, so that what dense retrieval
    finds without them can be measured."""
    if variant == "text":
        return chunk.text
    if variant == "header":
        return f"{chunk.citation}: {chunk.title}\n{chunk.text}"
    raise ValueError(f"unknown variant {variant!r}, expected one of {VARIANTS}")


def key(text: str, model: str = MODEL, revision: str = REVISION) -> str:
    """Fingerprint of a text and the model that reads it. ``worker.py`` computes it too."""
    content = json.dumps([model, revision, text])
    return hashlib.sha256(content.encode("utf-8")).hexdigest()[:32]


def needed_texts(chunks: Sequence[Chunk], questions: Iterable[str]) -> dict[str, str]:
    """Everything that needs a vector, by key: each chunk in every variant, and each question
    (bge-m3 takes questions as they are, with no instruction in front)."""
    texts = [embedded_text(chunk, variant) for variant in VARIANTS for chunk in chunks]
    return {key(text): text for text in (*texts, *questions)}
