"""On the real corpus: same ranking as the app's BM25, and nothing internal for a client.

``fixtures/rankings-ts.json`` is what ``apps/web/lib/bm25.ts`` returns for every golden question
(``npm run export:parity``; CI checks that it is current).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from rag.domain import DOMAINS_DIR, INTERNAL, PUBLIC, VISIBLE_TO, load_pack
from rag.eval.dataset import Case, load_cases
from rag.ingest.chunking import chunk_corpus
from rag.ingest.markdown import read_corpus
from rag.retrieval.bm25 import BM25Index
from rag.retrieval.tokenizer import Tokenizer

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "rankings-ts.json"
PACK = load_pack(DOMAINS_DIR / "steuer")


@pytest.fixture(scope="module")
def index() -> BM25Index:
    assert PACK.tokenizer is not None
    return BM25Index(chunk_corpus(read_corpus(PACK), PACK), Tokenizer(PACK.tokenizer))


@pytest.fixture(scope="module")
def cases() -> list[Case]:
    return load_cases(PACK.golden_set)


def test_rankings_match_typescript(index: BM25Index, cases: list[Case]) -> None:
    ts = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert list(ts["rankings"]) == [case.id for case in cases]

    for case in cases:
        hits = index.search(case.question, {PUBLIC, INTERNAL}, top=ts["top"])
        expected = ts["rankings"][case.id]
        assert [h.chunk.id for h in hits] == [id for id, _ in expected], case.id
        assert [h.score for h in hits] == pytest.approx([s for _, s in expected], abs=1e-9), case.id


def test_a_client_never_gets_an_internal_passage(index: BM25Index, cases: list[Case]) -> None:
    """Phase 2 exit criterion, for this leg. Everything that scores is checked, not a top k."""
    clients = [case for case in cases if case.audience == "client"]
    assert any(
        h.chunk.visibility == INTERNAL
        for case in clients
        for h in index.search(case.question, VISIBLE_TO["staff"])
    ), "without the filter there is something to leak"

    for case in clients:
        hits = index.search(case.question, VISIBLE_TO["client"], top=10_000)
        assert {h.chunk.visibility for h in hits} <= {PUBLIC}, case.id


def test_the_filter_only_removes(index: BM25Index, cases: list[Case]) -> None:
    """Public passages keep their score and order: statistics come from the whole index."""
    for case in cases:
        everything = index.search(case.question, VISIBLE_TO["staff"], top=10_000)
        public = index.search(case.question, VISIBLE_TO["client"], top=10_000)
        assert public == [h for h in everything if h.chunk.visibility == PUBLIC], case.id
