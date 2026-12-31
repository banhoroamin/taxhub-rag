"""The draw is chance alone, and the folders say neither what is measured nor any alias."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path

import pytest

from rag.domain import DOMAINS_DIR, INTERNAL, PUBLIC, load_pack
from rag.eval import fresh_sample
from rag.eval.fresh_sample import drawn, main, write_corpus, write_passages
from rag.ingest.chunking import Chunk, chunk_corpus
from rag.ingest.markdown import read_corpus

PACK = load_pack(DOMAINS_DIR / "steuer")
CHUNKS = chunk_corpus(read_corpus(PACK), PACK)
REPOSITORY = Path(__file__).resolve().parents[3]


def passage(id: str, visibility: str = PUBLIC) -> Chunk:
    document, _, section = id.partition("#")
    return Chunk(
        id=id,
        document_id=document,
        section=section,
        tier="rule",
        work="House rules",
        citation=f"Rule {section}",
        title="Keys",
        heading=None,
        source_url="",
        version=None,
        aliases=("latchkey",),
        text=f"¹Text of {section}.\n²Its second line.",
        char_span=(0, 1),
        visibility=visibility,
    )


OPEN, HIDDEN, STAFF_ONLY = passage("K#1"), passage("K#2", INTERNAL), passage("S#7", INTERNAL)


def contents(folder: Path) -> dict[str, str]:
    return {path.name: path.read_text(encoding="utf-8") for path in sorted(folder.iterdir())}


def test_the_seed_alone_decides_the_draw() -> None:
    draw = drawn(CHUNKS, seed=1)
    assert draw == drawn(CHUNKS, seed=1)
    assert draw != drawn(CHUNKS, seed=2)


def test_every_document_is_drawn_from_once_in_corpus_order() -> None:
    draw = drawn(CHUNKS, seed=1)
    assert list(draw) == list(dict.fromkeys(chunk.document_id for chunk in CHUNKS))
    for document, passages in draw.items():
        own = [chunk for chunk in CHUNKS if chunk.document_id == document]
        public = [chunk for chunk in own if chunk.visibility == PUBLIC]
        # Every passage a question may be about, each once: a skipped one always has a next.
        assert sorted(c.id for c in passages) == sorted(c.id for c in public or own)


def test_internal_passages_only_where_a_document_has_no_public_one() -> None:
    draw = drawn([OPEN, HIDDEN, STAFF_ONLY], seed=1)
    assert draw == {"K": [OPEN], "S": [STAFF_ONLY]}


def test_a_passage_file_holds_what_its_question_needs_and_no_id(tmp_path: Path) -> None:
    write_passages(tmp_path / "new", [STAFF_ONLY, OPEN])
    assert contents(tmp_path / "new") == {
        "01.txt": "Citation: Rule 7\nTitle: Keys\nAsked by: staff\n\n"
        "¹Text of 7.\n²Its second line.\n",
        "02.txt": "Citation: Rule 1\nTitle: Keys\nAsked by: client\n\n"
        "¹Text of 1.\n²Its second line.\n",
    }


def test_a_corpus_file_holds_a_document_with_the_ids_labels_are_given_by(tmp_path: Path) -> None:
    write_corpus(tmp_path, [OPEN, HIDDEN, STAFF_ONLY])
    files = contents(tmp_path)
    assert list(files) == ["K.txt", "S.txt"]
    first, second = files["K.txt"].split(fresh_sample.BETWEEN)
    assert first == (
        "Id: K#1\nCitation: Rule 1\nTitle: Keys\nVisibility: public\n\n"
        "¹Text of 1.\n²Its second line.\n"
    )
    assert second.startswith("Id: K#2\n")
    assert "Visibility: internal\n" in second


def test_no_alias_reaches_the_folders_unless_the_text_itself_says_it(tmp_path: Path) -> None:
    write_passages(tmp_path / "passages", CHUNKS)
    write_corpus(tmp_path / "corpus", CHUNKS)

    def own_words(chunks: Sequence[Chunk]) -> str:
        return "\n".join(f"{c.citation}\n{c.title}\n{c.text}" for c in chunks).lower()

    written = [
        (text, [chunk])
        for text, chunk in zip(contents(tmp_path / "passages").values(), CHUNKS, strict=True)
    ]
    corpus = contents(tmp_path / "corpus")
    for document in dict.fromkeys(chunk.document_id for chunk in CHUNKS):
        own = [chunk for chunk in CHUNKS if chunk.document_id == document]
        written.append((corpus.pop(f"{document}.txt"), own))
    assert not corpus

    checked = set()
    for text, chunks in written:
        words = own_words(chunks)
        assert all(chunk.text in text for chunk in chunks)
        for alias in chunks[0].aliases:
            checked.add((chunks[0].document_id, alias))
            assert alias.lower() not in text.lower() or alias.lower() in words, alias
    assert len(checked) == sum(len(document.aliases) for document in read_corpus(PACK)) > 0


def test_the_folders_do_not_say_what_is_measured(tmp_path: Path) -> None:
    write_passages(tmp_path / "passages", CHUNKS)
    write_corpus(tmp_path / "corpus", CHUNKS)
    for folder in ("passages", "corpus"):
        for name, text in contents(tmp_path / folder).items():
            for word in ("alias", "golden", "bm25"):  # "alias" also finds "aliase"
                assert word not in f"{name}\n{text}".lower(), (folder, name, word)


COMMANDS: list[Callable[[Path], list[str]]] = [
    lambda folder: ["passages", str(folder), CHUNKS[0].id],
    lambda folder: ["corpus", str(folder)],
]


@pytest.mark.parametrize("command", COMMANDS, ids=["passages", "corpus"])
def test_a_folder_that_is_not_empty_is_refused(
    command: Callable[[Path], list[str]], tmp_path: Path
) -> None:
    (tmp_path / "notes.txt").write_text("mine", encoding="utf-8")
    with pytest.raises(SystemExit, match="not empty"):
        main(command(tmp_path))
    assert contents(tmp_path) == {"notes.txt": "mine"}


@pytest.mark.parametrize("command", COMMANDS, ids=["passages", "corpus"])
def test_a_folder_inside_the_repository_is_refused(
    command: Callable[[Path], list[str]], tmp_path: Path
) -> None:
    (tmp_path / "link").symlink_to(REPOSITORY)
    for repository in (REPOSITORY, tmp_path / "link"):
        folder = repository / "eval" / "never-written"
        with pytest.raises(SystemExit, match="inside the repository"):
            main(command(folder))
        assert not folder.exists()


def test_passages_are_numbered_in_the_order_asked_for(tmp_path: Path) -> None:
    last, first = CHUNKS[-1], CHUNKS[0]
    main(["passages", str(tmp_path / "new"), last.id, first.id])
    files = contents(tmp_path / "new")
    assert list(files) == ["01.txt", "02.txt"]
    assert last.text in files["01.txt"]
    assert first.text in files["02.txt"]


def test_an_unknown_id_writes_nothing(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="no-such#1"):
        main(["passages", str(tmp_path / "new"), CHUNKS[0].id, "no-such#1"])
    assert not (tmp_path / "new").exists()


def test_the_draw_shows_the_first_five_of_each_document(capsys: pytest.CaptureFixture[str]) -> None:
    main(["draw", "--seed", "1"])
    printed = capsys.readouterr().out.strip().split("\n\n")
    draw = drawn(CHUNKS, seed=1)
    assert len(printed) == len(draw)
    for block, passages in zip(printed, draw.values(), strict=True):
        assert block.splitlines()[1:] == [
            line
            for i, chunk in enumerate(passages[:5], 1)
            for line in (f"{i}. {chunk.id}", f"   {' '.join(chunk.text.split())}")
        ]
