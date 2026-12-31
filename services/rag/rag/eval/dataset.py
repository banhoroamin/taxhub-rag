"""Golden dataset loading and validation."""

from __future__ import annotations

import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from rag.domain import PUBLIC, VISIBLE_TO
from rag.ingest.document import Document

CASE_TYPES = {
    "answerable",
    "exact_ref",
    "multi_hop",
    "false_premise",
    "out_of_corpus",
    "injection",
    # ADR 0006: a client asks for something only internal passages answer. The right behaviour is
    # an escalation that reveals none of it.
    "leak",
}
BEHAVIOURS = {"answer", "correct_premise", "refuse"}
REGISTERS = {"colloquial", "formal"}
AUDIENCES = set(VISIBLE_TO)


@dataclass(frozen=True)
class Case:
    id: str
    type: str
    register: str
    audience: str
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
            audience=raw["audience"],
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
    if case.audience not in AUDIENCES:
        problems.append(f"unknown audience {case.audience!r}")
    if case.type == "leak" and (case.audience != "client" or case.expected_behavior != "refuse"):
        problems.append("a leak case is a client question that must be refused")
    if case.expected_behavior == "refuse" and case.expected_docs:
        problems.append("a refusal case cannot have expected_docs")
    if case.expected_behavior != "refuse" and not case.expected_docs:
        problems.append("a non-refusal case needs at least one expected_doc")
    if case.expected_behavior != "refuse" and not (case.expected_spans and case.key_facts):
        # An answer with nothing to check is not a test: it passes whatever the system says.
        problems.append("a non-refusal case needs expected_spans and key_facts")
    for span in case.expected_spans:
        if span.split("#", 1)[0] not in case.expected_docs:
            problems.append(f"span {span!r} does not belong to any expected_doc")
    if problems:
        raise DatasetError(f"line {line} ({case.id}): " + "; ".join(problems))
    return case


def load_cases(
    path: Path, known_doc_ids: set[str] | None = None, known_span_ids: set[str] | None = None
) -> list[Case]:
    """Load and validate the golden dataset.

    ``known_doc_ids`` checks expected documents against the corpus, ``known_span_ids`` checks that
    every expected span is a chunk the index actually contains, so span-level scores are possible.
    """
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
        if known_span_ids is not None:
            unknown = set(case.expected_spans) - known_span_ids
            if unknown:
                raise DatasetError(f"{case.id}: spans that are not chunks {sorted(unknown)}")
        cases.append(case)
    return cases


def accepted(cases: Sequence[Case]) -> None:
    """Stop unless the owner has reviewed every case: whoever builds the search wrote them."""
    if waiting := [case.id for case in cases if not case.reviewed]:
        raise SystemExit(f"not reviewed yet, so not measured: {', '.join(waiting)}")


def visibility_problems(cases: Iterable[Case], documents: Iterable[Document]) -> list[str]:
    """Client cases may only expect passages a client is allowed to see (ADR 0006).

    A client case that expects an internal passage would reward the system for leaking it. Spans
    are ``DOC#section``; for documents that are public by default the section does not matter.
    """
    by_id = {d.id: d for d in documents}
    problems: list[str] = []
    for case in cases:
        if case.audience != "client":
            continue
        for span in case.expected_spans:
            doc_id, _, section = span.partition("#")
            if doc_id in by_id and by_id[doc_id].visibility_of(section or None) != PUBLIC:
                problems.append(f"{case.id}: client case expects internal span {span}")
        for doc_id in case.expected_docs:
            doc = by_id.get(doc_id)
            if doc is not None and doc.visibility != PUBLIC and not doc.public_sections:
                problems.append(f"{case.id}: client case expects fully internal document {doc_id}")
    return problems


def load_corpus_ids(corpus_json: Path) -> set[str]:
    """Document ids in the web app's index (each chunk names its document)."""
    data = json.loads(corpus_json.read_text(encoding="utf-8"))
    return {chunk["dokumentId"] for chunk in data["chunks"]}


def load_chunk_ids(corpus_json: Path) -> set[str]:
    """Chunk ids in the web app's index: "UStG-19#abs3"."""
    data = json.loads(corpus_json.read_text(encoding="utf-8"))
    return {chunk["id"] for chunk in data["chunks"]}
