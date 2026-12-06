"""Turn a source web page into plain text with its structure kept as line breaks.

An official statute page is mostly navigation, logos and footers; the text itself sits in one
element. This reader keeps that element only and writes it the way the corpus files are written:
one paragraph per block separated by a blank line, one list item per line ("1. ..."), so the
pack's section markers ("(3) ...") find a paragraph at the start of a line.

Which element holds the text is publisher-specific, so it comes from the pack
(``[import.html]``, :class:`rag.domain.HtmlLayout`); this module knows only HTML.

Written on the standard library's ``html.parser`` rather than a scraping library: the rules are
few and each one is visible here.
"""

from __future__ import annotations

import re
from html.parser import HTMLParser

from rag.domain import HtmlLayout
from rag.ingest.sentences import SUPERSCRIPT

_LINE = "\n"
_PARAGRAPH = "\n\n"
_INDENT = "\x01"
"""Placeholder for the indentation of a line that continues a list item (see ``_assemble``)."""

# Elements after which text continues on a new line.
_BLOCKS = frozenset(
    {"div", "p", "dl", "dd", "ul", "ol", "li", "table", "tr", "h1", "h2", "h3", "h4", "h5", "h6"}
)
_CELLS = frozenset({"td", "th"})
# Elements with no closing tag: they never open a level.
_VOID = frozenset({"br", "img", "hr", "meta", "link", "input", "area", "col", "wbr", "source"})


class _Extractor(HTMLParser):
    def __init__(self, root_class: str, layout: HtmlLayout | None) -> None:
        super().__init__(convert_charrefs=True)
        self.root_class = root_class
        self.paragraph_class = layout.paragraph_class if layout else None
        self.skip_classes = frozenset(layout.skip_classes) if layout else frozenset()
        self.sentence_class = layout.sentence_class if layout else None
        self.open: list[str] = []
        """Tags open inside the root, innermost last."""
        self.number_depth = 0
        """Depth of an open sentence-number element (0 = none)."""
        self.pieces: list[str] = []
        self.depth = 0
        """Open elements inside the root (0 = not inside it)."""
        self.skip_depth = 0
        """Depth at which a skipped element opened (0 = not skipping)."""
        self.done = False
        self.glue = False
        """After a list label: the item's own blocks must not push it onto the next line."""

    def _break(self, kind: str) -> None:
        if not self.glue:
            self.pieces.append(kind)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.done:
            return
        classes = set((dict(attrs).get("class") or "").split())
        if self.depth == 0:
            if self.root_class in classes and tag not in _VOID:
                self.depth = 1
            return
        if tag == "br":
            if not self.skip_depth:
                # A table row is one line: a break inside a cell is layout ("im Jahr der
                # Fertigstellung und<br/>in den folgenden 3 Jahren").
                self.pieces.append(" ") if self._in_cell() else self._break(_LINE)
            return
        if tag in _VOID:
            return
        self.depth += 1
        self.open.append(tag)
        if self.sentence_class in classes and not self.skip_depth:
            self.number_depth = self.depth
            return
        if self.skip_depth or classes & self.skip_classes:
            self.skip_depth = self.skip_depth or self.depth
            return
        if self.paragraph_class and self.paragraph_class in classes:
            self._break(_PARAGRAPH)
        elif tag == "dt":
            # A list label ("1.", "a)") starts a line; its item (<dd>) follows on the same line.
            self._break(_LINE)
        elif tag in _BLOCKS and tag != "dd":
            self._break(_LINE)

    def handle_endtag(self, tag: str) -> None:
        if self.depth == 0 or tag in _VOID:
            return
        if self.open:
            self.open.pop()
        if self.number_depth == self.depth:
            self.number_depth = 0
        elif self.skip_depth == self.depth:
            self.skip_depth = 0
        elif not self.skip_depth:
            if tag == "dt":
                self.pieces.append(" ")
                self.glue = True
            elif tag in _CELLS:
                self.pieces.append(" ")  # cells of a row are separated, never glued
            elif tag in _BLOCKS:
                self._break(_LINE)
        self.depth -= 1
        if self.depth == 0:
            self.done = True

    def handle_data(self, data: str) -> None:
        if self.depth and not self.skip_depth:
            # Source line breaks inside running text are layout, not structure.
            text = re.sub(r"\s+", " ", data.replace("\xa0", " "))
            if self.number_depth:
                text = text.strip().translate(SUPERSCRIPT)
            if text.strip() and not self.glue and self._continues_item():
                self.pieces.append(_INDENT)
            self.pieces.append(text)
            if text.strip():
                self.glue = False

    def _in_cell(self) -> bool:
        return any(t in _CELLS for t in self.open)

    def _continues_item(self) -> bool:
        """Text on a new line inside a list item (<dd>), after a list nested in it: it belongs to
        the item, and is indented under it as in Markdown."""
        inner = next((t for t in reversed(self.open) if t in ("dd", "dt")), None)
        if inner != "dd":
            return False
        last = next((p for p in reversed(self.pieces) if p.strip() or p in (_LINE, _PARAGRAPH)), "")
        return last in (_LINE, _PARAGRAPH)


def _assemble(pieces: list[str]) -> str:
    """Join text and breaks: the strongest break between two texts wins, spaces at breaks go."""
    out: list[str] = []
    pending = ""
    for piece in pieces:
        if piece in (_LINE, _PARAGRAPH):
            pending = _PARAGRAPH if _PARAGRAPH in (pending, piece) else _LINE
            continue
        if not piece.strip():
            if out and not pending:
                out.append(" ")
            continue
        if pending and out:
            out.append(pending)
        pending = ""
        out.append(piece)
    text = "".join(out)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(f"{_INDENT}+ *", "   ", text)
    text = re.sub("([⁰¹²³⁴⁵⁶⁷⁸⁹]+) +", r"\1", text)  # a sentence number is glued to its sentence
    return text.strip()


def element_text(markup: str, css_class: str, layout: HtmlLayout | None = None) -> str | None:
    """Text of the first element that has ``css_class``, or None if there is none.

    Paragraph and list structure become line breaks (see the module docstring); elements with one
    of ``layout.skip_classes`` are left out.
    """
    parser = _Extractor(css_class, layout)
    parser.feed(markup)
    parser.close()
    if not parser.done and parser.depth == 0:
        return None
    return _assemble(parser.pieces)


def html_to_text(markup: str, layout: HtmlLayout) -> str:
    """The source text of a page laid out as ``layout`` describes."""
    text = element_text(markup, layout.content_class, layout)
    if text is None:
        raise ValueError(f'no element with class "{layout.content_class}" on the page')
    return text


def page_title(markup: str, layout: HtmlLayout) -> str | None:
    """The document title the page shows, if the layout says where to find it."""
    if layout.title_class is None:
        return None
    return element_text(markup, layout.title_class) or None


def decode(raw: bytes, declared: str | None = None) -> str:
    """Bytes of a page → text, in the charset the server or the page itself declares.

    Official German pages are still often ISO-8859-1; decoding them as UTF-8 turns every umlaut
    into a replacement character, and BM25 would then never match "Umsätze".
    """
    charset = declared
    if charset is None:
        head = raw[:2048].decode("ascii", errors="ignore")
        found = re.search(r"charset=[\"']?([\w-]+)", head, re.IGNORECASE)
        charset = found.group(1) if found else "utf-8"
    return raw.decode(charset)
