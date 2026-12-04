"""Parity: the Python reader and the TypeScript ingest see the same corpus.

``apps/web/data/corpus.json`` is what ``npm run ingest`` produced from ``corpus/``. Until the
Python service builds the index itself, any difference between the two readers is a bug: the eval
would score one corpus while the app answers from another.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from rag.domain import load_pack
from rag.ingest.markdown import read_corpus

SERVICE = Path(__file__).resolve().parents[1]
CORPUS_JSON = SERVICE.parents[1] / "apps" / "web" / "data" / "corpus.json"


def _ts_chunks() -> dict[str, dict[str, Any]]:
    data = json.loads(CORPUS_JSON.read_text(encoding="utf-8"))
    return {c["id"]: c for c in data["chunks"]}


def test_python_reader_matches_typescript_ingest() -> None:
    documents = read_corpus(load_pack(SERVICE / "domains" / "steuer"))
    ts = _ts_chunks()

    assert [d.id for d in documents] == list(ts), "same documents, same order"
    for doc in documents:
        expected = ts[doc.id]
        assert doc.tier == expected["tier"], doc.id
        assert doc.work == expected["werk"], doc.id
        assert doc.citation == expected["fundstelle"], doc.id
        assert doc.title == expected["titel"], doc.id
        assert doc.source_url == expected["quelle"], doc.id
        # The TypeScript ingest writes "ohne Angabe" for a missing version; Python keeps None.
        assert (doc.version or "ohne Angabe") == expected["stand"], doc.id
        assert list(doc.aliases) == expected["aliase"], doc.id
        assert doc.text == expected["text"], doc.id
