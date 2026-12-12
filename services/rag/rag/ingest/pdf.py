"""Turn a PDF into corpus text: one line per paragraph, layout noise removed.

A PDF has no paragraphs, only lines placed on pages. Text extraction (``pypdf``) gives those lines
back with what a printed page adds around the text: page headers ("Seite 11"), words broken at the
end of a line ("Ein-" / "satz"), a table of contents. This module rebuilds the text the way the
corpus files are written, so the pack's section markers find each numbered paragraph at the start
of a line:

1. strip what the pack calls layout (``strip_patterns``: page headers),
2. keep the body between ``start`` and ``end`` (per document: the table of contents goes),
3. join lines into blocks. A block starts at a numbered paragraph ("38 Dies gilt ..."), a heading
   (``heading_patterns``), a bullet or an example (``block_patterns``); every other line
   continues the block before it,
4. inside a block, re-join words broken at a line end: "Ein-" + "satz" → "Einsatz", "BMF-" +
   "Schreiben" → "BMF-Schreiben", but "Ein-" + "und Ausgaben" keeps its hyphen and space,
5. repair umlauts: some PDFs store "ü" as "u" plus a combining diaeresis, and the extraction puts a
   space after it ("Zumutbarkeitsgrü nden"). The space goes, and the text is normalised to the
   composed form (NFC), the one the tokenizer folds ("ü" → "ue").

Numbered paragraphs are recognised by counting, not by shape: a line that starts with a number is
a paragraph only if that number is the next one expected. "12 Monate nach ..." wrapped to the start
of a line is not paragraph 12 when the last paragraph was 57.

Which patterns mean what is publisher-specific (``[import.pdf]`` in pack.toml); this module knows
only PDFs. ``pypdf`` is used for extraction: pure Python, BSD licence, and on the tax pack's PDFs it
keeps the paragraph number on the same line as the paragraph text.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from rag.domain import PdfLayout

# A hyphen at a line end followed by one of these words is a shortened compound ("Ein- und
# Ausgaben"), not a word broken in two.
_CONJUNCTIONS = frozenset({"und", "oder", "bzw", "sowie", "bis"})

# Opens the line that marks where a page starts (a private-use character: no PDF text uses it).
_PAGE = "\ue000"


def extract_pages(path: Path) -> list[str]:
    """The raw text of every page, in order."""
    from pypdf import PdfReader  # imported here: only imports need it, not the ingestion

    return [page.extract_text() or "" for page in PdfReader(path).pages]


def _body(text: str, start: str | None, end: str | None) -> tuple[int, int]:
    """Where the body sits in ``text``: [begin, end)."""
    begin, stop = 0, len(text)
    if start is not None:
        found = re.search(start, text, re.MULTILINE)
        if found is None:
            raise ValueError(f"start pattern {start!r} not found in the PDF text")
        begin = found.start()
    if end is not None:
        found = re.search(end, text[begin:], re.MULTILINE)
        if found is None:
            raise ValueError(f"end pattern {end!r} not found in the PDF text")
        stop = begin + found.start()
    return begin, stop


def _join(previous: str, line: str) -> str:
    """Append a continuation line to a block, repairing a word broken at the line end."""
    if previous.endswith("-"):
        if line[:1].isupper():
            return previous + line  # "BMF-" + "Schreiben": a hyphenated compound
        if line[:1].islower():
            first_word = re.match(r"[a-zäöüß]+", line)
            if first_word is None or first_word.group(0) not in _CONJUNCTIONS:
                return previous[:-1] + line
    return f"{previous} {line}"


def _repair_umlauts(text: str) -> str:
    """Drop the space extraction puts after a combining mark, then compose (NFC)."""
    text = re.sub(r"(\w[\u0300-\u036f]) (?=[a-zäöüß])", r"\1", text)
    return unicodedata.normalize("NFC", text)


@dataclass(frozen=True)
class PdfText:
    text: str
    pages: dict[str, int]
    """Numbered paragraph → the page (1, 2, 3 ... as the PDF counts them, not as printed) its
    number stands on, so a citation can open the PDF there (``#page=12``)."""


def _page_line(n: int) -> str:
    """A line of its own that says where page ``n`` starts. No layout pattern can match it, and
    it is dropped before the blocks are built."""
    return f"{_PAGE}{n}"


def read_pages(
    pages: list[str], layout: PdfLayout, start: str | None = None, end: str | None = None
) -> PdfText:
    """Corpus text from the extracted pages (see the module docstring for the steps), and the
    page of every numbered paragraph."""
    text = "\n".join(f"{_page_line(i)}\n{page}" for i, page in enumerate(pages, start=1))
    text = _repair_umlauts(text)
    for pattern in layout.strip_patterns:
        text = re.sub(pattern, "", text, flags=re.MULTILINE)
    begin, stop = _body(text, start, end)
    before = re.findall(rf"^{_PAGE}(\d+)$", text[:begin], re.MULTILINE)
    page = int(before[-1]) if before else 1

    starts = (*layout.heading_patterns, *layout.block_patterns)
    blocks: list[str] = []
    numbered: dict[str, int] = {}
    next_number = 1
    for raw in text[begin:stop].split("\n"):
        if raw.startswith(_PAGE):
            page = int(raw[len(_PAGE) :])
            continue
        line = re.sub(r"\s+", " ", raw).strip()
        if not line:
            continue
        number = re.match(r"(\d{1,3}) \S", line)
        if layout.numbered_paragraphs and number and int(number.group(1)) == next_number:
            numbered[str(next_number)] = page
            next_number += 1
            blocks.append(line)
        elif any(re.match(p, line) for p in starts) or not blocks:
            blocks.append(line)
        else:
            blocks[-1] = _join(blocks[-1], line)
    if layout.numbered_paragraphs and next_number == 1:
        raise ValueError("no numbered paragraph found: is the start pattern right?")
    return PdfText("\n".join(blocks), numbered)


def pages_to_text(
    pages: list[str], layout: PdfLayout, start: str | None = None, end: str | None = None
) -> str:
    return read_pages(pages, layout, start, end).text


def read_pdf(
    path: Path, layout: PdfLayout, start: str | None = None, end: str | None = None
) -> PdfText:
    return read_pages(extract_pages(path), layout, start, end)
