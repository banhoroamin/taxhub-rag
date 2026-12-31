"""The reference graph: references resolved against the indexed passages."""

from __future__ import annotations

from pathlib import Path

from rag.domain import DOMAINS_DIR, load_pack
from rag.ingest.chunking import chunk_corpus
from rag.ingest.document import Document
from rag.ingest.markdown import read_corpus
from rag.retrieval.graph import Link, ReferenceGraph

PACK = load_pack(DOMAINS_DIR / "steuer")
DOCUMENTS = read_corpus(PACK)
CHUNKS = chunk_corpus(DOCUMENTS, PACK)
GRAPH = ReferenceGraph.build(DOCUMENTS, CHUNKS, PACK)
MINIMAL = load_pack(Path(__file__).parent / "fixtures" / "minimal_pack")


def statute(number: str, *sections: str, law: str = "UStG") -> Document:
    """A statute with these texts: "(1) ..." starts a section."""
    return Document(
        id=f"{law}-{number}",
        tier="gesetz",
        work=law,
        citation=f"§ {number} {law}",
        title="Titel",
        source_url="https://example.org",
        version=None,
        aliases=(),
        text="\n\n".join(sections),
        path=Path("x.md"),
        visibility="public",
    )


def build(*documents: Document) -> ReferenceGraph:
    return ReferenceGraph.build(documents, chunk_corpus(list(documents), PACK), PACK)


def pairs(graph: ReferenceGraph) -> list[tuple[str, str]]:
    return [(link.source, link.target) for link in graph.links]


def test_a_range_covers_the_sections_that_exist() -> None:
    texts = ["(1) Eins.", "(2) Zwei.", "(2a) Zwei a.", "(3) Drei."]
    graph = build(statute("1", *texts, "(4) Die Absätze 1 bis 3 gelten."))
    assert pairs(graph) == [("UStG-1#abs4", f"UStG-1#abs{n}") for n in ("1", "2", "2a", "3")]


def test_a_range_with_an_unknown_end_is_missing() -> None:
    graph = build(statute("1", "(1) Eins.", "(2) Die Absätze 1 bis 7 gelten."))
    assert graph.links == ()
    assert graph.missing == {"§ 1 Abs. 7 UStG": 1}


def test_missing_targets_are_counted_in_the_order_of_the_text() -> None:
    # The report lists them; from a set, equal counts would change places from one run to the next.
    numbers = range(20, 32)
    text = " ".join(f"Es gilt § {number} der Abgabenordnung." for number in numbers)
    graph = build(statute("1", f"(1) {text}"))
    assert list(graph.missing) == [f"§ {number} AO" for number in numbers]


def test_a_whole_paragraph_is_followed_only_if_it_is_one_passage() -> None:
    graph = build(
        statute("1", "(1) Nach § 2 und § 3.", "(2) Zwei."),
        statute("2", "(1) Eins.", "(2) Zwei."),
        statute("3", "Ein einziger Text ohne Absätze."),
    )
    assert pairs(graph) == [("UStG-1#abs1", "UStG-3")]
    assert graph.whole == (("UStG-1#abs1", "§ 2 UStG"),)


def test_a_missing_target_becomes_a_link_when_its_document_arrives() -> None:
    old = statute("1", "(1) Nach § 146 Absatz 4 der Abgabenordnung.", "(2) Zwei.")
    before = build(old)
    assert before.links == ()
    assert before.missing == {"§ 146 AO": 1}  # the document is what one would add
    after = build(old, statute("146", "(1) Eins.", "(4) Vier.", law="AO"))
    assert pairs(after) == [("UStG-1#abs1", "AO-146#abs4")]
    assert after.missing == {}


def test_no_link_to_itself_and_one_link_per_target() -> None:
    graph = build(statute("1", "(1) Absatz 1 gilt, Absatz 2 Satz 1 und Absatz 2 Satz 9.", "(2) Z."))
    assert graph.links == (Link("UStG-1#abs1", "UStG-1#abs2", "Absatz 2 Satz 1"),)


def test_backward_is_forward_turned_around() -> None:
    for chunk in CHUNKS:
        assert GRAPH.forward(chunk.id) == tuple(k for k in GRAPH.links if k.source == chunk.id)
        assert GRAPH.backward(chunk.id) == tuple(k for k in GRAPH.links if k.target == chunk.id)


def test_a_pack_without_references_has_an_empty_graph() -> None:
    documents = read_corpus(MINIMAL)
    graph = ReferenceGraph.build(documents, chunk_corpus(documents, MINIMAL), MINIMAL)
    assert not graph.links and not graph.whole


def test_links_of_the_real_corpus() -> None:
    found = set(pairs(GRAPH))
    assert ("UStG-13b#abs5", "UStG-13b#abs2") in found
    assert ("UStG-19#abs1", "UStG-14a#abs3") in found
    assert ("UStG-19#abs1", "UStG-19#abs3") not in found
    assert ("E-Rechnung-2026#rz4", "E-Rechnung-2024#rz48") in found
    ids = {chunk.id for chunk in CHUNKS}
    assert all(link.source in ids and link.target in ids for link in GRAPH.links)
    texts = {chunk.id: chunk.text for chunk in CHUNKS}
    assert all(link.words in " ".join(texts[link.source].split()) for link in GRAPH.links)
