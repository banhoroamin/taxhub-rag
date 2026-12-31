"""The ranking without aliases and what it needs computed, with invented vectors."""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

import pytest

from rag.domain import DOMAINS_DIR, INTERNAL, VISIBLE_TO, DomainPack, load_pack
from rag.embed.__main__ import needed_questions
from rag.embed.inputs import embedded_text
from rag.embed.inputs import key as text_key
from rag.embed.store import load_store
from rag.eval import run_aliases
from rag.eval.dataset import Case, load_cases
from rag.eval.probe_references import name_sections, probe_questions
from rag.eval.run_aliases import alias_pairs, bare_index, fresh_cases
from rag.eval.run_bm25 import build_index
from rag.eval.run_hybrid import hybrid_index
from rag.eval.run_rewrite import READING, maintained_texts
from rag.eval.run_windows import window_texts
from rag.ingest.chunking import Chunk
from rag.rerank.__main__ import asked_questions, needed_pairs
from rag.rerank.inputs import Pair, key
from rag.retrieval.bm25 import BM25Index
from rag.retrieval.rerank import DEPTH
from tests.test_run_rewrite import SomeVector

PACK = load_pack(DOMAINS_DIR / "steuer")
UNNAMED = replace(PACK, fresh_set=None)
LEXICAL, CHUNKS = build_index(PACK)
CASES = load_cases(PACK.golden_set)
GOLDEN = [(case.question, case.audience) for case in CASES]
assert PACK.embeddings_dir is not None
VECTORS = SomeVector(load_store(PACK.embeddings_dir))
CLIENT = replace(
    CASES[0], id="f01", audience="client", question="Darf ich das behalten?", reviewed=True
)
STAFF = replace(CLIENT, id="f02", audience="staff", question="Wer prüft das bei uns?")


def named(directory: Path, *cases: Case) -> DomainPack:
    """The pack with a fresh set that holds ``cases``."""
    path = directory / "fresh.jsonl"
    path.write_text("".join(json.dumps(asdict(case)) + "\n" for case in cases), encoding="utf-8")
    return replace(PACK, fresh_set=path)


@pytest.fixture
def invented(monkeypatch: pytest.MonkeyPatch) -> None:
    """A vector for every question without computing any."""
    monkeypatch.setattr(run_aliases, "load_store", lambda _: VECTORS)


def test_the_pack_names_the_fresh_set_relative_to_itself(tmp_path: Path) -> None:
    fixture = Path(__file__).parent / "fixtures" / "minimal_pack" / "pack.toml"
    text = fixture.read_text(encoding="utf-8")
    assert load_pack(fixture.parent).fresh_set is None

    toml = text.replace("[eval]\n", '[eval]\nfresh_set = "fresh.jsonl"\n')
    (tmp_path / "pack.toml").write_text(toml, encoding="utf-8")

    assert load_pack(tmp_path).fresh_set == (tmp_path / "fresh.jsonl").resolve()


def test_unnamed_nothing_more_is_needed(monkeypatch: pytest.MonkeyPatch) -> None:
    def never(*_: Any) -> Any:
        raise AssertionError("work for the ranking without aliases although nobody measures it")

    for name in ("load_cases", "load_store", "bare_index", "hybrid_index"):
        monkeypatch.setattr(run_aliases, name, never)

    assert fresh_cases(UNNAMED) == []
    assert alias_pairs(UNNAMED, CHUNKS, GOLDEN) == []
    today = [
        *(question for question, _ in GOLDEN),
        *(question for _, question in probe_questions(CHUNKS)),
        *(question for _, question in name_sections(CASES, CHUNKS)),
        *(case.question for case in (load_cases(PACK.linked_set) if PACK.linked_set else [])),
    ]
    more = maintained_texts(UNNAMED, today) + window_texts(UNNAMED)
    assert needed_questions(UNNAMED, CHUNKS) == today + more
    assert needed_pairs(UNNAMED, CHUNKS, GOLDEN[:1])


@pytest.mark.parametrize(
    "command",
    [
        fresh_cases,
        lambda pack: needed_questions(pack, CHUNKS),
        lambda pack: asked_questions(pack, CHUNKS),
    ],
    ids=["fresh_cases", "needed_questions", "asked_questions"],
)
def test_unreviewed_questions_stop_every_command(
    tmp_path: Path, command: Callable[[DomainPack], Any]
) -> None:
    pack = named(tmp_path, CLIENT, replace(STAFF, reviewed=False))
    with pytest.raises(SystemExit, match="f02"):
        command(pack)


def test_named_every_fresh_question_needs_a_vector_and_is_asked_as_its_audience(
    tmp_path: Path,
) -> None:
    pack = named(tmp_path, CLIENT, STAFF)
    fresh = [(CLIENT.question, "client"), (STAFF.question, "staff")]

    assert fresh_cases(pack) == [CLIENT, STAFF]
    assert {question for question, _ in fresh} <= set(needed_questions(pack, CHUNKS))
    assert asked_questions(pack, CHUNKS) == asked_questions(UNNAMED, CHUNKS) + fresh


@pytest.mark.usefixtures("invented")
def test_pairs_are_only_for_the_questions_asked(tmp_path: Path) -> None:
    pack = named(tmp_path, CLIENT, STAFF)
    # Neither the other golden questions nor the second fresh one, and in the order asked.
    asked = [(CLIENT.question, "client"), *GOLDEN[2::-1]]

    pairs = alias_pairs(pack, CHUNKS, asked)

    assert [pair.question for pair in pairs] == [q for q, _ in asked for _ in range(DEPTH)]
    assert {pair.text for pair in pairs} <= {embedded_text(chunk, READING) for chunk in CHUNKS}


@pytest.mark.usefixtures("invented")
def test_pairs_never_join_a_client_question_with_an_internal_passage(tmp_path: Path) -> None:
    pack = named(tmp_path, CLIENT, STAFF)
    internal = {embedded_text(c, READING) for c in CHUNKS if c.visibility == INTERNAL}
    # The same questions for both: only the audience can make the difference.
    questions = [STAFF.question, *(q for q, audience in GOLDEN if audience == "staff")]

    def texts(audience: str) -> set[str]:
        asked = [(question, audience) for question in questions]
        return {pair.text for pair in alias_pairs(pack, CHUNKS, asked)}

    assert texts("staff") & internal  # otherwise this test would prove nothing
    assert not texts("client") & internal


@pytest.mark.usefixtures("invented")
def test_the_reranker_reads_what_bm25_without_aliases_finds(tmp_path: Path) -> None:
    pack = named(tmp_path, CLIENT)
    today = needed_pairs(UNNAMED, CHUNKS, GOLDEN[:5]).keys()

    without = {key(pair.question, pair.text) for pair in alias_pairs(pack, CHUNKS, GOLDEN[:5])}

    assert without - today
    assert needed_pairs(pack, CHUNKS, GOLDEN[:5]).keys() == today | without


@pytest.mark.usefixtures("invented")
def test_the_pairs_are_the_best_of_the_hybrid_todays_ranking_starts_from(tmp_path: Path) -> None:
    pack, bare = named(tmp_path, CLIENT), bare_index(PACK, CHUNKS)

    def best(stage: str) -> list[Pair]:
        index = hybrid_index(stage, bare, CHUNKS, VECTORS)
        return [
            Pair(question, embedded_text(hit.chunk, "header"))
            for question, audience in GOLDEN[:5]
            for hit in index.search(
                question, VECTORS[text_key(question)], VISIBLE_TO[audience], DEPTH
            )
        ]

    pairs = alias_pairs(pack, CHUNKS, GOLDEN[:5])

    assert pairs == best("scores-header-cited")
    assert set(pairs) != set(best("scores-text-cited"))


def test_the_bare_index_ranks_as_if_no_document_had_an_alias() -> None:
    def ranked(index: BM25Index, chunks: Sequence[Chunk]) -> list[tuple[str, float]]:
        hits = index.search("Kleinunternehmerregelung", VISIBLE_TO["client"], len(chunks))
        return [(hit.chunk.id, hit.score) for hit in hits]

    stripped = [replace(chunk, aliases=()) for chunk in CHUNKS]
    never_had_any = bare_index(PACK, stripped)
    assert ranked(bare_index(PACK, CHUNKS), CHUNKS) == ranked(never_had_any, CHUNKS)
    assert ranked(LEXICAL, CHUNKS) != ranked(never_had_any, CHUNKS)
