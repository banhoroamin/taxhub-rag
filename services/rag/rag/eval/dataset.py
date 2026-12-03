"""Golden dataset loading and validation."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

CASE_TYPES = {"answerable", "exact_ref", "multi_hop", "false_premise", "out_of_corpus", "injection"}
BEHAVIOURS = {"answer", "correct_premise", "refuse"}
REGISTERS = {"colloquial", "formal"}


@dataclass(frozen=True)
class Case:
    id: str
    type: str
    register: str
    question: str
    expected_behavior: str
    expected_docs: tuple[str, ...]
    expected_spans: tuple[str, ...]
    key_facts: tuple[str, ...]
    reviewed: bool
    notes: str

    @property
    def has_relevant_docs(self) -> bool:
        return bool(self.expected_docs)


class DatasetError(ValueError):
    pass


def _case_from_json(raw: dict[str, Any], line: int) -> Case:
    try:
        case = Case(
            id=raw["id"],
            type=raw["type"],
            register=raw["register"],
            question=raw["question"],
            expected_behavior=raw["expected_behavior"],
            expected_docs=tuple(raw["expected_docs"]),
            expected_spans=tuple(raw["expected_spans"]),
            key_facts=tuple(raw["key_facts"]),
            reviewed=bool(raw["reviewed"]),
            notes=raw.get("notes", ""),
        )
    except KeyError as missing:
        raise DatasetError(f"line {line}: missing field {missing}") from None

    problems: list[str] = []
    if case.type not in CASE_TYPES:
        problems.append(f"unknown type {case.type!r}")
    if case.expected_behavior not in BEHAVIOURS:
        problems.append(f"unknown expected_behavior {case.expected_behavior!r}")
    if case.register not in REGISTERS:
        problems.append(f"unknown register {case.register!r}")
    if case.expected_behavior == "refuse" and case.expected_docs:
        problems.append("a refusal case cannot have expected_docs")
    if case.expected_behavior != "refuse" and not case.expected_docs:
        problems.append("a non-refusal case needs at least one expected_doc")
    for span in case.expected_spans:
        if span.split("#", 1)[0] not in case.expected_docs:
            problems.append(f"span {span!r} does not belong to any expected_doc")
    if problems:
        raise DatasetError(f"line {line} ({case.id}): " + "; ".join(problems))
    return case


def load_cases(path: Path, known_doc_ids: set[str] | None = None) -> list[Case]:
    """Load and validate the golden dataset; `known_doc_ids` checks ids against the corpus."""
    cases: list[Case] = []
    seen: set[str] = set()
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        case = _case_from_json(json.loads(line), line_no)
        if case.id in seen:
            raise DatasetError(f"line {line_no}: duplicate id {case.id}")
        seen.add(case.id)
        if known_doc_ids is not None:
            unknown = set(case.expected_docs) - known_doc_ids
            if unknown:
                raise DatasetError(f"{case.id}: unknown document ids {sorted(unknown)}")
        cases.append(case)
    return cases


def load_corpus_ids(corpus_json: Path) -> set[str]:
    data = json.loads(corpus_json.read_text(encoding="utf-8"))
    return {chunk["id"] for chunk in data["chunks"]}
