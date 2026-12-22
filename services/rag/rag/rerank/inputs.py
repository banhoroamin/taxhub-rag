"""What the reranker reads, and the key a score is found by.

A score belongs to one question and one text together, read by one exact version of the model. Its
*key* is a fingerprint of all of them, so a score never has to be computed twice, and a changed
question or passage can never get an old one.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

from rag.embed.inputs import VARIANTS

MODEL = "BAAI/bge-reranker-v2-m3"
REVISION = "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e"
MAX_TOKENS = 8192
"""Question and passage together."""

READINGS = VARIANTS
"""``text``: the section alone. ``header``: preceded by its citation and title."""

STAGES = {"text": "scores-text-cited", "header": "scores-header-cited"}
"""The hybrids the passages come from (``rag.eval.run_hybrid``), by what was embedded."""


@dataclass(frozen=True)
class Pair:
    question: str
    text: str


def key(question: str, text: str, model: str = MODEL, revision: str = REVISION) -> str:
    """Fingerprint of a pair and the model that reads it. ``worker.py`` computes it too."""
    content = json.dumps([model, revision, question, text])
    return hashlib.sha256(content.encode("utf-8")).hexdigest()[:32]
