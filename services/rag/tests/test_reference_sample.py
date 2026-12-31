"""Which links questions are written for."""

from __future__ import annotations

from dataclasses import replace

from rag.domain import PUBLIC
from rag.eval.dataset import load_cases
from rag.eval.reference_sample import drawn
from rag.retrieval.graph import Link, ReferenceGraph
from tests.test_graph import CHUNKS, GRAPH, PACK

CASES = load_cases(PACK.golden_set)
BY_ID = {chunk.id: chunk for chunk in CHUNKS}


def test_the_draw_is_repeatable_and_split_by_document() -> None:
    inside, between = drawn(GRAPH, BY_ID, CASES, seed=1)
    assert (inside, between) == drawn(GRAPH, BY_ID, CASES, seed=1)
    assert (inside, between) != drawn(GRAPH, BY_ID, CASES, seed=2)
    assert all(BY_ID[k.source].document_id == BY_ID[k.target].document_id for k in inside)
    assert all(BY_ID[k.source].document_id != BY_ID[k.target].document_id for k in between)


def test_only_public_pairs_that_no_golden_question_expects_and_each_once() -> None:
    links = [link for kind in drawn(GRAPH, BY_ID, CASES, seed=1) for link in kind]
    pairs = [frozenset((link.source, link.target)) for link in links]
    assert len(pairs) == len(set(pairs)) > 100
    assert all(BY_ID[id].visibility == PUBLIC for pair in pairs for id in pair)
    assert not any(pair <= set(case.expected_spans) for pair in pairs for case in CASES)


def test_a_link_in_both_directions_counts_once() -> None:
    a, b = "UStG-14a#abs1", "UStG-14a#abs5"
    graph = ReferenceGraph((Link(a, b, "Absatz 5"), Link(b, a, "Absatz 1")))
    inside, between = drawn(graph, BY_ID, [], seed=1)
    assert (len(inside), between) == (1, [])
    hidden = BY_ID | {a: replace(BY_ID[a], visibility="internal")}
    assert drawn(graph, hidden, [], seed=1) == ([], [])
