"""The questions whose answer spans a reference. The owner reviews them, so that is not tested."""

from __future__ import annotations

from rag.domain import PUBLIC
from rag.eval.dataset import load_cases
from rag.eval.rewrite_trial import shares_wording
from rag.retrieval.tokenizer import REFERENCE, Tokenizer
from tests.test_graph import CHUNKS, GRAPH, PACK

BY_ID = {chunk.id: chunk for chunk in CHUNKS}
GOLDEN = load_cases(PACK.golden_set)
LINKED = load_cases(
    PACK.golden_set.with_name("linked.jsonl"),
    known_doc_ids={chunk.document_id for chunk in CHUNKS},
    known_span_ids=set(BY_ID),
)


def test_six_within_a_document_and_six_between_two() -> None:
    assert [case.id for case in LINKED] == [f"l{n:02}" for n in range(1, 13)]
    assert [len(case.expected_docs) for case in LINKED] == [1] * 6 + [2] * 6


def test_each_expects_the_two_ends_of_a_link_that_a_client_may_see() -> None:
    joined = {frozenset((link.source, link.target)) for link in GRAPH.links}
    for case in LINKED:
        assert (case.type, case.audience) == ("multi_hop", "client"), case.id
        assert len(case.expected_spans) == 2, case.id
        assert frozenset(case.expected_spans) in joined, case.id
        assert all(BY_ID[span].visibility == PUBLIC for span in case.expected_spans), case.id
        assert not any(set(case.expected_spans) <= set(g.expected_spans) for g in GOLDEN), case.id


def test_key_facts_are_quoted_and_each_end_has_one() -> None:
    for case in LINKED:
        texts = [" ".join(BY_ID[span].text.split()) for span in case.expected_spans]
        for fact in case.key_facts:
            assert any(fact in text for text in texts), f"{case.id}: {fact}"
        for span, text in zip(case.expected_spans, texts, strict=True):
            assert any(fact in text for fact in case.key_facts), f"{case.id}: none from {span}"


def test_no_question_names_a_paragraph_or_repeats_a_golden_one() -> None:
    assert PACK.tokenizer is not None
    tokenizer = Tokenizer(PACK.tokenizer)
    for case in LINKED:
        assert not any(t.startswith(REFERENCE) for t in tokenizer.tokenize(case.question)), case.id
        assert not [g.id for g in GOLDEN if shares_wording(case.question, g.question)], case.id
