"""BM25 on hand-made chunks: the formula, the weights, the filter, the explanation."""

from __future__ import annotations

from math import log

import pytest

from rag.domain import INTERNAL, PUBLIC, TokenizerRules
from rag.ingest.chunking import Chunk
from rag.lang import Language
from rag.retrieval.bm25 import BM25Index
from rag.retrieval.tokenizer import Tokenizer

EVERYTHING = {PUBLIC, INTERNAL}


def chunk(
    id: str,
    text: str,
    *,
    title: str = "",
    aliases: tuple[str, ...] = (),
    visibility: str = PUBLIC,
) -> Chunk:
    return Chunk(
        id=id,
        document_id=id,
        section=None,
        tier="rule",
        work="",
        citation="",
        title=title,
        heading=None,
        source_url="",
        version=None,
        aliases=aliases,
        text=text,
        char_span=(0, len(text)),
        visibility=visibility,
    )


def index(*chunks: Chunk) -> BM25Index:
    # No language and no domain words: a token is a lower-case word.
    return BM25Index(chunks, Tokenizer(TokenizerRules(language=Language(stopwords=("the",)))))


def ids(found: BM25Index, question: str, **kwargs: int) -> list[str]:
    return [hit.chunk.id for hit in found.search(question, EVERYTHING, **kwargs)]


def test_the_score_is_the_bm25_formula() -> None:
    hits = index(chunk("a", "apple apple pie"), chunk("b", "plum")).search("apple", EVERYTHING)

    # "apple" is in 1 of 2 chunks; it occurs twice in "a", whose 3 words are 1.5 x the average.
    idf = log(1 + (2 - 1 + 0.5) / (1 + 0.5))
    saturated = 2 * (1.4 + 1) / (2 + 1.4 * (1 - 0.72 + 0.72 * 1.5))
    assert [h.chunk.id for h in hits] == ["a"]
    assert hits[0].score == pytest.approx(idf * saturated)
    assert hits[0].score == pytest.approx(0.85223, abs=1e-5)


def test_a_rare_word_outweighs_a_common_one() -> None:
    found = index(chunk("a", "tax tax"), chunk("b", "tax rare"), chunk("c", "tax word"))
    assert ids(found, "tax rare")[0] == "b"


def test_a_shorter_chunk_wins_with_the_same_words() -> None:
    assert ids(index(chunk("long", "tax and more words"), chunk("short", "tax")), "tax") == [
        "short",
        "long",
    ]


def test_aliases_count_more_than_titles_and_titles_more_than_text() -> None:
    # Same length everywhere, so only the number of times "tax" counts differs (1, 2, 3).
    found = index(
        chunk("text", "tax a1 a2 a3 a4 a5"),
        chunk("title", "b1 b2 b3 b4", title="tax"),
        chunk("alias", "c1 c2 c3", aliases=("tax",)),
    )
    assert ids(found, "tax") == ["alias", "title", "text"]


def test_contributions_explain_the_score() -> None:
    hit = index(chunk("a", "apple pie"), chunk("b", "plum")).search(
        "Apple, apple pie and plum", EVERYTHING
    )[0]
    assert hit.chunk.id == "a"
    assert set(hit.terms) == {"apple", "pie"}  # what matched, not everything that was asked
    assert hit.terms["apple"] == pytest.approx(2 * hit.terms["pie"])  # asked twice, counts twice
    assert sum(hit.terms.values()) == pytest.approx(hit.score)


def test_equal_scores_keep_corpus_order() -> None:
    found = index(chunk("z", "tax"), chunk("a", "tax"), chunk("m", "tax"))
    assert ids(found, "tax") == ["z", "a", "m"]


def test_top_limits_the_number_of_hits() -> None:
    found = index(chunk("a", "tax"), chunk("b", "tax"), chunk("c", "other"))
    assert ids(found, "tax", top=1) == ["a"]
    assert ids(found, "tax", top=99) == ["a", "b"]
    assert ids(found, "tax", top=0) == []


@pytest.mark.parametrize("question", ["", "the", "unknown"])
def test_a_question_without_matching_words_finds_nothing(question: str) -> None:
    assert ids(index(chunk("a", "tax")), question) == []


def test_an_empty_index_finds_nothing() -> None:
    assert ids(index(), "tax") == []
    assert ids(index(chunk("a", "")), "tax") == []


def test_a_hidden_chunk_is_never_returned() -> None:
    found = index(chunk("secret", "tax tax", visibility=INTERNAL), chunk("open", "tax law"))
    assert [h.chunk.id for h in found.search("tax", {PUBLIC}, top=1)] == ["open"]
    assert [h.chunk.id for h in found.search("tax", EVERYTHING)] == ["secret", "open"]
    assert found.search("tax", set()) == []


def test_an_unknown_visibility_is_an_error() -> None:
    with pytest.raises(ValueError, match="Public"):
        index(chunk("a", "tax")).search("tax", {"Public"})
