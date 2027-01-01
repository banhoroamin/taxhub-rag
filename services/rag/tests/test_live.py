"""The ranking in use, on models that answer live, and what is left when they do not."""

from __future__ import annotations

from collections.abc import Sequence, Set
from pathlib import Path

import numpy as np
import pytest
from numpy.typing import NDArray

from rag.domain import DOMAINS_DIR, VISIBLE_TO, load_pack
from rag.embed.store import Vector, load_store
from rag.eval.dataset import load_cases
from rag.eval.run_bm25 import build_index
from rag.eval.run_dense import vector_of
from rag.eval.run_hybrid import hybrid_index
from rag.eval.run_rerank import CANDIDATES, reranked_search
from rag.models.pause import PAUSE
from rag.models.remote import InputRefused, ModelError
from rag.rerank.inputs import STAGES, Pair
from rag.rerank.store import load_scores, score_of
from rag.retrieval.dense import DenseHit
from rag.retrieval.live import LiveSearch, load_search
from rag.retrieval.rerank import DEPTH

PACK = load_pack(DOMAINS_DIR / "steuer")
CASES = load_cases(PACK.golden_set)
assert PACK.embeddings_dir and PACK.rerank_dir
VECTORS, SCORES = load_store(PACK.embeddings_dir), load_scores(PACK.rerank_dir).scores
LEXICAL, CHUNKS = build_index(PACK)
TEXTS = {c.id: c for c in CHUNKS}
QUESTION = CASES[0].question


class Embedder:
    """The stored vectors, as if the model had just computed them."""

    def __init__(self) -> None:
        self.error: Exception | None = None
        self.calls = 0

    def embed(self, question: str) -> Vector:
        self.calls += 1
        if self.error:
            raise self.error
        return vector_of(VECTORS, question, question)

    def ready(self) -> bool:
        return self.error is None


class Reranker:
    def __init__(self) -> None:
        self.error: Exception | None = None
        self.calls = 0
        self.read: list[str] = []

    def score(self, question: str, texts: Sequence[str]) -> list[float]:
        self.calls += 1
        self.read = list(texts)
        if self.error:
            raise self.error
        return [score_of(SCORES, Pair(question, text)) for text in texts]

    def ready(self) -> bool:
        return self.error is None


class Clock:
    now = 1000.0

    def __call__(self) -> float:
        return self.now


class BrokenStore:
    def search(
        self, question: NDArray[np.float32], visible: Set[str], top: int = 25
    ) -> list[DenseHit]:
        raise RuntimeError("the collection is gone")


@pytest.fixture(scope="module")
def chroma(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return tmp_path_factory.mktemp("chroma")


@pytest.fixture
def parts(chroma: Path) -> tuple[LiveSearch, Embedder, Reranker, Clock]:
    embedder, reranker, clock = Embedder(), Reranker(), Clock()
    return load_search(PACK, embedder, reranker, chroma, clock), embedder, reranker, clock


type Parts = tuple[LiveSearch, Embedder, Reranker, Clock]


def test_it_ranks_like_the_one_that_was_measured(parts: Parts) -> None:
    """Through Chroma and the interfaces, the passages and their order are those of Phase 2."""
    candidate = CANDIDATES["header-header-averaged-cited"]
    index = hybrid_index(STAGES[candidate.stage], LEXICAL, CHUNKS, VECTORS)
    measured = reranked_search(candidate, index, VECTORS, SCORES)
    for case in CASES:
        found = parts[0].search(case.question, case.audience)
        expected = measured(case.question, case.audience)
        assert found.mode == "full"
        assert [h.chunk.id for h in found.hits] == [h.chunk.id for h in expected], case.id


def test_without_the_reranker_the_hybrid_stays(parts: Parts) -> None:
    search, _, reranker, _ = parts
    reranker.error = ModelError("down")
    found = search.search(QUESTION, "client")
    assert found.mode == "hybrid"
    assert [h.place for h in found.hits] == list(range(1, DEPTH + 1))
    assert all(h.score is None for h in found.hits)


def bm25_ids(question: str, audience: str) -> list[str]:
    return [h.chunk.id for h in LEXICAL.search(question, VISIBLE_TO[audience], DEPTH)]


def test_without_a_vector_bm25_answers_alone(parts: Parts) -> None:
    search, embedder, reranker, _ = parts
    embedder.error = ModelError("down")
    found = search.search(QUESTION, "client")
    assert found.mode == "bm25"
    assert [h.chunk.id for h in found.hits] == bm25_ids(QUESTION, "client")
    first = found.hits[0].hybrid
    assert first.lexical is not None and first.lexical.hit.terms and first.dense is None
    assert reranker.calls == 0


@pytest.mark.parametrize("store", [None, BrokenStore()])
def test_without_the_vector_store_bm25_answers_alone(store: BrokenStore | None) -> None:
    found = LiveSearch(LEXICAL, store, Embedder(), Reranker()).search(QUESTION, "client")
    assert found.mode == "bm25"
    assert [h.chunk.id for h in found.hits] == bm25_ids(QUESTION, "client")


def test_missing_vectors_leave_bm25(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("rag.retrieval.live.load_store", lambda _: {})
    search = load_search(PACK, Embedder(), Reranker(), tmp_path)
    assert search.search(QUESTION, "client").mode == "bm25"
    assert not search.state()["vector_store"]


def test_a_model_that_failed_is_left_alone_for_a_while(parts: Parts) -> None:
    search, embedder, _, clock = parts
    embedder.error = ModelError("down")
    search.search(QUESTION, "client")
    embedder.error = None  # it is back, but the pause is not over
    clock.now += PAUSE - 1
    assert search.search(QUESTION, "client").mode == "bm25"
    assert embedder.calls == 1
    clock.now += 1
    assert search.search(QUESTION, "client").mode == "full"


def test_one_failing_model_does_not_pause_the_other(parts: Parts) -> None:
    search, embedder, reranker, _ = parts
    reranker.error = ModelError("down")
    search.search(QUESTION, "client")
    assert search.search(QUESTION, "client").mode == "hybrid"
    assert (embedder.calls, reranker.calls) == (2, 1)


def test_one_question_that_is_too_long_does_not_stop_the_model_for_others(parts: Parts) -> None:
    search, embedder, reranker, _ = parts
    embedder.error = InputRefused("too long")
    assert search.search(QUESTION, "client").mode == "bm25"
    embedder.error = None
    reranker.error = InputRefused("too long")
    assert search.search(QUESTION, "client").mode == "hybrid"
    reranker.error = None
    assert search.search(QUESTION, "client").mode == "full"


@pytest.mark.parametrize("mode", ["full", "hybrid", "bm25"])
def test_a_client_never_gets_an_internal_passage(parts: Parts, mode: str) -> None:
    search, embedder, reranker, clock = parts
    reranker.error = ModelError("down") if mode == "hybrid" else None
    embedder.error = ModelError("down") if mode == "bm25" else None
    internal = {c.text for c in CHUNKS if c.visibility == "internal"}
    assert internal
    for case in CASES:
        if mode == "full" and case.audience != "client":
            continue  # its scores are stored for the staff's passages only
        clock.now += PAUSE
        found = search.search(case.question, "client")
        assert found.mode == mode
        assert all(h.chunk.visibility == "public" for h in found.hits), case.id
        assert not [t for t in reranker.read if any(i in t for i in internal)], case.id


def test_an_unknown_audience_sees_nothing(parts: Parts) -> None:
    with pytest.raises(KeyError):
        parts[0].search(QUESTION, "admin")


def test_a_question_without_known_words_is_no_failure(parts: Parts) -> None:
    search, embedder, _, _ = parts
    embedder.error = ModelError("down")
    found = search.search("xqzv", "client")
    assert (found.mode, found.hits) == ("bm25", [])


def test_the_state_says_what_works(parts: Parts) -> None:
    search, _, reranker, _ = parts
    assert search.state() == {"vector_store": True, "embedder": True, "reranker": True}
    reranker.error = ModelError("down")
    assert search.state()["reranker"] is False
