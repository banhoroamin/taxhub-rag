"""Whole documents, so that a cited section can be shown where it stands.

A citation names one Absatz. Whether it says what an answer claims often depends on its neighbours,
so the page shows them too. Hidden sections are left out here as in every search (ADR 0006).
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence

from rag.domain import VISIBLE_TO
from rag.ingest.chunking import Chunk


class Documents:
    def __init__(self, chunks: Sequence[Chunk]) -> None:
        self._sections: dict[str, list[Chunk]] = defaultdict(list)
        for chunk in chunks:
            self._sections[chunk.document_id].append(chunk)

    def sections(self, document_id: str, audience: str) -> list[Chunk]:
        """In the order of the document. Empty if there is nothing ``audience`` may see: an unknown
        document and a hidden one look the same, or asking would tell which internal ones exist."""
        visible = VISIBLE_TO[audience]
        return [c for c in self._sections.get(document_id, []) if c.visibility in visible]
