"""The numbers retrievers are compared by, in one place for every check.

Counts are questions with the right passage first. *MRR* (mean reciprocal rank) also rewards second
places: 1 for first, 1/2 for second, and so on. *Recall@k* is the share of a question's expected
paragraphs found among the first k, averaged over the questions.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from statistics import mean

from rag.eval.dataset import Case
from rag.eval.metrics import collapse_to_documents, recall_at_k
from rag.eval.probe_references import EXACT_REF
from rag.eval.retrieval import APP_CANDIDATES, score_case, span_metrics
from rag.ingest.chunking import Chunk

FEWER = 6
"""What a reranker may allow instead of the app's 12 passages."""

type Search = Callable[[str, str], list[Chunk]]
"""Passages, best first, for a question and an audience."""


@dataclass(frozen=True)
class Result:
    name: str
    exact_ref: int
    """``exact_ref`` golden cases with the right document first."""
    probe_documents: int
    probe_sections: int
    """Probe questions with the right document, and the right Absatz, first."""
    paragraphs: int
    """Golden cases with an expected paragraph first."""
    mrr: float
    """Of the expected paragraphs."""
    named: int = 0
    """Golden cases with the section named ("§ 19 UStG") and an expected paragraph first."""
    documents: int = 0
    """Golden cases with an expected document first."""
    recall5: float = 0
    recall6: float = 0
    recall12: float = 0
    found6: int = 0
    """Expected paragraphs among the first 6, counted over all golden cases."""
    found12: int = 0
    chars6: float = 0
    chars12: float = 0


def measure(
    name: str,
    search: Search,
    cases: Sequence[Case],
    probe: Sequence[tuple[Chunk, str]],
    named: Sequence[tuple[Case, str]],
) -> Result:
    graded = [case for case in cases if case.has_relevant_docs]
    found = {case.id: search(case.question, case.audience) for case in graded}
    ids = {id: [chunk.id for chunk in chunks] for id, chunks in found.items()}
    documents = {c.id: score_case(c, collapse_to_documents(ids[c.id])) for c in graded}
    spanned = [case for case in graded if case.expected_spans]
    spans = [span_metrics(case, ids[case.id]) for case in spanned]
    first = [(wanted, search(question, "client")[0]) for wanted, question in probe]

    def recall(k: int) -> float:
        return mean(recall_at_k(ids[c.id], set(c.expected_spans), k) for c in spanned)

    def found_within(k: int) -> int:
        return sum(len(set(case.expected_spans) & set(ids[case.id][:k])) for case in spanned)

    def chars(k: int) -> float:
        return mean(sum(len(chunk.text) for chunk in found[case.id][:k]) for case in graded)

    return Result(
        name,
        exact_ref=int(sum(documents[c.id]["Hit@1"] for c in graded if c.type == EXACT_REF)),
        probe_documents=sum(want.document_id == got.document_id for want, got in first),
        probe_sections=sum(want.id == got.id for want, got in first),
        paragraphs=int(sum(span["Hit@1"] for span in spans)),
        mrr=mean(span["MRR"] for span in spans),
        named=sum(search(text, case.audience)[0].id in case.expected_spans for case, text in named),
        documents=int(sum(m["Hit@1"] for m in documents.values())),
        recall5=recall(5),
        recall6=recall(FEWER),
        recall12=recall(APP_CANDIDATES),
        found6=found_within(FEWER),
        found12=found_within(APP_CANDIDATES),
        chars6=chars(FEWER),
        chars12=chars(APP_CANDIDATES),
    )


def first_places(search: Search, cases: Sequence[Case]) -> dict[str, tuple[bool, bool]]:
    """For each answerable case: is the right document first, and the right paragraph?"""
    places = {}
    for case in cases:
        if case.has_relevant_docs:
            best = search(case.question, case.audience)[0]
            places[case.id] = (
                best.document_id in case.expected_docs,
                best.id in case.expected_spans,
            )
    return places
