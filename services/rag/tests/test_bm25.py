"""BM25 on hand-made chunks: the formula, the weights, the filter, the explanation."""

from __future__ import annotations

from dataclasses import replace
from math import log

import pytest

from rag.domain import DOMAINS_DIR, INTERNAL, PUBLIC, TokenizerRules, load_pack
from rag.eval.dataset import load_cases
from rag.ingest.chunking import Chunk, chunk_corpus
from rag.ingest.markdown import read_corpus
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


def test_without_aliases_a_word_only_an_alias_supplies_finds_nothing() -> None:
    chunks = [chunk("a", "apple", aliases=("tax",))]
    tokenizer = Tokenizer(TokenizerRules(language=Language()))

    assert [h.chunk.id for h in BM25Index(chunks, tokenizer).search("tax", EVERYTHING)] == ["a"]
    assert BM25Index(chunks, tokenizer, aliases=False).search("tax", EVERYTHING) == []


def test_without_aliases_the_index_equals_one_of_documents_that_have_none() -> None:
    """Word rarity and average length must forget the aliases too, not only the word counts."""
    pack = load_pack(DOMAINS_DIR / "steuer")
    assert pack.tokenizer is not None
    tokenizer = Tokenizer(pack.tokenizer)
    chunks = chunk_corpus(read_corpus(pack), pack)
    assert any(c.aliases for c in chunks), "without aliases in the corpus this shows nothing"
    left_out = BM25Index(chunks, tokenizer, aliases=False)
    never_had = BM25Index([replace(c, aliases=()) for c in chunks], tokenizer)

    for case in load_cases(pack.golden_set):
        found = left_out.search(case.question, EVERYTHING)
        expected = never_had.search(case.question, EVERYTHING)
        assert [(h.chunk.id, h.score) for h in found] == [
            (h.chunk.id, h.score) for h in expected
        ], case.id


def test_contributions_explain_the_score() -> None:
    hit = index(chunk("a", "apple pie"), chunk("b", "plum")).search(
        "Apple, apple pie and plum", EVERYTHING
    )[0]
    assert hit.chunk.id == "a"
    assert set(hit.terms) == {"apple", "pie"}  # what matched, not everything that was asked
    assert hit.terms["apple"] == pytest.approx(2 * hit.terms["pie"])  # asked twice, counts twice
    assert sum(hit.terms.values()) == pytest.approx(hit.score)


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("§ 14 Abs. 1 UStG", {"para:14", "para:14:1", "para:14:ustg", "para:14:ustg:1"}),
        ("§ 14 Abs. 1", set()),  # of which law?
        ("§ 14 Abs. 1 EStG", set()),  # another law's § 14
        ("§ 14 Abs. 1 BGB", set()),  # a law the tokenizer does not know
        ("§ 14 EStG und § 14 UStG", {"para:14", "para:14:ustg"}),
        ("§ 3 EStG und § 14", set()),
    ],
)
def test_a_hit_says_whether_it_is_the_paragraph_asked_for(
    question: str, expected: set[str]
) -> None:
    rules = load_pack(DOMAINS_DIR / "steuer").tokenizer
    assert rules is not None
    law = replace(chunk("law", "Rechnung"), citation="§ 14 Abs. 1 UStG")
    letter = replace(chunk("letter", "Rechnung nach § 14 Abs. 1 UStG"), citation="GoBD Rz. 5")
    hits = BM25Index([law, letter], Tokenizer(rules)).search(question, {PUBLIC})
    assert {hit.chunk.id: hit.itself for hit in hits} == {"law": expected, "letter": set()}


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
