import math

import pytest

from rag.eval.metrics import (
    collapse_to_documents,
    hit_at_k,
    ndcg_at_k,
    random_hit_at_k,
    recall_at_k,
    reciprocal_rank,
)

RANKING = ["A", "B", "C", "D"]


def test_hit_at_k() -> None:
    assert hit_at_k(RANKING, {"C"}, 2) == 0.0
    assert hit_at_k(RANKING, {"C"}, 3) == 1.0


def test_recall_counts_share_of_relevant_found() -> None:
    assert recall_at_k(RANKING, {"A", "D"}, 2) == 0.5
    assert recall_at_k(RANKING, {"A", "D"}, 4) == 1.0


def test_recall_rejects_empty_relevance() -> None:
    with pytest.raises(ValueError):
        recall_at_k(RANKING, set(), 5)


def test_reciprocal_rank_uses_first_relevant() -> None:
    assert reciprocal_rank(RANKING, {"C", "D"}) == pytest.approx(1 / 3)
    assert reciprocal_rank(RANKING, {"Z"}) == 0.0


def test_ndcg_perfect_and_partial() -> None:
    assert ndcg_at_k(["A", "B"], {"A", "B"}, 10) == pytest.approx(1.0)
    # Single relevant doc at rank 2: DCG = 1/log2(3), IDCG = 1.
    assert ndcg_at_k(RANKING, {"B"}, 10) == pytest.approx(1 / math.log2(3))


def test_random_hit_baseline() -> None:
    assert random_hit_at_k(8, 1, 1) == pytest.approx(1 / 8)
    assert random_hit_at_k(8, 1, 3) == pytest.approx(3 / 8)
    assert random_hit_at_k(8, 2, 8) == 1.0


def test_collapse_keeps_first_occurrence_per_document() -> None:
    chunks = ["UStG-19#abs3", "AO-149#abs4", "UStG-19#abs1", "HGB-257"]
    assert collapse_to_documents(chunks) == ["UStG-19", "AO-149", "HGB-257"]
