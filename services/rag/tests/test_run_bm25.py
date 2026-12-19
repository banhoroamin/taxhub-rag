"""Evaluation runs of the Python BM25, with and without the audience filter."""

from __future__ import annotations

import pytest

from rag.domain import DOMAINS_DIR, load_pack
from rag.eval.dataset import load_cases
from rag.eval.retrieval import evaluate, is_filtered
from rag.eval.run_bm25 import bm25_run, build_index

PACK = load_pack(DOMAINS_DIR / "steuer")


@pytest.mark.parametrize("by_audience", [True, False])
def test_a_run_searches_each_case_as_its_audience(by_audience: bool) -> None:
    index, chunks = build_index(PACK)
    internal = {c.id for c in chunks if c.visibility == "internal"}
    cases = load_cases(PACK.golden_set)

    run = bm25_run(index, chunks, cases, by_audience=by_audience)
    assert is_filtered(run) is by_audience
    assert run["system"] == ("bm25-py" if by_audience else "bm25-py-unfiltered")
    evaluate(cases, run)  # the format the report reads, with a result for every case

    def exposed(audience: str) -> bool:
        return any(
            hit["id"] in internal
            for case in cases
            if case.audience == audience
            for hit in run["results"][case.id]
        )

    assert exposed("client") is not by_audience
    assert exposed("staff")  # the filter must not take the handbook from the staff
