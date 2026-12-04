"""Validate the active pack's corpus and print a summary.

    uv run python -m rag.ingest            # RAG_DOMAIN selects the pack (default: steuer)

Read-only for now: the web app's ``corpus.json`` is still built by the TypeScript ingest.
"""

from __future__ import annotations

import sys
from collections import Counter

from rag.domain import PackError, active_pack
from rag.ingest.markdown import CorpusError, read_corpus


def main() -> int:
    try:
        pack = active_pack()
        documents = read_corpus(pack)
    except (PackError, CorpusError) as error:
        print(f"✗ {error}", file=sys.stderr)
        return 1

    per_tier = Counter(d.tier for d in documents)
    print(f"Pack {pack.name}: {len(documents)} documents from {pack.corpus_dir}")
    for tier in pack.tiers:
        print(f"  {tier:<22} {per_tier[tier]}")
    for doc in documents:
        warning = "  ⚠ no aliases" if not doc.aliases else ""
        public = f" (public: {', '.join(doc.public_sections)})" if doc.public_sections else ""
        print(f"  {doc.id:<22} {len(doc.text):>6} characters  {doc.visibility}{public}{warning}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
