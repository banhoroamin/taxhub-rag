"""Structural chunking, tested on the domain-neutral fixture pack and on the real tax corpus."""

import shutil
from pathlib import Path

import pytest

from rag.domain import INTERNAL, PUBLIC, PackError, load_pack
from rag.eval.dataset import load_cases
from rag.ingest.chunking import Chunk, chunk_corpus, chunk_document
from rag.ingest.markdown import CorpusError, read_corpus

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "minimal_pack"
STEUER = Path(__file__).resolve().parents[1] / "domains" / "steuer"


@pytest.fixture
def pack_copy(tmp_path: Path) -> Path:
    target = tmp_path / "pack"
    shutil.copytree(FIXTURE, target)
    return target


def _chunks(pack_dir: Path) -> dict[str, Chunk]:
    pack = load_pack(pack_dir)
    return {c.id: c for c in chunk_corpus(read_corpus(pack), pack)}


def test_sections_get_ids_citations_and_spans() -> None:
    pack = load_pack(FIXTURE)
    doc = next(d for d in read_corpus(pack) if d.id == "LIB-LOAN")
    first, second = chunk_document(doc, pack)

    assert [first.id, second.id] == ["LIB-LOAN#1", "LIB-LOAN#2"]
    assert first.citation == "Rule 3(1)"
    assert first.title == doc.title  # inherited, so the index keeps the document's words
    assert first.aliases == doc.aliases
    assert first.text == "(1) Books may be borrowed for 28 days."
    start, end = second.char_span
    assert doc.text[start:end] == second.text  # the span points back into the document


def test_document_without_markers_stays_whole() -> None:
    pack = load_pack(FIXTURE)
    doc = next(d for d in read_corpus(pack) if d.id == "LIB-FAQ-FINES")
    (only,) = chunk_document(doc, pack)
    assert only.id == "LIB-FAQ-FINES"
    assert only.section is None
    assert only.text == doc.text


def test_visibility_is_decided_per_section() -> None:
    pack = load_pack(FIXTURE)
    by_id = {c.id: c for c in chunk_corpus(read_corpus(pack), pack)}
    assert by_id["LIB-STAFF#S.1"].visibility == INTERNAL
    assert by_id["LIB-STAFF#S.2"].visibility == PUBLIC
    assert by_id["LIB-STAFF#S.2"].heading == "Opening hours"


def test_preamble_becomes_its_own_chunk(pack_copy: Path) -> None:
    path = pack_copy / "corpus" / "LIB-LOAN.md"
    path.write_text(path.read_text().replace("---\n(1)", "---\nGeneral provisions.\n\n(1)"))
    pack = load_pack(pack_copy)
    doc = next(d for d in read_corpus(pack) if d.id == "LIB-LOAN")
    chunks = chunk_document(doc, pack)
    assert chunks[0].id == "LIB-LOAN#intro"
    assert chunks[0].text == "General provisions."


def test_duplicate_section_is_rejected(pack_copy: Path) -> None:
    path = pack_copy / "corpus" / "LIB-LOAN.md"
    path.write_text(path.read_text().replace("(2) A loan", "(1) A loan"))
    pack = load_pack(pack_copy)
    with pytest.raises(CorpusError, match="duplicate sections"):
        chunk_corpus(read_corpus(pack), pack)


def test_content_hash_changes_with_the_text_only(pack_copy: Path) -> None:
    before = _chunks(pack_copy)
    path = pack_copy / "corpus" / "LIB-LOAN.md"
    path.write_text(path.read_text().replace("28 days", "21 days"))
    after = _chunks(pack_copy)
    assert before["LIB-LOAN#1"].content_hash != after["LIB-LOAN#1"].content_hash
    assert before["LIB-LOAN#2"].content_hash == after["LIB-LOAN#2"].content_hash


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("pattern", "'^(\\d+)\\s'", "named group"),
        ("tiers", '["gossip"]', "tiers"),
        ("citation", '"{rule} {nope}"', "unknown field"),
        ("pattern", "'('", "invalid regular expression"),
    ],
)
def test_pack_rejects_broken_markers(pack_copy: Path, field: str, value: str, message: str) -> None:
    toml = pack_copy / "pack.toml"
    text = toml.read_text()
    marker = text.index("[[chunking.markers]]")
    head, rest = text[:marker], text[marker:]
    lines = rest.splitlines()
    for i, line in enumerate(lines):
        if line.startswith(f"{field} ="):
            lines[i] = f"{field} = {value}"
            break
    toml.write_text(head + "\n".join(lines) + "\n")
    with pytest.raises(PackError, match=message):
        load_pack(toml.parent)


def test_tax_corpus_cuts_at_absatz_and_handbook_section() -> None:
    pack = load_pack(STEUER)
    by_id = {c.id: c for c in chunk_corpus(read_corpus(pack), pack)}
    abs3 = by_id["UStG-19#abs3"]
    assert abs3.citation == "§ 19 Abs. 3 UStG"
    assert "fünf Kalenderjahre" in abs3.text
    assert by_id["KANZLEI-FRIST-01#2.2"].citation == "Kanzlei-Handbuch, Abschnitt 2.2"
    # An Absatz indented after a numbered list is still found, and the list stays with the
    # sentence that introduces it.
    assert by_id["UStG-13b#abs3"].text.startswith("(3) Abweichend")
    assert "10. Lieferungen von Mobilfunkgeräten" in by_id["UStG-13b#abs2"].text


def test_tax_corpus_visibility_follows_the_labels() -> None:
    pack = load_pack(STEUER)
    by_id = {c.id: c for c in chunk_corpus(read_corpus(pack), pack)}
    assert by_id["KANZLEI-HONORAR-01#3.1"].visibility == PUBLIC
    assert by_id["KANZLEI-HONORAR-01#3.2"].visibility == INTERNAL
    assert all(
        c.visibility == INTERNAL for c in by_id.values() if c.document_id == "KANZLEI-FRIST-01"
    )
    assert all(c.visibility == PUBLIC for c in by_id.values() if c.tier == "gesetz")


def test_every_golden_span_is_a_chunk() -> None:
    pack = load_pack(STEUER)
    ids = {c.id for c in chunk_corpus(read_corpus(pack), pack)}
    spans = {s for case in load_cases(pack.golden_set) for s in case.expected_spans}
    assert spans <= ids, sorted(spans - ids)
