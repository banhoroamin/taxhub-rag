"""Real German law as material for the index benchmark (``rag.eval.index_benchmark``).

475 sections are too few to show what an approximate vector index gains or loses, so the benchmark
runs on about 50,000 passages. They come from gesetze-im-internet.de, the official federal site
(statutes are public domain, § 5 UrhG), and are benchmark material only: nothing here reaches
``corpus/`` or the application. Texts and vectors stay in a cache that git ignores; only the list of
laws is committed, with a fingerprint of each file, because laws change.

Usage, from ``services/rag``:
    uv run python -m domains.steuer.benchmark_laws fetch   # download, cut into passages
    TAXHUB_COMPUTE_HOST=<ssh name, or local> uv run python -m domains.steuer.benchmark_laws embed
    uv run python -m domains.steuer.benchmark_laws run     # measure, write the report
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import time
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import asdict, dataclass, field
from datetime import date
from http.client import HTTPException
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from rag.compute import HOST_VARIABLE, ComputeError
from rag.domain import active_pack
from rag.embed.inputs import MODEL, embedded_text, key
from rag.embed.store import StoreError, load_store
from rag.embed.update import compute_on, update
from rag.eval.dataset import load_cases
from rag.eval.index_benchmark import Row, benchmark, render
from rag.ingest.chunking import chunk_corpus
from rag.ingest.markdown import read_corpus

REPO_ROOT = Path(__file__).resolve().parents[4]
CACHE = REPO_ROOT / "services" / "rag" / ".cache" / "faiss-benchmark"
MANIFEST = REPO_ROOT / "eval" / "datasets" / "faiss-benchmark-laws.json"
REPORTS = REPO_ROOT / "eval" / "reports"

TARGET = 50_000
LIMIT_BYTES = 100_000_000
LARGER_SIZES = (5_000, 50_000)
"""Measured after the corpus alone. The corpus is part of each."""

SITE = "https://www.gesetze-im-internet.de"
CATALOGUE_URL = f"{SITE}/gii-toc.xml"
USER_AGENT = "taxhub-rag-importer"
TIMEOUT_S = 30
PAUSE_S = 0.5
MAX_FAILURES_IN_A_ROW = 5
"""More means the site is down, not that a law is missing: stop asking."""

NOT_LISTED = "not in the catalogue"

# fmt: off
MAJOR_LAWS = (
    "bgb", "hgb", "zpo", "stpo", "estg", "ao_1977", "ustg_1980", "kstg_1977", "gewstg",
    "erbstg_1974", "grestg_1983", "sgb_4", "sgb_5", "sgb_6", "sgb_11", "aktg", "gmbhg", "inso",
    "stgb", "stberg", "vag_2016", "kagb", "famfg", "arbgg", "bimschg", "aufenthg_2004",
    "estdv_1955", "ustdv_1980", "astg", "umwstg_2006", "fgo", "vwgo", "gg",
)
# fmt: on

MIN_CHARACTERS = 40
"""Shorter ones are mostly "(weggefallen)", repealed."""
MAX_CHARACTERS = 8000
"""Longer ones are large tables, which could exceed the graphics card's memory."""

INLINE = {"B", "I", "U", "SUB", "SUP", "SP", "small", "F", "NB", "FnR", "noindex"}
"""Formatting inside a word or sentence. Any other element (list items, line breaks) separates."""

type Fetch = Callable[[str], bytes]


@dataclass(frozen=True)
class LawEntry:
    name: str
    sha256: str
    passages: int


@dataclass
class Collection:
    texts: list[str] = field(default_factory=list)
    laws: list[LawEntry] = field(default_factory=list)
    skipped: dict[str, str] = field(default_factory=dict)
    """Laws that could not be fetched or read, with the reason."""
    left_out: Counter[str] = field(default_factory=Counter)


def law_url(name: str) -> str:
    return f"{SITE}/{name}/xml.zip"


def fetch_url(url: str) -> bytes:
    """One polite request: a pause before it, and a limit on the wait."""
    time.sleep(PAUSE_S)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
        content: bytes = response.read()
    return content


def law_order(catalogue: str) -> list[str]:
    """Major laws first, then the others by the hash of their name: arbitrary, so that no subject
    is favoured, but the same every time."""
    names = set(re.findall(r"<link>https?://[^/<]+/([^/<]+)/xml\.zip</link>", catalogue))
    major = [name for name in MAJOR_LAWS if name in names]
    others = names - set(major)
    return major + sorted(others, key=lambda name: hashlib.sha256(name.encode()).hexdigest())


def plain_text(element: ET.Element) -> str:
    parts = [element.text or ""]
    for child in element:
        gap = "" if child.tag in INLINE else " "
        parts += [gap, plain_text(child), gap, child.tail or ""]
    return "".join(parts)


def passages(xml: bytes) -> list[str]:
    """The paragraphs (Absätze) of a law's sections and articles, in order.

    Norms without a "§" or "Art" label are headings, tables of contents and preambles.
    """
    out = []
    for norm in ET.fromstring(xml).iter("norm"):
        if (norm.findtext("metadaten/enbez") or "").startswith(("§", "Art")):
            for paragraph in norm.findall("textdaten/text/Content/P"):
                out.append(" ".join(plain_text(paragraph).split()))
    return out


def select(texts: Iterable[str], seen: set[str]) -> tuple[list[str], Counter[str]]:
    """The usable texts, and how many were left out and why. ``seen`` is updated."""
    kept: list[str] = []
    left_out: Counter[str] = Counter()
    for text in texts:
        if len(text) < MIN_CHARACTERS:
            left_out["short"] += 1
        elif len(text) > MAX_CHARACTERS:
            left_out["long"] += 1
        elif text in seen:
            left_out["duplicate"] += 1
        else:
            seen.add(text)
            kept.append(text)
    return kept, left_out


def _save(path: Path, content: bytes) -> None:
    """Written under another name first, so an interrupted run leaves no half file behind."""
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".part")
    partial.write_bytes(content)
    partial.replace(path)


def law_xml(content: bytes) -> bytes:
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        return archive.read(next(n for n in archive.namelist() if n.endswith(".xml")))


def _read_law(name: str, fetch: Fetch, cache: Path) -> tuple[bytes, list[str]]:
    """The law's file and its passages, from the cache when the cached file is readable."""
    path = cache / "laws" / f"{name}.zip"
    if path.is_file():
        try:
            content = path.read_bytes()
            return content, passages(law_xml(content))
        except (zipfile.BadZipFile, ET.ParseError, StopIteration):
            pass
    content = fetch(law_url(name))
    found = passages(law_xml(content))
    _save(path, content)
    return content, found


def collect(fetch: Fetch, cache: Path, target: int, limit_bytes: int) -> Collection:
    """Passages of law after law until there are ``target``, or ``limit_bytes`` have been read."""
    catalogue = cache / "gii-toc.xml"
    if not catalogue.is_file():
        content = fetch(CATALOGUE_URL)
        # A maintenance page also arrives without an error, and would be read again on every run.
        if not law_order(content.decode("utf-8", errors="replace")):
            raise OSError(f"{CATALOGUE_URL} lists no laws")
        _save(catalogue, content)

    order = law_order(catalogue.read_text(encoding="utf-8"))
    result, seen, size, failures = Collection(), set[str](), 0, 0
    result.skipped = {name: NOT_LISTED for name in MAJOR_LAWS if name not in order}
    for name in order:
        if len(result.texts) >= target or size >= limit_bytes:
            break
        try:
            content, found = _read_law(name, fetch, cache)
        except StopIteration:
            result.skipped[name] = "no XML file in the archive"
            continue
        except (zipfile.BadZipFile, ET.ParseError) as error:
            result.skipped[name] = str(error)
            continue
        except (OSError, HTTPException) as error:  # the second: cut off halfway
            result.skipped[name] = str(error)
            failures += 1
            if failures == MAX_FAILURES_IN_A_ROW:
                raise OSError(f"{failures} laws in a row not fetched, last: {error}") from error
            continue
        failures = 0
        size += len(content)
        kept, left_out = select(found, seen)
        kept = kept[: target - len(result.texts)]
        result.left_out += left_out
        if kept:
            result.texts += kept
            fingerprint = hashlib.sha256(content).hexdigest()
            result.laws.append(LawEntry(name, fingerprint, len(kept)))
    return result


def fetch(cache: Path = CACHE, manifest: Path = MANIFEST) -> None:
    try:
        found = collect(fetch_url, cache, TARGET, LIMIT_BYTES)
    except (OSError, HTTPException) as error:
        raise SystemExit(f"{error}. Laws already fetched are kept: run `fetch` again.") from None
    if len(found.texts) < TARGET:
        raise SystemExit(f"{len(found.texts)} passages, {TARGET} needed: nothing was replaced")
    _save(cache / "passages.json", json.dumps(found.texts, ensure_ascii=False).encode("utf-8"))
    content = {
        "source": CATALOGUE_URL,
        "date": date.today().isoformat(),
        "passages": len(found.texts),
        "left_out": dict(sorted(found.left_out.items())),
        "skipped": found.skipped,
        "laws": [asdict(entry) for entry in found.laws],
    }
    text = json.dumps(content, indent=1, ensure_ascii=False) + "\n"
    manifest.write_text(text, encoding="utf-8")
    print(f"{len(found.texts)} passages from {len(found.laws)} laws; left out {found.left_out}")
    for name, reason in found.skipped.items():
        print(f"skipped {name}: {reason}")


def _texts(cache: Path) -> list[str]:
    path = cache / "passages.json"
    if not path.is_file():
        raise SystemExit("no passages yet: run `fetch` first")
    texts: list[str] = json.loads(path.read_text(encoding="utf-8"))
    return texts


def embed(cache: Path = CACHE) -> None:
    needed = {key(text): text for text in _texts(cache)}
    host = os.environ.get(HOST_VARIABLE)
    if not host:
        raise SystemExit(f"set {HOST_VARIABLE} to the ssh name of the compute machine, or to local")
    try:
        added, removed = update(cache / "vectors", needed, compute_on(host))
    except (StoreError, ComputeError) as error:
        raise SystemExit(f"{error}. The passages are kept: run `embed` again.") from None
    print(f"{len(needed)} vectors needed: {added} added, {removed} removed")


def sizes(
    corpus: NDArray[np.float32], laws: NDArray[np.float32], targets: Sequence[int], seed: int = 0
) -> dict[int, NDArray[np.float32]]:
    """Collections of the given sizes, each containing the smaller ones: the corpus, then laws.

    The laws are shuffled first, always the same way. In the order they were collected, the first
    5,000 passages would all come from one law.
    """
    order = np.random.default_rng(seed).permutation(len(laws))
    everything = np.concatenate([corpus, laws[order]])
    if max(targets) > len(everything):
        raise ValueError(f"{max(targets)} passages asked for, only {len(everything)} there")
    return {target: everything[:target] for target in targets}


def run(cache: Path = CACHE, reports: Path = REPORTS) -> None:
    pack = active_pack()
    if pack.embeddings_dir is None:
        raise SystemExit(f"pack {pack.name} has no [embeddings]")
    chunks = chunk_corpus(read_corpus(pack), pack)
    own, law_vectors = load_store(pack.embeddings_dir), load_store(cache / "vectors")
    texts = _texts(cache)
    if missing := sum(key(text) not in law_vectors for text in texts):
        raise SystemExit(f"{missing} passages have no vector: run `embed` first")

    corpus = np.array([own[key(embedded_text(chunk, "text"))] for chunk in chunks])
    laws = np.array([law_vectors[key(text)] for text in texts])
    questions = [case.question for case in load_cases(pack.golden_set)]
    queries = np.array([own[key(question)] for question in questions])

    rows: list[Row] = []
    for size, vectors in sizes(corpus, laws, (len(corpus), *LARGER_SIZES)).items():
        print(f"measuring {size} passages", flush=True)
        rows += benchmark(vectors, queries)
    today = date.today().isoformat()
    about = (
        f"# FAISS indexes on German law: {today}\n\n"
        f"{len(corpus)} sections of the corpus, then passages of federal laws, some of them also "
        f"in the corpus (`eval/datasets/{MANIFEST.name}`), embedded with {MODEL}. "
        f"{len(queries)} golden questions. Produced by `make benchmark-indexes`; the vectors are "
        "not in the repository (`services/rag/domains/steuer/benchmark_laws.py` says how to "
        "compute them)."
    )
    out = reports / f"{today}-faiss-index-benchmark.md"
    out.write_text(render(rows, about), encoding="utf-8")
    print(out)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("command", choices=["fetch", "embed", "run"])
    {"fetch": fetch, "embed": embed, "run": run}[parser.parse_args(argv).command]()


if __name__ == "__main__":
    main()
