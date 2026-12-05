"""Validate the active pack's corpus and print a summary.

    uv run python -m rag.ingest            # RAG_DOMAIN selects the pack (default: steuer)

Read-only for now: the web app's ``corpus.json`` is still built by the TypeScript ingest, with
the same chunks (``tests/test_ingest_parity.py``).
"""

from __future__ import annotations

import sys
from collections import Counter

from rag.domain import PUBLIC, PackError, active_pack
from rag.ingest.chunking import chunk_document
from rag.ingest.markdown import CorpusError, read_corpus


def main() -> int:
    try:
        pack = active_pack()
        documents = read_corpus(pack)
        chunks = {d.id: chunk_document(d, pack) for d in documents}
    except (PackError, CorpusError) as error:
        print(f"✗ {error}", file=sys.stderr)
        return 1

    per_tier = Counter(d.tier for d in documents)
    total = sum(len(c) for c in chunks.values())
    print(f"Pack {pack.name}: {len(documents)} documents, {total} chunks from {pack.corpus_dir}")
    for tier in pack.tiers:
        print(f"  {tier:<22} {per_tier[tier]}")
    for doc in documents:
        warning = "  ⚠ no aliases" if not doc.aliases else ""
        own = chunks[doc.id]
        internal = sum(c.visibility != PUBLIC for c in own)
        print(
            f"  {doc.id:<22} {len(doc.text):>6} characters  {len(own):>3} chunks, "
            f"{internal} internal{warning}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
