"""From ranked windows back to sections: search in windows, cite with sections.

A window (:mod:`rag.ingest.windows`) is searched like a section, but nobody can cite it. So the
ranking of windows has to become a ranking of sections again. Three ways, from the simplest:

- :func:`replace_windows`: the windows decide alone. The first window gives the sections it stands
  for, then the second, and so on.
- :func:`documents`: the windows choose the document, today's search of sections the paragraph.
  Today's sections are regrouped by document, in the order of the windows.
- :func:`averaged`: both count the same. A section adds the score it has today to the score of its
  best window, both stretched to one scale first.

In all three, a section today's ranking put first for a cited paragraph stays first (ADR 0014), no
section appears twice, there are at most ``DEPTH``, and without windows today's order stays.

Both rankings come best first and were filtered by visibility before they arrive here (ADR 0006).
Nothing is filtered again: the caller guarantees that a public window stands only for public
sections.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from itertools import chain

from rag.ingest.chunking import Chunk
from rag.retrieval.hybrid import stretched
from rag.retrieval.rerank import DEPTH, RerankedHit, added

PER_DOCUMENT = 3
"""How many sections of a document :func:`documents` lets in before every document had its turn."""


@dataclass(frozen=True)
class SectionHit:
    chunk: Chunk
    """The section, which is what gets cited."""
    window: Chunk | None
    """The first window in the windows' ranking that stands for it, so that the trace can show why
    it was retrieved. ``None`` if no window found it."""


type Way = Callable[
    [Sequence[RerankedHit], Sequence[RerankedHit], Mapping[str, Sequence[Chunk]]],
    list[SectionHit],
]
"""Today's sections, the ranked windows, and for each window's id the sections it stands for, in
the order of the text."""


def final_scores(hits: Sequence[RerankedHit]) -> list[float]:
    """What ordered ``hits``: the sum of :func:`~rag.retrieval.rerank.averaged`, which a
    :class:`~rag.retrieval.rerank.RerankedHit` does not keep. Without the reranker, the hybrid's
    score alone."""
    fused = [hit.hybrid.score for hit in hits]
    read = [hit.score for hit in hits if hit.score is not None]
    return added(fused, read) if len(read) == len(hits) else stretched(fused)


def replace_windows(
    today: Sequence[RerankedHit],
    windows: Sequence[RerankedHit],
    sections_of: Mapping[str, Sequence[Chunk]],
) -> list[SectionHit]:
    place = {hit.chunk.id: n for n, hit in enumerate(today)}
    found = (
        section
        for window in windows
        # The sort keeps the order of equals: what today does not have stays in text order.
        for section in sorted(
            sections_of[window.chunk.id], key=lambda s: place.get(s.id, len(today))
        )
    )
    # Today's follow, in case the windows stand for fewer than DEPTH sections.
    order = chain(found, (hit.chunk for hit in today))
    return _hits(order, today, windows, sections_of)


def documents(
    today: Sequence[RerankedHit],
    windows: Sequence[RerankedHit],
    sections_of: Mapping[str, Sequence[Chunk]],
) -> list[SectionHit]:
    if not windows:  # grouping by document would already change today's order
        return _hits((hit.chunk for hit in today), today, windows, sections_of)
    # A dict keeps the order in which its keys came: the windows' documents, then the others.
    of_document: dict[str, list[Chunk]] = {window.chunk.document_id: [] for window in windows}
    for hit in today:
        of_document.setdefault(hit.chunk.document_id, []).append(hit.chunk)
    first = (s for sections in of_document.values() for s in sections[:PER_DOCUMENT])
    rest = (s for sections in of_document.values() for s in sections[PER_DOCUMENT:])
    return _hits(chain(first, rest), today, windows, sections_of)


def averaged(
    today: Sequence[RerankedHit],
    windows: Sequence[RerankedHit],
    sections_of: Mapping[str, Sequence[Chunk]],
) -> list[SectionHit]:
    if not windows:  # today's order is not always that of its scores
        return _hits((hit.chunk for hit in today), today, windows, sections_of)
    sections = {hit.chunk.id: hit.chunk for hit in today}
    of_today = dict(zip(sections, stretched(final_scores(today)), strict=True))
    of_window: dict[str, float] = {}
    for window, score in zip(windows, stretched(final_scores(windows)), strict=True):
        for section in sections_of[window.chunk.id]:
            sections.setdefault(section.id, section)
            of_window[section.id] = max(score, of_window.get(section.id, 0.0))
    # Equals keep the order they were added in: today's first, then the windows'.
    order = sorted(sections, key=lambda id: -(of_today.get(id, 0.0) + of_window.get(id, 0.0)))
    return _hits((sections[id] for id in order), today, windows, sections_of)


WAYS: Mapping[str, Way] = {"replace": replace_windows, "documents": documents, "averaged": averaged}


def _hits(
    order: Iterable[Chunk],
    today: Sequence[RerankedHit],
    windows: Sequence[RerankedHit],
    sections_of: Mapping[str, Sequence[Chunk]],
) -> list[SectionHit]:
    """The last step of every way: the cited section first, none twice, at most ``DEPTH``."""
    cited = [hit.chunk for hit in today if hit.matches_reference]
    unique: dict[str, Chunk] = {}
    for section in chain(cited, order):
        unique.setdefault(section.id, section)
    best: dict[str, Chunk] = {}
    for window in windows:
        for section in sections_of[window.chunk.id]:
            best.setdefault(section.id, window.chunk)
    return [SectionHit(section, best.get(id)) for id, section in list(unique.items())[:DEPTH]]
