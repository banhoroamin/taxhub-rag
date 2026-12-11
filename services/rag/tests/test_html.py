"""The HTML reader and the importer, on made-up pages (the core never sees tax law in tests)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from rag.domain import HtmlLayout, PackError, load_pack
from rag.ingest.html import decode, element_text, html_to_text, page_title
from rag.ingest.importer import import_source
from rag.ingest.markdown import CorpusError, document_from_file

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "minimal_pack"

LAYOUT = HtmlLayout(
    content_class="rules",
    paragraph_class="rule",
    title_class="name",
    skip_classes=("num",),
)

PAGE = """<html><head><meta charset="utf-8"></head><body>
<div class="nav">Home | Search</div>
<h1><span class="name">Borrowing &amp; returns</span></h1>
<div class="rules"><div>
  <div class="rule">(1) <sup class="num">1</sup>Members may borrow
     five items. <sup class="num">2</sup>Children may borrow three:
    <dl><dt>1.</dt><dd><div>picture books,</div></dd>
        <dt>2.</dt><dd><div>comics.</div></dd></dl>
    Loans run for <b>three</b>&nbsp;weeks.</div>
  <div class="rule">(2) Late returns<br/>are fined.</div>
</div></div>
<div class="rules"><div class="rule">(+++ editorial note +++)</div></div>
<div class="footer">Imprint</div>
</body></html>"""


def test_keeps_only_the_content_element_with_its_structure() -> None:
    assert html_to_text(PAGE, LAYOUT) == (
        "(1) Members may borrow five items. Children may borrow three:\n"
        "1. picture books,\n"
        "2. comics.\n"
        "Loans run for three weeks.\n"
        "\n"
        "(2) Late returns\n"
        "are fined."
    )


def test_skipped_classes_leave_no_trace() -> None:
    # Sentence numbers would otherwise glue onto the next word: "2Children".
    assert "2Children" not in html_to_text(PAGE, LAYOUT)


def test_sentence_numbers_become_superscripts_and_item_text_is_indented() -> None:
    layout = HtmlLayout(content_class="rules", paragraph_class="rule", sentence_class="num")
    page = """<div class="rules"><div class="rule">(1) <sup class="num">1</sup> Members may
      borrow: <dl><dt>1.</dt><dd><div>books,<dl><dt>a)</dt><dd><div>new ones,</div></dd></dl>
      <sup class="num">2</sup>Old ones too.</div></dd></dl>
      <sup class="num">2</sup>Loans run three weeks.</div></div>"""
    assert html_to_text(page, layout) == (
        "(1) ¹Members may borrow:\n1. books,\na) new ones,\n"
        "   ²Old ones too.\n²Loans run three weeks."
    )


def test_a_table_row_is_one_line_with_its_cells_apart() -> None:
    page = (
        '<div class="rules"><div class="rule">(1) Fines:<table><tr><td>&#8211;</td>'
        "<td>in the first<br/>3 weeks</td><td>one coin,</td></tr><tr><td>&#8211;</td>"
        "<td>after that</td><td><br/>two coins.</td></tr></table></div></div>"
    )
    dash = "\u2013"  # the en dash the page writes as &#8211;
    assert html_to_text(page, LAYOUT) == (
        f"(1) Fines:\n{dash} in the first 3 weeks one coin,\n{dash} after that two coins."
    )


def test_only_the_first_content_element_counts() -> None:
    # On statute pages a footnote block reuses the content class; it is not statute text.
    assert "editorial" not in html_to_text(PAGE, LAYOUT)


def test_title_and_missing_elements() -> None:
    assert page_title(PAGE, LAYOUT) == "Borrowing & returns"
    assert element_text(PAGE, "nope") is None
    with pytest.raises(ValueError, match="no element"):
        html_to_text(PAGE, HtmlLayout(content_class="nope"))


def test_decodes_the_declared_charset() -> None:
    latin = '<meta http-equiv="Content-Type" content="text/html; charset=iso-8859-1" />Gebühr'
    assert decode(latin.encode("iso-8859-1")).endswith("Gebühr")
    assert decode("Gebühr".encode()) == "Gebühr"  # no declaration: UTF-8
    assert decode("Gebühr".encode("cp1252"), "cp1252") == "Gebühr"  # the server's word wins


@pytest.fixture
def pack_dir(tmp_path: Path) -> Path:
    target = tmp_path / "pack"
    shutil.copytree(FIXTURE, target)
    return target


FIELDS = {
    "id": "LIB-NEW",
    "tier": "rule",
    "work": "Library rules",
    "citation": "Rule 9",
    "title": "Borrowing",
    "source_url": "https://library.example/rules/9",
}


def test_import_writes_a_valid_corpus_file(pack_dir: Path) -> None:
    pack = load_pack(pack_dir)
    path = import_source(pack, html_to_text(PAGE, LAYOUT), FIELDS)
    doc = document_from_file(path, pack)
    assert (doc.id, doc.citation, doc.title) == ("LIB-NEW", "Rule 9", "Borrowing")
    assert doc.text.startswith("(1) Members may borrow")


def test_reimport_keeps_hand_written_fields(pack_dir: Path) -> None:
    pack = load_pack(pack_dir)
    path = import_source(pack, "(1) Old text of the rule, long enough to be accepted.", FIELDS)
    path.write_text(
        path.read_text(encoding="utf-8").replace("---\n(1)", "aliases: lend | loan\n---\n(1)"),
        encoding="utf-8",
    )
    import_source(pack, html_to_text(PAGE, LAYOUT), {"id": "LIB-NEW", "version": "2027"})
    doc = document_from_file(path, pack)
    assert doc.aliases == ("lend", "loan")
    assert doc.version == "2027"
    assert doc.text.startswith("(1) Members may borrow")


def test_a_rejected_import_leaves_the_corpus_as_it_was(pack_dir: Path) -> None:
    pack = load_pack(pack_dir)
    with pytest.raises(CorpusError, match="too short"):
        import_source(pack, "(1) Short.", FIELDS)
    assert not (pack.corpus_dir / "LIB-NEW.md").exists()

    path = import_source(pack, html_to_text(PAGE, LAYOUT), FIELDS)
    before = path.read_text(encoding="utf-8")
    with pytest.raises(CorpusError, match="tier"):
        import_source(pack, html_to_text(PAGE, LAYOUT), {"id": "LIB-NEW", "tier": "poem"})
    assert path.read_text(encoding="utf-8") == before


def test_pack_layout_is_optional_and_validated(pack_dir: Path) -> None:
    assert load_pack(pack_dir).html_layout is None
    toml = pack_dir / "pack.toml"
    toml.write_text(
        toml.read_text(encoding="utf-8")
        + '\n[import.html]\ncontent_class = "rules"\nskip_classes = ["num"]\n',
        encoding="utf-8",
    )
    assert load_pack(pack_dir).html_layout == HtmlLayout(
        content_class="rules", skip_classes=("num",)
    )
    toml.write_text(toml.read_text(encoding="utf-8") + 'colour = "red"\n', encoding="utf-8")
    with pytest.raises(PackError, match="unknown keys"):
        load_pack(pack_dir)
