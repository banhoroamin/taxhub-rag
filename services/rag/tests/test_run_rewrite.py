"""Searching with rewrites over the golden set, with invented texts, vectors and scores."""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

import numpy as np
import pytest

from rag.domain import DOMAINS_DIR, load_pack
from rag.embed.store import StoreError, Vector, load_store
from rag.eval import run_rewrite
from rag.eval.dataset import load_cases
from rag.eval.probe_references import probe_questions
from rag.eval.run_bm25 import build_index
from rag.eval.run_hybrid import hybrid_index
from rag.eval.run_rerank import CANDIDATES, reranked_search
from rag.eval.run_rewrite import (
    BASE,
    TOP_STAGE,
    Rewriting,
    is_rewritten,
    load_rewriting,
    maintained_pairs,
    maintained_texts,
    rewrite_run,
    rewritten_search,
    search_texts,
)
from rag.retrieval.hybrid import HybridIndex
from rag.retrieval.tokenizer import Tokenizer
from rag.rewrite.inputs import TECHNIQUES, Model, Request, key
from rag.rewrite.store import Rewrite, Stored, load_rewrites
from tests.test_run_rerank import Invented

PACK = load_pack(DOMAINS_DIR / "steuer")
LEXICAL, CHUNKS = build_index(PACK)
CASES = load_cases(PACK.golden_set)
assert PACK.tokenizer is not None and PACK.embeddings_dir is not None
assert PACK.rewrite_dir is not None
REWRITES = PACK.rewrite_dir
TOKENIZER = Tokenizer(PACK.tokenizer)
VECTORS = load_store(PACK.embeddings_dir)
MODEL = Model("m", "d")
PROMPTS = dict.fromkeys(TECHNIQUES, "p")
MADE_UP = "Mobilfunkgeräte nach § 13b UStG im Sinne des Gesetzes, Fassung"


class SomeVector(dict[str, Vector]):
    """The stored vectors, and an arbitrary one for any other text."""

    def __missing__(self, key: str) -> Vector:
        vector = np.random.default_rng(int(key[:8], 16)).normal(size=1024).astype(np.float32)
        return vector / np.linalg.norm(vector)


class Recording:
    """An index that remembers what was searched for."""

    def __init__(self, index: HybridIndex) -> None:
        self.index, self.asked = index, list[tuple[str, Vector]]()

    def search(self, question: str, vector: Vector, *rest: Any) -> Any:
        self.asked.append((question, vector))
        return self.index.search(question, vector, *rest)


def answered(raw: str | None = None) -> Stored:
    """Every question that is rewritten got ``raw``, or made-up texts."""
    rewrites = {}
    for case in CASES:
        for technique, count in TECHNIQUES.items():
            texts = [f"{MADE_UP} {i} {case.id}" for i in range(count)]
            rewrites[key(Request(technique, "p", case.question), MODEL)] = Rewrite(
                case.question, technique, json.dumps({"texts": texts}) if raw is None else raw
            )
    return Stored(MODEL, rewrites, {})


def rewriting(
    stored: Stored, vectors: Mapping[str, Vector] | None = None, index: Any = None
) -> Rewriting:
    index = index or hybrid_index(TOP_STAGE, LEXICAL, CHUNKS, VECTORS)
    return Rewriting(
        index, TOKENIZER, SomeVector(VECTORS) if vectors is None else vectors, stored, PROMPTS
    )


def order(search: Any, question: str, audience: str = "client") -> list[str]:
    return [hit.chunk.id for hit in search(question, audience)]


def test_a_question_that_names_a_paragraph_is_not_rewritten() -> None:
    assert is_rewritten("Muss ich Steuern zahlen?", TOKENIZER)
    assert not is_rewritten("Was regelt § 19 Abs. 3 UStG?", TOKENIZER)
    assert sum(is_rewritten(case.question, TOKENIZER) for case in CASES) == 106


def test_references_are_only_kept_where_no_word_is_searched() -> None:
    def texts(technique: str, *said: str) -> list[str]:
        raw = json.dumps({"texts": said})
        return search_texts(Rewrite("q", technique, raw), TOKENIZER)

    (left,) = texts("legal", "Steuer nach § 13b UStG bei Mobilfunkgeräten")
    assert not TOKENIZER.references(left) and "Mobilfunkgeräten" in left
    assert texts("hyde", "Steuer nach § 13b UStG") == ["Steuer nach § 13b UStG"]
    assert texts("legal", "§ 13b UStG") == []  # nothing is left to search for
    assert texts("multi", "a", "b") == []


@pytest.mark.parametrize("technique", TECHNIQUES)
def test_without_a_usable_rewrite_the_ranking_is_todays(technique: str) -> None:
    index = hybrid_index(TOP_STAGE, LEXICAL, CHUNKS, VECTORS)
    today = reranked_search(CANDIDATES[BASE], index, VECTORS, Invented())
    broken = rewritten_search(technique, rewriting(answered("kaputt")), Invented())
    working = rewritten_search(technique, rewriting(answered()), Invented())
    changed = 0
    for case in CASES:
        expected = order(today, case.question, case.audience)
        assert order(broken, case.question, case.audience) == expected
        new = order(working, case.question, case.audience)
        if case.type == "exact_ref":
            assert new == expected
        changed += new != expected
    assert changed > 50  # otherwise this test would prove nothing


def test_paragraphs_asked_for_by_number_rank_exactly_as_today() -> None:
    index = hybrid_index(TOP_STAGE, LEXICAL, CHUNKS, VECTORS)
    today = reranked_search(CANDIDATES[BASE], index, VECTORS, Invented())
    new = rewritten_search("legal", rewriting(answered()), Invented())
    for _, question in probe_questions(CHUNKS):
        assert order(new, question) == order(today, question), question


def test_the_made_up_paragraph_never_reaches_bm25() -> None:
    index = Recording(hybrid_index(TOP_STAGE, LEXICAL, CHUNKS, VECTORS))
    question = "Muss der Verkäufer von Smartphones Umsatzsteuer berechnen?"
    stored = Stored(
        MODEL,
        {
            key(Request("hyde", "p", question), MODEL): Rewrite(
                question, "hyde", json.dumps({"texts": [MADE_UP]})
            )
        },
        {},
    )
    rewriting(stored, index=index).hits("hyde", question, "client")
    assert [asked for asked, _ in index.asked] == [question, question]
    assert not np.array_equal(index.asked[0][1], index.asked[1][1])


@pytest.mark.parametrize("technique", TECHNIQUES)
def test_no_internal_passage_reaches_a_client(technique: str) -> None:
    search = rewritten_search(technique, rewriting(answered()), Invented())
    staff = 0
    for case in CASES:
        hits = search(case.question, case.audience)
        assert len(hits) == 30
        internal = [hit for hit in hits if hit.chunk.visibility != "public"]
        assert not internal or case.audience == "staff", case.id
        staff += bool(internal)
    assert staff


def test_a_rewrite_without_a_vector_names_the_command() -> None:
    with pytest.raises(StoreError, match="make embed"):
        rewriting(answered(), VECTORS).hits("legal", CASES[0].question, "client")


def test_a_run_can_be_scored_like_any_other() -> None:
    search = rewritten_search("multi", rewriting(answered()), Invented())
    run = rewrite_run("multi", search, CHUNKS, CASES[:2])
    assert run["system"] == "rewrite-multi" and run["audience_filter"] is True
    assert [len(hits) for hits in run["results"].values()] == [25, 25]


def test_a_dropped_experiment_asks_for_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    question = next(iter(load_rewrites(REWRITES).rewrites.values())).question
    assert maintained_texts(PACK, [question]) == []
    assert maintained_pairs(PACK, CHUNKS, [(question, "client")]) == []
    with pytest.raises(SystemExit, match="ADR 0016"):
        load_rewriting(PACK, hybrid_index(TOP_STAGE, LEXICAL, CHUNKS, VECTORS), VECTORS)
    monkeypatch.setattr(run_rewrite, "MAINTAINED", tuple(TECHNIQUES))
    assert len(maintained_texts(PACK, [question, "Was regelt § 19 UStG?"])) == 5
