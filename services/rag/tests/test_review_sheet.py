import json
from dataclasses import asdict
from pathlib import Path

import pytest

from rag.domain import DomainPack, load_pack
from rag.eval import review_sheet
from rag.eval.dataset import Case
from rag.eval.review_sheet import load_documents, render

STATUTE = """(1) 1Erster Absatz.
1. eine Nummer
    (2) Zweiter Absatz, eingerückt nach einer Liste.

(3) 1Der Verzicht bindet mindestens für fünf Kalenderjahre."""


CASE = Case(
    id="q1",
    type="answerable",
    register="formal",
    audience="client",
    question="Wie lange?",
    expected_behavior="answer",
    expected_docs=("X",),
    expected_spans=("X#abs3", "X#abs9"),
    key_facts=("fünf Kalenderjahre", "zehn Jahre"),
    reviewed=False,
    notes="",
)


def small_pack(tmp_path: Path) -> DomainPack:
    """A pack of one law whose alias stands nowhere in its text."""
    (tmp_path / "pack.toml").write_text(
        'name = "t"\n[corpus]\ndir = "corpus"\ntiers = ["law"]\n'
        '[visibility.default]\nlaw = "public"\n[eval]\ngolden_set = "golden.jsonl"\n'
        "[[chunking.markers]]\ntiers = [\"law\"]\npattern = '^[ \\t]*\\((?P<n>\\d+)\\)\\s'\n"
        'id = "abs{n}"\ncitation_split = "^(?P<c>.+)$"\ncitation = "{c} Abs. {n}"\n',
        encoding="utf-8",
    )
    (tmp_path / "corpus").mkdir()
    (tmp_path / "corpus" / "X.md").write_text(
        "---\nid: X\ntier: law\nwork: W\ncitation: § 1 X\ntitle: T\nsource_url: u\n"
        "aliases: Rücktritt\n---\n" + STATUTE,
        encoding="utf-8",
    )
    return load_pack(tmp_path)


def test_render_highlights_facts_and_flags_missing_spans(tmp_path: Path) -> None:
    docs = load_documents(small_pack(tmp_path))
    # Paragraphs are found even when indented after a numbered list.
    assert list(docs["X"].spans) == ["abs1", "abs2", "abs3"]
    page = render([CASE], docs)
    assert "<mark>fünf Kalenderjahre</mark>" in page
    assert '<li class="para">zehn Jahre</li>' in page
    assert "X#abs9</b> — span not found" in page


def test_the_golden_set_is_the_default(tmp_path: Path) -> None:
    page = render([CASE], load_documents(small_pack(tmp_path)))
    assert "<title>Golden set review</title>" in page
    assert "<h1>Golden set review — 1 cases, 1 to review</h1>" in page
    assert "<code>eval/datasets/golden.jsonl</code>" in page


def test_the_sheet_of_another_set_names_that_set_and_shows_no_alias(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pack = small_pack(tmp_path)
    assert load_documents(pack)["X"].source.aliases == ("Rücktritt",)
    dataset = tmp_path / "fresh.jsonl"
    dataset.write_text(json.dumps(asdict(CASE)) + "\n", encoding="utf-8")
    monkeypatch.setattr(review_sheet, "active_pack", lambda: pack)
    monkeypatch.setattr(review_sheet, "REPO_ROOT", tmp_path)
    monkeypatch.setattr("sys.argv", ["review_sheet", "--dataset", str(dataset)])

    review_sheet.main()

    # Its own file: the sheet of the golden set is not overwritten.
    page = (tmp_path / "eval/runs/fresh-review.html").read_text(encoding="utf-8")
    assert "<title>Fresh set review</title>" in page
    assert "<h1>Fresh set review — 1 cases, 1 to review</h1>" in page
    assert "<code>eval/datasets/fresh.jsonl</code>" in page
    assert "golden" not in page.lower()
    assert "Rücktritt" not in page
