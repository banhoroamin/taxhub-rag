"""Reading references between paragraphs out of a text."""

from __future__ import annotations

from pathlib import Path

import pytest

from rag.domain import DOMAINS_DIR, PackError, load_pack
from rag.ingest.markdown import read_corpus
from rag.ingest.references import Reading, ReferenceReader, own_law

MINIMAL = Path(__file__).parent / "fixtures" / "minimal_pack"
PACK = load_pack(DOMAINS_DIR / "steuer")
assert PACK.references is not None
READER = ReferenceReader(PACK.references)

type Expected = list[tuple[str, str | None, str | None]]


def statute(text: str) -> Reading:
    """As if it stood in § 18 UStG."""
    return READER.read(text, "gesetz", "§ 18 UStG", "UStG")


def letter(text: str) -> Reading:
    return READER.read(text, "verwaltungsanweisung", "BMF E-Rechnung 2026")


def found(reading: Reading) -> Expected:
    return [(r.document, r.section, r.upto) for r in reading.references]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("nach § 14 Absatz 4 Satz 1 Nummer 2 UStG", [("§ 14 UStG", "4", None)]),
        ("§ 18 Abs. 4a ist", [("§ 18 UStG", "4a", None)]),
        ("die Absätze 1 bis 4 gelten", [("§ 18 UStG", "1", "4")]),
        (
            "nach Absatz 2 und den Absätzen 5, 5a",
            [("§ 18 UStG", s, None) for s in ("2", "5", "5a")],
        ),
        (
            "die Absätze 2, 4 Satz 2, Absatz 5 Satz 2 sowie Absatz 7",
            [("§ 18 UStG", s, None) for s in ("2", "4", "5", "7")],
        ),
        ("§§ 14, 14a UStG", [("§ 14 UStG", None, None), ("§ 14a UStG", None, None)]),
        ("§§ 145 bis 147 AO", [(f"§ {n} AO", None, None) for n in (145, 146, 147)]),
        ("§ 4 Absatz 7 und § 41 EStG", [("§ 4 EStG", "7", None), ("§ 41 EStG", None, None)]),
        ("§§ 14 Absatz 4 und 14a UStG", [("§ 14 UStG", "4", None), ("§ 14a UStG", None, None)]),
        (
            "§§ 90 Absatz 3, 141 bis 143 AO",
            [("§ 90 AO", "3", None), *((f"§ {n} AO", None, None) for n in (141, 142, 143))],
        ),
        ("§ 149 Absatz 1 Satz 2 der Abgabenordnung", [("§ 149 AO", "1", None)]),
        # The Absätze after the first belong to § 14a, not to the paragraph the text is from.
        (
            "(§ 14a Absatz 1 Satz 3, Absatz 3 Satz 2 und Absatz 7 Satz 2)",
            [("§ 14a UStG", s, None) for s in ("1", "3", "7")],
        ),
        # "von den" starts anew: the Absätze are of the own paragraph.
        (
            "abweichend von § 16 und von den Absätzen 1 bis 4",
            [("§ 16 UStG", None, None), ("§ 18 UStG", "1", "4")],
        ),
        (
            "§ 4 Absatz 3 Satz 5, Absatz 7 EStG",
            [("§ 4 EStG", "3", None), ("§ 4 EStG", "7", None)],
        ),
        # A law spelled out with its article counts for its own "§" only.
        (
            "§ 10 Absatz 1 und § 162 der Abgabenordnung",
            [("§ 10 UStG", "1", None), ("§ 162 AO", None, None)],
        ),
        ("§ 18 Absatz 4a dieses Gesetzes", [("§ 18 UStG", "4a", None)]),
        ("§ 14 Absatz 2 Satz 2 Nummer 1, 2. Halbsatz UStG", [("§ 14 UStG", "2", None)]),
        ("Absatz 2 200 000 Euro", [("§ 18 UStG", "2", None)]),
        ("nach Absatz 2 25 000 Euro", [("§ 18 UStG", "2", None)]),
        ("nach Absatz 2, 25 000 Euro", [("§ 18 UStG", "2", None)]),
        ("nach den Absätzen 1 und 2. Der Rest", [("§ 18 UStG", s, None) for s in ("1", "2")]),
        ("nach Absatz 4 und 10. in den Fällen", [("§ 18 UStG", "4", None)]),
        ("nach § 149 Absatz 4 der Steuerpflichtige", [("§ 149 UStG", "4", None)]),
        ("§ 149 Absatz 4 zu dem in der Anordnung", [("§ 149 UStG", "4", None)]),
        ("§ 149 Absatz 4 der Anordnung", [("§ 149 UStG", "4", None)]),
        ("§\u00a019 Abs.\u00a03 UStG", [("§ 19 UStG", "3", None)]),
        ("Satz 1 Nummer 2 gilt", []),
    ],
)
def test_a_statute_is_read(text: str, expected: Expected) -> None:
    assert found(statute(text)) == expected


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("§ 18 des Außensteuergesetzes", "unknown law"),
        ("§ 31 Absatz 1 UStDV", "unknown law"),
        ("§ 33 Genossenschaftsgesetz", "unknown law"),
        ("§§ 187 bis 193 des Bürgerlichen Gesetzbuchs", "unknown law"),
        ("Artikel 199b Absatz 3 der Richtlinie", "foreign"),
        ("§ 14 Absatz 3 UStG a. F.", "outdated"),
    ],
)
def test_what_must_not_become_a_link_is_counted(text: str, reason: str) -> None:
    reading = statute(text)
    assert reading.references == ()
    assert set(reading.left_out) == {reason}


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("§ 14 Absatz 1 UStG", [("§ 14 UStG", "1", None)]),
        (
            "§ 4 Absatz 3 Satz 5, § 4 Absatz 4a Satz 6 und § 41 EStG",
            [("§ 4 EStG", "3", None), ("§ 4 EStG", "4a", None), ("§ 41 EStG", None, None)],
        ),
        (
            "§ 140 AO und nach den §§ 238 ff. HGB",
            [("§ 140 AO", None, None), ("§ 238 HGB", None, None)],
        ),
        ("§ 14 Umsatzsteuergesetz (UStG)", [("§ 14 UStG", None, None)]),
        ("vgl. Rz. 78", [("BMF E-Rechnung 2026", "78", None)]),
        ("im Sinne der Rzn. 3 bis 5", [("BMF E-Rechnung 2026", "3", "5")]),
        ("Rzn. 23, 25 und 28", [("BMF E-Rechnung 2026", s, None) for s in ("23", "25", "28")]),
        (
            "in Rn. 48 des BMF-Schreibens vom 15. Oktober 2024",
            [("BMF E-Rechnung 2024", "48", None)],
        ),
        (
            "auf das BMF-Schreiben vom 28. November 2019, BStBl I S. 1269, Rn. 130 ff.",
            [("GoBD", "130", None)],
        ),
        ("Absatz 2 gilt", []),
    ],
)
def test_a_letter_is_read(text: str, expected: Expected) -> None:
    assert found(letter(text)) == expected


def test_a_letter_does_not_say_which_law_it_means() -> None:
    assert dict(letter("§ 14 Absatz 1 gilt").left_out) == {"no law": 1}
    assert dict(letter("Abschnitt 14.8 Absatz 8 Nummer 2 UStAE").left_out) == {"foreign": 1}
    assert dict(letter("Rn. 5 des BMF-Schreibens vom 1. Mai 1990").left_out) == {"unknown law": 1}


def test_the_place_of_a_reference_covers_its_words() -> None:
    text = "Es gelten § 14 Absatz 4 Satz 1 UStG und Absatz 2."
    first, second = statute(text).references
    assert text[first.start : first.end] == "§ 14 Absatz 4 Satz 1 UStG"
    assert text[second.start : second.end] == "Absatz 2"


def test_every_document_of_the_corpus_can_be_read() -> None:
    for document in read_corpus(PACK):
        law = own_law(document, PACK)
        assert (law is None) == (document.tier != "gesetz"), document.id
        for r in READER.read(document.text, document.tier, document.citation, law).references:
            words = document.text[r.start : r.end]
            assert r.section is None or r.section in words


def pack_with(tmp_path: Path, table: str) -> Path:
    text = (MINIMAL / "pack.toml").read_text(encoding="utf-8")
    (tmp_path / "pack.toml").write_text(text + table, encoding="utf-8")
    return tmp_path


def test_a_pack_may_have_no_references() -> None:
    assert load_pack(MINIMAL).references is None


@pytest.mark.parametrize(
    ("table", "message"),
    [
        ('[references]\nparagraph = "§ {n} {law}"\nlawz = 1', "unknown keys"),
        ('[references]\nown_tiers = ["rule"]', "paragraph"),
        ('[references]\nparagraph = "§ {n}"', "paragraph"),
        ('[references]\nparagraph = "§ {n} {law}"\nown_tiers = ["novel"]', "tiers"),
    ],
)
def test_a_broken_table_is_rejected(tmp_path: Path, table: str, message: str) -> None:
    with pytest.raises(PackError, match=message):
        load_pack(pack_with(tmp_path, table))
