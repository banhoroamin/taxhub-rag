"""Section links (ADR 0011): anchors, text fragments, PDF pages; then checked on the corpus."""

from __future__ import annotations

from pathlib import Path

import pytest

from rag.domain import LinkRule, load_pack
from rag.ingest.chunking import chunk_corpus
from rag.ingest.document import Document
from rag.ingest.links import LinkError, encode, section_url
from rag.ingest.markdown import read_corpus

SERVICE = Path(__file__).resolve().parents[1]
RULES = (
    LinkRule(host="anchors.example", anchor="para-{n}"),
    LinkRule(host="plain.example", text_fragment=True),
)
TEXT = "(1) Members may borrow books.\n\n(2) ¹A loan runs two weeks. ²It can be renewed."


def _doc(url: str, text: str = TEXT, pages: tuple[tuple[str, int], ...] = ()) -> Document:
    return Document(
        id="R-1",
        tier="rule",
        work="Rules",
        citation="Rule 1",
        title="Loans",
        source_url=url,
        version=None,
        aliases=(),
        text=text,
        path=Path("R-1.md"),
        visibility="public",
        pages=pages,
    )


def _url(doc: Document, label: str, order: list[str] | None = None) -> str | None:
    at = doc.text.index(f"({label})")
    rest = doc.text[at + len(f"({label}) ") :]
    return section_url(doc, RULES, label, f"({label})", at, rest, order or ["1", "2"])


def test_encoding_leaves_only_letters_digits_and_four_marks() -> None:
    assert encode("(2) a-b, c&d ü_.~") == "%282%29%20a%2Db%2C%20c%26d%20%C3%BC_.~"


def test_a_page_with_anchors_gets_the_anchor() -> None:
    assert _url(_doc("https://anchors.example/r1"), "2") == "https://anchors.example/r1#para-2"


def test_a_page_without_anchors_gets_a_text_fragment() -> None:
    # From the label to the next words. The first word is skipped: some pages print the sentence
    # number glued to it ("1A loan"), and a fragment cannot start inside a word.
    assert _url(_doc("https://plain.example/r1"), "1") == (
        "https://plain.example/r1#:~:text=%281%29,may%20borrow%20books."
    )
    # It stops before the next sentence's number: "loan runs two", not "... ²It".
    assert _url(_doc("https://plain.example/r1"), "2") == (
        "https://plain.example/r1#:~:text=%282%29,loan%20runs%20two"
    )


def test_a_label_that_occurs_earlier_is_refused() -> None:
    # The browser stops at the first "(2)", inside section 1: a link to the wrong place.
    text = "(1) See (2) below.\n\n(2) A loan runs two weeks."
    doc = _doc("https://plain.example/r1", text)
    with pytest.raises(LinkError, match="occurs before"):
        section_url(doc, RULES, "2", "(2)", text.rindex("(2)"), "A loan runs", ["1", "2"])


def test_a_pdf_opens_at_the_section_page() -> None:
    doc = _doc("https://plain.example/r1.pdf", pages=(("1", 4), ("3", 5)))
    order = ["1", "2", "2a", "3"]
    pages = [_page(doc, label, order) for label in order]
    # "2a", inserted by a later letter, is on the page of the section before it.
    assert pages == [4, 4, 4, 5]
    with pytest.raises(LinkError, match="not sections"):
        _page(_doc("https://x.example/a.pdf", pages=(("9", 1),)), "1", ["1"])


def _page(doc: Document, label: str, order: list[str]) -> int:
    url = section_url(doc, RULES, label, order=order)
    assert url is not None
    return int(url.rsplit("#page=", 1)[1])


def test_no_web_address_no_link_and_no_rule_no_depth() -> None:
    assert _url(_doc("intern"), "1") is None
    assert section_url(_doc("https://plain.example/r1"), RULES) == "https://plain.example/r1"
    assert _url(_doc("https://other.example/r1"), "1") == "https://other.example/r1"


# --- On the corpus -----------------------------------------------------------------------------


def test_every_section_of_a_web_source_links_into_it() -> None:
    """ROADMAP Phase 1: every chunk resolves to its section. A source on the web gets a link past
    its top (anchor, text fragment or page); a firm document has none, by design."""
    pack = load_pack(SERVICE / "domains" / "steuer")
    shallow, internal = [], []
    for chunk in chunk_corpus(read_corpus(pack), pack):
        if chunk.url is None:
            internal.append(chunk.document_id)
        elif chunk.section is not None and "#" not in chunk.url:
            shallow.append(chunk.id)
    assert shallow == []
    assert internal and all(d.startswith("KANZLEI-") for d in internal)
