"""Choose the model that rewrites questions, on twelve questions made up for it.

Choosing on the golden set would test twice as many candidates there, and the best of many looks
good by chance. These twelve were written before either model had seen them, and the prompts are
adjusted on them alone (docs/superpowers/specs/2026-12-23-query-transformation-design.md).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
TRIAL_SET = REPO_ROOT / "eval" / "datasets" / "rewrite-trial.jsonl"


@dataclass(frozen=True)
class TrialCase:
    id: str
    question: str
    expected_spans: tuple[str, ...]
    """Public passages; any of them answers the question."""


def load_trial(path: Path) -> list[TrialCase]:
    lines = path.read_text(encoding="utf-8").splitlines()
    rows = [json.loads(line) for line in lines if line.strip()]
    return [TrialCase(row["id"], row["question"], tuple(row["expected_spans"])) for row in rows]


def shares_wording(a: str, b: str, words: int = 5) -> bool:
    """Do both contain the same ``words`` words in a row, whatever case and punctuation?"""

    def runs(text: str) -> set[tuple[str, ...]]:
        found = re.findall(r"\w+", text.lower())
        return {tuple(found[i : i + words]) for i in range(len(found) - words + 1)}

    return bool(runs(a) & runs(b))
