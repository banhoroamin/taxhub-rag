"""Parity: the Python tokenizer and ``apps/web/lib/german.ts`` agree, token for token.

``fixtures/tokens-ts.json`` is what the TypeScript tokenizer holds and produces: its word lists, and
the tokens of every golden question, of every string BM25 indexes, and of edge cases where the two
languages' regular expressions differ. ``npm run export:parity`` writes it and CI checks that it is
current. One token of difference changes a BM25 score, so there is no tolerance.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from rag.domain import PackError, load_pack
from rag.retrieval.tokenizer import Tokenizer

SERVICE = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture(scope="module")
def ts() -> dict[str, Any]:
    data: dict[str, Any] = json.loads((FIXTURES / "tokens-ts.json").read_text(encoding="utf-8"))
    return data


def test_vocabulary_matches_typescript(ts: dict[str, Any]) -> None:
    rules = load_pack(SERVICE / "domains" / "steuer").tokenizer
    assert rules is not None
    expected = ts["vocabulary"]

    assert [list(pair) for pair in rules.language.folding] == expected["folding"]
    assert list(rules.language.stopwords) == expected["stopwords"]
    assert [
        {"longer_than": step.longer_than, "endings": list(step.endings)}
        for step in rules.language.suffixes
    ] == expected["suffixes"]
    assert list(rules.compounds) == expected["compounds"]
    assert list(rules.language.linking_morphemes) == expected["linking_morphemes"]
    assert list(rules.law_abbreviations) == expected["law_abbreviations"]
    assert list(rules.subdivisions) == expected["subdivisions"]
    assert list(rules.section_words) == expected["section_words"]
    assert list(rules.amount_blockers) == expected["amount_blockers"]


def test_python_tokens_match_typescript(ts: dict[str, Any]) -> None:
    rules = load_pack(SERVICE / "domains" / "steuer").tokenizer
    assert rules is not None
    tokenizer = Tokenizer(rules)

    differing = [
        (entry["source"], tokens, entry["tokens"])
        for entry in ts["texts"]
        if (tokens := " ".join(tokenizer.tokenize(entry["text"]))) != entry["tokens"]
    ]
    assert len(ts["texts"]) > 1000, "the fixture covers the corpus"
    assert not differing, f"{len(differing)} texts differ, first (Python, TS): {differing[:3]}"


def _minimal_pack_with(tmp_path: Path, extra_toml: str) -> Path:
    pack = tmp_path / "pack"
    shutil.copytree(FIXTURES / "minimal_pack", pack)
    with (pack / "pack.toml").open("a", encoding="utf-8") as f:
        f.write(extra_toml)
    return pack


def test_a_pack_without_tokenizer_has_none() -> None:
    assert load_pack(FIXTURES / "minimal_pack").tokenizer is None


@pytest.mark.parametrize(
    "toml",
    [
        "\n[tokenizer]\nlanguage = 'de'\nstemmer = []\n",
        "\n[tokenizer]\ncompounds = []\n",  # no language
        "\n[tokenizer]\nlanguage = 'xx'\n",
        # A section word the reference never reads would silently do nothing.
        "\n[tokenizer]\nlanguage = 'de'\nsubdivisions = ['satz']\nsection_words = ['absatz']\n",
    ],
)
def test_a_malformed_tokenizer_table_is_rejected(tmp_path: Path, toml: str) -> None:
    with pytest.raises(PackError, match="tokenizer"):
        load_pack(_minimal_pack_with(tmp_path, toml))
