from pathlib import Path

from rag.domain import load_pack
from rag.eval.dataset import Case
from rag.eval.review_sheet import load_documents, render

STATUTE = """(1) 1Erster Absatz.
1. eine Nummer
    (2) Zweiter Absatz, eingerückt nach einer Liste.

(3) 1Der Verzicht bindet mindestens für fünf Kalenderjahre."""


def test_render_highlights_facts_and_flags_missing_spans(tmp_path: Path) -> None:
    (tmp_path / "pack.toml").write_text(
        'name = "t"\n[corpus]\ndir = "corpus"\ntiers = ["law"]\n'
        '[visibility.default]\nlaw = "public"\n[eval]\ngolden_set = "golden.jsonl"\n'
        "[[chunking.markers]]\ntiers = [\"law\"]\npattern = '^[ \\t]*\\((?P<n>\\d+)\\)\\s'\n"
        'id = "abs{n}"\ncitation_split = "^(?P<c>.+)$"\ncitation = "{c} Abs. {n}"\n',
        encoding="utf-8",
    )
    (tmp_path / "corpus").mkdir()
    (tmp_path / "corpus" / "X.md").write_text(
        "---\nid: X\ntier: law\nwork: W\ncitation: § 1 X\ntitle: T\nsource_url: u\n---\n" + STATUTE,
        encoding="utf-8",
    )
    docs = load_documents(load_pack(tmp_path))
    # Paragraphs are found even when indented after a numbered list.
    assert list(docs["X"].spans) == ["abs1", "abs2", "abs3"]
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
