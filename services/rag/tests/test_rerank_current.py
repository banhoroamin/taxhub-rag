"""The committed rerank scores belong to the current corpus, questions and hybrids."""

from __future__ import annotations

from rag.domain import DOMAINS_DIR, load_pack
from rag.eval.run_bm25 import build_index
from rag.rerank.__main__ import asked_questions, needed_pairs
from rag.rerank.store import load_scores


def test_every_pair_has_its_score_and_no_score_is_left_over() -> None:
    pack = load_pack(DOMAINS_DIR / "steuer")
    assert pack.rerank_dir is not None
    _, chunks = build_index(pack)
    needed = needed_pairs(pack, chunks, asked_questions(pack, chunks)).keys()
    stored = load_scores(pack.rerank_dir).scores.keys()
    assert needed == stored, (
        f"{len(needed - stored)} scores missing, {len(stored - needed)} left over: "
        "run `make rerank` and commit services/rag/domains/steuer/rerank/"
    )
