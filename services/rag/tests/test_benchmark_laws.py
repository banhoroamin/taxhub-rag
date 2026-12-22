"""Benchmark material: from the official law files to a list of passages, without the network."""

from __future__ import annotations

import io
import json
import zipfile
from http.client import IncompleteRead
from pathlib import Path

import numpy as np
import pytest

from domains.steuer import benchmark_laws
from domains.steuer.benchmark_laws import (
    CATALOGUE_URL,
    MAJOR_LAWS,
    NOT_LISTED,
    Collection,
    collect,
    embed,
    fetch,
    law_order,
    law_url,
    passages,
    select,
    sizes,
)

FILLER = "Dieser Satz macht den Absatz lang genug, damit er gezählt wird."
ROOM = 10_000_000


def norm(label: str | None, *paragraphs: str) -> str:
    enbez = f"<enbez>{label}</enbez>" if label else ""
    body = "".join(f"<P>{p}</P>" for p in paragraphs)
    return (
        f"<norm><metadaten>{enbez}</metadaten><textdaten><text><Content>{body}</Content>"
        "</text></textdaten></norm>"
    )


def law(*norms: str) -> bytes:
    return f"<?xml version='1.0' encoding='UTF-8'?><dokumente>{''.join(norms)}</dokumente>".encode()


def zipped(xml: bytes) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("BJNR0.xml", xml)
    return buffer.getvalue()


class Site:
    """The official site, in memory. Remembers what was asked for."""

    def __init__(self, laws: dict[str, bytes]) -> None:
        self.laws = laws
        self.asked: list[str] = []

    def __call__(self, url: str) -> bytes:
        self.asked.append(url)
        if url == CATALOGUE_URL:
            return catalogue(*self.laws).encode()
        return next(content for name, content in self.laws.items() if url == law_url(name))


def catalogue(*names: str) -> str:
    links = (
        f"<item><link>http://www.gesetze-im-internet.de/{n}/xml.zip</link></item>" for n in names
    )
    return f"<items>{''.join(links)}</items>"


def three_laws() -> dict[str, bytes]:
    return {
        name: zipped(law(norm("§ 1", f"(1) {name} {FILLER}", f"(2) {name} {FILLER}")))
        for name in ("hgb", "bgb", "xyz")
    }


def unreadable(result: Collection) -> dict[str, str]:
    """Skipped although the catalogue lists them: the small catalogues here lack most major laws."""
    return {name: why for name, why in result.skipped.items() if why != NOT_LISTED}


def test_one_passage_per_absatz_with_spaces_between_list_items() -> None:
    xml = law(
        norm(
            "§ 1",
            "(1) Wer<DL><DT>1.</DT><DD><LA>kauft,</LA></DD>"
            "<DT>2.</DT><DD><LA>verkauft</LA></DD></DL>",
            "(2) H<SUB>2</SUB>O und <B>fett</B>es",
        )
    )
    assert passages(xml) == ["(1) Wer 1. kauft, 2. verkauft", "(2) H2O und fettes"]


def test_norms_that_are_not_sections_are_left_out() -> None:
    xml = law(
        norm(None, "Eingangsformel"),
        norm("Inhaltsübersicht", "Übersicht"),
        norm("§ 1", "a"),
        norm("Art 20", "b"),
    )
    assert passages(xml) == ["a", "b"]


def test_major_laws_first_then_a_repeatable_order() -> None:
    names = ["zzz", "hgb", "aaa", "bgb", "mmm"]
    order = law_order(catalogue(*names))
    assert order[:2] == ["bgb", "hgb"]
    assert sorted(order) == sorted(names)
    assert law_order(catalogue(*reversed(names))) == order
    assert len(MAJOR_LAWS) == len(set(MAJOR_LAWS)) == 33


def test_short_long_and_duplicate_texts_are_counted() -> None:
    seen: set[str] = set()
    kept, left_out = select(["a" * 39, "a" * 40, "b" * 8000, "b" * 8001, "a" * 40], seen)
    assert kept == ["a" * 40, "b" * 8000]
    assert left_out == {"short": 1, "long": 1, "duplicate": 1}
    assert select(["a" * 40], seen)[0] == []


def test_collection_stops_at_the_target(tmp_path: Path) -> None:
    result = collect(Site(three_laws()), tmp_path, target=3, limit_bytes=ROOM)
    assert len(result.texts) == 3
    assert [(entry.name, entry.passages) for entry in result.laws] == [("bgb", 2), ("hgb", 1)]


def test_collection_stops_at_the_size_limit(tmp_path: Path) -> None:
    laws = three_laws()
    result = collect(Site(laws), tmp_path, target=100, limit_bytes=len(laws["bgb"]))
    assert [entry.name for entry in result.laws] == ["bgb"]


def test_cached_laws_are_not_fetched_again(tmp_path: Path) -> None:
    first = collect(Site(three_laws()), tmp_path, target=100, limit_bytes=ROOM)
    again = Site(three_laws())
    assert collect(again, tmp_path, target=100, limit_bytes=ROOM) == first
    assert again.asked == []


def test_a_truncated_cache_file_is_fetched_again(tmp_path: Path) -> None:
    first = collect(Site(three_laws()), tmp_path, target=100, limit_bytes=ROOM)
    file = tmp_path / "laws" / "hgb.zip"
    file.write_bytes(file.read_bytes()[:50])
    site = Site(three_laws())
    assert collect(site, tmp_path, target=100, limit_bytes=ROOM) == first
    assert site.asked == [law_url("hgb")]


@pytest.mark.parametrize("content", [b"<html>not found</html>", zipped(b"<broken")])
def test_an_unreadable_law_is_skipped_and_named(tmp_path: Path, content: bytes) -> None:
    site = Site(three_laws() | {"hgb": content})
    result = collect(site, tmp_path, target=100, limit_bytes=ROOM)
    assert sorted(entry.name for entry in result.laws) == ["bgb", "xyz"]
    assert list(unreadable(result)) == ["hgb"]


@pytest.mark.parametrize("error", [OSError("404"), IncompleteRead(b"half")])
def test_a_law_that_does_not_arrive_is_skipped_and_named(tmp_path: Path, error: Exception) -> None:
    site = Site(three_laws())

    def get(url: str) -> bytes:
        if url == law_url("hgb"):
            raise error
        return site(url)

    result = collect(get, tmp_path, target=100, limit_bytes=ROOM)
    assert unreadable(result) == {"hgb": str(error)}
    assert [entry.name for entry in result.laws] == ["bgb", "xyz"]


def test_a_major_law_the_catalogue_no_longer_lists_is_named(tmp_path: Path) -> None:
    result = collect(Site(three_laws()), tmp_path, target=100, limit_bytes=ROOM)
    assert set(result.skipped) == set(MAJOR_LAWS) - {"bgb", "hgb"}


def test_a_page_that_is_no_catalogue_is_not_kept(tmp_path: Path) -> None:
    with pytest.raises(OSError, match="lists no laws"):
        collect(lambda url: b"<html>Wartung</html>", tmp_path, target=3, limit_bytes=ROOM)
    result = collect(Site(three_laws()), tmp_path, target=3, limit_bytes=ROOM)
    assert len(result.texts) == 3  # the next run asks again


def test_too_few_passages_replace_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(benchmark_laws, "fetch_url", Site(three_laws()))
    manifest, kept = tmp_path / "laws.json", tmp_path / "passages.json"
    monkeypatch.setattr(benchmark_laws, "TARGET", 6)
    fetch(tmp_path, manifest)
    before = manifest.read_bytes(), kept.read_bytes()
    assert json.loads(before[0])["passages"] == 6

    monkeypatch.setattr(benchmark_laws, "TARGET", 7)
    with pytest.raises(SystemExit, match="6 passages, 7 needed"):
        fetch(tmp_path, manifest)
    assert (manifest.read_bytes(), kept.read_bytes()) == before


def test_a_site_that_is_down_ends_fetch_with_a_message(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def down(url: str) -> bytes:
        raise OSError("unreachable")

    monkeypatch.setattr(benchmark_laws, "fetch_url", down)
    with pytest.raises(SystemExit, match="unreachable"):
        fetch(tmp_path, tmp_path / "laws.json")


def test_a_site_that_is_down_stops_the_collection(tmp_path: Path) -> None:
    names = [f"law{i}" for i in range(20)]
    asked = []

    def fetch(url: str) -> bytes:
        asked.append(url)
        if url == CATALOGUE_URL:
            return catalogue(*names).encode()
        raise OSError("unreachable")

    with pytest.raises(OSError, match="5 laws in a row"):
        collect(fetch, tmp_path, target=100, limit_bytes=ROOM)
    assert len(asked) == 1 + 5


def test_sizes_are_nested_and_start_with_the_corpus() -> None:
    corpus = np.arange(3, dtype=np.float32).reshape(3, 1)
    laws = np.arange(10, 30, dtype=np.float32).reshape(20, 1)
    by_size = sizes(corpus, laws, (3, 8, 20))
    assert list(by_size) == [3, 8, 20]
    assert by_size[3].tolist() == corpus.tolist()
    assert by_size[8].tolist() == by_size[20][:8].tolist()
    assert by_size[8][:3].tolist() == corpus.tolist()


def test_laws_are_shuffled_the_same_way_every_time() -> None:
    corpus, laws = np.zeros((1, 1), np.float32), np.arange(50, dtype=np.float32).reshape(50, 1)
    first, second = (sizes(corpus, laws, (51,))[51] for _ in range(2))
    assert first.tolist() == second.tolist()
    assert first[1:].tolist() != laws.tolist()
    assert sorted(first[1:].ravel()) == sorted(laws.ravel())


def test_too_few_passages_for_a_size_is_an_error() -> None:
    with pytest.raises(ValueError, match="only 3"):
        sizes(np.zeros((1, 1), np.float32), np.zeros((2, 1), np.float32), (5,))


def test_embed_without_a_host_says_what_to_set(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("TAXHUB_COMPUTE_HOST", raising=False)
    (tmp_path / "passages.json").write_text('["ein Text"]', encoding="utf-8")
    with pytest.raises(SystemExit, match="TAXHUB_COMPUTE_HOST"):
        embed(tmp_path)
    assert (tmp_path / "passages.json").is_file()
