"""Fusion of two rankings, on lists small enough to work out by hand."""

from __future__ import annotations

from collections.abc import Set
from dataclasses import replace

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
    assert [hit.matches_reference for hit in hits] == [True, False, False, False]


def law(id: str, document_id: str, score: float, *tokens: str) -> Hit:
    section = replace(chunk(id), document_id=document_id)
    return Hit(section, score, dict.fromkeys(tokens, 1.0))


@BOTH
def test_among_paragraphs_that_match_a_reference_alike_fusion_chooses(fuse: Fuse) -> None:
    """ "§ 19 UStG" without an Absatz matches all of them: BM25 cannot tell which is meant."""
    bm25_hits = [
        law("19-1", "19", 9, "para:19", "a"),
        law("19-2", "19", 8, "para:19", "b"),
        law("20-1", "20", 7, "para:19"),
        law("19-3", "19", 6, "c"),
    ]
    meaning = [DenseHit(hit.chunk, 0.9 - i / 10) for i, hit in enumerate(reversed(bm25_hits))]
    # By meaning: 19-3, 20-1, 19-2, 19-1. Neither another document nor a paragraph without the
    # reference may take the place.
    assert ids(citing(fuse)(bm25_hits, meaning))[0] == best_of(fuse(bm25_hits, meaning))
    # The meaning clearly prefers the second Absatz, although BM25 has it behind the first.
    clear = [DenseHit(bm25_hits[1].chunk, 0.9), *dense(z=0.2), DenseHit(bm25_hits[0].chunk, 0.1)]
    assert ids(citing(fuse)(bm25_hits, clear))[0] == "19-2"


def best_of(hits: list[HybridHit]) -> str:
    return next(id for id in ids(hits) if id in {"19-1", "19-2"})


@BOTH
def test_the_exact_absatz_beats_its_neighbours(fuse: Fuse) -> None:
    bm25_hits = [
        law("19-3", "19", 9, "para:19", "para:19:3"),
        law("19-2", "19", 8.9, "para:19"),
        law("x", "x", 1, "word"),
    ]
    meaning = [DenseHit(bm25_hits[1].chunk, 0.9), DenseHit(bm25_hits[2].chunk, 0.8)]
    assert ids(fuse(bm25_hits, meaning))[0] == "19-2"
    assert ids(citing(fuse)(bm25_hits, meaning))[0] == "19-3"


def itself(hit: Hit) -> Hit:
    """The same hit, of a passage whose own citation is what it matched."""
    return replace(hit, itself=frozenset(hit.terms))


@BOTH
def test_the_paragraph_itself_comes_before_a_letter_that_cites_it(fuse: Fuse) -> None:
    bm25_hits = [
        law("letter", "L", 9, "para:14", "para:14:1"),
        itself(law("14-2", "14", 8, "para:14")),
        itself(law("14-1", "14", 7, "para:14", "para:14:1")),
    ]
    meaning = [DenseHit(bm25_hits[0].chunk, 0.9), DenseHit(bm25_hits[1].chunk, 0.8)]
    hits = citing(fuse)(bm25_hits, meaning)
    assert ids(hits)[0] == "14-1"
    assert [hit.matches_reference for hit in hits] == [True, False, False]


@BOTH
def test_a_section_cited_without_an_absatz_still_lets_fusion_choose(fuse: Fuse) -> None:
    bm25_hits = [
        law("letter", "L", 9, "para:14"),
        itself(law("14-1", "14", 8, "para:14")),
        itself(law("14-2", "14", 7, "para:14")),
    ]
    meaning = [DenseHit(bm25_hits[2].chunk, 0.9), *dense(z=0.2), DenseHit(bm25_hits[1].chunk, 0.1)]
    assert ids(citing(fuse)(bm25_hits, meaning))[0] == "14-2"


@BOTH
def test_a_long_absatz_asked_for_by_number_beats_its_shorter_neighbours(fuse: Fuse) -> None:
    bm25_hits = [
        itself(law("4-4", "4", 9, "para:4")),
        itself(law("4-5", "4", 5, "para:4", "para:4:5")),
    ]
    assert ids(citing(fuse)(bm25_hits, [DenseHit(bm25_hits[0].chunk, 0.9)]))[0] == "4-5"


@BOTH
def test_a_paragraph_far_down_in_bm25_still_comes_before_the_letters(fuse: Fuse) -> None:
    """ "§ 14 UStG": so many letters cite it that none of its own Absätze is among the 50."""
    letters = [law(f"l{i}", f"L{i}", 200 - i, "para:14") for i in range(60)]
    bm25_hits = [*letters, itself(law("14-1", "14", 9, "para:14"))]
    unseen = citing(fuse)(bm25_hits, dense(l0=0.9))
    assert ids(unseen)[0] == "14-1" and len(unseen) == DEPTH + 1
    # Dense retrieval found it: it keeps what both legs said, and is there once.
    seen = citing(fuse)(bm25_hits, [DenseHit(bm25_hits[-1].chunk, 0.9)])
    assert ids(seen)[0] == "14-1" and len(seen) == DEPTH + 1
    # No lower than the others: the reranker stretches these scores to one scale.
    assert unseen[0].score == min(hit.score for hit in unseen[1:])
    for first in (unseen[0], seen[0]):
        assert first.lexical is not None and first.lexical.rank == 61
    assert seen[0].dense is not None


@BOTH
def test_a_letter_stays_first_when_the_paragraph_itself_was_not_found(fuse: Fuse) -> None:
    bm25_hits = [
        law("letter", "L", 9, "para:14", "para:14:9"),
        itself(law("14-1", "14", 8, "para:14")),
    ]
    meaning = [DenseHit(bm25_hits[1].chunk, 0.9)]
    assert ids(citing(fuse)(bm25_hits, meaning))[0] == "letter"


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
