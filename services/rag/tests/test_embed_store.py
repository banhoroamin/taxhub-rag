"""What is embedded for a chunk, the key of a vector, and the files vectors are kept in."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from numpy.typing import NDArray

from rag.domain import PackError, load_pack
from rag.embed.inputs import DIMENSIONS, embedded_text, key, needed_texts
from rag.embed.store import StoreError, load_store, save_store
from rag.ingest.chunking import Chunk, chunk_corpus
from rag.ingest.markdown import read_corpus

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "minimal_pack"


def chunks() -> list[Chunk]:
    pack = load_pack(FIXTURE)
    return chunk_corpus(read_corpus(pack), pack)


def unit_vectors(*keys: str) -> dict[str, NDArray[np.float32]]:
    rng = np.random.default_rng(0)
    rows = rng.normal(size=(len(keys), DIMENSIONS)).astype(np.float32)
    rows /= np.linalg.norm(rows, axis=1, keepdims=True)
    return dict(zip(keys, rows, strict=True))


def test_the_header_says_which_source_a_section_belongs_to() -> None:
    chunk = replace(chunks()[0], aliases=("everyday-word",))
    assert embedded_text(chunk, "text") == chunk.text
    assert embedded_text(chunk, "header") == f"{chunk.citation}: {chunk.title}\n{chunk.text}"
    assert "everyday-word" not in embedded_text(chunk, "header")
    with pytest.raises(ValueError, match="variant"):
        embedded_text(chunk, "summary")


def test_the_key_changes_with_text_model_and_revision() -> None:
    assert key("a", "m", "r") == key("a", "m", "r")
    others = [key("b", "m", "r"), key("a", "n", "r"), key("a", "m", "s"), key("a", "mr", "")]
    assert key("a", "m", "r") not in others
    assert len(set(others)) == len(others)


def test_every_variant_and_question_is_needed_once() -> None:
    some = chunks()[:2]
    needed = needed_texts(some, ["How long?", "How long?"])
    expected = {embedded_text(c, v) for c in some for v in ("text", "header")} | {"How long?"}
    assert sorted(needed.values()) == sorted(expected)
    assert all(key(text) == k for k, text in needed.items())


def test_vectors_survive_the_file(tmp_path: Path) -> None:
    assert load_store(tmp_path) == {}
    vectors = unit_vectors("b", "a", "c")
    save_store(tmp_path, vectors)
    loaded = load_store(tmp_path)
    assert set(loaded) == {"a", "b", "c"}
    for k, vector in loaded.items():
        assert vector.dtype == np.float32
        assert np.linalg.norm(vector) == pytest.approx(1, abs=1e-6)
        assert np.abs(vector - vectors[k]).max() < 1e-3


def test_the_files_do_not_depend_on_the_order_of_the_vectors(tmp_path: Path) -> None:
    vectors = unit_vectors("a", "b", "c")
    save_store(tmp_path / "one", vectors)
    save_store(tmp_path / "two", dict(reversed(vectors.items())))
    for name in ("vectors.npy", "index.json"):
        assert (tmp_path / "one" / name).read_bytes() == (tmp_path / "two" / name).read_bytes()


def test_files_that_do_not_belong_together_are_rejected(tmp_path: Path) -> None:
    save_store(tmp_path, unit_vectors("a", "b"))
    index = (tmp_path / "index.json").read_text()
    save_store(tmp_path, unit_vectors("c", "d", "e"))
    (tmp_path / "index.json").write_text(index)
    with pytest.raises(StoreError, match="do not belong together"):
        load_store(tmp_path)


@pytest.mark.parametrize("field", ["model", "revision"])
def test_vectors_of_another_model_are_rejected(tmp_path: Path, field: str) -> None:
    save_store(tmp_path, unit_vectors("a"))
    path = tmp_path / "index.json"
    path.write_text(json.dumps(json.loads(path.read_text()) | {field: "other"}))
    with pytest.raises(StoreError, match=field):
        load_store(tmp_path)


@pytest.mark.parametrize("name", ["vectors.npy", "index.json"])
def test_half_a_store_is_rejected(tmp_path: Path, name: str) -> None:
    save_store(tmp_path, unit_vectors("a"))
    (tmp_path / name).unlink()
    with pytest.raises(StoreError, match=name):
        load_store(tmp_path)


def test_the_pack_says_where_vectors_are_kept(tmp_path: Path) -> None:
    assert load_pack(FIXTURE).embeddings_dir is None
    toml = (FIXTURE / "pack.toml").read_text()
    (tmp_path / "pack.toml").write_text(toml + '\n[embeddings]\ndir = "vectors"\n')
    assert load_pack(tmp_path).embeddings_dir == (tmp_path / "vectors").resolve()
    (tmp_path / "pack.toml").write_text(toml + '\n[embeddings]\nfolder = "vectors"\n')
    with pytest.raises(PackError, match="embeddings"):
        load_pack(tmp_path)


def test_loading_and_saving_again_changes_no_number(tmp_path: Path) -> None:
    """Otherwise every update would rewrite, and slowly wear down, the vectors it keeps."""
    save_store(tmp_path, unit_vectors(*(f"k{i:03}" for i in range(200))))
    before = (tmp_path / "vectors.npy").read_bytes()
    save_store(tmp_path, load_store(tmp_path))
    assert (tmp_path / "vectors.npy").read_bytes() == before


def test_keys_merged_from_another_branch_are_rejected(tmp_path: Path) -> None:
    """Git can merge the key list line by line while keeping one side's vectors: as many keys as
    rows, and most rows under the wrong key."""
    save_store(tmp_path, unit_vectors("b", "c", "d"))
    path = tmp_path / "index.json"
    index = json.loads(path.read_text())
    path.write_text(json.dumps(index | {"keys": ["a", "b", "d"]}))
    with pytest.raises(StoreError, match=r"do not belong together.*make embed"):
        load_store(tmp_path)
