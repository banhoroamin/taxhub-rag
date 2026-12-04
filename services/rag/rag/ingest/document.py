"""The intermediate document model every parser produces.

Markdown today, HTML and PDF later (ROADMAP, Phase 1): whatever the source format, a parser's job
ends when it has produced a ``Document``. Chunkers only ever see ``Document``s, so adding a format
never touches chunking, and changing chunking never touches parsing.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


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
