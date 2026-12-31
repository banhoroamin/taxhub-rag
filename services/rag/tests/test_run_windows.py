"""The search on windows and what it needs computed, with invented vectors and scores."""

from __future__ import annotations

import random
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from rag.domain import DOMAINS_DIR, INTERNAL, PUBLIC, DomainPack, load_pack
from rag.embed.__main__ import needed_questions
from rag.embed.inputs import embedded_text
from rag.embed.inputs import key as text_key
from rag.embed.store import load_store
from rag.eval import run_windows
from rag.eval.dataset import load_cases
from rag.eval.run_bm25 import build_index
from rag.eval.run_hybrid import hybrid_index
from rag.eval.run_rerank import CANDIDATES, reranked_search
from rag.eval.run_windows import (
    SIZES,
    WindowSearch,
    load_windows,
    section_search,
    window_pairs,
    window_texts,
)
from rag.ingest.markdown import read_corpus
from rag.ingest.windows import SIZE, cut_corpus
from rag.rerank.__main__ import needed_pairs
from rag.rerank.inputs import key
from rag.retrieval.dense import DenseIndex
from rag.retrieval.windows import WAYS
from tests.test_run_rerank import Invented
from tests.test_run_rewrite import SomeVector
from tests.test_sections_of_windows import ranked, standing

PACK = load_pack(DOMAINS_DIR / "steuer")
MINIMAL = load_pack(Path(__file__).parent / "fixtures" / "minimal_pack")
LEXICAL, CHUNKS = build_index(PACK)
CASES = load_cases(PACK.golden_set)
GOLDEN = [(case.question, case.audience) for case in CASES]
assert PACK.embeddings_dir is not None
VECTORS = SomeVector(load_store(PACK.embeddings_dir))
WINDOWS = {size: cut_corpus(read_corpus(PACK), CHUNKS, size) for size in SIZES}
READ = {size: {embedded_text(w, "header") for w in windows} for size, windows in WINDOWS.items()}
EXTRA = "Welche Frist gilt hier?"


@pytest.fixture
def measured(monkeypatch: pytest.MonkeyPatch) -> None:
    """The switch on, and a vector for every window without computing any."""
    monkeypatch.setattr(run_windows, "MEASURED", True)
    monkeypatch.setattr(run_windows, "load_store", lambda _: VECTORS)


def test_the_candidates_size_comes_first() -> None:
    assert SIZES == (SIZE, 2000) == (720, 2000)


def test_switched_off_nothing_more_is_needed(monkeypatch: pytest.MonkeyPatch) -> None:
    def never(*_: Any) -> Any:
        raise AssertionError("work for windows although the switch is off")

    monkeypatch.setattr(run_windows, "MEASURED", False)
    for name in ("read_corpus", "cut_corpus", "load_store", "load_cases", "hybrid_index"):
        monkeypatch.setattr(run_windows, name, never)

    assert window_texts(PACK) == []
    assert window_pairs(PACK, CHUNKS, GOLDEN) == []
    assert not READ[SIZE] & set(needed_questions(PACK, CHUNKS))
    assert needed_pairs(PACK, CHUNKS, GOLDEN[:1])


@pytest.mark.usefixtures("measured")
def test_switched_on_every_window_needs_one_vector() -> None:
    expected = [embedded_text(w, "header") for size in SIZES for w in WINDOWS[size]]
    assert window_texts(PACK) == expected
    assert set(expected) <= set(needed_questions(PACK, CHUNKS))


@pytest.mark.usefixtures("measured")
def test_switched_on_the_reranker_reads_the_windows_too() -> None:
    windows = {key(pair.question, pair.text) for pair in window_pairs(PACK, CHUNKS, GOLDEN[:2])}
    assert windows and windows <= needed_pairs(PACK, CHUNKS, GOLDEN[:2]).keys()


@pytest.mark.usefixtures("measured")
def test_pairs_never_join_a_client_question_with_an_internal_window() -> None:
    windows = [window for size in SIZES for window in WINDOWS[size]]
    internal = {embedded_text(w, "header") for w in windows if w.visibility == INTERNAL}
    client = {question for question, audience in GOLDEN if audience == "client"}
    assert client.isdisjoint(question for question, audience in GOLDEN if audience == "staff")

    pairs = window_pairs(PACK, CHUNKS, [*GOLDEN, (EXTRA, "client")])

    asked_with_internal = {pair.question for pair in pairs if pair.text in internal}
    assert asked_with_internal  # otherwise this test would prove nothing
    assert asked_with_internal.isdisjoint(client | {EXTRA})


@pytest.mark.usefixtures("measured")
def test_large_windows_are_scored_for_golden_questions_only() -> None:
    pairs = window_pairs(PACK, CHUNKS, [*GOLDEN, (EXTRA, "client")])

    small, large = pairs[: 30 * (len(GOLDEN) + 1)], pairs[30 * (len(GOLDEN) + 1) :]
    assert [pair.question for pair in small[::30]] == [*(q for q, _ in GOLDEN), EXTRA]
    assert [pair.question for pair in large[::30]] == [q for q, _ in GOLDEN]
    assert len(large) == 30 * len(GOLDEN)
    assert {pair.text for pair in small} <= READ[720]
    assert {pair.text for pair in large} <= READ[2000]


@pytest.mark.usefixtures("measured")
def test_no_pair_is_for_a_question_that_was_not_asked() -> None:
    # Backwards, to see that the order is the one asked in and not the golden set's.
    some = [(question, audience) for question, audience in GOLDEN if audience == "client"][4::-1]

    pairs = window_pairs(PACK, CHUNKS, [*some, (EXTRA, "client")])

    small, large = pairs[: 30 * 6], pairs[30 * 6 :]
    assert [pair.question for pair in small[::30]] == [*(q for q, _ in some), EXTRA]
    assert [pair.question for pair in large[::30]] == [q for q, _ in some]
    assert {pair.question for pair in pairs} == {EXTRA, *(q for q, _ in some)}


def one_section_each(directory: Path) -> DomainPack:
    """A pack of 50 short documents without sections, ten of them internal."""
    words = ["Steuer", "Rechnung", "Frist", "Umsatz", "Beleg", "Antrag", "Zahlung", "Bescheid"]
    chance = random.Random(1)
    for n in range(50):
        text = " ".join(chance.choices(words, k=chance.randint(10, 60)))
        (directory / f"D{n:02}.md").write_text(
            f"---\nid: D{n:02}\ntier: {'handbook' if n % 5 == 0 else 'faq'}\nwork: UStG\n"
            f"citation: § {n + 1} UStG\ntitle: {chance.choice(words)}\n"
            f"source_url: https://example.org/{n}\n---\n{text}\n",
            encoding="utf-8",
        )
    return replace(MINIMAL, corpus_dir=directory, tokenizer=PACK.tokenizer)


@pytest.mark.parametrize("audience", ["client", "staff"])
@pytest.mark.parametrize("question", ["Frist für den Antrag?", "Was regelt § 7 UStG?"])
def test_the_search_on_windows_is_todays_with_other_passages(
    tmp_path: Path, question: str, audience: str
) -> None:
    # Where a document is one section shorter than a window, its window has the same text: only
    # the id differs, so every stage must rank the documents alike.
    pack = one_section_each(tmp_path)
    lexical, sections = build_index(pack)
    index = hybrid_index("scores-header-cited", lexical, sections, VECTORS)
    base = CANDIDATES["header-header-averaged-cited"]
    today = reranked_search(base, index, VECTORS, Invented())
    windows = load_windows(pack, SIZE, VECTORS, Invented())

    def ranked(hits: Any) -> list[tuple[str, float]]:
        return [(hit.chunk.document_id, hit.score) for hit in hits]

    visible = {PUBLIC} if audience == "client" else {PUBLIC, INTERNAL}
    vector = VECTORS[text_key(question)]
    new = windows.reranked(question, audience)
    assert ranked(windows.bm25(question, audience)) == ranked(lexical.search(question, visible))
    assert ranked(windows.hybrid(question, audience)) == ranked(
        index.search(question, vector, visible)
    )
    assert ranked(new) == ranked(today(question, audience)) and len(new) == 30
    assert all(hit.chunk.id == f"{hit.chunk.document_id}#w1" for hit in new)
    rows = np.array([VECTORS[text_key(embedded_text(s, "header"))] for s in sections])
    dense = DenseIndex(sections, rows).search(vector, visible)
    assert ranked(windows.dense(question, audience)) == ranked(dense)

    for way in WAYS:
        found = section_search(way, today, windows)(question, audience)
        assert [hit.chunk for hit in found] == [hit.chunk for hit in today(question, audience)]
        assert all(hit.window and hit.window.id == f"{hit.chunk.id}#w1" for hit in found)


@pytest.mark.parametrize(
    ("way", "expected"),
    [
        # Window by window; B#1 no window stands for, so it comes last.
        ("replace", ["B#2", "A#1", "D#1", "B#1"]),
        # B before A as the windows have them, inside B today's order; today does not have D.
        ("documents", ["B#1", "B#2", "A#1"]),
        # Today A#1 0.5, B#1 0.25, B#2 0; windows B#2 0.5, A#1 0.25, D#1 0.
        # Added: A#1 0.75, B#2 0.5, B#1 0.25, D#1 0.
        ("averaged", ["A#1", "B#2", "B#1", "D#1"]),
    ],
)
def test_the_search_uses_the_way_it_is_given(way: str, expected: list[str]) -> None:
    def never(*_: Any) -> Any:
        raise AssertionError("only the last stage leads back to sections")

    today = [ranked("A#1", 1.0, 1.0), ranked("B#1", 0.5, 0.5), ranked("B#2", 0.0, 0.0)]
    found = [ranked("B#w1", 1.0, 1.0), ranked("A#w1", 0.5, 0.5), ranked("D#w1", 0.0, 0.0)]
    sections_of = standing(B1="B#2", A1="A#1", D1="D#1")
    windows = WindowSearch(never, never, never, lambda *_: found, sections_of)

    hits = section_search(way, lambda *_: today, windows)("q", "client")

    assert [hit.chunk.id for hit in hits] == expected


@pytest.mark.parametrize("size", SIZES)
def test_a_public_window_stands_for_public_sections_only(size: int) -> None:
    # The ways back to sections do not filter again: they rely on this (ADR 0006).
    sections_of = load_windows(PACK, size, VECTORS, Invented()).sections_of
    assert list(sections_of) == [window.id for window in WINDOWS[size]]  # an empty one has an entry
    for window in WINDOWS[size]:
        assert {s.visibility for s in sections_of[window.id]} <= {window.visibility}, window.id


@pytest.mark.parametrize("way", WAYS)
def test_no_internal_section_reaches_a_client(way: str) -> None:
    index = hybrid_index("scores-header-cited", LEXICAL, CHUNKS, VECTORS)
    today = reranked_search(CANDIDATES["header-header-averaged-cited"], index, VECTORS, Invented())
    search = section_search(way, today, load_windows(PACK, SIZE, VECTORS, Invented()))
    staff = 0
    for question, audience in GOLDEN:
        hits = search(question, audience)
        internal = [hit for hit in hits if hit.chunk.visibility == INTERNAL]
        assert len(hits) == 30 and (not internal or audience == "staff"), question
        if audience == "client":  # the trace shows the window too
            assert all(h.window is None or h.window.visibility == PUBLIC for h in hits), question
        staff += bool(internal)
    assert staff
