"""Phase 2 exit criterion: a paragraph asked for by its number comes first, in today's ranking.

With the committed vectors and scores, so a change to corpus, tokenizer, fusion or order that loses
one fails here.
"""

from __future__ import annotations

import pytest

from rag.domain import DOMAINS_DIR, load_pack
from rag.embed.store import load_store
from rag.eval.dataset import load_cases
from rag.eval.probe_references import EXACT_REF, probe_questions
from rag.eval.run_bm25 import build_index
from rag.eval.run_hybrid import hybrid_index
from rag.eval.run_rerank import CANDIDATES, RerankedSearch, reranked_search
from rag.rerank.inputs import STAGES
from rag.rerank.store import load_scores

PACK = load_pack(DOMAINS_DIR / "steuer")
LEXICAL, CHUNKS = build_index(PACK)


@pytest.fixture(scope="module")
def today() -> RerankedSearch:
    assert PACK.embeddings_dir is not None and PACK.rerank_dir is not None
    candidate = CANDIDATES["header-header-averaged-cited"]
    vectors = load_store(PACK.embeddings_dir)
    index = hybrid_index(STAGES[candidate.stage], LEXICAL, CHUNKS, vectors)
    return reranked_search(candidate, index, vectors, load_scores(PACK.rerank_dir).scores)


def test_golden_questions_that_cite_a_paragraph_get_it_first(today: RerankedSearch) -> None:
    cases = [case for case in load_cases(PACK.golden_set) if case.type == EXACT_REF]
    assert len(cases) >= 4
    for case in cases:
        assert today(case.question, case.audience)[0].chunk.id in case.expected_spans, case.id


def test_every_absatz_of_the_corpus_comes_first_when_asked_for(today: RerankedSearch) -> None:
    asked = probe_questions(CHUNKS)
    assert len(asked) >= 168
    for wanted, question in asked:
        assert today(question, "client")[0].chunk.id == wanted.id, question
