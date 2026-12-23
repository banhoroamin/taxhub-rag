"""The committed rewrites belong to the current questions, prompts and model."""

from __future__ import annotations

from rag.domain import DOMAINS_DIR, load_pack
from rag.eval.run_bm25 import build_index
from rag.rewrite.__main__ import needed_rewrites
from rag.rewrite.inputs import MODEL
from rag.rewrite.store import load_rewrites


def test_every_question_has_its_rewrites_and_none_is_left_over() -> None:
    pack = load_pack(DOMAINS_DIR / "steuer")
    assert pack.rewrite_dir is not None
    needed = needed_rewrites(pack, build_index(pack)[1])
    assert len({request.question for request in needed.values()}) == 106
    stored = load_rewrites(pack.rewrite_dir)
    assert stored.model == MODEL and needed.keys() == stored.rewrites.keys(), (
        f"{len(needed.keys() - stored.rewrites.keys())} rewrites missing, "
        f"{len(stored.rewrites.keys() - needed.keys())} left over: "
        "run `make rewrite` and commit services/rag/domains/steuer/rewrite/"
    )
