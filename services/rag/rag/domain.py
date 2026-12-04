"""Domain packs: what the core needs to know about a domain, and nothing more (ADR 0007).

A pack is a directory with a ``pack.toml`` file (and later prompt files). The core reads it as
data; it never imports a pack as code. That keeps the dependency one-way: the core can run any
pack, and no tax-law knowledge can leak into core modules.

Paths inside ``pack.toml`` are relative to the directory that contains it.

A configuration point is added here only when the tax pack actually needs it (ADR 0007, rule 7).
"""

from __future__ import annotations

import os
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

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
)
REQUIRED_FIELDS = ("id", "tier", "work", "citation", "title", "source_url")

# ADR 0006. Who may see a passage: anyone (public) or staff only (internal). This is core
# behaviour, not domain knowledge: a pack decides which tier defaults to which, never whether the
# distinction exists.
PUBLIC = "public"
INTERNAL = "internal"
VISIBILITIES = (PUBLIC, INTERNAL)


class PackError(ValueError):
    pass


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


def _resolve(root: Path, raw: Any, key: str) -> Path:
    if not isinstance(raw, str) or not raw:
        raise PackError(f"{key} must be a non-empty path")
    return (root / raw).resolve()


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
    )


def active_pack() -> DomainPack:
    """The pack named by ``RAG_DOMAIN`` (default: the tax pack), from ``services/rag/domains``."""
    return load_pack(DOMAINS_DIR / os.environ.get("RAG_DOMAIN", DEFAULT_DOMAIN))
