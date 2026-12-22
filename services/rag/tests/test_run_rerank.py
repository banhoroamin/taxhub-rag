"""The reranking candidates over the golden set, with invented scores."""

from __future__ import annotations

from collections.abc import Iterator, Mapping

import pytest

from rag.domain import DOMAINS_DIR, load_pack
from rag.embed.store import StoreError, load_store
from rag.eval.dataset import load_cases
from rag.eval.run_bm25 import build_index
from rag.eval.run_hybrid import hybrid_index
from rag.eval.run_rerank import CANDIDATES, rerank_run, reranked_search
from rag.rerank.inputs import STAGES

PACK = load_pack(DOMAINS_DIR / "steuer")
LEXICAL, CHUNKS = build_index(PACK)
CASES = load_cases(PACK.golden_set)


class Invented(Mapping[str, float]):
    """A score for every key, as arbitrary as a fingerprint but always the same."""

    def __getitem__(self, key: str) -> float:
        return int(key[:6], 16) / 1e6

    def __iter__(self) -> Iterator[str]:
        return iter(())

    def __len__(self) -> int:
        return 0


def test_the_candidates_go_from_the_simplest() -> None:
    plain = ["text-text", "text-header", "header-text", "header-header"]
    assert list(CANDIDATES) == [
        name + suffix for suffix in ("", "-cited", "-averaged-cited") for name in plain
    ]


@pytest.mark.parametrize("name", CANDIDATES)
def test_the_best_thirty_are_reordered_and_no_internal_passage_reaches_a_client(name: str) -> None:
    assert PACK.embeddings_dir is not None
    vectors = load_store(PACK.embeddings_dir)
    index = hybrid_index(STAGES[CANDIDATES[name].stage], LEXICAL, CHUNKS, vectors)
    search = reranked_search(CANDIDATES[name], index, vectors, Invented())
    moved = 0
    for case in CASES:
        hits = search(case.question, case.audience)
        assert sorted(hit.place for hit in hits) == list(range(1, 31))
        moved += [hit.place for hit in hits] != list(range(1, 31))
        if case.audience == "client":
            assert all(hit.chunk.visibility == "public" for hit in hits), case.id
    assert moved == len(CASES)
    run = rerank_run(name, search, CHUNKS, CASES[:2])
    assert run["system"] == f"rerank-{name}" and run["audience_filter"] is True
    assert [len(hits) for hits in run["results"].values()] == [25, 25]


def test_a_missing_score_is_an_error_that_names_the_command() -> None:
    assert PACK.embeddings_dir is not None
    vectors = load_store(PACK.embeddings_dir)
    index = hybrid_index(STAGES["text"], LEXICAL, CHUNKS, vectors)
    search = reranked_search(CANDIDATES["text-text"], index, vectors, {})
    with pytest.raises(StoreError, match="make rerank"):
        search(CASES[0].question, CASES[0].audience)
