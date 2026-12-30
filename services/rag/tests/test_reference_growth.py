"""How links grow with the corpus, on invented laws."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from domains.steuer.reference_growth import (
    Citing,
    collections,
    counted,
    genitives,
    read_law,
    references_of,
    run,
)
from rag.domain import DOMAINS_DIR, load_pack

PACK = load_pack(DOMAINS_DIR / "steuer")


def law_file(short: str, title: str, **paragraphs: str) -> bytes:
    head = f"<jurabk>{short} 1980</jurabk><amtabk>{short}</amtabk><langue>{title}</langue>"
    norms = "".join(
        f"<norm><metadaten><jurabk>{short} 1980</jurabk><enbez>§ {n[1:]}</enbez></metadaten>"
        f"<textdaten><text><Content><P>{text}</P></Content></text></textdaten></norm>"
        for n, text in paragraphs.items()
    )
    article = "<norm><metadaten><enbez>Art 1</enbez></metadaten></norm>"
    return (
        f"<dokumente><norm><metadaten>{head}</metadaten></norm>{norms}{article}</dokumente>"
    ).encode()


A = read_law(
    law_file("AlphaG", "Alphagesetz", p1="(1) Nach § 2.", p2="(1) Nach § 7 des Betagesetzes.")
)
B = read_law(law_file("BetaG", "Betagesetz", p7="(1) Absatz 1 gilt.", p8="(1) § 7 und § 9 gelten."))
C = read_law(law_file("GammaG", "Gammagesetz", p1="(1) Nach § 7 BetaG und § 5 des Deltagesetzes."))


def test_a_law_file_gives_its_names_and_paragraphs() -> None:
    assert A.short == "AlphaG"
    assert "Alphagesetzes" in A.names
    assert [citation for citation, _ in A.passages] == ["§ 1 AlphaG", "§ 2 AlphaG"]


def test_titles_are_also_known_in_the_genitive() -> None:
    assert "Bürgerlichen Gesetzbuchs" in genitives("Bürgerliches Gesetzbuch")
    assert "Betagesetzes" in genitives("Betagesetz")


def test_references_go_to_other_paragraphs_across_laws() -> None:
    assert PACK.references is not None
    citing = references_of([A, B, C], replace(PACK.references, laws={}))
    assert [(c.source, c.targets) for c in citing] == [
        ("§ 1 AlphaG", ("§ 2 AlphaG",)),
        ("§ 2 AlphaG", ("§ 7 BetaG",)),
        ("§ 7 BetaG", ()),  # its own Absatz
        ("§ 8 BetaG", ("§ 7 BetaG", "§ 9 BetaG")),
        ("§ 1 GammaG", ("§ 7 BetaG",)),
    ]


def test_a_target_is_present_once_its_law_is_added() -> None:
    own = [Citing("§ 1 X", "X", ("§ 7 BetaG",)), Citing("GoBD", None, ("§ 7 BetaG", "§ 1 X"))]
    beta = [Citing("§ 7 BetaG", "BetaG", ()), Citing("§ 8 BetaG", "BetaG", ("§ 7 BetaG",))]
    small, large = (counted(some, {"§ 1 X"}, 2) for some in (own, [*own, *beta]))
    assert (small.passages, small.laws) == (2, 1)
    assert small.present == pytest.approx(1 / 3)
    assert large.present == small.ours_present + 2 / 3 == large.ours_present == 1.0
    assert large.backward.highest == 3
    assert small.fixed.highest == large.fixed.highest == 1


def test_whole_laws_are_added_and_the_larger_contains_the_smaller() -> None:
    corpus = [Citing("§ 7 BetaG", "BetaG", ())]
    laws = [[Citing(f"§ {n} L{i}", f"L{i}", ()) for n in range(10)] for i in range(5)] + [
        [Citing("§ 7 BetaG", "BetaG", ()), Citing("§ 8 BetaG", "BetaG", ())]
    ]
    small, large = collections(corpus, laws, (15,), seed=0)[1:]
    assert small == large[: len(small)]
    assert len(small) >= 15 and len(small) % 10 in (1, 2)
    assert sum(c.source == "§ 7 BetaG" for c in large) == 1, "the corpus's own copy is kept"
    assert len(large) == 1 + 50 + 1


def test_nothing_is_downloaded(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="fetch"):
        run(cache=tmp_path, reports=tmp_path)
