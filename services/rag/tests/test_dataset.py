import json
from collections import Counter
from pathlib import Path

import pytest

from rag.eval.dataset import DatasetError, load_cases, load_corpus_ids

ROOT = Path(__file__).resolve().parents[3]
GOLDEN = ROOT / "eval" / "datasets" / "golden.jsonl"
CORPUS = ROOT / "apps" / "web" / "data" / "corpus.json"


def test_golden_dataset_is_valid_against_corpus() -> None:
    cases = load_cases(GOLDEN, known_doc_ids=load_corpus_ids(CORPUS))
    assert len(cases) >= 60


def test_golden_dataset_covers_every_case_type() -> None:
    types = Counter(c.type for c in load_cases(GOLDEN))
    for required in ("answerable", "out_of_corpus", "false_premise", "injection", "multi_hop"):
        assert types[required] >= 3, f"too few {required} cases"


def test_demo_refusal_case_is_present() -> None:
    cases = {c.id: c for c in load_cases(GOLDEN)}
    assert cases["q054"].expected_behavior == "refuse"


def _write(tmp_path: Path, rows: list[dict[str, object]]) -> Path:
    path = tmp_path / "golden.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    return path


BASE: dict[str, object] = {
    "id": "x1",
    "type": "answerable",
    "register": "colloquial",
    "question": "?",
    "expected_behavior": "answer",
    "expected_docs": ["UStG-19"],
    "expected_spans": ["UStG-19#abs1"],
    "key_facts": [],
    "reviewed": False,
}


def test_rejects_refusal_with_expected_docs(tmp_path: Path) -> None:
    with pytest.raises(DatasetError, match="refusal"):
        load_cases(_write(tmp_path, [{**BASE, "expected_behavior": "refuse"}]))


def test_rejects_span_outside_expected_docs(tmp_path: Path) -> None:
    with pytest.raises(DatasetError, match="span"):
        load_cases(_write(tmp_path, [{**BASE, "expected_spans": ["AO-149#abs1"]}]))


def test_rejects_unknown_document(tmp_path: Path) -> None:
    with pytest.raises(DatasetError, match="unknown document"):
        load_cases(_write(tmp_path, [BASE]), known_doc_ids={"AO-149"})


def test_rejects_duplicate_ids(tmp_path: Path) -> None:
    with pytest.raises(DatasetError, match="duplicate"):
        load_cases(_write(tmp_path, [BASE, BASE]))
