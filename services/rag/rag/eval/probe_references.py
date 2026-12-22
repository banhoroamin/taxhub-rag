"""Does asking for a paragraph by its number find it, however the reference is written?

The golden set only writes "§ 19 Abs. 2 UStG"; people and authorities also write "Absatz", add
"Satz 1" or leave the law out. This probe asks "Was regelt <citation>?" for every Absatz of every
statute, in five spellings, as a client, and prints how often the right document and the right
Absatz come first, and how often they are among the 12 passages the app sends to the model.
The questions are generated, not real ones: use it to compare two versions of the tokenizer or two
retrievers, never as a measure of quality. The first spelling also has committed vectors, so that
``rag.eval.fusion_check`` can ask it of dense and hybrid retrieval.

Usage:
    python -m rag.eval.probe_references
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from rag.domain import VISIBLE_TO, active_pack
from rag.eval.dataset import Case
from rag.eval.run_bm25 import build_index
from rag.ingest.chunking import Chunk

_ABSATZ = re.compile(r"Abs\. (\d+[a-z]?)( \S+)$")
CANDIDATES = 12
EXACT_REF = "exact_ref"
"""The golden cases that cite a paragraph."""
SPELLINGS = {
    "Abs. 3": r"Abs. \1\2",
    "Absatz 3": r"Absatz \1\2",
    "Abs. 3 Satz 1": r"Abs. \1 Satz 1\2",
    "Absatz 3 Satz 1": r"Absatz \1 Satz 1\2",
    "Abs. 3, no law": r"Abs. \1",
}


def probe_questions(
    chunks: Sequence[Chunk], pattern: str = SPELLINGS["Abs. 3"]
) -> list[tuple[Chunk, str]]:
    """Every Absatz of every statute, and the question that asks for it."""
    return [
        (chunk, f"Was regelt {_ABSATZ.sub(pattern, chunk.citation)}?")
        for chunk in chunks
        if _ABSATZ.search(chunk.citation)
    ]


def section_named(question: str, expected: Chunk) -> str | None:
    """The question with the paragraph it is about, but not the Absatz: "... (§ 19 UStG)"."""
    if not _ABSATZ.search(expected.citation):
        return None
    return f"{question} ({' '.join(_ABSATZ.sub(r'\2', expected.citation).split())})"


def name_sections(cases: Sequence[Case], chunks: Sequence[Chunk]) -> list[tuple[Case, str]]:
    """The golden questions about a statute, each naming its section and not the Absatz.

    An approximation: the reworded questions have no vector, so dense retrieval gets the original
    one. Shown in the report, not used by the rule: it was added after the rule was written.
    """
    by_id = {chunk.id: chunk for chunk in chunks}
    named = []
    for case in cases:
        if case.type != EXACT_REF:
            texts = [section_named(case.question, by_id[span]) for span in case.expected_spans]
            named += [(case, text) for text in texts if text][:1]
    return named


def main() -> None:
    index, chunks = build_index(active_pack())
    print("| Spelling | n | document first | Absatz first | document in 12 | Absatz in 12 |")
    print("|---|---|---|---|---|---|")
    for spelling, pattern in SPELLINGS.items():
        counts = [0, 0, 0, 0]
        asked = probe_questions(chunks, pattern)
        for chunk, question in asked:
            hits = index.search(question, VISIBLE_TO["client"], CANDIDATES)
            documents = [hit.chunk.document_id == chunk.document_id for hit in hits]
            sections = [hit.chunk.id == chunk.id for hit in hits]
            for i, found in enumerate((documents[:1], sections[:1], documents, sections)):
                counts[i] += any(found)
        print(f"| {spelling} | {len(asked)} | " + " | ".join(map(str, counts)) + " |")


if __name__ == "__main__":
    main()
