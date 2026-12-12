"""The intermediate document model every parser produces.

Whatever the source format, a parser's job ends when it has produced a ``Document``. Official HTML
pages are imported into Markdown once (``rag.ingest.importer``, ADR 0008), so the corpus readers
see Markdown only. Chunkers only ever see ``Document``s, so adding a format
never touches chunking, and changing chunking never touches parsing.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from rag.domain import PUBLIC


@dataclass(frozen=True)
class Document:
    id: str
    """Stable citation id, e.g. ``UStG-19``. Chunk ids extend it (``UStG-19#abs3``)."""
    tier: str
    """Source category, one of the pack's tiers (statute, guidance, firm handbook, ...)."""
    work: str
    """The work the document belongs to, e.g. "Umsatzsteuergesetz (UStG)"."""
    citation: str
    """How a professional cites it, e.g. "§ 19 UStG"."""
    title: str
    source_url: str
    version: str | None
    """Which version of the text this is (for statutes: amending act and date in force)."""
    aliases: tuple[str, ...]
    """Words users say that the text itself never uses ("Kleinunternehmerregelung")."""
    text: str
    """Verbatim source text, never paraphrased."""
    path: Path
    visibility: str
    """Visibility of every section not listed in ``public_sections`` (the tier's default)."""
    public_sections: tuple[str, ...] = ()
    """Sections of an internal document that clients may see, e.g. ("1.4", "1.5")."""
    pages: tuple[tuple[str, int], ...] = ()
    """For a document imported from a PDF: (section, page) where a new page starts, in order.
    A section is on the page of the last entry at or before it: ``(("1", 3), ("5", 4))`` puts
    sections 1 to 4 on page 3."""

    def visibility_of(self, section: str | None = None) -> str:
        """Who may see a section (``"2.5"`` in ``KANZLEI-FRIST-01#2.5``), or the whole document.

        A whole document counts as public only if it is public by default: one internal section
        is enough to keep the full text away from clients.
        """
        if self.visibility == PUBLIC or (section is not None and section in self.public_sections):
            return PUBLIC
        return self.visibility
