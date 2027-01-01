"""Rerank scores: which pairs need one, how they are computed elsewhere, and how they are kept."""

from __future__ import annotations

import json
import math
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
import pytest

import rag.rerank.__main__ as command
from rag.compute import ComputeError
from rag.domain import DOMAINS_DIR, PackError, load_pack
from rag.embed.inputs import VARIANTS, embedded_text
from rag.embed.store import StoreError
from rag.eval import run_windows
from rag.eval.dataset import load_cases
from rag.eval.run_bm25 import build_index
from rag.rerank import worker
from rag.rerank.__main__ import needed_pairs, run
from rag.rerank.inputs import Pair, key
from rag.rerank.store import SCORES, Stored, Timing, load_scores, save_scores, score_of
from rag.rerank.update import Answer, compute_on, update
from rag.retrieval.rerank import DEPTH

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "minimal_pack"
PACK = load_pack(DOMAINS_DIR / "steuer")
TIMING = Timing("a card", questions=2, passages=30, median_ms=100.0, p95_ms=120.0)


def pairs(*texts: str) -> dict[str, Pair]:
    return {key("§ 19?", text): Pair("§ 19?", text) for text in texts}


class FakeModel:
    """The score of a pair is the length of its text."""

    def __init__(self) -> None:
        self.asked: list[list[str]] = []

    def __call__(self, asked: dict[str, Pair], timed: list[list[Pair]]) -> Answer:
        self.asked.append(sorted(pair.text for pair in asked.values()))
        scores = {k: float(len(pair.text)) for k, pair in reversed(asked.items())}
        return Answer(scores, TIMING if timed else None)


def test_scores_and_timing_are_kept(tmp_path: Path) -> None:
    assert load_scores(tmp_path) == Stored({}, None)
    stored = Stored({"b": -2.5, "a": 1.0625}, TIMING)
    save_scores(tmp_path, stored)
    before = (tmp_path / SCORES).read_bytes()
    assert load_scores(tmp_path) == stored
    save_scores(tmp_path, Stored({"a": 1.0625, "b": -2.5}, TIMING))
    assert (tmp_path / SCORES).read_bytes() == before


def test_scores_of_another_model_are_an_error(tmp_path: Path) -> None:
    save_scores(tmp_path, Stored({"a": 1.0}, None))
    file = tmp_path / SCORES
    file.write_text(file.read_text().replace("bge-reranker-v2-m3", "other"))
    with pytest.raises(StoreError, match="other"):
        load_scores(tmp_path)


def test_a_pair_without_a_score_names_the_command() -> None:
    assert score_of({key("q", "t"): 1.5}, Pair("q", "t")) == 1.5
    with pytest.raises(StoreError, match="make rerank"):
        score_of({}, Pair("q", "t"))


def test_only_missing_pairs_are_computed(tmp_path: Path) -> None:
    model = FakeModel()
    assert update(tmp_path, pairs("a", "bb"), [], model) == (2, 0)
    assert update(tmp_path, pairs("a", "bb"), [], model) == (0, 0)
    assert update(tmp_path, pairs("a", "ccc"), [], model) == (1, 1)
    assert model.asked == [["a", "bb"], ["ccc"]]
    assert load_scores(tmp_path).scores == {key("§ 19?", "a"): 1.0, key("§ 19?", "ccc"): 3.0}


def test_the_time_is_measured_on_request_and_kept_otherwise(tmp_path: Path) -> None:
    update(tmp_path, pairs("a"), [[Pair("§ 19?", "a")]], FakeModel())
    assert load_scores(tmp_path).timing == TIMING
    update(tmp_path, pairs("b"), [], FakeModel())
    assert load_scores(tmp_path).timing == TIMING


@pytest.mark.parametrize(
    "spoil",
    [
        lambda scores: scores.popitem(),
        lambda scores: scores.update(unknown=1.0),
        lambda scores: scores.update({next(iter(scores)): math.nan}),
        lambda scores: scores.update({next(iter(scores)): math.inf}),
    ],
    ids=["missing", "extra", "nan", "infinite"],
)
def test_a_bad_answer_leaves_the_scores_untouched(
    tmp_path: Path, spoil: Callable[[dict[str, float]], object]
) -> None:
    update(tmp_path, pairs("a"), [], FakeModel())
    before = (tmp_path / SCORES).read_bytes()

    def compute(asked: dict[str, Pair], timed: list[list[Pair]]) -> Answer:
        answer = FakeModel()(asked, timed)
        spoil(answer.scores)
        return answer

    with pytest.raises(ComputeError):
        update(tmp_path, pairs("b", "c"), [], compute)
    assert (tmp_path / SCORES).read_bytes() == before


class FakeWorker:
    """Stands in for subprocess.run with the host "local": reads the request, writes an answer."""

    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []

    def __call__(self, command: list[str], **_: Any) -> subprocess.CompletedProcess[str]:
        request = json.loads(Path(command[-2]).read_text(encoding="utf-8"))
        self.requests.append(request)
        asked = worker.check_pairs(request)
        scores = np.array([len(text) for _, text in asked.values()], dtype=np.float32)
        seconds = [0.1 * (i + 1) for i in range(len(request["timing"]))]
        worker.write_answer(Path(command[-1]), list(asked), scores, seconds, "a card")
        return subprocess.CompletedProcess(command, 0)


def test_pairs_travel_unchanged_and_each_text_once(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeWorker()
    monkeypatch.setattr(subprocess, "run", fake)
    asked = pairs("(3) ¹Der Unternehmer", "b")
    asked[key("other?", "b")] = Pair("other?", "b")
    timed = [[Pair("§ 19?", "b"), Pair("§ 19?", "not scored now")]] * 3
    answer = compute_on("local")(asked, timed)
    assert answer.scores == {k: float(len(pair.text)) for k, pair in asked.items()}
    assert answer.timing is not None
    assert (answer.timing.device, answer.timing.questions, answer.timing.passages) == (
        "a card",
        3,
        2,
    )
    assert answer.timing.median_ms == pytest.approx(200)
    assert answer.seconds == pytest.approx((0.1, 0.2, 0.3))
    request = fake.requests[0]
    assert sorted(request["texts"]) == ["(3) ¹Der Unternehmer", "b", "not scored now"]
    assert sorted(request["questions"]) == ["other?", "§ 19?"]


def test_the_worker_computes_the_same_key() -> None:
    for text in ("", "§ 19 Umsätze", "line\nbreak", "😀"):
        assert worker.key("Frage?", text, "m", "r") == key("Frage?", text, "m", "r")
    assert key("a", "b") != key("b", "a")


def test_the_worker_refuses_damaged_texts() -> None:
    request = {
        "model": "m",
        "revision": "r",
        "questions": ["q"],
        "texts": ["UmsÃ¤tze"],
        "pairs": {key("q", "Umsätze", "m", "r"): [0, 0]},
    }
    with pytest.raises(SystemExit, match="arrived changed"):
        worker.check_pairs(request)


def test_the_worker_refuses_pairs_the_model_would_cut() -> None:
    worker.check_lengths({"short": 8192}, 8192)
    with pytest.raises(SystemExit, match=r"long.*8193"):
        worker.check_lengths({"short": 3, "long": 8193}, 8192)


def test_a_client_question_never_sends_an_internal_passage() -> None:
    _, chunks = build_index(PACK)
    internal = {embedded_text(c, v) for c in chunks if c.visibility == "internal" for v in VARIANTS}
    cases = load_cases(PACK.golden_set)
    seen_by_staff = False
    for audience in ("client", "staff"):
        questions = {case.question for case in cases if case.audience == audience}
        needed = needed_pairs(PACK, chunks, [(q, audience) for q in questions])
        assert needed and {pair.question for pair in needed.values()} == questions
        # Two readings, and the best 30 of two hybrids that mostly agree. While windows are
        # measured, the best 30 of each size come on top, and while the ranking without
        # aliases is, its best 30.
        windows = DEPTH * len(run_windows.SIZES) if run_windows.MEASURED else 0
        aliases = DEPTH if PACK.fresh_set else 0
        assert 60 * len(questions) <= len(needed) <= (120 + windows + aliases) * len(questions)
        found = {pair.text for pair in needed.values()} & internal
        assert not found if audience == "client" else True
        seen_by_staff = seen_by_staff or bool(found)
    assert seen_by_staff  # otherwise this test would prove nothing


def test_without_a_host_nothing_is_downloaded_by_surprise(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = FakeWorker()
    monkeypatch.setattr(subprocess, "run", fake)
    (tmp_path / "pack.toml").write_text(
        (FIXTURE / "pack.toml").read_text() + '\n[rerank]\ndir = "rerank"\n'
    )
    pack = load_pack(tmp_path)
    assert pack.rerank_dir == (tmp_path / "rerank").resolve()
    monkeypatch.setattr(command, "build_index", lambda pack: (None, []))
    monkeypatch.setattr(command, "asked_questions", lambda pack, chunks: [])
    monkeypatch.setattr(command, "needed_pairs", lambda *_: pairs("a"))
    with pytest.raises(SystemExit, match="TAXHUB_COMPUTE_HOST"):
        run(pack, None, time_it=False)
    assert fake.requests == []
    run(pack, "local", time_it=False)
    run(pack, None, time_it=False)  # nothing is missing, so no host is needed
    assert len(fake.requests) == 1


def test_the_pack_setting_has_one_key(tmp_path: Path) -> None:
    assert load_pack(FIXTURE).rerank_dir is None
    (tmp_path / "pack.toml").write_text(
        (FIXTURE / "pack.toml").read_text() + '\n[rerank]\nfolder = "x"\n'
    )
    with pytest.raises(PackError, match="rerank"):
        load_pack(tmp_path)
