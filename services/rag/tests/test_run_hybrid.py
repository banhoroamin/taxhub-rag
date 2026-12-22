"""The fusion candidates over the golden set, from the committed vectors."""

from __future__ import annotations

import pytest

from rag.domain import DOMAINS_DIR, load_pack
from rag.embed.store import load_store
from rag.eval.dataset import load_cases
from rag.eval.run_bm25 import build_index
from rag.eval.run_hybrid import CANDIDATES, hybrid_index, hybrid_run

PACK = load_pack(DOMAINS_DIR / "steuer")
LEXICAL, CHUNKS = build_index(PACK)
CASES = load_cases(PACK.golden_set)


def test_the_candidates_go_from_the_simplest() -> None:
    plain = ["rrf-text", "rrf-header", "scores-text", "scores-header"]
    assert list(CANDIDATES) == plain + [f"{name}-cited" for name in plain]


@pytest.mark.parametrize("name", CANDIDATES)
def test_no_client_question_finds_an_internal_passage(name: str) -> None:
    assert PACK.embeddings_dir is not None
    vectors = load_store(PACK.embeddings_dir)
    run = hybrid_run(name, hybrid_index(name, LEXICAL, CHUNKS, vectors), CHUNKS, CASES, vectors)
    assert run["system"] == f"hybrid-{name}" and run["audience_filter"] is True
    internal = {chunk.id for chunk in CHUNKS if chunk.visibility == "internal"}
    for case in CASES:
        found = {hit["id"] for hit in run["results"][case.id]}
        assert len(found) == 25
        if case.audience == "client":
            assert not found & internal, case.id
