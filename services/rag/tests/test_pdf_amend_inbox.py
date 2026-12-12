"""The PDF reader, the amendments engine and the drop-box, on made-up rules (no tax law)."""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path
from typing import Any

import pytest

from rag.domain import PackError, PdfLayout, load_pack
from rag.ingest.amend import AmendmentError, apply, parse
from rag.ingest.inbox import InboxError, import_description, page_starts
from rag.ingest.markdown import document_from_file
from rag.ingest.pdf import pages_to_text, read_pages

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "minimal_pack"

LAYOUT = PdfLayout(
    strip_patterns=(r"^\s*Page \d+\s*",),
    heading_patterns=(r"^\d+(?:\.\d+)+ [A-Z]", r"^\d{1,2}\. [A-Z][^\d]*$"),
    block_patterns=(r"^• ", r"^Example \d+"),
    numbered_paragraphs=True,
)

PAGES = [
    "Library rules\nContents\n1. General ........ 2\n",
    "Page 2 1. General\n1.1 Scope\n1 Members may bor-\nrow books and maga-\n"
    "zines. Short- and long-\nterm loans differ. Ask the BMF-\nDesk.\n",
    "Page 3 2 Late returns are fined at the end of the\n12 months after the loan. The fine is\n"
    "listed:\n• per day,\n• per item.\nExample 1: a book kept one week costs one coin.\n"
    "1.2 Children\n3 Children may borrow three items. Zumutbarkeitsgrü nden apply.\n"
    "This text is valid from today.\n",
]


def test_pages_become_one_line_per_block() -> None:
    text = pages_to_text(PAGES, LAYOUT, start=r"^1\. General$", end=r"^This text is valid")
    assert text.split("\n") == [
        "1. General",
        "1.1 Scope",
        "1 Members may borrow books and magazines. Short- and longterm loans differ. "
        "Ask the BMF-Desk.",
        # "12 months" at a line start is not paragraph 12: paragraph 3 comes next.
        "2 Late returns are fined at the end of the 12 months after the loan. The fine is listed:",
        "• per day,",
        "• per item.",
        "Example 1: a book kept one week costs one coin.",
        "1.2 Children",
        "3 Children may borrow three items. Zumutbarkeitsgründen apply.",
    ]


def test_each_numbered_paragraph_knows_its_page() -> None:
    # Paragraph 1 is on page 2, paragraphs 2 and 3 on page 3: the page as the PDF counts it.
    read = read_pages(PAGES, LAYOUT, start=r"^1\. General$", end=r"^This text is valid")
    assert read.pages == {"1": 2, "2": 3, "3": 3}
    assert read.text == pages_to_text(PAGES, LAYOUT, r"^1\. General$", r"^This text is valid")
    assert page_starts(read.pages, "|") == "1=2 | 2=3"


def test_hyphen_rules() -> None:
    # "long-" + "term": a broken word is rejoined ("longterm" in this made-up text); "Short-" +
    # "and": a shortened compound keeps its hyphen; "BMF-" + "Desk": a compound keeps it, no space.
    text = pages_to_text(PAGES, LAYOUT, start=r"^1\. General$", end=r"^This text")
    assert "Short- and" in text and "BMF-Desk" in text and "borrow" in text


def test_combining_umlauts_are_composed() -> None:
    text = pages_to_text(PAGES, LAYOUT, start=r"^1\. General$", end=r"^This text")
    assert "̈" not in text and "Zumutbarkeitsgründen" in text


def test_body_bounds_and_numbering_are_checked() -> None:
    with pytest.raises(ValueError, match="start pattern"):
        pages_to_text(PAGES, LAYOUT, start=r"^Nowhere")
    with pytest.raises(ValueError, match="no numbered paragraph"):
        pages_to_text(["Just prose.\nMore prose."], LAYOUT)


BASE = "\n".join(
    [
        "1. General",
        "1 Members may borrow five items. The desk decides.",
        "2 Loans run for three weeks.",
        "• renewals once,",
        "• online.",
        "1.2 Fines charged by the desk",
        "3 Late returns are fined by the desk. The desk keeps a list.",
    ]
)
HEADINGS = (r"^\d+(?:\.\d+)+ [A-Z]", r"^\d{1,2}\. [A-Z][^\d]*$")


def amendments(*entries: dict[str, Any], items: list[str] | None = None) -> dict[str, Any]:
    numbers = items if items is not None else sorted({e["nr"].split()[0] for e in entries})
    return {
        "note": "[Changed by {changes}]",
        "letter": [{"key": "L1", "cite": "Letter 1", "items": numbers}],
        "amendment": [{"letter": "L1", **e} for e in entries],
    }


def test_each_action_and_the_notes() -> None:
    raw = amendments(
        {"nr": "1 a", "rz": 1, "action": "replace", "old": "five", "new": "six"},
        {"nr": "1 b", "rz": 1, "action": "replace", "old": "desk", "new": "librarian", "count": 1},
        {"nr": "2", "rz": 2, "action": "append", "text": "• by phone.", "new_paragraph": True},
        {"nr": "3", "rz": 3, "action": "set", "text": "(repealed)"},
        {"nr": "4", "rz": 2, "action": "prepend", "text": "Staff decide."},
        {"nr": "5", "heading": "1.2", "action": "replace", "old": "desk", "new": "librarian"},
        {"nr": "6", "rz": 4, "action": "add", "text": "New rules apply from today."},
    )
    assert apply(BASE, parse(raw), HEADINGS).split("\n") == [
        "1. General",
        "1 Members may borrow six items. The librarian decides.",
        "[Changed by Letter 1 (Nr. 1 a, 1 b)]",
        "2 Staff decide. Loans run for three weeks.",
        "• renewals once,",
        "• online.",
        "• by phone.",
        "[Changed by Letter 1 (Nr. 2, 4)]",
        # The heading belongs to paragraph 3: changing paragraph 2 leaves it in place.
        "1.2 Fines charged by the librarian",
        "3 (repealed)",
        "[Changed by Letter 1 (Nr. 3)]",
        "4 New rules apply from today.",
        "[Changed by Letter 1 (Nr. 6)]",
    ]


def test_a_wrong_transcription_fails() -> None:
    wrong = amendments({"nr": "1", "rz": 1, "action": "replace", "old": "seven", "new": "x"})
    with pytest.raises(AmendmentError, match="occurs 0 times"):
        apply(BASE, parse(wrong), HEADINGS)
    twice = amendments({"nr": "1", "rz": 3, "action": "replace", "old": "desk", "new": "x"})
    with pytest.raises(AmendmentError, match="occurs 2 times"):
        apply(BASE, parse(twice), HEADINGS)
    missing = amendments({"nr": "1", "rz": 9, "action": "set", "text": "x"})
    with pytest.raises(AmendmentError, match=r"Rz\. 9 not found"):
        apply(BASE, parse(missing), HEADINGS)
    taken = amendments({"nr": "1", "rz": 3, "action": "add", "text": "x"})
    with pytest.raises(AmendmentError, match="already exists"):
        apply(BASE, parse(taken), HEADINGS)


def test_paragraphs_inserted_between_two_numbers() -> None:
    # A later letter adds 1a and 1b after 1 without renumbering, then restates 1b and 2.
    raw = amendments(
        {"nr": "1a", "rz": "1a", "action": "add", "text": "Children may borrow two items."},
        {"nr": "1b", "rz": "1b", "action": "add", "text": "Guests may borrow none."},
        {"nr": "1b2", "rz": "1b", "action": "set", "text": "Guests may borrow one item."},
        {"nr": "2", "rz": "2", "action": "prepend", "text": "Not for guests."},
    )
    lines = apply(BASE, parse(raw), HEADINGS).split("\n")
    assert lines[:8] == [
        "1. General",
        "1 Members may borrow five items. The desk decides.",
        "1a Children may borrow two items.",
        "[Changed by Letter 1 (Nr. 1a)]",
        "1b Guests may borrow one item.",
        "[Changed by Letter 1 (Nr. 1b, 1b2)]",
        "2 Not for guests. Loans run for three weeks.",
        "• renewals once,",
    ]
    # Inserted paragraphs are counted too: 1c needs 1b, and 1a cannot be added twice.
    with pytest.raises(AmendmentError, match=r"Rz\. 1b not found"):
        apply(BASE, parse(amendments({"nr": "1", "rz": "1c", "action": "add", "text": "x"})))
    twice = amendments(
        {"nr": "1", "rz": "1a", "action": "add", "text": "x"},
        {"nr": "2", "rz": "1a", "action": "add", "text": "y"},
    )
    with pytest.raises(AmendmentError, match="already exists"):
        apply(BASE, parse(twice), HEADINGS)
    with pytest.raises(AmendmentError, match="rz must be"):
        parse(amendments({"nr": "1", "rz": "a1", "action": "set", "text": "x"}))


def test_every_item_of_a_letter_is_accounted_for() -> None:
    one = {"nr": "1", "rz": 1, "action": "set", "text": "x"}
    with pytest.raises(AmendmentError, match=r"not accounted for \['2'\]"):
        parse(amendments(one, items=["1", "2"]))
    raw = amendments(one, items=["1", "2"])
    raw["skipped"] = [{"letter": "L1", "nr": "2", "reason": "table of contents"}]
    assert len(parse(raw).amendments) == 1
    with pytest.raises(AmendmentError, match=r"unknown items \['1'\]"):
        parse(amendments(one, items=["2"]))
    with pytest.raises(AmendmentError, match="exactly one target"):
        parse(amendments({"nr": "1", "action": "set", "text": "x"}))


PAGE = """<html><body><div class="rules"><div class="rule">(1) Members may borrow five
items for three weeks.</div><div class="rule">(2) Late returns are fined.</div></div>
</body></html>"""


@pytest.fixture
def pack_dir(tmp_path: Path) -> Path:
    target = tmp_path / "pack"
    shutil.copytree(FIXTURE, target)
    toml = target / "pack.toml"
    toml.write_text(
        toml.read_text(encoding="utf-8")
        + '\n[import]\ninbox = "inbox"\n[import.html]\ncontent_class = "rules"\n'
        'paragraph_class = "rule"\n',
        encoding="utf-8",
    )
    (target / "inbox").mkdir()
    return target


DESCRIPTION = """
[document]
id = "LIB-NEW"
tier = "rule"
work = "Library rules"
citation = "Rule 9"
title = "Borrowing"
source_url = "https://library.example/rules/9"
aliases = ["lend", "loan"]

[source]
file = "rule-9.html"
"""


def test_inbox_imports_a_described_file(pack_dir: Path) -> None:
    pack = load_pack(pack_dir)
    assert pack.inbox_dir == pack_dir / "inbox"
    description = pack_dir / "inbox" / "LIB-NEW.toml"
    description.write_text(DESCRIPTION, encoding="utf-8")
    raw_file = pack_dir / "inbox" / "rule-9.html"
    raw_file.write_text(PAGE, encoding="utf-8")

    path = import_description(pack, description)
    assert path is not None
    doc = document_from_file(path, pack)
    assert doc.aliases == ("lend", "loan")
    assert doc.text.startswith("(1) Members may borrow five items")

    digest = hashlib.sha256(raw_file.read_bytes()).hexdigest()
    description.write_text(DESCRIPTION + f'sha256 = "{digest}"\n', encoding="utf-8")
    assert import_description(pack, description) == path
    # The description is the whole header: an alias removed there leaves the corpus file too.
    description.write_text(DESCRIPTION.replace('aliases = ["lend", "loan"]\n', ""), "utf-8")
    assert document_from_file(import_description(pack, description) or path, pack).aliases == ()

    description.write_text(DESCRIPTION + 'sha256 = "0000"\n', encoding="utf-8")
    with pytest.raises(InboxError, match="checksum"):
        import_description(pack, description)


def test_inbox_skips_a_missing_raw_file(pack_dir: Path) -> None:
    pack = load_pack(pack_dir)
    description = pack_dir / "inbox" / "LIB-NEW.toml"
    description.write_text(DESCRIPTION, encoding="utf-8")
    assert import_description(pack, description) is None
    assert not (pack.corpus_dir / "LIB-NEW.md").exists()


def test_inbox_rejects_unknown_keys(pack_dir: Path) -> None:
    pack = load_pack(pack_dir)
    description = pack_dir / "inbox" / "LIB-NEW.toml"
    description.write_text(DESCRIPTION.replace("[source]", 'colour = "red"\n[source]'), "utf-8")
    with pytest.raises(InboxError, match="unknown keys"):
        import_description(pack, description)


def test_pack_import_keys_are_validated(pack_dir: Path) -> None:
    toml = pack_dir / "pack.toml"
    toml.write_text(
        toml.read_text(encoding="utf-8").replace('inbox = "inbox"', 'inbox = "inbox"\nftp = 1'),
        encoding="utf-8",
    )
    with pytest.raises(PackError, match="unknown keys in import"):
        load_pack(pack_dir)
