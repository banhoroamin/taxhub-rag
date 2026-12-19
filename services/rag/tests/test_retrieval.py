"""The eval's section-level, context and exposure numbers, on a hand-made index."""

import json
from pathlib import Path

import pytest

from rag.eval.dataset import Case
from rag.eval.retrieval import (
    evaluate,
    headline,
    load_passages,
    render_report,
    span_metrics,
    with_run_passages,
)

CORPUS = {
    "chunks": [
        {"id": "LAW#abs1", "dokumentId": "LAW", "text": "a" * 100, "sichtbarkeit": "public"},
        {"id": "LAW#abs2", "dokumentId": "LAW", "text": "b" * 50, "sichtbarkeit": "public"},
        {"id": "BOOK#1.1", "dokumentId": "BOOK", "text": "c" * 30, "sichtbarkeit": "internal"},
        {"id": "BOOK#1.2", "dokumentId": "BOOK", "text": "d" * 20, "sichtbarkeit": "public"},
    ]
}


def _case(case_id: str, audience: str, spans: tuple[str, ...]) -> Case:
    refuse = not spans
    return Case(
        id=case_id,
        type="out_of_corpus" if refuse else "answerable",
        register="formal",
        audience=audience,
        question="?",
        expected_behavior="refuse" if refuse else "answer",
        expected_docs=tuple({s.split("#")[0] for s in spans}),
        expected_spans=spans,
        key_facts=() if refuse else ("x",),
        reviewed=True,
        notes="",
    )


def _run(results: dict[str, list[str]]) -> dict[str, object]:
    return {
        "system": "t",
        "results": {q: [{"id": i, "score": 1.0} for i in r] for q, r in results.items()},
    }


def test_whole_documents_are_measured_on_the_same_scale(tmp_path: Path) -> None:
    path = tmp_path / "corpus.json"
    path.write_text(json.dumps(CORPUS), encoding="utf-8")
    passages = load_passages(path)
    assert passages["LAW"].chars == 150
    assert passages["BOOK"].visibility == "internal"  # one internal section is enough
    assert passages["BOOK#1.2"].visibility == "public"


def test_headline_scores_sections_context_and_exposure(tmp_path: Path) -> None:
    path = tmp_path / "corpus.json"
    path.write_text(json.dumps(CORPUS), encoding="utf-8")
    corpus = load_passages(path)
    cases = [_case("q1", "client", ("LAW#abs2",)), _case("q2", "client", ())]

    sections = _run({"q1": ["LAW#abs1", "LAW#abs2"], "q2": ["BOOK#1.1"]})
    numbers = headline(sections, *evaluate(cases, sections), corpus)
    assert numbers["Hit@1"] == 1.0  # right document first
    assert numbers["span Hit@1"] == 0.0  # but not the right paragraph
    assert numbers["span MRR"] == 0.5
    assert numbers["chars in top 5"] == 150
    assert numbers["client cases exposed@5"] == 0.5  # q2 pulled an internal section

    documents = _run({"q1": ["LAW"], "q2": ["BOOK"]})
    numbers = headline(documents, *evaluate(cases, documents), corpus)
    assert numbers["span Hit@1"] is None  # a document-level run cannot point at a paragraph
    assert numbers["chars in top 5"] == 150


def test_declared_passages_hit_the_spans_they_contain(tmp_path: Path) -> None:
    # A fixed-size window over both Absätze of LAW: it contains abs2, so it is a span hit, and it
    # costs the length of the window, not of one section.
    path = tmp_path / "corpus.json"
    path.write_text(json.dumps(CORPUS), encoding="utf-8")
    run = _run({"q1": ["LAW#w1", "LAW#abs1"]})
    window: dict[str, object] = {
        "chars": 160,
        "visibility": "public",
        "covers": ["LAW#abs1", "LAW#abs2"],
    }
    run["passages"] = {"LAW#w1": window}
    corpus = with_run_passages(load_passages(path), run)
    cases = [_case("q1", "client", ("LAW#abs2",))]
    numbers = headline(run, *evaluate(cases, run), corpus)
    assert numbers["span Hit@1"] == 1.0
    assert numbers["chars in top 5"] == 160 + 100

    window["covers"] = ["LAW#abs9"]
    with pytest.raises(SystemExit, match="unknown sections"):
        with_run_passages(load_passages(path), run)


def test_a_section_run_scores_as_before(tmp_path: Path) -> None:
    path = tmp_path / "corpus.json"
    path.write_text(json.dumps(CORPUS), encoding="utf-8")
    corpus = load_passages(path)
    case = _case("q1", "client", ("LAW#abs2", "LAW#abs1"))
    assert span_metrics(case, ["LAW#abs2", "BOOK#1.1"], corpus) == {
        "Hit@1": 1.0,
        "Hit@3": 1.0,
        "Recall@5": 0.5,
        "MRR": 1.0,
    }
    assert span_metrics(case, ["BOOK#1.1", "LAW#abs1"], corpus)["MRR"] == 0.5


@pytest.mark.parametrize("filtered", [True, False])
def test_the_report_says_whether_the_run_filters_by_audience(
    tmp_path: Path, filtered: bool
) -> None:
    path = tmp_path / "corpus.json"
    path.write_text(json.dumps(CORPUS), encoding="utf-8")
    cases = [_case("q1", "client", ("LAW#abs2",)), _case("q2", "client", ())]
    run = _run({"q1": ["LAW#abs1"], "q2": []}) | {"audience_filter": filtered}
    report = render_report(run, *evaluate(cases, run), load_passages(path))
    assert ("does not filter" in report) is not filtered
    assert ("searched as its audience" in report) is filtered
