"""What the language model is asked to rewrite, and the key its answer is found by.

A language model may word the same answer differently each time, even with every source of chance
switched off. So each answer is kept, under a *key*: a fingerprint of the model, its exact version,
the prompt and the question. A changed prompt or question can never get an old text.
"""

from __future__ import annotations

import hashlib
import json
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from rag.domain import PackError

TECHNIQUES: Mapping[str, int] = {"legal": 1, "hyde": 1, "multi": 3}
"""How many texts each asks for (:mod:`rag.retrieval.rewriting` says what they are), from the
simplest."""

MAINTAINED: tuple[str, ...] = ()
"""The techniques whose vectors and scores ``make embed`` and ``make rerank`` keep up to date.
Empty: none was worth it (ADR 0016), and a rejected experiment should not cost work at every change
of the corpus. To measure again, name all of ``TECHNIQUES`` here, then
``make rewrite embed rerank``."""

MAX_CHARACTERS = 1200
"""Of one text. A longer one is not a question, nor a paragraph."""

PROMPTS = "prompts.toml"


@dataclass(frozen=True)
class Model:
    name: str
    """As the program that runs it calls it: ``name:size``."""
    digest: str
    """Fingerprint of the model's files. The same name can get other files later."""


MODEL = Model("ministral-3:8b", "1922accd5827ebe6829e536369195db25eaf664528dc66206d646ea3bb386b71")
"""Chosen on twelve invented questions (eval/reports/2026-12-23-rewrite-model-trial.md)."""


@dataclass(frozen=True)
class Request:
    technique: str
    prompt: str
    question: str


def key(request: Request, model: Model) -> str:
    """``worker.py`` computes it too."""
    content = json.dumps(
        [model.name, model.digest, request.technique, request.prompt, request.question]
    )
    return hashlib.sha256(content.encode("utf-8")).hexdigest()[:32]


def load_prompts(directory: Path) -> dict[str, str]:
    """The pack's instructions to the model, one per technique. They are domain knowledge."""
    path = directory / PROMPTS
    prompts = tomllib.loads(path.read_text(encoding="utf-8"))
    if prompts.keys() != TECHNIQUES.keys():
        raise PackError(f"{path}: needs exactly one prompt for each of {', '.join(TECHNIQUES)}")
    return {name: prompts[name].strip() for name in TECHNIQUES}


def usable(raw: str, technique: str) -> list[str] | None:
    """The texts of an answer, or ``None`` if it is not what was asked for.

    A question whose answer is unusable is searched as it is, as if there were no model.
    """
    try:
        answer = json.loads(raw)
    except json.JSONDecodeError:
        return None
    texts = answer.get("texts") if isinstance(answer, dict) else None
    if not isinstance(texts, list) or len(texts) != TECHNIQUES[technique]:
        return None
    if not all(isinstance(text, str) and len(text.strip()) > 0 for text in texts):
        return None
    stripped = [text.strip() for text in texts]
    return stripped if max(map(len, stripped)) <= MAX_CHARACTERS else None
