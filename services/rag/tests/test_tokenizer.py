"""The tokenizer's rules, one decision per test.

The first five are the cases of ``apps/web/scripts/test-german.ts``; keep the two files in step.
"""

from __future__ import annotations

import pytest

from rag.domain import DOMAINS_DIR, TokenizerRules, load_pack
from rag.lang import GERMAN, Language, SuffixStep
from rag.retrieval.tokenizer import Tokenizer


@pytest.fixture(scope="module")
def tok() -> Tokenizer:
    rules = load_pack(DOMAINS_DIR / "steuer").tokenizer
    assert rules is not None
    return Tokenizer(rules)


def test_stopwords_with_umlauts_are_dropped_after_folding(tok: Tokenizer) -> None:
    for word in ["für", "über", "können", "während", "würde"]:
        assert tok.tokenize(word) == [], word
    assert tok.tokenize("Gebühr für Beratung") == tok.tokenize("Gebühr Beratung")


def test_client_and_statute_amounts_give_the_same_token(tok: Tokenizer) -> None:
    tokens = tok.tokenize("40.000 Euro")
    assert "40000" in tokens
    assert "000" not in tokens
    assert "25000" in tok.tokenize("25 000 Euro")
    assert "25000" in tok.tokenize("25\u00a0000 Euro")
    assert "100000" in tok.tokenize("100.000 Euro")
    assert "1000000" in tok.tokenize("1.000.000 Euro")


def test_a_number_after_a_reference_word_is_not_the_start_of_an_amount(tok: Tokenizer) -> None:
    folded = tok.fold("nach Absatz 2 200 000 Euro nicht")
    assert tok.join_amounts(folded) == "nach absatz 2 200000 euro nicht"
    assert tok.join_amounts("abs. 3 250 euro") == "abs. 3 250 euro"
    assert tok.join_amounts("nr. 1 000 euro") == "nr. 1 000 euro"


@pytest.mark.parametrize(
    "text", ["29.6.2026", "abschnitt 2.2", "0,25 prozent", "20 km", "§ 13 1234"]
)
def test_dates_and_short_groups_stay_apart(tok: Tokenizer, text: str) -> None:
    assert tok.join_amounts(text) == text


def test_a_sentence_number_is_a_separator(tok: Tokenizer) -> None:
    assert tok.tokenize("¹Gesamtumsatz ist") == tok.tokenize("Gesamtumsatz ist")
    assert tok.tokenize("verzichtet. ²Der Verzicht") == tok.tokenize("verzichtet. Der Verzicht")
    assert "25000" in tok.tokenize("überschritten hat. ²In den 25 000 Euro")


def test_an_amount_after_a_blocked_one_is_still_joined(tok: Tokenizer) -> None:
    text = "nach absatz 2 200 000 euro und 30 000 euro"
    assert tok.join_amounts(text) == "nach absatz 2 200000 euro und 30000 euro"


def test_a_reference_becomes_an_exact_token(tok: Tokenizer) -> None:
    assert tok.references("§ 19 Abs. 3 UStG") == ["para:19", "para:19:ustg"]
    assert tok.references("§§ 13B und § 149") == ["para:13b", "para:149"]


@pytest.mark.parametrize(
    "text",
    [
        "§ 19 UStG",
        "§ 19 Abs. 3 UStG",
        "§ 19 Absatz 3 UStG",
        "§ 19 absatz 3 ustg",
        "§ 19 Abs. 2a UStG",
        "§ 19 Abs. 3 Satz 1 Nr. 2 UStG",
        "§ 19 Absatz 3 Satz 1 Nummer 2 UStG",
    ],
)
def test_every_way_to_cite_a_law_gives_the_same_token(tok: Tokenizer, text: str) -> None:
    assert tok.references(text) == ["para:19", "para:19:ustg"]


@pytest.mark.parametrize(
    "text",
    [
        "§ 19 Absatz 3",
        "§ 19 Absatz UStG",  # a subdivision without its number
        "§ 19 gilt nach dem UStG",
        "§ 19 Absatz 3 und das UStG",
    ],
)
def test_a_law_further_away_is_not_part_of_the_reference(tok: Tokenizer, text: str) -> None:
    assert tok.references(text) == ["para:19"]


def test_a_compound_is_split_into_its_parts(tok: Tokenizer) -> None:
    parts = tok.split_compound("umsatzsteuervoranmeldungsfrist")
    assert parts == ["umsatzsteuer", "voranmeldung", "frist"]
    assert tok.split_compound("arbeitsvertrag") == []


@pytest.mark.parametrize("text", ["", "   ", "§", "¹²³"])
def test_text_without_words_gives_no_tokens(tok: Tokenizer, text: str) -> None:
    assert tok.tokenize(text) == []


def test_the_vocabulary_comes_from_the_rules() -> None:
    english = Language(stopwords=("the",), suffixes=(SuffixStep(3, ("s",)),))
    tokens = Tokenizer(TokenizerRules(language=english)).tokenize("The rules of § 5, 1 000 times")
    assert tokens == ["para:5", "rule", "of", "1000", "time"]


def test_german_works_without_any_domain_vocabulary() -> None:
    tokens = Tokenizer(TokenizerRules(language=GERMAN)).tokenize("Die Prüfungen für Ärzte")
    assert tokens == ["pruef", "aerz"]
