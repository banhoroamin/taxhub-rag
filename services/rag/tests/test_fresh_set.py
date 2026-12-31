"""The questions written without sight of aliases. The owner reviews them, so that is not tested."""

from __future__ import annotations

from rag.domain import DOMAINS_DIR, load_pack
from rag.eval.dataset import load_cases, visibility_problems
from rag.eval.rewrite_trial import shares_wording
from rag.ingest.chunking import chunk_corpus
from rag.ingest.markdown import read_corpus
from rag.retrieval.tokenizer import REFERENCE, Tokenizer

PACK = load_pack(DOMAINS_DIR / "steuer")
DOCUMENTS = read_corpus(PACK)
BY_ID = {chunk.id: chunk for chunk in chunk_corpus(DOCUMENTS, PACK)}
FRESH = load_cases(
    PACK.golden_set.with_name("fresh.jsonl"),
    known_doc_ids={document.id for document in DOCUMENTS},
    known_span_ids=set(BY_ID),
)


def test_one_question_for_a_passage_of_each_document() -> None:
    """The passage a question was written for is the first one it expects; the notes name it."""
    assert [case.id for case in FRESH] == [f"f{n:02}" for n in range(1, 31)]
    for case in FRESH:
        assert case.notes.startswith(f"Drawn: {case.expected_spans[0]}."), case.id
    written_for = [BY_ID[case.expected_spans[0]].document_id for case in FRESH]
    assert written_for == list(dict.fromkeys(chunk.document_id for chunk in BY_ID.values()))


def test_every_key_fact_is_quoted_and_the_passage_drawn_has_one() -> None:
    for case in FRESH:
        texts = [" ".join(BY_ID[span].text.split()) for span in case.expected_spans]
        for fact in case.key_facts:
            assert any(fact in text for text in texts), f"{case.id}: {fact}"
        assert any(fact in texts[0] for fact in case.key_facts), case.id


def test_client_questions_expect_only_public_passages() -> None:
    assert visibility_problems(FRESH, DOCUMENTS) == []


def test_no_question_names_a_paragraph_or_repeats_a_golden_one() -> None:
    assert PACK.tokenizer is not None
    tokenizer, golden = Tokenizer(PACK.tokenizer), load_cases(PACK.golden_set)
    for case in FRESH:
        assert not any(t.startswith(REFERENCE) for t in tokenizer.tokenize(case.question)), case.id
        assert not [g.id for g in golden if shares_wording(case.question, g.question)], case.id
