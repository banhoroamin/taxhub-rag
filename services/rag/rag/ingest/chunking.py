"""Structural chunking: cut each document where its own structure says a new unit begins.

A *chunk* is the unit the retriever ranks and the model cites. Until now one document was one
chunk, so the best citation possible was "§ 19 UStG" and the model received all six paragraphs to
answer a question about one. Here a statute is cut at its paragraphs ("Absätze") and the firm
handbook at its numbered sections, which is where a professional cites them:
"§ 19 Abs. 3 UStG", "Kanzlei-Handbuch, Abschnitt 2.2".

Where a document is cut is domain knowledge, so it lives in the pack (``[[chunking.markers]]``);
this module only applies it. The rules match ``apps/web/scripts/ingest.ts``, and
``tests/test_ingest_parity.py`` checks that both produce the same chunks.

A section always runs to the start of the next one, so a numbered list stays with the sentence
that introduces it (ROADMAP, Phase 1 pitfalls).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from rag.domain import DomainPack
from rag.ingest.document import Document
from rag.ingest.links import section_url
from rag.ingest.markdown import CorpusError
from rag.ingest.sentences import spans

PREAMBLE = "intro"
"""Section id of text that comes before a document's first marker."""


@dataclass(frozen=True)
class Chunk:
    id: str
    """``UStG-19#abs3``; just the document id when the document is a single chunk."""
    document_id: str
    section: str | None
    """The fragment after ``#`` (``abs3``, ``2.2``), None for a whole document."""
    tier: str
    work: str
    citation: str
    """Citation of this section: "§ 19 Abs. 3 UStG"."""
    title: str
    """The document's title, inherited: a section is still about what its document is about."""
    heading: str | None
    """The section's own heading, where it has one ("Beratene Fälle"). It is also the first line
    of ``text``, so it is searchable without being indexed twice."""
    source_url: str
    version: str | None
    aliases: tuple[str, ...]
    """Inherited from the document: a user's words for the topic fit every section of it."""
    text: str
    """Verbatim slice of the document text."""
    char_span: tuple[int, int]
    """Where ``text`` sits in ``Document.text`` (start, end), so a citation can be highlighted."""
    visibility: str
    """ADR 0006: decided per section, so a client can see a public section of an internal
    document and never the internal one next to it."""
    sentences: tuple[tuple[int, int], ...] = ()
    """Where Satz 1, 2, 3 ... sit in ``text`` (start, end), read from their numbers ("¹Ein ...
    ²Der"). Empty when the section has one sentence, or its tier is not counted by sentence."""
    url: str | None = None
    """Where the citation links to: this section in its source (``…#Abs3``, a text fragment,
    ``…pdf#page=12``), the document where the source has no deeper link, None for a source that
    is not a web address (:mod:`rag.ingest.links`, ADR 0011)."""

    @property
    def content_hash(self) -> str:
        """Fingerprint of the text: the same text always gives the same hash, any edit changes it.
        Incremental ingestion (Phase 1) uses it to re-embed only what changed."""
        return hashlib.sha256(self.text.encode("utf-8")).hexdigest()[:16]


def _chunk(
    doc: Document,
    section: str | None,
    label: str | None,
    citation: str,
    heading: str | None,
    span: tuple[int, int],
    pack: DomainPack,
    url: str | None,
) -> Chunk:
    text = doc.text[span[0] : span[1]]
    sentences: list[tuple[int, int]] = []
    if pack.sentences and doc.tier in pack.sentences.tiers:
        try:
            sentences = spans(text)
        except ValueError as error:
            # A wrong number would be a wrong citation ("Satz 3" for what is Satz 4).
            raise CorpusError(f"{doc.path.name}, section {section}: {error}") from None
    return Chunk(
        id=f"{doc.id}#{section}" if section else doc.id,
        document_id=doc.id,
        section=section,
        tier=doc.tier,
        work=doc.work,
        citation=citation,
        title=doc.title,
        heading=heading,
        source_url=doc.source_url,
        version=doc.version,
        aliases=doc.aliases,
        text=text,
        char_span=span,
        visibility=doc.visibility_of(label),
        sentences=tuple(sentences),
        url=url,
    )


def _span(text: str, start: int, end: int) -> tuple[int, int]:
    """Shrink [start, end) so it excludes surrounding whitespace."""
    piece = text[start:end]
    lead = len(piece) - len(piece.lstrip())
    return start + lead, start + len(piece.rstrip())


def chunk_document(doc: Document, pack: DomainPack) -> list[Chunk]:
    marker = pack.marker_for(doc.tier)
    starts = list(marker.pattern.finditer(doc.text)) if marker else []
    if marker is None or not starts:
        if doc.public_sections:
            # Without sections, the listed ones cannot be opened: the whole text would stay
            # internal while its author believes part of it is public. Say so instead.
            raise CorpusError(f"{doc.path.name}: public sections listed, but no section markers")
        whole = _span(doc.text, 0, len(doc.text))
        return [_chunk(doc, None, None, doc.citation, None, whole, pack, section_url(doc, ()))]

    chunks: list[Chunk] = []
    preamble = _span(doc.text, 0, starts[0].start())
    if preamble[1] > preamble[0]:
        url = section_url(doc, ())
        chunks.append(_chunk(doc, PREAMBLE, None, doc.citation, None, preamble, pack, url))

    order = [m.group("n") for m in starts]
    for i, match in enumerate(starts):
        label = match.group("n")
        end = starts[i + 1].start() if i + 1 < len(starts) else len(doc.text)
        span = _span(doc.text, match.start(), end)
        citation = marker.section_citation(doc.citation, label)
        if citation is None:
            raise CorpusError(
                f'{doc.path.name}: citation "{doc.citation}" does not match the pack\'s '
                f"citation_split for tier {doc.tier}"
            )
        heading = match.groupdict().get("heading")
        heading = heading.strip() if heading else None
        opening = match.group(0)
        url = section_url(
            doc,
            pack.links,
            label,
            label_text=opening.strip(),
            label_at=match.start() + len(opening) - len(opening.lstrip()),
            section_text=doc.text[match.end() : end],
            order=order,
        )
        section = marker.section_id(label)
        chunks.append(_chunk(doc, section, label, citation, heading, span, pack, url))

    ids = [c.id for c in chunks]
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        # Two "(2)" in one statute means a marker matched something that is not a paragraph
        # (a quoted list, a typo). Guessing which one is real would mislabel citations.
        raise CorpusError(f"{doc.path.name}: duplicate sections {duplicates}")

    labels = {m.group("n") for m in starts}
    missing = [s for s in doc.public_sections if s not in labels]
    if missing:
        raise CorpusError(f"{doc.path.name}: public sections {missing} are not sections")
    return chunks


def chunk_corpus(documents: list[Document], pack: DomainPack) -> list[Chunk]:
    return [chunk for doc in documents for chunk in chunk_document(doc, pack)]
