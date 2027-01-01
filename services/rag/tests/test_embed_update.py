"""Computing only what is missing, and never storing an answer that does not fit the request."""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable, Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from rag.compute import ComputeError
from rag.domain import DomainPack, load_pack
from rag.embed import worker
from rag.embed.__main__ import run
from rag.embed.inputs import DIMENSIONS, key
from rag.embed.store import Vector, load_store, save_store
from rag.embed.update import compute_on, seconds_on, update

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "minimal_pack"


def vector_of(text: str) -> Vector:
    """A made-up vector that depends on the text, as a model's does."""
    rng = np.random.default_rng(list(text.encode("utf-8")))
    row = rng.normal(size=DIMENSIONS).astype(np.float32)
    unit: Vector = row / np.linalg.norm(row)
    return unit


class FakeModel:
    def __init__(self) -> None:
        self.asked: list[list[str]] = []

    def __call__(self, texts: dict[str, str]) -> dict[str, Vector]:
        self.asked.append(sorted(texts.values()))
        # In reverse order: an answer must be matched by key, not by position.
        return {k: vector_of(text) for k, text in reversed(texts.items())}


def needed(*texts: str) -> dict[str, str]:
    return {key(text): text for text in texts}


def files(directory: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in directory.iterdir()}


def test_only_missing_texts_are_computed(tmp_path: Path) -> None:
    model = FakeModel()
    assert update(tmp_path, needed("a", "b"), model) == (2, 0)
    assert update(tmp_path, needed("a", "b"), model) == (0, 0)
    assert update(tmp_path, needed("a", "b, edited"), model) == (1, 1)
    assert update(tmp_path, needed("a"), model) == (0, 1)
    assert model.asked == [["a", "b"], ["b, edited"]]
    assert set(load_store(tmp_path)) == {key("a")}


def test_each_text_gets_its_own_vector(tmp_path: Path) -> None:
    update(tmp_path, needed("a", "b", "c"), FakeModel())
    stored = load_store(tmp_path)
    for text in ("a", "b", "c"):
        assert np.abs(stored[key(text)] - vector_of(text)).max() < 1e-3


def _drop(answer: dict[str, Vector]) -> None:
    answer.popitem()


def _add(answer: dict[str, Vector]) -> None:
    answer["unknown"] = vector_of("x")


def _change(edit: Callable[[Vector], Vector]) -> Callable[[dict[str, Vector]], None]:
    def apply(answer: dict[str, Vector]) -> None:
        first = next(iter(answer))
        answer[first] = edit(answer[first])

    return apply


def _with_nan(vector: Vector) -> Vector:
    broken = vector.copy()
    broken[3] = np.nan
    return broken


@pytest.mark.parametrize(
    "spoil",
    [
        _drop,
        _add,
        _change(lambda v: v[:10]),
        _change(_with_nan),
        _change(lambda v: v * 2),
    ],
    ids=["missing", "extra", "size", "nan", "length"],
)
def test_a_bad_answer_leaves_the_store_untouched(
    tmp_path: Path, spoil: Callable[[dict[str, Vector]], None]
) -> None:
    update(tmp_path, needed("a"), FakeModel())
    before = files(tmp_path)

    def compute(texts: dict[str, str]) -> Mapping[str, Vector]:
        answer = FakeModel()(texts)
        spoil(answer)
        return answer

    with pytest.raises(ComputeError):
        update(tmp_path, needed("b", "c"), compute)
    assert files(tmp_path) == before


def test_a_failed_computation_leaves_the_store_untouched(tmp_path: Path) -> None:
    update(tmp_path, needed("a"), FakeModel())
    before = files(tmp_path)

    def compute(texts: dict[str, str]) -> Mapping[str, Vector]:
        raise ComputeError("connection lost")

    with pytest.raises(ComputeError, match="connection lost"):
        update(tmp_path, needed("b"), compute)
    assert files(tmp_path) == before


class FakeShell:
    """Stands in for subprocess.run: "copies" files between this machine and a remote home."""

    def __init__(self, home: Path, fail_at: str | None = None) -> None:
        self.home, self.fail_at = home, fail_at
        self.programs: list[str] = []
        self.commands: list[list[str]] = []
        self.request: dict[str, Any] = {}

    def _path(self, raw: str) -> Path:
        return self.home / raw.split(":", 1)[1] if raw.startswith("box:") else Path(raw)

    def _work(self, request: Path, answer: Path) -> None:
        self.request = json.loads(request.read_text(encoding="utf-8"))
        texts = self.request["texts"]
        vectors = np.array([vector_of(t) for t in texts.values()])
        seconds = [0.01 * len(text) for text in self.request["timing"]]
        worker.write_answer(answer, list(texts), vectors, seconds, "a card")

    def __call__(self, command: list[str], **_: Any) -> subprocess.CompletedProcess[str]:
        self.programs.append(command[0])
        self.commands.append(command)
        if len(self.programs) - 1 == {"copy": 0, "run": 1, "fetch": 2}.get(self.fail_at or "", -1):
            return subprocess.CompletedProcess(command, 255)
        if command[0] == "scp":
            source, target = self._path(command[-2]), self._path(command[-1])
            if source.is_dir():
                (target / source.name).mkdir()
                for file in source.iterdir():
                    (target / source.name / file.name).write_bytes(file.read_bytes())
            else:
                target.write_bytes(source.read_bytes())
        elif command[0] == "ssh":
            self._work(self.home / command[-2], self.home / command[-1])
        else:
            self._work(Path(command[-2]), Path(command[-1]))
        return subprocess.CompletedProcess(command, 0)


def test_texts_can_be_timed_one_by_one(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    shell = FakeShell(tmp_path)
    monkeypatch.setattr(subprocess, "run", shell)
    device, seconds = seconds_on("local", ["§ 19", "ab", "§ 19"])
    assert device == "a card" and seconds == pytest.approx([0.04, 0.02, 0.04])
    assert shell.request["texts"] == {}


def test_each_text_is_timed_alone_after_one_that_does_not_count() -> None:
    asked: list[list[str]] = []

    class Model:
        def encode(self, texts: list[str], **_: Any) -> None:
            asked.append(texts)

    assert len(worker.time_each(Model(), ["a", "b"])) == 2
    assert asked == [["a"], ["a"], ["b"]]
    assert worker.time_each(Model(), []) == []


@pytest.mark.parametrize(("host", "programs"), [("box", ["scp", "ssh", "scp"]), ("local", ["uv"])])
def test_texts_travel_unchanged_and_vectors_come_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, host: str, programs: list[str]
) -> None:
    shell = FakeShell(tmp_path)
    monkeypatch.setattr(subprocess, "run", shell)
    texts = needed("§ 19 Umsätze — ¹Ein", "b")
    answer = compute_on(host)(texts)
    assert shell.programs == programs
    assert shell.request["texts"] == texts
    for k, text in texts.items():
        assert np.array_equal(answer[k], vector_of(text))


@pytest.mark.parametrize("step", ["copy", "run", "fetch"])
def test_a_failing_step_is_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, step: str
) -> None:
    monkeypatch.setattr(subprocess, "run", FakeShell(tmp_path, fail_at=step))
    with pytest.raises(ComputeError, match=step):
        compute_on("box")(needed("a"))


def test_the_worker_computes_the_same_key() -> None:
    for text in ("", "§ 19 Umsätze", "line\nbreak", "😀"):
        assert worker.key(text, "m", "r") == key(text, "m", "r")


def test_the_worker_refuses_damaged_texts() -> None:
    request = {"model": "m", "revision": "r", "texts": {key("Umsätze", "m", "r"): "UmsÃ¤tze"}}
    with pytest.raises(SystemExit, match="arrived changed"):
        worker.check_texts(request)


def test_the_worker_refuses_texts_the_model_would_cut() -> None:
    worker.check_lengths({"short": 8192}, 8192)
    with pytest.raises(SystemExit, match=r"long.*8193"):
        worker.check_lengths({"short": 3, "long": 8193}, 8192)


def pack(directory: Path) -> DomainPack:
    return replace(load_pack(FIXTURE), embeddings_dir=directory)


def test_without_a_host_nothing_is_downloaded_by_surprise(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shell = FakeShell(tmp_path)
    monkeypatch.setattr(subprocess, "run", shell)
    with pytest.raises(SystemExit, match=r"TAXHUB_COMPUTE_HOST.*2\.3 GB"):
        run(pack(tmp_path / "store"), None)
    assert shell.programs == []


def test_a_second_run_contacts_nobody(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    shell = FakeShell(tmp_path)
    monkeypatch.setattr(subprocess, "run", shell)
    run(pack(tmp_path / "store"), "local")
    run(pack(tmp_path / "store"), None)  # nothing is missing, so no host is needed
    assert shell.programs == ["uv"]


def test_a_store_of_another_model_is_not_overwritten(tmp_path: Path) -> None:
    save_store(tmp_path, {key("a"): vector_of("a")})
    index = tmp_path / "index.json"
    index.write_text(index.read_text().replace("bge-m3", "other"))
    with pytest.raises(ValueError, match="other"):
        update(tmp_path, needed("b"), FakeModel())


def test_a_sleeping_machine_is_given_up_on(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    shell = FakeShell(tmp_path)
    monkeypatch.setattr(subprocess, "run", shell)
    compute_on("box")(needed("a"))
    for command in shell.commands:
        assert "ConnectTimeout=15" in command and "ServerAliveInterval=15" in command
