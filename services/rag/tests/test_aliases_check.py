"""The rule that decides whether aliases retire, and its report, on made-up results."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

import pytest

from rag.domain import DOMAINS_DIR, INTERNAL, VISIBLE_TO, DomainPack, load_pack
from rag.embed.inputs import key
from rag.embed.store import load_store
from rag.eval import aliases_check
from rag.eval.aliases_check import RULE, alias_only, decide, lost, report
from rag.eval.dataset import Case, load_cases
from rag.eval.measure import Result, Search
from rag.eval.run_aliases import bare_index
from rag.eval.run_bm25 import build_index
from rag.eval.run_hybrid import hybrid_index
from rag.eval.windows_check import STAGES
from rag.ingest.chunking import Chunk
from rag.rerank.store import load_scores
from rag.retrieval.rerank import DEPTH
from rag.retrieval.tokenizer import Tokenizer
from tests.test_measure import case, chunk
from tests.test_run_rerank import Invented
from tests.test_run_rewrite import SomeVector

PACK = load_pack(DOMAINS_DIR / "steuer")
LEXICAL, CHUNKS = build_index(PACK)
assert PACK.embeddings_dir is not None and PACK.tokenizer is not None
VECTORS = SomeVector(load_store(PACK.embeddings_dir))
TOKENIZER = Tokenizer(PACK.tokenizer)

GOLDEN = Result("with", 4, 162, 160, paragraphs=74, mrr=0.8, named=55, documents=88, found12=127)
FRESH = Result("with", 0, 0, 0, paragraphs=20, mrr=0.7, documents=26, found12=31)

MEANING = "meaning does the work of aliases"
FLATTERING = "the golden set may be flattering aliases; more fresh questions needed"
HIDING = "the golden set hides what aliases do"
NEEDED = "aliases do work that dense retrieval and reranker do not"


def less(result: Result, **by: int) -> Result:
    """``result`` with some of its numbers lower."""
    return replace(result, **{field: getattr(result, field) - n for field, n in by.items()})


def verdict(golden: Result = GOLDEN, fresh: Result = FRESH) -> tuple[bool, list[str]]:
    return decide((GOLDEN, golden), (FRESH, fresh))


def test_equal_results_let_aliases_retire() -> None:
    retire, sentences = verdict()
    assert retire
    assert [sentence.split(":")[0] for sentence in sentences[:3]] == [
        "References hold",
        "Fresh questions hold",
        "Golden questions hold",
    ]


REFERENCE_COUNTS = {
    "exact_ref": "exact references: 2 instead of 4",
    "probe_documents": "probe documents: 160 instead of 162",
    "probe_sections": "probe paragraphs: 158 instead of 160",
    "named": "section named: 53 instead of 55",
}


@pytest.mark.parametrize("field", REFERENCE_COUNTS)
def test_each_reference_count_may_lose_one_and_not_two(field: str) -> None:
    assert verdict(less(GOLDEN, **{field: 1}))[0]
    retire, sentences = verdict(less(GOLDEN, **{field: 2}))
    assert not retire
    assert sentences[0].startswith("References fail: ")
    assert sentences[0].endswith(f"Lost too much: {REFERENCE_COUNTS[field]}.")


@pytest.mark.parametrize("field", ["documents", "paragraphs", "found12"])
def test_each_number_on_fresh_questions_may_lose_one_and_not_two(field: str) -> None:
    assert verdict(fresh=less(FRESH, **{field: 1}))[0]
    retire, sentences = verdict(fresh=less(FRESH, **{field: 2}))
    assert not retire
    assert [sentence.split(":")[0] for sentence in sentences[:3]] == [
        "References hold",
        "Fresh questions fail",
        "Golden questions hold",
    ]


@pytest.mark.parametrize("field", ["documents", "paragraphs", "found12"])
def test_each_number_on_golden_questions_may_lose_three_and_not_four(field: str) -> None:
    assert verdict(less(GOLDEN, **{field: 3}))[0]
    retire, sentences = verdict(less(GOLDEN, **{field: 4}))
    assert not retire
    assert [sentence.split(":")[0] for sentence in sentences[:3]] == [
        "References hold",
        "Fresh questions hold",
        "Golden questions fail",
    ]


def test_a_gain_never_makes_up_for_a_loss() -> None:
    better = {"documents": -5, "paragraphs": -5, "found12": -5}
    references = {"exact_ref": -5, "probe_documents": -5, "probe_sections": -5, "named": -5}
    golden, fresh = less(GOLDEN, **better, **references), less(FRESH, **better)
    assert verdict(golden, fresh)[0]
    for field in references:
        assert not verdict(less(golden, **{field: 5 + 2}), fresh)[0], field
    for field in better:
        assert not verdict(golden, less(fresh, **{field: 5 + 2}))[0], field
        assert not verdict(less(golden, **{field: 5 + 4}), fresh)[0], field


def test_what_the_rule_does_not_name_does_not_count() -> None:
    assert verdict(replace(GOLDEN, mrr=0.1, found6=-9), replace(FRESH, mrr=0.1, found6=-9))[0]


def test_every_group_is_shown_with_its_numbers() -> None:
    _, sentences = verdict(less(GOLDEN, probe_sections=1, documents=4), less(FRESH, documents=-2))
    assert sentences[:3] == [
        "References hold: exact references: 4 → 4, probe documents: 162 → 162, probe paragraphs: "
        "160 → 159, section named: 55 → 55. Each may be lower by at most 1.",
        "Fresh questions hold: documents first: 26 → 28, paragraphs first: 20 → 20, expected "
        "paragraphs in first 12: 31 → 31. Each may be lower by at most 1.",
        "Golden questions fail: documents first: 88 → 84, paragraphs first: 74 → 74, expected "
        "paragraphs in first 12: 127 → 127. Each may be lower by at most 3. Lost too much: "
        "documents first: 84 instead of 88.",
    ]


@pytest.mark.parametrize("references_lose", [0, 5])
@pytest.mark.parametrize(
    ("fresh_loses", "golden_loses", "when", "reading"),
    [
        (0, 0, "the fresh questions hold and the golden ones hold", MEANING),
        (0, 4, "the fresh questions hold and the golden ones fail", FLATTERING),
        (2, 0, "the fresh questions fail and the golden ones hold", HIDING),
        (2, 4, "the fresh questions fail and the golden ones fail", NEEDED),
    ],
)
def test_each_outcome_prints_the_reading_of_what_the_design_speaks_of(
    fresh_loses: int, golden_loses: int, when: str, reading: str, references_lose: int
) -> None:
    retire, sentences = verdict(
        less(GOLDEN, documents=golden_loses, named=references_lose),
        less(FRESH, documents=fresh_loses),
    )
    assert retire is (reading == MEANING and not references_lose)
    # The design's table has a column for fresh and one for golden questions, none for references.
    quoted = f'What the design, written before the measurement, says when {when}: "{reading}".'
    unread = " It has no reading for a loss on references." if references_lose else ""
    assert sentences[3:] == [quoted + unread]


def test_lost_names_only_what_lost_more_than_allowed() -> None:
    names = {"documents": "documents first", "paragraphs": "paragraphs first"}
    without = less(GOLDEN, documents=3, paragraphs=2)
    assert lost(without, GOLDEN, 3, names) == []
    assert lost(without, GOLDEN, 2, names) == ["documents first 85 instead of 88"]
    assert lost(without, GOLDEN, 1, names) == [
        "documents first 85 instead of 88",
        "paragraphs first 72 instead of 74",
    ]


ASKED = replace(case("q", "answerable", ("A",), ("A#1",)), question="Was gilt bei Minijobs?")
WITH_ALIAS = replace(chunk("A#1"), aliases=("Minijob",))


def supplied(*chunks: Chunk, asked: Case = ASKED) -> bool:
    return alias_only(asked, chunks, TOKENIZER)


def test_a_word_only_an_alias_has() -> None:
    assert supplied(WITH_ALIAS, chunk("A#2"))
    assert not supplied(chunk("A#1"), chunk("A#2"))
    assert not supplied(replace(WITH_ALIAS, aliases=("Ferien",)), chunk("A#2"))


@pytest.mark.parametrize("field", ["text", "title", "citation"])
def test_a_word_the_document_has_too_is_not_only_an_alias(field: str) -> None:
    assert not supplied(WITH_ALIAS, replace(chunk("A#2"), **{field: "Der Minijob"}))  # type: ignore[arg-type]
    # What another document says does not matter.
    assert supplied(WITH_ALIAS, replace(chunk("B#1"), **{field: "Der Minijob"}))  # type: ignore[arg-type]


def test_an_alias_of_another_document_does_not_count() -> None:
    assert not supplied(chunk("A#1"), replace(chunk("B#1"), aliases=("Minijob",)))


def test_each_expected_document_is_judged_by_its_own_words() -> None:
    both = replace(ASKED, expected_docs=("A", "B"))
    assert supplied(WITH_ALIAS, replace(chunk("B#1"), text="Der Minijob"), asked=both)


def named(directory: Path, *cases: Case) -> DomainPack:
    path = directory / "fresh.jsonl"
    path.write_text("".join(json.dumps(asdict(case)) + "\n" for case in cases), encoding="utf-8")
    return replace(PACK, fresh_set=path)


CLIENT = replace(
    load_cases(PACK.golden_set)[0], id="f01", question="Darf ich das behalten?", reviewed=True
)


def nothing_loads(monkeypatch: pytest.MonkeyPatch) -> None:
    def never(*_: Any) -> Any:
        raise AssertionError("loaded although there is nothing to measure")

    for name in ("build_index", "bare_index", "load_store", "load_scores", "load_cases"):
        monkeypatch.setattr(aliases_check, name, never)


def test_the_check_refuses_to_run_without_fresh_questions(monkeypatch: pytest.MonkeyPatch) -> None:
    nothing_loads(monkeypatch)
    monkeypatch.setattr(aliases_check, "active_pack", lambda: replace(PACK, fresh_set=None))
    with pytest.raises(SystemExit, match=r"fresh_set.*pack\.toml.*make embed rerank"):
        aliases_check.main()


def test_the_check_refuses_unreviewed_questions(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    nothing_loads(monkeypatch)
    pack = named(tmp_path, CLIENT, replace(CLIENT, id="f02", reviewed=False))
    monkeypatch.setattr(aliases_check, "active_pack", lambda: pack)
    with pytest.raises(SystemExit, match=r"not reviewed yet.*f02"):
        aliases_check.main()


# Made-up searches say for each question which section comes first.
GOLDEN_CASES = [
    case("q001", "exact_ref", ("A",), ("A#1",)),
    case("q096", "factual", ("A",), ("A#2",)),
    case("q097", "factual", ("B",), ("B#1",)),
    case("q098", "factual", ("C",), ("C#1",)),
    case("q099", "out_of_corpus", (), ()),
]
FRESH_CASES = [
    case("f01", "factual", ("A",), ("A#1",)),
    case("f02", "factual", ("B",), ("B#1",)),
]


def first(**sections: str) -> Search:
    """A search that finds one section per question, and A#1 for any other question."""
    return lambda question, audience: [chunk(sections.get(question, "A#1"))]


def nothing(question: str, audience: str) -> list[Chunk]:
    """BM25 for a question that shares no word with the corpus."""
    return []


RIGHT = {"q096": "A#2", "q097": "B#1", "q098": "C#1", "f02": "B#1"}
RANKINGS: Mapping[str, Mapping[str, Search]] = {
    "with": {"BM25": first(q097="B#7"), "dense": first(), "hybrid": first(), "reranked": first()},
    "without": {
        "BM25": nothing,
        "dense": first(),
        "hybrid": first(f01="C#1"),
        "reranked": first(**RIGHT | {"f01": "A#9"}),
    },
}


def made_up(rankings: Mapping[str, Mapping[str, Search]] = RANKINGS) -> str:
    return report(
        GOLDEN_CASES,
        FRESH_CASES,
        [(chunk("A#1"), "p")],
        [(GOLDEN_CASES[1], "q096")],
        rankings,
        lambda case: case.id in ("q001", "q097", "f02"),
    )


def part(text: str, heading: str) -> list[str]:
    """The lines under a heading, up to the next one."""
    _, found, rest = text.partition(f"\n{heading}\n")
    assert found, heading
    return [line for line in rest.split("\n## ")[0].splitlines() if line]


def test_the_report_says_what_it_compares() -> None:
    intro = made_up().split("\n## ")[0]
    for words in ("`with`", "`without`", "`header-header-averaged-cited`", "never embedded"):
        assert words in intro
    assert "`make eval-aliases`" in intro


def test_the_parts_of_the_report_come_in_the_order_of_the_plan() -> None:
    assert [line for line in made_up().splitlines() if line.startswith("## ")] == [
        "## The stages",
        "## Words that only an alias supplies",
        "## The reranked rankings",
        "## The rule, applied",
        "## Golden questions gained and lost",
        "## Fresh questions gained and lost",
    ]


def test_the_report_counts_answerable_questions_and_says_so() -> None:
    text = made_up()
    assert "also split at q097" in text and "{" not in text
    assert "4 golden and 2 fresh answerable questions" in text
    for heading in ("## The stages", "## Words that only an alias supplies"):
        assert part(text, heading)[0].startswith("Answerable questions with ")


def test_the_report_says_what_was_known_before_the_rule() -> None:
    [known] = [line for line in part(made_up(), "## The rule, applied") if "known" in line]
    for words in ("BM25 and the hybrid", "the hybrid's reference counts", "lower by 1"):
        assert words in known


def test_the_report_shows_every_stage_of_every_set() -> None:
    rows = [row for row in part(made_up(), "## The stages") if row.startswith("| ")]
    assert rows[1:] == [
        "| golden (4) | BM25 | 3 | 0 | 1 | 0 |",
        "| golden (4) | dense | 2 | 2 | 1 | 1 |",
        "| golden (4) | hybrid | 2 | 2 | 1 | 1 |",
        "| golden (4) | reranked | 2 | 4 | 1 | 4 |",
        "| golden before q097 (2) | BM25 | 2 | 0 | 1 | 0 |",
        "| golden before q097 (2) | dense | 2 | 2 | 1 | 1 |",
        "| golden before q097 (2) | hybrid | 2 | 2 | 1 | 1 |",
        "| golden before q097 (2) | reranked | 2 | 2 | 1 | 2 |",
        "| golden from q097 on (2) | BM25 | 1 | 0 | 0 | 0 |",
        "| golden from q097 on (2) | dense | 0 | 0 | 0 | 0 |",
        "| golden from q097 on (2) | hybrid | 0 | 0 | 0 | 0 |",
        "| golden from q097 on (2) | reranked | 0 | 2 | 0 | 2 |",
        "| fresh (2) | BM25 | 1 | 0 | 1 | 0 |",
        "| fresh (2) | dense | 1 | 1 | 1 | 1 |",
        "| fresh (2) | hybrid | 1 | 0 | 1 | 0 |",
        "| fresh (2) | reranked | 1 | 2 | 1 | 1 |",
    ]


def test_the_report_counts_the_words_only_an_alias_supplies() -> None:
    assert part(made_up(), "## Words that only an alias supplies")[-4:] == [
        "- golden: 2 of 4",
        "- golden before q097: 1 of 2",
        "- golden from q097 on: 1 of 2",
        "- fresh: 1 of 2",
    ]


def test_the_report_shows_reference_counts_for_golden_only() -> None:
    lines = part(made_up(), "## The reranked rankings")
    heads = [line for line in lines if line.startswith("| | ")]
    assert ["Probe" in head for head in heads] == [True, False]
    assert "(of 4)" in heads[0] and "(of 2)" in heads[1]
    rows = [line for line in lines if line.startswith("| `")]
    assert [row.split("|")[1:4] for row in rows] == [
        [" `with` ", " 2 ", " 1 "],
        [" `without` ", " 4 ", " 4 "],
        [" `with` ", " 1 ", " 1 "],
        [" `without` ", " 2 ", " 1 "],
    ]
    # Every row has a cell for each column.
    assert [line.count("|") for line in lines if line.startswith("|")] == [13] * 4 + [9] * 4


def test_the_report_applies_the_rule() -> None:
    lines = part(made_up(), "## The rule, applied")
    for number, sentence in enumerate(RULE, 1):
        assert f"{number}. {sentence}" in lines
    assert any(line.startswith("- Golden questions hold: documents first: 2 → 4") for line in lines)
    assert any(line.startswith("- Fresh questions hold: documents first: 1 → 2") for line in lines)
    assert "**Aliases retire from the Python search.**" in lines
    assert "**Aliases stay.**" not in lines


def test_the_report_keeps_aliases_when_the_rule_fails() -> None:
    wrong = dict.fromkeys(STAGES, first(f01="C#9", f02="C#9"))
    lines = part(made_up({"with": RANKINGS["without"], "without": wrong}), "## The rule, applied")
    assert "**Aliases stay.**" in lines
    assert "**Aliases retire from the Python search.**" not in lines


def test_the_report_lists_gains_and_losses_of_each_set() -> None:
    text = made_up()
    assert part(text, "## Golden questions gained and lost")[-5:] == [
        "- Document gained (2): q097, q098",
        "- Document lost (0): none",
        "- Paragraph gained (3): q096, q097, q098",
        "- Paragraph lost (0): none",
        "- Sign test: p = 0.50 for the document, p = 0.25 for the paragraph",
    ]
    assert part(text, "## Fresh questions gained and lost")[-5:] == [
        "- Document gained (1): f02",
        "- Document lost (0): none",
        "- Paragraph gained (1): f02",
        "- Paragraph lost (1): f01",
        "- Sign test: p = 1.00 for the document, p = 1.00 for the paragraph",
    ]


def test_the_report_is_the_same_twice() -> None:
    assert made_up() == made_up()


@pytest.mark.parametrize("leaking", ["with", "without"])
@pytest.mark.parametrize("case_id", ["q099", "f01"])
def test_an_internal_passage_for_a_client_stops_the_check_before_the_report(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, leaking: str, case_id: str
) -> None:
    hidden = replace(chunk("H#1"), visibility=INTERNAL)

    def searches(lexical: str, *_: Any) -> tuple[dict[str, Search], None]:
        def found(question: str, audience: str) -> list[Chunk]:
            leaks = lexical == leaking and question == case_id and audience == "client"
            return [chunk("A#1"), hidden] if leaks else [chunk("A#1")]

        return dict.fromkeys(STAGES, found), None

    def never(*_: Any) -> Any:
        raise AssertionError("a report although a client was shown an internal passage")

    for name, value in {
        "active_pack": lambda: named(tmp_path),
        "fresh_cases": lambda _: FRESH_CASES,
        "load_cases": lambda _: GOLDEN_CASES,
        "build_index": lambda _: ("with", CHUNKS),
        "bare_index": lambda *_: "without",
        "load_store": lambda _: VECTORS,
        "searches": searches,
        "probe_questions": lambda _: [],
        "name_sections": lambda *_: [],
        "report": never,
        "write_report": never,
    }.items():
        monkeypatch.setattr(aliases_check, name, value)
    with pytest.raises(SystemExit, match=f"internal.*{case_id}.*`{leaking}`.*H#1"):
        aliases_check.main()


def test_the_check_runs_on_the_tax_corpus(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """With invented scores, so only the shape counts, and that each ranking has its own BM25."""
    written: list[tuple[Path, str]] = []
    handed: list[tuple[Any, ...]] = []

    def recorded(*args: Any) -> str:
        handed.append(args)
        return report(*args)

    invented = replace(load_scores(Path("nowhere")), scores=Invented())  # type: ignore[arg-type]
    pack = named(tmp_path, CLIENT, replace(CLIENT, id="f02", audience="staff"))
    monkeypatch.setattr(aliases_check, "active_pack", lambda: pack)
    monkeypatch.setattr(aliases_check, "load_store", lambda _: VECTORS)
    monkeypatch.setattr(aliases_check, "load_scores", lambda _: invented)
    monkeypatch.setattr(aliases_check, "report", recorded)
    monkeypatch.setattr(aliases_check, "write_report", lambda *args: written.append(args))

    aliases_check.main()

    [(path, text)] = written
    assert path.name.endswith("-alias-retirement.md")
    assert text in capsys.readouterr().out
    [(golden, fresh, _, _, rankings, only_alias)] = handed
    assert [case.id for case in fresh] == ["f01", "f02"]
    assert golden == load_cases(PACK.golden_set)
    answerable = [case for case in golden if case.has_relevant_docs]
    supplied_by_alias = [case for case in answerable if alias_only(case, CHUNKS, TOKENIZER)]
    assert 0 < len(supplied_by_alias) < len(answerable)
    assert [case for case in answerable if only_alias(case)] == supplied_by_alias
    assert f"- golden: {len(supplied_by_alias)} of {len(answerable)}\n" in text
    question = "Gilt für mich die Kleinunternehmerregelung?"
    visible = VISIBLE_TO["client"]
    for name, lexical in (("with", LEXICAL), ("without", bare_index(PACK, CHUNKS))):
        stages = rankings[name]
        assert list(stages) == list(STAGES)
        hybrid = hybrid_index("scores-header-cited", lexical, CHUNKS, VECTORS)
        vector = VECTORS[key(question)]
        read = [hit.chunk for hit in hybrid.search(question, vector, visible, DEPTH)]
        assert stages["BM25"](question, "client") == [
            hit.chunk for hit in lexical.search(question, visible)
        ]
        assert stages["hybrid"](question, "client") == read[:25]
        assert {c.id for c in stages["reranked"](question, "client")} == {c.id for c in read}
    assert rankings["with"]["BM25"](question, "client") != rankings["without"]["BM25"](
        question, "client"
    )
    assert rankings["with"]["dense"](question, "client") == rankings["without"]["dense"](
        question, "client"
    )
