"""Fusion of two rankings, on lists small enough to work out by hand."""

from __future__ import annotations

from collections.abc import Set

import numpy as np
import pytest
from numpy.typing import NDArray

from rag.domain import INTERNAL, PUBLIC, TokenizerRules
from rag.ingest.chunking import Chunk
from rag.lang import Language
from rag.retrieval.bm25 import BM25Index, Hit
from rag.retrieval.dense import DenseHit, DenseIndex
from rag.retrieval.hybrid import DEPTH, Fuse, HybridHit, HybridIndex, citing, rrf, scores
from rag.retrieval.tokenizer import Tokenizer

BOTH = pytest.mark.parametrize("fuse", [rrf, scores])
QUESTION = np.array([1, 0], dtype=np.float32)


def chunk(id: str, text: str = "", visibility: str = PUBLIC) -> Chunk:
    return Chunk(
        id=id,
        document_id=id,
        section=None,
        tier="rule",
        work="",
        citation="",
        title="",
        heading=None,
        source_url="",
        version=None,
        aliases=(),
        text=text,
        char_span=(0, len(text)),
        visibility=visibility,
    )


def lexical(**found: float) -> list[Hit]:
    return [Hit(chunk(id), score, {"word": score}) for id, score in found.items()]


def dense(**found: float) -> list[DenseHit]:
    return [DenseHit(chunk(id), score) for id, score in found.items()]


def ids(hits: list[HybridHit]) -> list[str]:
    return [hit.chunk.id for hit in hits]


LEXICAL = lexical(a=10, b=6, c=2)
DENSE = dense(c=0.9, a=0.5, d=0.4)


def test_rrf_adds_one_over_sixty_plus_rank() -> None:
    hits = rrf(LEXICAL, DENSE)
    assert ids(hits) == ["a", "c", "b", "d"]
    expected = [1 / 61 + 1 / 62, 1 / 63 + 1 / 61, 1 / 62, 1 / 63]
    assert [hit.score for hit in hits] == pytest.approx(expected)


def test_scores_are_stretched_then_averaged() -> None:
    hits = scores(LEXICAL, DENSE)
    assert ids(hits) == ["a", "c", "b", "d"]
    assert [hit.score for hit in hits] == pytest.approx([0.6, 0.5, 0.25, 0])


@BOTH
def test_a_hit_says_what_each_leg_found(fuse: Fuse) -> None:
    by_id = {hit.chunk.id: hit for hit in fuse(LEXICAL, DENSE)}
    a, d = by_id["a"], by_id["d"]
    assert a.lexical is not None and a.dense is not None
    assert (a.lexical.rank, a.dense.rank) == (1, 2)
    assert isinstance(a.lexical.hit, Hit) and a.lexical.hit.terms == {"word": 10}
    assert a.dense.hit.score == 0.5
    assert d.lexical is None and d.dense is not None and d.dense.rank == 3


@BOTH
def test_an_empty_leg_keeps_the_other_order(fuse: Fuse) -> None:
    assert ids(fuse([], DENSE)) == ["c", "a", "d"]
    assert ids(fuse(LEXICAL, [])) == ["a", "b", "c"]
    assert fuse([], []) == []


def test_equal_scores_in_a_leg_count_in_full() -> None:
    assert [hit.score for hit in scores(lexical(a=3), [])] == [0.5]
    assert [hit.score for hit in scores([], dense(a=0.4, b=0.4))] == [0.5, 0.5]


def test_ties_keep_bm25_first() -> None:
    assert ids(rrf(lexical(x=1), dense(y=1))) == ["x", "y"]


def cited(*tokens: str) -> list[Hit]:
    best = Hit(chunk("law"), 9, dict.fromkeys(tokens, 1.0))
    return [best, *lexical(other=8, last=1)]


@BOTH
def test_a_cited_paragraph_comes_first(fuse: Fuse) -> None:
    meaning = dense(other=0.9, more=0.5, law=0.1)
    assert ids(fuse(cited("para:19"), meaning))[0] == "other"
    plain, hits = fuse(cited("para:19"), meaning), citing(fuse)(cited("para:19"), meaning)
    assert ids(hits) == ["law", *(id for id in ids(plain) if id != "law")]
    assert [hit.cited for hit in hits] == [True, False, False, False]


@BOTH
def test_without_a_matched_reference_nothing_moves(fuse: Fuse) -> None:
    meaning = dense(other=0.9, more=0.5, law=0.1)
    assert citing(fuse)(cited("word"), meaning) == fuse(cited("word"), meaning)
    assert citing(fuse)([], meaning) == fuse([], meaning)


def bm25(chunks: list[Chunk]) -> BM25Index:
    return BM25Index(chunks, Tokenizer(TokenizerRules(language=Language(stopwords=("the",)))))


def test_each_leg_is_asked_for_fifty_and_the_caller_gets_top() -> None:
    chunks = [chunk(f"c{i}", "tax") for i in range(60)]
    asked: list[tuple[Set[str], int]] = []

    class Recorder:
        def search(
            self, question: NDArray[np.float32], visible: Set[str], top: int = 25
        ) -> list[DenseHit]:
            asked.append((visible, top))
            return []

    index = HybridIndex(bm25(chunks), Recorder(), rrf)
    assert len(index.search("tax", QUESTION, {PUBLIC})) == 25
    assert len(index.search("tax", QUESTION, {PUBLIC}, 100)) == DEPTH == 50
    assert asked == [({PUBLIC}, 50)] * 2


@BOTH
def test_hidden_passages_change_nothing(fuse: Fuse) -> None:
    seen = [chunk("a", "tax return"), chunk("b", "tax office")]
    rows = [[0.6, 0.8], [0.8, 0.6]]
    hidden = chunk("secret", "tax", INTERNAL)  # the best passage for both legs

    def search(chunks: list[Chunk], vectors: list[list[float]]) -> list[HybridHit]:
        dense_index = DenseIndex(chunks, np.array(vectors, dtype=np.float32))
        return HybridIndex(bm25(chunks), dense_index, fuse).search("tax", QUESTION, {PUBLIC})

    with_hidden, without = search([hidden, *seen], [[1, 0], *rows]), search(seen, rows)
    assert ids(with_hidden) == ids(without)
    assert [hit.score for hit in with_hidden] == pytest.approx([hit.score for hit in without])


def test_a_question_without_a_known_word_still_gets_the_dense_ranking() -> None:
    chunks = [chunk("a", "tax"), chunk("b", "office")]
    vectors = DenseIndex(chunks, np.array([[0, 1], [1, 0]], dtype=np.float32))
    assert ids(HybridIndex(bm25(chunks), vectors, scores).search("xyz", QUESTION, {PUBLIC})) == [
        "b",
        "a",
    ]
