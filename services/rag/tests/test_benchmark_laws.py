"""Benchmark material: from the official law files to a list of passages, without the network."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest

from domains.steuer.benchmark_laws import (
    CATALOGUE_URL,
    MAJOR_LAWS,
    collect,
    law_order,
    law_url,
    passages,
    select,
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
    assert list(result.skipped) == ["hgb"]


def test_a_law_the_site_refuses_is_skipped_and_named(tmp_path: Path) -> None:
    site = Site(three_laws())

    def fetch(url: str) -> bytes:
        if url == law_url("hgb"):
            raise OSError("404")
        return site(url)

    result = collect(fetch, tmp_path, target=100, limit_bytes=ROOM)
    assert result.skipped == {"hgb": "404"}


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
