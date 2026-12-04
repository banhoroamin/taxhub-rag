"""Core ingestion, tested on the domain-neutral fixture pack (no tax law involved)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from rag.domain import PackError, load_pack
from rag.ingest.markdown import CorpusError, parse_front_matter, read_corpus

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "minimal_pack"


@pytest.fixture
def pack_copy(tmp_path: Path) -> Path:
    """A writable copy of the fixture pack, for tests that break it on purpose."""
    target = tmp_path / "pack"
    shutil.copytree(FIXTURE, target)
    return target


def test_fixture_pack_loads() -> None:
    pack = load_pack(FIXTURE)
    assert pack.name == "minimal"
    assert pack.tiers == ("rule", "faq", "handbook")
    assert dict(pack.default_visibility) == {
        "rule": "public",
        "faq": "public",
        "handbook": "internal",
    }
    assert pack.field_names["title"] == "title"  # no renaming: core names are used as-is
    assert pack.golden_set.is_file()


def test_reads_sources_and_skips_readme_and_drafts() -> None:
    documents = read_corpus(load_pack(FIXTURE))
    assert [d.id for d in documents] == ["LIB-FAQ-FINES", "LIB-LOAN", "LIB-STAFF"]


def test_optional_fields() -> None:
    by_id = {d.id: d for d in read_corpus(load_pack(FIXTURE))}
    loan, fines = by_id["LIB-LOAN"], by_id["LIB-FAQ-FINES"]
    assert loan.aliases == ("borrow", "how long can I keep a book", "due date")
    assert loan.version == "2026 edition"
    assert fines.aliases == ()
    assert fines.version is None


def test_front_matter_rules() -> None:
    header, body = parse_front_matter(
        "---\n# comment\nid: X\n\nsource_url: https://a.b/c:d\nno colon here\n---\n\n  Body.  \n",
        "x.md",
    )
    assert header == {"id": "X", "source_url": "https://a.b/c:d"}
    assert body == "Body."


def test_front_matter_with_windows_line_endings() -> None:
    header, body = parse_front_matter("---\r\nid: X\r\n---\r\nBody.\r\n", "x.md")
    assert header == {"id": "X"}
    assert body == "Body."


def test_missing_front_matter_is_rejected() -> None:
    with pytest.raises(CorpusError, match="no front-matter"):
        parse_front_matter("Just text.", "x.md")


def _edit(path: Path, old: str, new: str) -> None:
    path.write_text(path.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")


def test_unknown_tier_is_rejected(pack_copy: Path) -> None:
    _edit(pack_copy / "corpus" / "LIB-LOAN.md", "tier: rule", "tier: gossip")
    with pytest.raises(CorpusError, match='tier "gossip"'):
        read_corpus(load_pack(pack_copy))


def test_missing_required_field_is_rejected(pack_copy: Path) -> None:
    _edit(pack_copy / "corpus" / "LIB-LOAN.md", "title: Loan periods\n", "")
    with pytest.raises(CorpusError, match='"title" missing'):
        read_corpus(load_pack(pack_copy))


def test_short_text_is_rejected(pack_copy: Path) -> None:
    path = pack_copy / "corpus" / "LIB-LOAN.md"
    header = path.read_text(encoding="utf-8").split("---\n")[1]
    path.write_text(f"---\n{header}---\nToo short.\n", encoding="utf-8")
    with pytest.raises(CorpusError, match="too short"):
        read_corpus(load_pack(pack_copy))


def test_duplicate_id_is_rejected(pack_copy: Path) -> None:
    _edit(pack_copy / "corpus" / "LIB-FAQ-FINES.md", "id: LIB-FAQ-FINES", "id: LIB-LOAN")
    with pytest.raises(CorpusError, match="duplicate id"):
        read_corpus(load_pack(pack_copy))


def test_pack_rejects_unknown_field_mapping(pack_copy: Path) -> None:
    with (pack_copy / "pack.toml").open("a", encoding="utf-8") as f:
        f.write('\n[corpus.fields]\ncolour = "farbe"\n')
    with pytest.raises(PackError, match="unknown document fields"):
        load_pack(pack_copy)


def test_visibility_defaults_and_public_sections() -> None:
    by_id = {d.id: d for d in read_corpus(load_pack(FIXTURE))}
    loan, staff = by_id["LIB-LOAN"], by_id["LIB-STAFF"]
    assert loan.visibility == "public"
    assert loan.visibility_of("2") == "public"
    assert staff.visibility == "internal"
    assert staff.public_sections == ("S.2",)
    assert staff.visibility_of("S.2") == "public"
    assert staff.visibility_of("S.1") == "internal"
    # One internal section is enough to keep the whole document away from clients.
    assert staff.visibility_of() == "internal"


def test_unknown_public_section_is_rejected(pack_copy: Path) -> None:
    _edit(pack_copy / "corpus" / "LIB-STAFF.md", "public_sections: S.2", "public_sections: S.9")
    with pytest.raises(CorpusError, match=r'public section "S\.9" not found'):
        read_corpus(load_pack(pack_copy))


def test_public_sections_on_a_public_document_are_rejected(pack_copy: Path) -> None:
    _edit(pack_copy / "corpus" / "LIB-LOAN.md", "aliases:", "public_sections: (1)\naliases:")
    with pytest.raises(CorpusError, match="public anyway"):
        read_corpus(load_pack(pack_copy))


def test_tier_without_visibility_default_is_rejected(pack_copy: Path) -> None:
    _edit(pack_copy / "pack.toml", 'handbook = "internal"\n', "")
    with pytest.raises(PackError, match=r"visibility\.default missing"):
        load_pack(pack_copy)
