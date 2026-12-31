"""Windows of equal size: where they are cut and which sections each stands for."""

from __future__ import annotations

from dataclasses import replace
from itertools import pairwise
from pathlib import Path

import pytest

from rag.domain import DOMAINS_DIR, INTERNAL, PUBLIC, load_pack
from rag.ingest.chunking import Chunk, chunk_corpus, chunk_document
from rag.ingest.document import Document
from rag.ingest.markdown import read_corpus
from rag.ingest.windows import OVERLAP, SIZE, cut, cut_corpus, stands_for

PACK = load_pack(DOMAINS_DIR / "steuer")
DOCUMENTS = read_corpus(PACK)
CHUNKS = chunk_corpus(DOCUMENTS, PACK)
MINIMAL = load_pack(Path(__file__).parent / "fixtures" / "minimal_pack")


def document(text: str, *public_sections: str, visibility: str = PUBLIC) -> Document:
    return Document(
        id="UStG-1",
        tier="gesetz",
        work="UStG",
        citation="§ 1 UStG",
        title="Titel",
        source_url="https://example.org",
        version="1",
        aliases=("Alias",),
        text=text,
        path=Path("x.md"),
        visibility=visibility,
        public_sections=public_sections,
    )


def words(prefix: str, count: int) -> str:
    """Words that are all different, so a window's words tell where it was cut."""
    return " ".join(f"{prefix}{n}" for n in range(count))


def windows_of(doc: Document, size: int) -> list[Chunk]:
    return cut(doc, chunk_document(doc, PACK), size)


def test_windows_are_at_most_one_word_longer_than_the_size() -> None:
    doc = document(words("wort", 200))
    windows = windows_of(doc, 100)

    longest_word = max(len(word) for word in doc.text.split())
    all_words = set(doc.text.split())
    for window in windows:
        start, end = window.char_span
        assert window.text == doc.text[start:end] == window.text.strip()
        assert len(window.text) < 100 + longest_word
        assert set(window.text.split()) <= all_words  # no word is cut
    assert all(len(w.text) > 100 - longest_word for w in windows[:-1])
    assert windows[-1].char_span[1] == len(doc.text)


def test_neighbours_overlap_and_leave_no_gap() -> None:
    doc = document(words("wort", 200))
    windows = windows_of(doc, 100)

    for before, after in pairwise(windows):
        assert before.char_span[0] < after.char_span[0] < before.char_span[1]
        shared = before.char_span[1] - after.char_span[0]
        assert shared >= OVERLAP * 100
    covered = {i for w in windows for i in range(*w.char_span)}
    assert all(i in covered for i, char in enumerate(doc.text) if not char.isspace())


def test_a_word_longer_than_the_size_is_neither_cut_nor_repeated_for_ever() -> None:
    long_word = "x" * 250
    doc = document(f"vor {long_word} nach und noch mehr")
    windows = windows_of(doc, 100)

    assert any(long_word in w.text for w in windows)
    assert all(long_word in w.text or "x" not in w.text for w in windows)
    assert windows[-1].text.endswith("mehr")
    assert len(windows) <= len(doc.text.split())


def test_a_window_carries_its_document_not_a_section() -> None:
    doc = document(f"(1) {words('a', 40)}\n\n(2) {words('b', 40)}")
    windows = windows_of(doc, 100)

    assert [w.id for w in windows] == [f"UStG-1#w{n}" for n in range(1, len(windows) + 1)]
    first = windows[0]
    assert (first.document_id, first.section, first.heading) == ("UStG-1", None, None)
    assert (first.citation, first.title) == (doc.citation, doc.title)
    assert (first.tier, first.work, first.version) == (doc.tier, doc.work, doc.version)
    assert (first.source_url, first.url) == (doc.source_url, doc.source_url)
    assert (first.aliases, first.sentences) == (doc.aliases, ())


def test_neighbouring_sections_share_windows() -> None:
    # Short sections of one visibility are one run: windows of equal size that ignore where a
    # section ends. Cut section by section, we would measure sections and call them windows.
    text = "\n\n".join(f"({n}) {words(f's{n}wort', 8)}" for n in range(1, 13))
    doc = document(text)
    sections = chunk_document(doc, PACK)
    size = 200
    assert len(sections) == 12
    assert all(len(s.text) < size for s in sections)

    windows = cut(doc, sections, size)

    assert any(len(stands_for(w, sections)) >= 2 for w in windows)
    longest_word = max(len(word) for word in doc.text.split())
    assert all(len(w.text) >= size - longest_word for w in windows[:-1])


def test_a_window_never_crosses_a_change_of_visibility() -> None:
    texts = [words("a", 60), words("geheim", 60), words("c", 60)]
    text = "\n\n".join(f"({n}) {body}" for n, body in enumerate(texts, start=1))
    doc = document(text, "1", "3", visibility=INTERNAL)
    sections = chunk_document(doc, PACK)
    assert [s.visibility for s in sections] == [PUBLIC, INTERNAL, PUBLIC]

    windows = cut(doc, sections, 200)

    for window in windows:
        start, end = window.char_span
        touched = [s for s in sections if s.char_span[0] < end and start < s.char_span[1]]
        assert [s.visibility for s in touched] == [window.visibility]
    # What a client may find is still there, on both sides of the internal section.
    public = [w.text for w in windows if w.visibility == PUBLIC]
    assert any("a0 " in t for t in public) and any("a59" in t for t in public)
    assert any("c0 " in t for t in public) and any("c59" in t for t in public)
    assert any("geheim59" in w.text for w in windows if w.visibility == INTERNAL)


def test_a_window_stands_for_sections_half_inside_it_or_filling_half_of_it() -> None:
    (base,) = chunk_document(document("Text."), PACK)

    def at(name: str, start: int, end: int) -> Chunk:
        return replace(base, id=name, char_span=(start, end))

    window = at("window", 100, 200)  # 100 characters
    neither = at("neither", 0, 130)  # 30 of its 130, 30 of the window's 100
    half_inside = at("half inside", 80, 120)  # 20 of its 40, only 20 of the window
    fills_half = at("fills half", 150, 600)  # 50 of its 450, 50 of the window
    after = at("after", 700, 800)
    other = replace(at("other document", 100, 200), document_id="UStG-2")

    found = stands_for(window, [fills_half, other, after, half_inside, neither])

    assert [s.id for s in found] == ["half inside", "fills half"]  # in text order


@pytest.mark.parametrize("size", [SIZE, 2000])
def test_every_section_belongs_to_a_window(size: int) -> None:
    windows = cut_corpus(DOCUMENTS, CHUNKS, size)

    found = {s.id for w in windows for s in stands_for(w, CHUNKS)}

    assert found == {c.id for c in CHUNKS}
    assert len({w.id for w in windows}) == len(windows)


def test_it_works_without_a_domain() -> None:
    documents = read_corpus(MINIMAL)
    sections = chunk_corpus(documents, MINIMAL)

    windows = cut_corpus(documents, sections, 60)

    assert {s.id for w in windows for s in stands_for(w, sections)} == {s.id for s in sections}
    staff = [w for w in windows if w.document_id == "LIB-STAFF"]
    assert {w.visibility for w in staff} == {PUBLIC, INTERNAL}
    assert not any("Escalation" in w.text for w in staff if w.visibility == PUBLIC)
