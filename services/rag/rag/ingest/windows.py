"""Windows: pieces of a document of roughly equal size, to search in (cite with sections).

A *section* (:mod:`rag.ingest.chunking`) follows the structure of the law, so one is a single line
and another fills pages. A *window* is a stretch of a fixed number of characters, cut without
looking at that structure. Neighbouring windows share their edge, the *overlap*: the text at a cut
also appears in the next window, so a sentence shorter than the overlap is whole in one of them.

A window is a :class:`~rag.ingest.chunking.Chunk`, so every index takes it unchanged. It is only
searched, never cited: :func:`stands_for` leads from a window back to the sections.

A window never holds text of two visibilities (ADR 0006). Calling a mixed window internal would be
safe too, but would hide from clients a public section next to an internal one.
"""

from __future__ import annotations

import re
from bisect import bisect_left, bisect_right
from collections.abc import Iterator, Sequence
from itertools import groupby

from rag.ingest.chunking import Chunk
from rag.ingest.document import Document
from rag.ingest.links import section_url

SIZE = 720
"""Characters in a window: close to the mean section of the tax corpus (694), so that a comparison
with sections measures equal length against unequal, not more text against less."""

OVERLAP = 0.15
"""The part of the size that a window shares with the one before."""


def _spans(text: str, lo: int, hi: int, size: int) -> Iterator[tuple[int, int]]:
    """Where the windows of ``text[lo:hi]`` start and end, always between words."""
    words = [(lo + m.start(), lo + m.end()) for m in re.finditer(r"\S+", text[lo:hi])]
    starts = [start for start, _ in words]
    overlap = round(size * OVERLAP)
    first = 0
    while first < len(words):
        # The last word that begins within the size, whole: so never shorter than one word.
        last = bisect_left(starts, starts[first] + size) - 1
        end = words[last][1]
        yield starts[first], end
        if last == len(words) - 1:
            return
        # The word at the overlap's distance from the end; after a very long word that would be
        # this window's own start, so move on by at least one word.
        first = max(bisect_right(starts, end - overlap) - 1, first + 1)


def cut(document: Document, sections: Sequence[Chunk], size: int = SIZE) -> list[Chunk]:
    """The windows of one document, given its sections in text order.

    The sections only say where visibility changes: neighbours of the same visibility form a run,
    and each run is cut on its own.
    """
    windows: list[Chunk] = []
    for visibility, group in groupby(sections, key=lambda s: s.visibility):
        run = list(group)
        for start, end in _spans(document.text, run[0].char_span[0], run[-1].char_span[1], size):
            windows.append(
                Chunk(
                    # "#" as in section ids: what is before it names the document.
                    id=f"{document.id}#w{len(windows) + 1}",
                    document_id=document.id,
                    section=None,
                    tier=document.tier,
                    work=document.work,
                    citation=document.citation,
                    title=document.title,
                    heading=None,
                    source_url=document.source_url,
                    version=document.version,
                    aliases=document.aliases,
                    text=document.text[start:end],
                    char_span=(start, end),
                    visibility=visibility,
                    url=section_url(document, ()),
                )
            )
    return windows


def cut_corpus(
    documents: Sequence[Document], sections: Sequence[Chunk], size: int = SIZE
) -> list[Chunk]:
    of_document: dict[str, list[Chunk]] = {}
    for section in sections:
        of_document.setdefault(section.document_id, []).append(section)
    return [w for doc in documents for w in cut(doc, of_document.get(doc.id, []), size)]


def stands_for(window: Chunk, sections: Sequence[Chunk]) -> list[Chunk]:
    """The sections a window answers for, in text order.

    One that lies at least half in the window, or that fills at least half of it. The second rule
    is for a section far longer than a window, which no window could hold half of.
    """
    start, end = window.char_span
    found = []
    for section in sections:
        if section.document_id != window.document_id:
            continue
        first, last = section.char_span
        shared = min(end, last) - max(start, first)
        if 2 * shared >= min(last - first, end - start):
            found.append(section)
    return sorted(found, key=lambda s: s.char_span)
