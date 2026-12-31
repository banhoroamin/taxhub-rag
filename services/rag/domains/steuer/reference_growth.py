"""Do references scale? Counted on the federal laws downloaded for the index benchmark.

The reference graph is measured on a small corpus, where two of three references lead to a
paragraph that is not there. Would more documents help it or drown it? Two numbers decide:

- forward: how many other paragraphs a passage cites. If it stays level, following them stays cheap.
- backward: how many passages cite one paragraph. If it grows, somebody has to choose among them.

Only links are counted here, no answers. Everything is counted by paragraph (§), not by Absatz.

Usage, from ``services/rag``, after ``benchmark_laws fetch``:
    uv run python -m domains.steuer.reference_growth    # → eval/reports/<date>-reference-growth.md
"""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from collections import defaultdict
from collections.abc import Collection, Sequence
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path

import numpy as np

from domains.steuer.benchmark_laws import CACHE, MANIFEST, REPORTS, law_xml, plain_text
from rag.domain import ReferenceRules, active_pack
from rag.eval.report import write_report
from rag.ingest.chunking import chunk_corpus
from rag.ingest.markdown import read_corpus
from rag.ingest.references import ReferenceReader, own_law

SIZES = (5_000, 15_000)
"""Next to the corpus alone and everything."""
STATUTE = "gesetz"


@dataclass(frozen=True)
class Law:
    short: str
    names: tuple[str, ...]
    """How other laws call it."""
    passages: tuple[tuple[str, str], ...]
    """Citation of the paragraph, and the text of one Absatz."""


@dataclass(frozen=True)
class Citing:
    """A passage and the other paragraphs it cites."""

    source: str
    law: str | None
    targets: tuple[str, ...]


@dataclass(frozen=True)
class Spread:
    median: float
    p95: float
    highest: int


@dataclass(frozen=True)
class Row:
    passages: int
    laws: int
    forward: Spread
    """Other paragraphs cited, per passage that cites any."""
    present: float
    """Share of those that are in the collection."""
    ours_present: float
    """The same for what the passages of our corpus cite."""
    backward: Spread
    """Passages citing it, per cited paragraph that is in the collection."""
    fixed: Spread
    """The same for the statutes of our corpus only, so that every size counts the same ones."""


def genitives(title: str) -> list[str]:
    """ "Bürgerliches Gesetzbuch" → "Bürgerlichen Gesetzbuchs", "Bürgerlichen Gesetzbuches"."""
    inflected = re.sub(r"es(?= )", "en", title)
    return [inflected, f"{inflected}s", f"{inflected}es"]


def read_law(xml: bytes) -> Law:
    root = ET.fromstring(xml)
    names = [root.findtext(f"norm/metadaten/{tag}") for tag in ("amtabk", "jurabk")]
    # "UStG 1980" is cited as "UStG".
    short = next(re.sub(r" \d{4}$", "", name) for name in names if name)
    titles = [root.findtext(f"norm/metadaten/{tag}") for tag in ("kurzue", "langue")]
    found = []
    for norm in root.iter("norm"):
        label = re.fullmatch(r"§ (\d+[a-z]?)", norm.findtext("metadaten/enbez") or "")
        if label:
            for paragraph in norm.findall("textdaten/text/Content/P"):
                text = " ".join(plain_text(paragraph).split())
                found.append((f"§ {label[1]} {short}", text))
    # A long title ("Gesetz über die ...") is never cited in full.
    called = [name for t in titles if t and len(t.split()) <= 3 for name in (t, *genitives(t))]
    return Law(short, tuple(called), tuple(found))


def references_of(laws: Sequence[Law], rules: ReferenceRules) -> list[Citing]:
    """What each passage of ``laws`` cites. All of them are known by name, next to the pack's."""
    known = {law.short: law.names for law in laws} | dict(rules.laws)
    reader = ReferenceReader(replace(rules, laws=known))
    return [
        Citing(source, law.short, _others(reader, text, STATUTE, source, law.short))
        for law in laws
        for source, text in law.passages
    ]


def _others(
    reader: ReferenceReader, text: str, tier: str, source: str, law: str | None
) -> tuple[str, ...]:
    references = reader.read(text, tier, source, law).references
    return tuple(dict.fromkeys(r.document for r in references if r.document != source))


def collections(
    corpus: Sequence[Citing], laws: Sequence[Sequence[Citing]], sizes: Sequence[int], seed: int
) -> list[list[Citing]]:
    """The corpus alone, then with whole laws added until each size is reached, then with all.
    The order of the laws is by chance, but the same every time. A paragraph our corpus holds is
    not added again."""
    ours = {citing.source for citing in corpus}
    order = np.random.default_rng(seed).permutation(len(laws))
    everything, ends = list(corpus), list[int]()
    for i in order:
        everything += [citing for citing in laws[i] if citing.source not in ours]
        ends.append(len(everything))
    cuts = [next(end for end in ends if end >= size) for size in sizes]
    return [everything[:cut] for cut in (len(corpus), *cuts, len(everything))]


def counted(citing: Sequence[Citing], ours: Collection[str], own: int) -> Row:
    """``ours`` are the statutes of our corpus, whose passages are the first ``own``."""
    there = {passage.source for passage in citing}
    cited_by = defaultdict[str, int](int)
    for passage in citing:
        for target in passage.targets:
            cited_by[target] += 1
    present = {target: count for target, count in cited_by.items() if target in there}
    wanted = [target for passage in citing[:own] for target in passage.targets]
    return Row(
        passages=len(citing),
        laws=len({passage.law for passage in citing} - {None}),
        forward=_spread([len(passage.targets) for passage in citing if passage.targets]),
        present=sum(present.values()) / max(1, sum(cited_by.values())),
        ours_present=sum(target in there for target in wanted) / max(1, len(wanted)),
        backward=_spread(list(present.values())),
        fixed=_spread([cited_by[citation] for citation in sorted(ours)]),
    )


def _spread(counts: Sequence[int]) -> Spread:
    if not counts:
        return Spread(0, 0, 0)
    return Spread(float(np.median(counts)), float(np.percentile(counts, 95)), max(counts))


def _cell(spread: Spread) -> str:
    return f"{spread.median:.0f} / {spread.p95:.0f} / {spread.highest:,}"


def run(cache: Path = CACHE, reports: Path = REPORTS, manifest: Path = MANIFEST) -> None:
    pack = active_pack()
    if pack.references is None:
        raise SystemExit(f"pack {pack.name} has no [references]")
    names = [entry["name"] for entry in json.loads(manifest.read_text(encoding="utf-8"))["laws"]]
    files = [cache / "laws" / f"{name}.zip" for name in names]
    if absent := [file for file in files if not file.is_file()]:
        raise SystemExit(f"{len(absent)} laws are not here: run `benchmark_laws fetch` first")
    laws = [read_law(law_xml(file.read_bytes())) for file in files]

    known = {law.short: law.names for law in laws} | dict(pack.references.laws)
    reader = ReferenceReader(replace(pack.references, laws=known))
    documents = {document.id: document for document in read_corpus(pack)}
    corpus = []
    for chunk in chunk_corpus(list(documents.values()), pack):
        document = documents[chunk.document_id]
        law = own_law(document, pack)
        targets = _others(reader, chunk.text, chunk.tier, document.citation, law)
        corpus.append(Citing(document.citation, law, targets))
    ours = {citing.source for citing in corpus if citing.law}

    by_law = defaultdict[str | None, list[Citing]](list)
    for citing in references_of(laws, pack.references):
        by_law[citing.law].append(citing)
    sizes = collections(corpus, list(by_law.values()), SIZES, seed=0)
    rows = [counted(some, ours, len(corpus)) for some in sizes]
    lines = [
        f"# How references grow with the corpus: {date.today().isoformat()}",
        "",
        "Our corpus, then with whole federal laws added in a random order "
        f"(`eval/datasets/{manifest.name}`). Counted by paragraph (§); a reference to an Absatz of "
        "the own paragraph is left out. Three numbers in a cell: median / 95th percentile / "
        "highest. Produced by `python -m domains.steuer.reference_growth`.",
        "",
        "| Passages | Laws | Forward: paragraphs a passage cites, if any | Of those, present | "
        "Of those our corpus cites, present | "
        "Backward: passages that cite a paragraph | "
        f"The same for the {len(ours)} statutes of our corpus |",
        "|" + "---:|" * 7,
        *(
            f"| {row.passages:,} | {row.laws} | {_cell(row.forward)} | {row.present:.0%} | "
            f"{row.ours_present:.0%} | {_cell(row.backward)} | {_cell(row.fixed)} |"
            for row in rows
        ),
    ]
    out = reports / f"{date.today().isoformat()}-reference-growth.md"
    write_report(out, "\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    run()
