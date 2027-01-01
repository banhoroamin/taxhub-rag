"""The committed vectors belong to the current corpus and golden questions."""

from __future__ import annotations

from pathlib import Path

import pytest

from rag.domain import DOMAINS_DIR, load_pack
from rag.embed.__main__ import needed_questions
from rag.embed.inputs import VARIANTS, needed_texts
from rag.embed.store import load_store
from rag.eval.dataset import load_cases
from rag.eval.run_dense import dense_run
from rag.ingest.chunking import chunk_corpus
from rag.ingest.markdown import read_corpus

PACK = load_pack(DOMAINS_DIR / "steuer")
CHUNKS = chunk_corpus(read_corpus(PACK), PACK)
CASES = load_cases(PACK.golden_set)


def test_every_text_has_its_vector_and_no_vector_is_left_over() -> None:
    assert PACK.embeddings_dir is not None
    needed = needed_texts(CHUNKS, needed_questions(PACK, CHUNKS)).keys()
    stored = load_store(PACK.embeddings_dir).keys()
    assert needed == stored, (
        f"{len(needed - stored)} vectors missing, {len(stored - needed)} left over: "
        "run `make embed` and commit services/rag/domains/steuer/embeddings/"
    )


@pytest.mark.parametrize("store", ["exact", "chroma"])
@pytest.mark.parametrize("variant", VARIANTS)
def test_no_client_question_finds_an_internal_passage(
    variant: str, store: str, tmp_path: Path
) -> None:
    assert PACK.embeddings_dir is not None
    chroma = tmp_path if store == "chroma" else None
    run = dense_run(CHUNKS, CASES, load_store(PACK.embeddings_dir), variant, chroma_dir=chroma)
    internal = {chunk.id for chunk in CHUNKS if chunk.visibility == "internal"}
    for case in CASES:
        found = {hit["id"] for hit in run["results"][case.id]}
        assert len(found) == 25
        if case.audience == "client":
            assert not found & internal, case.id
