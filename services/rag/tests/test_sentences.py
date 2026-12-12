"""Sentence numbering ("Satz"): the rules one by one, then measured on the corpus statutes."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from rag.domain import SentenceRules, load_pack
from rag.ingest.chunking import chunk_corpus
from rag.ingest.markdown import read_corpus
from rag.ingest.sentences import number, own_numbers, sentence_starts, spans, unmark

SERVICE = Path(__file__).resolve().parents[1]
DEJURE = Path(__file__).parent / "fixtures" / "dejure_sentences.json"

RULES = SentenceRules(
    tiers=("gesetz",),
    abbreviations=frozenset({"Abs", "Nr", "ABl"}),
    months=frozenset({"Oktober"}),
    reference_words=frozenset({"Satz", "Nummer", "bis"}),
)


def _sentences(paragraph: str) -> list[str]:
    starts = sentence_starts(paragraph, RULES)
    ends = [*starts[1:], len(paragraph)]
    return [paragraph[s:e].strip() for s, e in zip(starts, ends, strict=True)]


def test_full_stop_before_a_capital_ends_a_sentence() -> None:
    assert _sentences("Der Verzicht ist wirksam. Er bindet. § 15 gilt entsprechend.") == [
        "Der Verzicht ist wirksam.",
        "Er bindet.",
        "§ 15 gilt entsprechend.",
    ]


def test_abbreviations_and_single_letters_end_nothing() -> None:
    assert len(_sentences("Nach Abs. 2 Nr. 1 gilt z. B. Folgendes: Die Frist läuft.")) == 1
    assert len(_sentences("Siehe ABl. L 133 S. 1 und Seite Drei.")) == 1


def test_a_number_ends_a_sentence_only_after_a_reference_word() -> None:
    assert len(_sentences("Das gilt bis zum 10. Tag nach Ablauf.")) == 1
    assert len(_sentences("Das gilt nach Satz 2. Die Frist läuft.")) == 2
    assert len(_sentences("Steuerfrei nach Nummer 8 bis 29. Die Frist läuft.")) == 2
    assert len(_sentences("Die Empfehlung vom 19. Oktober 1994 gilt.")) == 1  # a date


def test_a_full_stop_in_brackets_ends_nothing() -> None:
    assert len(_sentences("Die Richtlinie (ABl. L 133 vom 6.5.2014. Seite 1) gilt.")) == 1


def test_a_list_belongs_to_the_sentence_that_introduces_it() -> None:
    paragraph = (
        "Eine Rechnung muss enthalten:\n"
        "1. den Namen. Das gilt auch für Vertreter.\n"
        "2. das Datum.\n"
        "   Ist das Datum unbekannt, genügt der Monat.\n"
        "Satz 1 gilt nicht für Kleinbeträge."
    )
    sentences = _sentences(paragraph)
    # The item's own sentence ("Das gilt ...") and the line indented under item 2 stay in Satz 1;
    # the capitalised line after the list is Satz 2.
    assert len(sentences) == 2
    assert sentences[1] == "Satz 1 gilt nicht für Kleinbeträge."
    assert _sentences("Es gilt, wenn\n1. dies und\n2. das\nvorliegt.") == [
        "Es gilt, wenn\n1. dies und\n2. das\nvorliegt."
    ]


def test_number_writes_superscripts_and_spans_reads_them_back() -> None:
    numbered = number("Der Verzicht ist wirksam. Er bindet fünf Jahre.", RULES)
    assert numbered == "¹Der Verzicht ist wirksam. ²Er bindet fünf Jahre."
    assert [numbered[s:e] for s, e in spans(numbered)] == [
        "¹Der Verzicht ist wirksam.",
        "²Er bindet fünf Jahre.",
    ]
    assert number("Ein Satz.", RULES) == "Ein Satz."  # one sentence, no number
    assert number(numbered, RULES) == numbered  # numbers of the source are kept
    assert unmark(numbered) == "Der Verzicht ist wirksam. Er bindet fünf Jahre."


def test_numbers_inside_list_items_are_the_items_own() -> None:
    text = "¹Es gilt Folgendes:\n5. ¹eine Einlage. ²Sie ist zu bewerten.\n²Die Frist läuft."
    assert [m.group() for m in own_numbers(text)] == ["¹", "²"]
    assert len(spans(text)) == 2


@pytest.mark.parametrize(
    "text",
    ["¹Erster. ³Dritter.", "²Zweiter. ³Dritter.", "¹Nur einer."],
    ids=["gap", "start", "lone"],
)
def test_numbers_must_run_from_one(text: str) -> None:
    with pytest.raises(ValueError):
        spans(text)


# --- Measured on the corpus ---------------------------------------------------------------------

PACK = load_pack(SERVICE / "domains" / "steuer")


def _statute_sections() -> list[tuple[str, str]]:
    chunks = chunk_corpus(read_corpus(PACK), PACK)
    marker = PACK.marker_for("gesetz")
    assert marker is not None
    out = []
    for chunk in chunks:
        if chunk.tier == "gesetz":
            label = marker.pattern.match(chunk.text)
            out.append((chunk.id, chunk.text[label.end() :] if label else chunk.text))
    return out


def test_corpus_numbers_are_what_the_rules_give() -> None:
    """Every statute section, numbered by its source (dejure copies, EStG pages) or by the
    importer, is numbered as the rules number its plain text."""
    assert PACK.sentences is not None
    wrong = []
    for chunk_id, text in _statute_sections():
        own = own_numbers(text)
        starts = [0, *(m.end() for m in own)]
        ends = [*(m.start() for m in own), len(text)]
        plain = "".join(text[a:b] for a, b in zip(starts, ends, strict=True))
        if number(plain, PACK.sentences) != text:
            wrong.append(chunk_id)
    assert wrong == []


# Where dejure.org and the official page disagree, the official page wins. § 15 Abs. 3 UStG: on
# gesetze-im-internet.de "Satz 1 gilt nicht ..." follows the list, outside it (Satz 2); dejure
# counts it as Satz 2 of Nummer 2.
DEJURE_DIFFERS = {"UStG-15#abs3"}


def test_numbering_matches_dejure() -> None:
    reference = json.loads(DEJURE.read_text(encoding="utf-8"))["documents"]
    marker = PACK.marker_for("gesetz")
    assert marker is not None
    checked, wrong = 0, []
    for chunk_id, text in _statute_sections():
        doc, _, section = chunk_id.partition("#")
        if doc not in reference:
            continue
        label = section.removeprefix("abs")
        found = spans(text) or [(0, len(text))]
        ours = [" ".join(unmark(text[s:e]).split()[:2]) for s, e in found]
        theirs = reference[doc].get(label) or [" ".join(unmark(text).split()[:2])]
        checked += 1
        if ours != theirs:
            wrong.append(chunk_id)
    # Every Absatz of the 16 statutes checked: the six of the first import (67 Absätze) and the
    # ten added for the 30-source corpus (47, all equal).
    assert checked == 114
    assert set(wrong) == DEJURE_DIFFERS
