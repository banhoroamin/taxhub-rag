"""The generated reference questions."""

from __future__ import annotations

from rag.domain import DOMAINS_DIR, load_pack
from rag.eval.probe_references import probe_questions
from rag.ingest.chunking import chunk_corpus
from rag.ingest.markdown import read_corpus

PACK = load_pack(DOMAINS_DIR / "steuer")
CHUNKS = chunk_corpus(read_corpus(PACK), PACK)


def test_every_absatz_of_a_statute_is_asked_for_once() -> None:
    asked = {chunk.id: question for chunk, question in probe_questions(CHUNKS)}
    assert asked["UStG-19#abs3"] == "Was regelt § 19 Abs. 3 UStG?"
    assert "GoBD#rz121" not in asked
    assert len(asked) == len(set(asked.values())) == 168
