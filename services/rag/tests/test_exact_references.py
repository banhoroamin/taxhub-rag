"""Phase 2 exit criterion: a paragraph asked for by its number comes first, in today's ranking.

With the committed vectors and scores, so a change to corpus, tokenizer, fusion or order that loses
one fails here.
"""

from __future__ import annotations

import re

import numpy as np
import pytest

from rag.domain import DOMAINS_DIR, VISIBLE_TO, load_pack
from rag.embed.inputs import DIMENSIONS
from rag.embed.store import load_store
from rag.eval.dataset import load_cases
from rag.eval.probe_references import EXACT_REF, probe_questions
from rag.eval.run_bm25 import build_index
from rag.eval.run_hybrid import hybrid_index
from rag.eval.run_rerank import CANDIDATES, RerankedSearch, reranked_search
from rag.rerank.inputs import STAGES
from rag.rerank.store import load_scores
from rag.retrieval.hybrid import HybridIndex

PACK = load_pack(DOMAINS_DIR / "steuer")
LEXICAL, CHUNKS = build_index(PACK)


@pytest.fixture(scope="module")
def hybrid() -> HybridIndex:
    assert PACK.embeddings_dir is not None
    return hybrid_index(STAGES["header"], LEXICAL, CHUNKS, load_store(PACK.embeddings_dir))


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


def test_every_paragraph_comes_first_when_asked_for_without_an_absatz(hybrid: HybridIndex) -> None:
    """ "§ 14 UStG", which so many letters cite that BM25 has its own text at place 60 and below.

    These questions have no committed vectors. Which document comes first does not depend on them,
    so one that means nothing will do; which Absatz of it does, and is not checked.
    """
    nothing = np.full(DIMENSIONS, DIMENSIONS**-0.5, dtype=np.float32)
    wanted = {
        f"Was regelt § {found[1]} {found[2]}?": chunk.document_id
        for chunk in CHUNKS
        if (found := re.fullmatch(r"§ (\S+)(?: Abs\. \S+)? (\w+)", chunk.citation))
    }
    assert len(wanted) >= 23
    for question, document in wanted.items():
        first = hybrid.search(question, nothing, VISIBLE_TO["client"])[0]
        assert first.chunk.document_id == document, question
        assert first.matches_reference


@pytest.mark.parametrize(
    ("question", "other"),
    [
        ("Ist die Vermietung nach § 4 Nr. 12 UStG steuerfrei?", "EStG-4"),
        ("Was muss nach § 14 UStDV auf die Rechnung?", "UStG-14"),
        ("Was regelt § 14 BGB?", "UStG-14"),
    ],
)
def test_another_laws_paragraph_of_that_number_is_not_lifted(
    hybrid: HybridIndex, question: str, other: str
) -> None:
    nothing = np.full(DIMENSIONS, DIMENSIONS**-0.5, dtype=np.float32)
    first = hybrid.search(question, nothing, VISIBLE_TO["client"])[0]
    assert first.chunk.document_id != other
