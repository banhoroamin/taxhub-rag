"""The reference graph: which passage points to which.

Every passage is a point, every reference an arrow. "Absatz 5" of a statute says who owes the tax
"in den in Absatz 2 genannten Fällen": the search may find Absatz 5 alone, but the arrow leads to
the cases. *Forward* is what a passage points to, *backward* what points to it.

The references are read from the text (:mod:`rag.ingest.references`) and looked up here among the
indexed passages. What is not indexed is counted, not forgotten: once the document is added, the
next start finds it. The graph is built from the texts at every start, like the BM25 index, so it
can never be out of date.

:func:`with_linked` uses it: the best passages of a ranking stay as they are, and a few passages
they point to, or that point to them, follow. One *hop* only: what those point to is not followed
again, because every further hop multiplies the passages and says less about the question.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence, Set
from dataclasses import dataclass, field
from functools import cached_property

from rag.domain import DomainPack
from rag.ingest.chunking import Chunk
from rag.ingest.document import Document
from rag.ingest.references import Reference, ReferenceReader, own_law

KEPT = 12
"""How many passages of the ranking come first, untouched."""
SEEDS = 3
"""How many of the best have their references followed."""
ADDED = 3
"""At most so many linked passages are added."""

FORWARD, BACKWARD = "forward", "backward"


@dataclass(frozen=True)
class Link:
    source: str
    """Id of the passage that refers."""
    target: str
    """Id of the passage it means."""
    words: str
    """The reference as written: "Absatz 2 Nummer 1"."""


@dataclass(frozen=True)
class ReferenceGraph:
    links: tuple[Link, ...] = ()
    """By source in corpus order, then by place in the text."""
    whole: tuple[tuple[str, str], ...] = ()
    """Passage and citation of each reference to a whole document of several passages. It does not
    say which one it means, so it is not followed."""
    missing: Counter[str] = field(default_factory=Counter)
    """Citation → how many passages refer to it although it is not indexed."""
    left_out: Counter[str] = field(default_factory=Counter)
    """Why other references could not be followed (:mod:`rag.ingest.references`)."""

    @cached_property
    def _by_source(self) -> dict[str, list[Link]]:
        return _grouped(self.links, lambda link: link.source)

    @cached_property
    def _by_target(self) -> dict[str, list[Link]]:
        return _grouped(self.links, lambda link: link.target)

    def forward(self, chunk_id: str) -> tuple[Link, ...]:
        return tuple(self._by_source.get(chunk_id, ()))

    def backward(self, chunk_id: str) -> tuple[Link, ...]:
        return tuple(self._by_target.get(chunk_id, ()))

    @classmethod
    def build(
        cls, documents: Iterable[Document], chunks: Sequence[Chunk], pack: DomainPack
    ) -> ReferenceGraph:
        """``chunks`` are the passages of ``documents``, in corpus order."""
        if pack.references is None:
            return cls()
        reader = ReferenceReader(pack.references)
        targets = _Targets(documents, chunks, pack)
        links: dict[tuple[str, str], Link] = {}  # the first reference to a target explains the link
        whole: dict[tuple[str, str], None] = {}
        missing: Counter[str] = Counter()
        left_out: Counter[str] = Counter()
        for chunk in chunks:
            document = targets.documents[chunk.document_id]
            reading = reader.read(
                chunk.text, chunk.tier, document.citation, own_law(document, pack)
            )
            left_out.update(reading.left_out)
            absent: list[str] = []
            for reference in reading.references:
                found, not_there = targets.find(reference)
                absent += not_there
                if reference.section is None and len(found) > 1:
                    if chunk.document_id != found[0].document_id:
                        whole[chunk.id, reference.document] = None
                    continue
                words = " ".join(chunk.text[reference.start : reference.end].split())
                for target in found:
                    if target.id != chunk.id:
                        links.setdefault((chunk.id, target.id), Link(chunk.id, target.id, words))
            missing.update(dict.fromkeys(absent).keys())  # once per passage, in text order
        return cls(tuple(links.values()), tuple(whole), missing, left_out)


@dataclass(frozen=True)
class Passage:
    chunk: Chunk
    link: Link | None = None
    """The reference it was added for; None if it is here for its place in the ranking."""
    direction: str | None = None


def with_linked(
    ranking: Sequence[Chunk],
    graph: ReferenceGraph,
    directions: Sequence[str],
    chunks: Mapping[str, Chunk],
    similarity: Callable[[Chunk], float],
    visible: Set[str],
) -> list[Passage]:
    """The first ``KEPT`` of the ranking, up to ``ADDED`` passages linked with the best ``SEEDS``,
    then the next of the ranking: ``KEPT + ADDED`` in all, if there are so many.

    ``ranking`` holds what the caller may see, best first. ``chunks`` is every indexed passage by
    id, so each linked one is checked against ``visible`` before anything is chosen (ADR 0006). If
    there are too many, those most similar to the question win: a passage may refer to ten others,
    and their order in the text says nothing about which one the question needs.
    """
    kept = [Passage(chunk) for chunk in ranking[:KEPT]]
    here = {passage.chunk.id for passage in kept}
    reached: dict[str, Passage] = {}
    for seed in ranking[:SEEDS]:
        for direction in directions:
            forward = direction == FORWARD
            for link in graph.forward(seed.id) if forward else graph.backward(seed.id):
                chunk = chunks[link.target if forward else link.source]
                if chunk.id not in here and chunk.visibility in visible:
                    reached.setdefault(chunk.id, Passage(chunk, link, direction))
    # Python's sort keeps the order of equals: the order they were reached in.
    linked = sorted(reached.values(), key=lambda passage: -similarity(passage.chunk))[:ADDED]
    here |= {passage.chunk.id for passage in linked}
    rest = [Passage(chunk) for chunk in ranking[KEPT:] if chunk.id not in here]
    return [*kept, *linked, *rest][: KEPT + ADDED]


def _grouped(links: Iterable[Link], end: Callable[[Link], str]) -> dict[str, list[Link]]:
    groups = defaultdict[str, list[Link]](list)
    for link in links:
        groups[end(link)].append(link)
    return dict(groups)


class _Targets:
    """The indexed passages, findable by document citation and section."""

    def __init__(
        self, documents: Iterable[Document], chunks: Sequence[Chunk], pack: DomainPack
    ) -> None:
        self._pack = pack
        self.documents = {document.id: document for document in documents}
        self._by_citation = {document.citation: document for document in self.documents.values()}
        self._passages = defaultdict[str, list[Chunk]](list)
        for chunk in chunks:
            self._passages[chunk.document_id].append(chunk)

    def find(self, reference: Reference) -> tuple[list[Chunk], list[str]]:
        """The passages a reference means, and the citations of those that are not indexed."""
        document = self._by_citation.get(reference.document)
        if document is None:
            return [], [reference.document]
        passages = self._passages[document.id]
        if reference.section is None:
            return passages, []
        marker = self._pack.marker_for(document.tier)
        if marker is None:
            return [], [reference.document]
        places = {passage.section: place for place, passage in enumerate(passages)}
        ends = [reference.section, reference.upto or reference.section]
        if absent := [end for end in dict.fromkeys(ends) if marker.section_id(end) not in places]:
            citations = (marker.section_citation(document.citation, end) for end in absent)
            return [], [citation or reference.document for citation in citations]
        # Passages are in the order of the text, so 2a lies between 2 and 3 without counting.
        first, last = (places[marker.section_id(end)] for end in ends)
        return passages[first : last + 1], []
