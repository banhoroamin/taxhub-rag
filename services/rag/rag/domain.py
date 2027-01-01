"""Domain packs: what the core needs to know about a domain, and nothing more (ADR 0007).

A pack is a directory with a ``pack.toml`` file (and later prompt files). The core reads it as
data; it never imports a pack as code. That keeps the dependency one-way: the core can run any
pack, and no tax-law knowledge can leak into core modules.

Paths inside ``pack.toml`` are relative to the directory that contains it.

A configuration point is added here only when the tax pack actually needs it (ADR 0007, rule 7).
"""

from __future__ import annotations

import os
import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field, fields
from pathlib import Path
from types import MappingProxyType
from typing import Any

from rag.lang import LANGUAGES, Language

SERVICE_ROOT = Path(__file__).resolve().parents[1]
DOMAINS_DIR = SERVICE_ROOT / "domains"
DEFAULT_DOMAIN = "steuer"

# The core's own names for document fields. A pack maps them to the keys its source files use
# (the tax corpus writes German front matter: "titel", "quelle", ...).
DOCUMENT_FIELDS = (
    "id",
    "tier",
    "work",
    "citation",
    "title",
    "source_url",
    "version",
    "aliases",
    "public_sections",
    "pages",
)
REQUIRED_FIELDS = ("id", "tier", "work", "citation", "title", "source_url")

# ADR 0006. Who may see a passage: anyone (public) or staff only (internal). This is core
# behaviour, not domain knowledge: a pack decides which tier defaults to which, never whether the
# distinction exists.
PUBLIC = "public"
INTERNAL = "internal"
VISIBILITIES = (PUBLIC, INTERNAL)

# What each audience may retrieve. The audience comes from the authenticated session (from the case
# in an evaluation), never from the question.
VISIBLE_TO: Mapping[str, frozenset[str]] = MappingProxyType(
    {"client": frozenset({PUBLIC}), "staff": frozenset({PUBLIC, INTERNAL})}
)


SOURCES = "{sources}"
"""Where the passages go in a pack's prompt."""


class PackError(ValueError):
    pass


@dataclass(frozen=True)
class SectionMarker:
    """How one kind of document is cut into sections (``[[chunking.markers]]`` in pack.toml).

    The core knows nothing about "Absatz" or handbook numbering: a pack names a regular expression
    that finds the start of each section, and templates that turn the match into an id and a
    citation. Statutes: ``(3)`` → ``abs3`` and "§ 19 Abs. 3 UStG".
    """

    tiers: tuple[str, ...]
    """Tiers whose documents are cut this way. A tier without a marker stays one chunk."""
    pattern: re.Pattern[str]
    """Matches at the start of a section (multiline). Group ``n`` is the section's label;
    an optional group ``heading`` is kept as the chunk's heading."""
    id: str
    """Template for the fragment after ``#``, from ``{n}``: ``"abs{n}"``."""
    citation_split: re.Pattern[str]
    """Splits the document's citation into named parts the citation template can use."""
    citation: str
    """Template for the chunk's citation: ``"{head} Abs. {n} {law}"``."""

    def section_id(self, label: str) -> str:
        return self.id.format(n=label)

    def section_citation(self, document_citation: str, label: str) -> str | None:
        """The citation of section ``label``, or None if the document's citation has an
        unexpected shape (the caller reports it)."""
        parts = self.citation_split.match(document_citation)
        if parts is None:
            return None
        return self.citation.format(n=label, **parts.groupdict())


@dataclass(frozen=True)
class HtmlLayout:
    """Where the text sits on the pack's HTML source pages (``[import.html]`` in pack.toml).

    The HTML reader is generic; these class names are what is specific to one publisher's pages.
    """

    content_class: str
    """The first element with this class holds the source text."""
    paragraph_class: str | None = None
    """Elements that start a new paragraph (a blank line before them)."""
    title_class: str | None = None
    """The element whose text is the document's title, when none is given."""
    skip_classes: tuple[str, ...] = ()
    """Elements left out with everything inside them (editorial numbering, notes)."""
    sentence_class: str | None = None
    """Elements holding a sentence number the page prints ("<sup>2</sup>"), written as a
    superscript glued to the sentence (:mod:`rag.ingest.sentences`)."""


@dataclass(frozen=True)
class LinkRule:
    """How a section of a document from one site is linked to (``[[links]]`` in pack.toml).

    A document links to its source URL. A section links deeper where the site allows it: an
    anchor the page has (``"Abs{n}"`` → ``#Abs3``), or a text fragment (``#:~:text=``) that the
    browser scrolls to and highlights, for pages without anchors (:mod:`rag.ingest.links`).
    """

    host: str
    """The source URL's host this rule is for: ``dejure.org``."""
    anchor: str | None = None
    """Template of the page's anchor for section ``{n}``."""
    text_fragment: bool = False
    """Link to the section's first words instead of an anchor."""


@dataclass(frozen=True)
class SentenceRules:
    """How sentences are counted in the pack's paragraphs (``[chunking.sentences]``).

    Numbering them is generic (:mod:`rag.ingest.sentences`); what ends a sentence in the pack's
    language is not: its abbreviations, its month names, the words after which a number is a
    reference ("Satz 2.") rather than an ordinal ("zum 10. Tag").
    """

    tiers: tuple[str, ...]
    """Tiers whose paragraphs are numbered by sentence; a chunk of them carries its sentences."""
    abbreviations: frozenset[str] = frozenset()
    """Words that end with a full stop without ending a sentence ("Abs", "Nr"), without the stop.
    A single letter ("z. B.") always counts as one."""
    months: frozenset[str] = frozenset()
    """A number before a full stop and a month is a date: "19. Oktober"."""
    reference_words: frozenset[str] = frozenset()
    """A number after one of these words and before a full stop ends a sentence: "nach Satz 2."
    After any other word it is an ordinal: "bis zum 10. Tag"."""


@dataclass(frozen=True)
class TokenizerRules:
    """The pack's vocabulary for lexical retrieval (``[tokenizer]``).

    How text is cut into tokens is generic (:mod:`rag.retrieval.tokenizer`), and spelling, endings
    and stopwords come from the language (:mod:`rag.lang`). What is left is the domain's: the nouns
    its compounds are built from and how it refers to its sources.
    """

    language: Language
    compounds: tuple[str, ...] = ()
    """Nouns (folded) that long compounds are built from."""
    law_abbreviations: tuple[str, ...] = ()
    """Laws recognised after a paragraph number: "§ 19 UStG" → ``para:19:ustg``."""
    subdivisions: tuple[str, ...] = ()
    """Words that, with a number, may stand between a paragraph and its law: "§ 19 Abs. 3 UStG"."""
    section_words: tuple[str, ...] = ()
    """The subdivisions the corpus is cut into. Their number goes into the token: "§ 19 Abs. 3" →
    ``para:19:3``."""
    amount_blockers: tuple[str, ...] = ()
    """A number after one of these words is a reference, not the start of an amount."""


@dataclass(frozen=True)
class ReferenceRules:
    """How the pack's documents refer to each other (``[references]``).

    Reading a reference piece by piece is generic (:mod:`rag.ingest.references`); the words are the
    domain's. A new law is one line in ``laws``.
    """

    paragraph: str
    """The citation of a document, from its number and law: ``"§ {n} {law}"``."""
    laws: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    """Laws we know: abbreviation → its other names, in the cases they are written in."""
    law_endings: tuple[str, ...] = ()
    """A noun with one of these endings is a law, so an unknown one is not mistaken for ours."""
    not_laws: tuple[str, ...] = ()
    """Nouns with such an ending that are none ("Anordnung")."""
    own_tiers: tuple[str, ...] = ()
    """Tiers whose texts leave out their own law and paragraph."""
    section_words: tuple[str, ...] = ()
    detail_words: tuple[str, ...] = ()
    """Below a section ("Satz", "Nummer"): read over, passages are not cut that fine."""
    following: tuple[str, ...] = ()
    """"ff.", after a number."""
    and_words: tuple[str, ...] = ()
    range_words: tuple[str, ...] = ()
    articles: tuple[str, ...] = ()
    prepositions: tuple[str, ...] = ()
    foreign: tuple[str, ...] = ()
    """Start a reference to something we do not hold ("Artikel"), whose sections are not ours."""
    outdated: tuple[str, ...] = ()
    """Marks an old version of a law."""
    margin_words: tuple[str, ...] = ()
    """"Rz.", before the number of a section in a document of ``margin_tiers``."""
    margin_tiers: tuple[str, ...] = ()
    documents: Mapping[str, str] = field(default_factory=dict)
    """Names that others use for a document → its citation."""


@dataclass(frozen=True)
class PdfLayout:
    """How the pack's PDF sources are laid out (``[import.pdf]`` in pack.toml)."""

    strip_patterns: tuple[str, ...] = ()
    """Removed everywhere before anything else (multiline): page headers, page numbers."""
    heading_patterns: tuple[str, ...] = ()
    """A line matching one of these is a heading: it starts a block of its own, and an amendment
    of the paragraph before it leaves it alone."""
    block_patterns: tuple[str, ...] = ()
    """A line matching one of these starts a new block inside a paragraph (bullet, example)."""
    numbered_paragraphs: bool = False
    """Paragraphs are numbered 1, 2, 3 ... at the start of a line (margin numbers)."""


@dataclass(frozen=True)
class DomainPack:
    name: str
    root: Path
    corpus_dir: Path
    golden_set: Path
    tiers: tuple[str, ...]
    field_names: Mapping[str, str]
    """Core field name → front-matter key in this pack's source files."""
    alias_separator: str
    default_visibility: Mapping[str, str]
    """Tier → visibility of a document's sections unless the document lists them as public."""
    section_markers: tuple[SectionMarker, ...] = ()
    html_layout: HtmlLayout | None = None
    pdf_layout: PdfLayout | None = None
    sentences: SentenceRules | None = None
    links: tuple[LinkRule, ...] = ()
    tokenizer: TokenizerRules | None = None
    references: ReferenceRules | None = None
    linked_set: Path | None = None
    """Questions whose answer spans a reference (``eval.linked_set``), in the golden set's format.
    While it is named, their vectors and scores are kept up to date."""
    fresh_set: Path | None = None
    """Questions whose author never saw an alias (``eval.fresh_set``), in the golden set's format.
    While it is named, their vectors and scores and those of the ranking without aliases are kept
    up to date."""
    inbox_dir: Path | None = None
    """Where source files wait to be imported (``import.inbox``): ``<id>.toml`` describes one
    document, next to the raw file it names (``python -m rag.ingest.inbox``)."""
    embeddings_dir: Path | None = None
    """Where the pack's vectors are kept (``embeddings.dir``, generated by ``rag.embed``)."""
    rerank_dir: Path | None = None
    """Where the reranker's scores are kept (``rerank.dir``, generated by ``rag.rerank``)."""
    rewrite_dir: Path | None = None
    """The prompts for rewriting questions and the texts they gave (``rewrite.dir``, the texts
    generated by ``rag.rewrite``)."""

    answer_prompt: str | None = None
    """What the writing model is told (``answer.prompt``, a file), with ``{sources}`` where the
    passages go."""

    def marker_for(self, tier: str) -> SectionMarker | None:
        return next((m for m in self.section_markers if tier in m.tiers), None)


def _resolve(root: Path, raw: Any, key: str) -> Path:
    if not isinstance(raw, str) or not raw:
        raise PackError(f"{key} must be a non-empty path")
    return (root / raw).resolve()


def _compile(raw: Any, key: str, flags: int = 0) -> re.Pattern[str]:
    if not isinstance(raw, str) or not raw:
        raise PackError(f"{key} must be a non-empty regular expression")
    try:
        return re.compile(raw, flags)
    except re.error as error:
        raise PackError(f"{key}: invalid regular expression ({error})") from None


def _markers(
    raw: list[dict[str, Any]], tiers: tuple[str, ...], path: Path
) -> tuple[SectionMarker, ...]:
    markers: list[SectionMarker] = []
    claimed: set[str] = set()
    for i, entry in enumerate(raw):
        key = f"{path}: chunking.markers[{i}]"
        try:
            marker = SectionMarker(
                tiers=tuple(entry["tiers"]),
                pattern=_compile(entry["pattern"], f"{key}.pattern", re.MULTILINE),
                id=entry["id"],
                citation_split=_compile(entry["citation_split"], f"{key}.citation_split"),
                citation=entry["citation"],
            )
        except KeyError as missing:
            raise PackError(f"{key}: missing key {missing}") from None
        if "n" not in marker.pattern.groupindex:
            raise PackError(f"{key}.pattern needs a named group (?P<n>...) for the label")
        unknown = set(marker.tiers) - set(tiers)
        if unknown or not marker.tiers:
            raise PackError(f"{key}.tiers must name tiers of the pack, got {list(marker.tiers)}")
        if claimed & set(marker.tiers):
            raise PackError(
                f"{key}: tiers {sorted(claimed & set(marker.tiers))} already have a marker"
            )
        claimed |= set(marker.tiers)
        # A template that names a field nobody provides would fail on the first document; fail at
        # load time instead.
        try:
            marker.id.format(n="1")
            marker.citation.format(n="1", **dict.fromkeys(marker.citation_split.groupindex, "x"))
        except (KeyError, IndexError, ValueError) as error:
            raise PackError(f"{key}: template refers to an unknown field ({error})") from None
        markers.append(marker)
    return tuple(markers)


def _links(raw: list[dict[str, Any]], path: Path) -> tuple[LinkRule, ...]:
    rules: list[LinkRule] = []
    for i, entry in enumerate(raw):
        key = f"{path}: links[{i}]"
        if set(entry) - {"host", "anchor", "text_fragment"} or "host" not in entry:
            raise PackError(f"{key}: a rule has a host and an anchor or text_fragment")
        rule = LinkRule(
            host=entry["host"],
            anchor=entry.get("anchor"),
            text_fragment=bool(entry.get("text_fragment", False)),
        )
        if (rule.anchor is None) == (not rule.text_fragment):
            raise PackError(f"{key}: give either anchor or text_fragment = true")
        if rule.anchor is not None and "{n}" not in rule.anchor:
            raise PackError(f"{key}.anchor needs {{n}}, the section's label")
        if any(r.host == rule.host for r in rules):
            raise PackError(f"{key}: a second rule for {rule.host}")
        rules.append(rule)
    return tuple(rules)


def _html_layout(raw: dict[str, Any] | None, path: Path) -> HtmlLayout | None:
    if raw is None:
        return None
    try:
        content_class = raw["content_class"]
    except KeyError:
        raise PackError(f"{path}: import.html.content_class is required") from None
    known = {"content_class", "paragraph_class", "title_class", "skip_classes", "sentence_class"}
    if set(raw) - known:
        raise PackError(f"{path}: unknown keys in import.html: {sorted(set(raw) - known)}")
    return HtmlLayout(
        content_class=content_class,
        paragraph_class=raw.get("paragraph_class"),
        title_class=raw.get("title_class"),
        skip_classes=tuple(raw.get("skip_classes", ())),
        sentence_class=raw.get("sentence_class"),
    )


def _sentence_rules(
    raw: dict[str, Any] | None, tiers: tuple[str, ...], path: Path
) -> SentenceRules | None:
    if raw is None:
        return None
    known = {"tiers", "abbreviations", "months", "reference_words"}
    if set(raw) - known:
        raise PackError(f"{path}: unknown keys in chunking.sentences: {sorted(set(raw) - known)}")
    rules = SentenceRules(
        tiers=tuple(raw.get("tiers", ())),
        abbreviations=frozenset(raw.get("abbreviations", ())),
        months=frozenset(raw.get("months", ())),
        reference_words=frozenset(raw.get("reference_words", ())),
    )
    if not rules.tiers or set(rules.tiers) - set(tiers):
        raise PackError(f"{path}: chunking.sentences.tiers must name tiers of the pack")
    if any(a.endswith(".") for a in rules.abbreviations):
        raise PackError(f"{path}: chunking.sentences.abbreviations are written without the stop")
    return rules


def _tokenizer_rules(raw: dict[str, Any] | None, path: Path) -> TokenizerRules | None:
    if raw is None:
        return None
    words = ("compounds", "law_abbreviations", "subdivisions", "section_words", "amount_blockers")
    known = {"language", *words}
    if set(raw) - known:
        raise PackError(f"{path}: unknown keys in tokenizer: {sorted(set(raw) - known)}")
    language = LANGUAGES.get(raw.get("language", ""))
    if language is None:
        raise PackError(f"{path}: tokenizer.language must be one of {sorted(LANGUAGES)}")
    if extra := set(raw.get("section_words", ())) - set(raw.get("subdivisions", ())):
        raise PackError(f"{path}: tokenizer.section_words not in subdivisions: {sorted(extra)}")
    return TokenizerRules(
        language=language,
        **{key: tuple(raw.get(key, ())) for key in words},
    )


def _reference_rules(
    raw: dict[str, Any] | None, tiers: tuple[str, ...], path: Path
) -> ReferenceRules | None:
    if raw is None:
        return None
    if unknown := set(raw) - {f.name for f in fields(ReferenceRules)}:
        raise PackError(f"{path}: unknown keys in references: {sorted(unknown)}")
    paragraph = raw.get("paragraph", "")
    if "{n}" not in paragraph or "{law}" not in paragraph:
        raise PackError(f"{path}: references.paragraph needs {{n}} and {{law}}")
    rules = ReferenceRules(
        paragraph=paragraph,
        laws={law: tuple(names) for law, names in raw.get("laws", {}).items()},
        documents=dict(raw.get("documents", {})),
        **{
            key: tuple(words)
            for key, words in raw.items()
            if key not in {"paragraph", "laws", "documents"}
        },
    )
    if unknown := {*rules.own_tiers, *rules.margin_tiers} - set(tiers):
        raise PackError(f"{path}: references: not tiers of the pack: {sorted(unknown)}")
    return rules


def _pdf_layout(raw: dict[str, Any] | None, path: Path) -> PdfLayout | None:
    if raw is None:
        return None
    known = {"strip_patterns", "heading_patterns", "block_patterns", "numbered_paragraphs"}
    if set(raw) - known:
        raise PackError(f"{path}: unknown keys in import.pdf: {sorted(set(raw) - known)}")
    layout = PdfLayout(
        strip_patterns=tuple(raw.get("strip_patterns", ())),
        heading_patterns=tuple(raw.get("heading_patterns", ())),
        block_patterns=tuple(raw.get("block_patterns", ())),
        numbered_paragraphs=bool(raw.get("numbered_paragraphs", False)),
    )
    for pattern in (*layout.strip_patterns, *layout.heading_patterns, *layout.block_patterns):
        _compile(pattern, f"{path}: import.pdf pattern")
    return layout


def load_pack(pack_dir: Path) -> DomainPack:
    """Read and validate ``pack_dir/pack.toml``."""
    path = pack_dir / "pack.toml"
    if not path.is_file():
        raise PackError(f"{path}: not found")
    with path.open("rb") as f:
        raw = tomllib.load(f)

    try:
        name = raw["name"]
        corpus = raw["corpus"]
        tiers = tuple(corpus["tiers"])
        fields = dict(corpus.get("fields", {}))
    except KeyError as missing:
        raise PackError(f"{path}: missing key {missing}") from None

    unknown = set(fields) - set(DOCUMENT_FIELDS)
    if unknown:
        raise PackError(f"{path}: unknown document fields {sorted(unknown)}")
    if not tiers:
        raise PackError(f"{path}: corpus.tiers is empty")

    # Fail closed (ADR 0006): every tier must say who may see it. A tier without a default is an
    # error, not "public", so a forgotten line can never expose a source.
    defaults = dict(raw.get("visibility", {}).get("default", {}))
    undefined = [t for t in tiers if t not in defaults]
    if undefined:
        raise PackError(f"{path}: visibility.default missing for tiers {undefined}")
    invalid = {t: v for t, v in defaults.items() if v not in VISIBILITIES}
    if invalid or set(defaults) - set(tiers):
        raise PackError(f"{path}: visibility.default must map the pack's tiers to {VISIBILITIES}")

    root = pack_dir.resolve()
    imports = raw.get("import", {})
    known_imports = {"html", "pdf", "inbox"}
    if set(imports) - known_imports:
        raise PackError(f"{path}: unknown keys in import: {sorted(set(imports) - known_imports)}")
    return DomainPack(
        name=name,
        root=root,
        corpus_dir=_resolve(root, corpus.get("dir"), "corpus.dir"),
        golden_set=_resolve(root, raw.get("eval", {}).get("golden_set"), "eval.golden_set"),
        tiers=tiers,
        # Fields a pack does not rename keep the core's name.
        field_names=MappingProxyType({f: fields.get(f, f) for f in DOCUMENT_FIELDS}),
        alias_separator=corpus.get("alias_separator", "|"),
        default_visibility=MappingProxyType(defaults),
        section_markers=_markers(raw.get("chunking", {}).get("markers", []), tiers, path),
        html_layout=_html_layout(imports.get("html"), path),
        pdf_layout=_pdf_layout(imports.get("pdf"), path),
        sentences=_sentence_rules(raw.get("chunking", {}).get("sentences"), tiers, path),
        links=_links(raw.get("links", []), path),
        tokenizer=_tokenizer_rules(raw.get("tokenizer"), path),
        references=_reference_rules(raw.get("references"), tiers, path),
        linked_set=_resolve(root, raw["eval"]["linked_set"], "eval.linked_set")
        if "linked_set" in raw["eval"]
        else None,
        fresh_set=_resolve(root, raw["eval"]["fresh_set"], "eval.fresh_set")
        if "fresh_set" in raw["eval"]
        else None,
        inbox_dir=_resolve(root, imports["inbox"], "import.inbox") if "inbox" in imports else None,
        embeddings_dir=_generated_dir(raw, "embeddings", root, path),
        rerank_dir=_generated_dir(raw, "rerank", root, path),
        rewrite_dir=_generated_dir(raw, "rewrite", root, path),
        answer_prompt=_answer_prompt(raw.get("answer"), root, path),
    )


def _answer_prompt(raw: dict[str, Any] | None, root: Path, path: Path) -> str | None:
    if raw is None:
        return None
    if set(raw) != {"prompt"}:
        raise PackError(f"{path}: answer has exactly one key, prompt, got {sorted(raw)}")
    file = _resolve(root, raw["prompt"], "answer.prompt")
    if not file.is_file():
        raise PackError(f"{path}: answer.prompt: {file} not found")
    text = file.read_text(encoding="utf-8")
    if text.count(SOURCES) != 1:
        raise PackError(f"{file}: needs {SOURCES} exactly once, where the passages go")
    return text


def _generated_dir(raw: Mapping[str, Any], name: str, root: Path, path: Path) -> Path | None:
    table = raw.get(name)
    if table is None:
        return None
    if set(table) != {"dir"}:
        raise PackError(f"{path}: {name} has exactly one key, dir, got {sorted(table)}")
    return _resolve(root, table["dir"], f"{name}.dir")


def active_pack() -> DomainPack:
    """The pack named by ``RAG_DOMAIN`` (default: the tax pack), from ``services/rag/domains``."""
    return load_pack(DOMAINS_DIR / os.environ.get("RAG_DOMAIN", DEFAULT_DOMAIN))
