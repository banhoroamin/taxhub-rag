from pathlib import Path

from rag.domain import load_pack
from rag.eval.dataset import Case
from rag.eval.review_sheet import load_documents, render, split_spans

STATUTE = """(1) 1Erster Absatz.
1. eine Nummer
    (2) Zweiter Absatz, eingerückt nach einer Liste.

(3) 1Der Verzicht bindet mindestens für fünf Kalenderjahre."""

HANDBOOK = """2.1 Vorfrist
Dreißig Kalendertage.

2.2 Beratene Fälle
Bis zum 31. Dezember."""


def test_statute_paragraphs_including_indented_markers() -> None:
    spans = split_spans(STATUTE)
    assert list(spans) == ["abs1", "abs2", "abs3"]
    assert "1. eine Nummer" in spans["abs1"]
    assert spans["abs3"].endswith("fünf Kalenderjahre.")


def test_handbook_sections() -> None:
    spans = split_spans(HANDBOOK)
    assert list(spans) == ["2.1", "2.2"]
    assert spans["2.2"] == "2.2 Beratene Fälle\nBis zum 31. Dezember."


def test_render_highlights_facts_and_flags_missing_spans(tmp_path: Path) -> None:
    (tmp_path / "pack.toml").write_text(
        'name = "t"\n[corpus]\ndir = "corpus"\ntiers = ["law"]\n'
        '[visibility.default]\nlaw = "public"\n[eval]\ngolden_set = "golden.jsonl"\n',
        encoding="utf-8",
    )
    (tmp_path / "corpus").mkdir()
    (tmp_path / "corpus" / "X.md").write_text(
        "---\nid: X\ntier: law\nwork: W\ncitation: § 1 X\ntitle: T\nsource_url: u\n---\n" + STATUTE,
        encoding="utf-8",
    )
    docs = load_documents(load_pack(tmp_path))
    case = Case(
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
    page = render([case], docs)
    assert "<mark>fünf Kalenderjahre</mark>" in page
    assert '<li class="para">zehn Jahre</li>' in page
    assert "X#abs9</b> — span not found" in page
