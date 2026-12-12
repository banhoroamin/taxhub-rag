"""Parity: the Python reader and chunker and the TypeScript ingest see the same corpus.

``apps/web/data/corpus.json`` is what ``npm run ingest`` produced from ``corpus/``. Until the
Python service builds the index itself, any difference between the two readers is a bug: the eval
would score one corpus while the app answers from another.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from rag.domain import load_pack
from rag.ingest.chunking import chunk_corpus
from rag.ingest.markdown import read_corpus

SERVICE = Path(__file__).resolve().parents[1]
CORPUS_JSON = SERVICE.parents[1] / "apps" / "web" / "data" / "corpus.json"


def _ts_chunks() -> dict[str, dict[str, Any]]:
    data = json.loads(CORPUS_JSON.read_text(encoding="utf-8"))
    return {c["id"]: c for c in data["chunks"]}


def test_python_chunks_match_typescript_ingest() -> None:
    pack = load_pack(SERVICE / "domains" / "steuer")
    chunks = chunk_corpus(read_corpus(pack), pack)
    ts = _ts_chunks()

    assert [c.id for c in chunks] == list(ts), "same chunks, same order"
    for chunk in chunks:
        expected = ts[chunk.id]
        assert chunk.document_id == expected["dokumentId"], chunk.id
        assert chunk.section == expected["abschnitt"], chunk.id
        assert chunk.tier == expected["tier"], chunk.id
        assert chunk.work == expected["werk"], chunk.id
        assert chunk.citation == expected["fundstelle"], chunk.id
        assert chunk.title == expected["titel"], chunk.id
        assert chunk.heading == expected["ueberschrift"], chunk.id
        assert chunk.source_url == expected["quelle"], chunk.id
        # The TypeScript ingest writes "ohne Angabe" for a missing version; Python keeps None.
        assert (chunk.version or "ohne Angabe") == expected["stand"], chunk.id
        assert list(chunk.aliases) == expected["aliase"], chunk.id
        assert chunk.text == expected["text"], chunk.id
        assert list(chunk.char_span) == expected["zeichen"], chunk.id
        assert chunk.visibility == expected["sichtbarkeit"], chunk.id
        assert chunk.content_hash == expected["hash"], chunk.id
        assert [list(s) for s in chunk.sentences] == expected["saetze"], chunk.id
        assert chunk.url == expected["url"], chunk.id
