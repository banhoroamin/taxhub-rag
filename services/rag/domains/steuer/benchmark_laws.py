"""Real German law as material for the index benchmark (``rag.eval.index_benchmark``).

475 sections are too few to show what an approximate vector index gains or loses, so the benchmark
runs on about 50,000 passages. They come from gesetze-im-internet.de, the official federal site
(statutes are public domain, § 5 UrhG), and are benchmark material only: nothing here reaches
``corpus/`` or the application. Texts and vectors stay in a cache that git ignores; only the list of
laws is committed, with a fingerprint of each file, because laws change.
"""

from __future__ import annotations

import hashlib
import io
import re
import time
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path

SITE = "https://www.gesetze-im-internet.de"
CATALOGUE_URL = f"{SITE}/gii-toc.xml"
USER_AGENT = "taxhub-rag-importer"
TIMEOUT_S = 30
PAUSE_S = 0.5
MAX_FAILURES_IN_A_ROW = 5
"""More means the site is down, not that a law is missing: stop asking."""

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


def _text(element: ET.Element) -> str:
    parts = [element.text or ""]
    for child in element:
        gap = "" if child.tag in INLINE else " "
        parts += [gap, _text(child), gap, child.tail or ""]
    return "".join(parts)


def passages(xml: bytes) -> list[str]:
    """The paragraphs (Absätze) of a law's sections and articles, in order.

    Norms without a "§" or "Art" label are headings, tables of contents and preambles.
    """
    out = []
    for norm in ET.fromstring(xml).iter("norm"):
        if (norm.findtext("metadaten/enbez") or "").startswith(("§", "Art")):
            for paragraph in norm.findall("textdaten/text/Content/P"):
                out.append(" ".join(_text(paragraph).split()))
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


def _law_xml(content: bytes) -> bytes:
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        return archive.read(next(n for n in archive.namelist() if n.endswith(".xml")))


def _read_law(name: str, fetch: Fetch, cache: Path) -> tuple[bytes, list[str]]:
    """The law's file and its passages, from the cache when the cached file is readable."""
    path = cache / "laws" / f"{name}.zip"
    if path.is_file():
        try:
            content = path.read_bytes()
            return content, passages(_law_xml(content))
        except (zipfile.BadZipFile, ET.ParseError, StopIteration):
            pass
    content = fetch(law_url(name))
    found = passages(_law_xml(content))
    _save(path, content)
    return content, found


def collect(fetch: Fetch, cache: Path, target: int, limit_bytes: int) -> Collection:
    """Passages of law after law until there are ``target``, or ``limit_bytes`` have been read."""
    catalogue = cache / "gii-toc.xml"
    if not catalogue.is_file():
        _save(catalogue, fetch(CATALOGUE_URL))

    result, seen, size, failures = Collection(), set[str](), 0, 0
    for name in law_order(catalogue.read_text(encoding="utf-8")):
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
        except OSError as error:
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
