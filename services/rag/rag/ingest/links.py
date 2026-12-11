"""Where a citation links to: the exact section in its source, not the top of the page.

A professional who reads "§ 14 Abs. 2 UStG" wants to land on Absatz 2, not on a page of seven
Absätze; "GoBD Rz. 121" should open the 40-page PDF at Rz. 121. Three ways to get there, each
for the sources that allow it (ADR 0011):

- **Anchor.** The page has one per section: dejure.org writes ``<a id="Abs3">``, so the link is
  ``…/19.html#Abs3``. Exact and robust, but only where a site provides anchors.
- **Text fragment.** gesetze-im-internet.de, the official source, has no anchors. Browsers can
  scroll to a piece of text instead, and highlight it: ``#:~:text=(2),der%20Unternehmer%20eine``
  means "from the first "(2)" on the page to the next "der Unternehmer eine"". The fragment starts
  at the section's label because the page prints sentence numbers glued to the first word
  ("1Gewinn" in the EStG), which a fragment cannot start in; it ends a few words in. The label
  must be the first of its kind on the page, or the browser would stop at the wrong one: that is
  checked here, on the corpus text. A browser without text fragments opens the page at the top.
- **PDF page.** PDF viewers open ``file.pdf#page=12`` at page 12. The PDF import records the page
  of every margin number (``seiten`` in the corpus file).

A source that is not a web address ("intern", the firm handbook) has no link: there is nothing
to open. Which sites have anchors is the pack's data (``[[links]]``); this module knows the three
mechanisms, not the sites. ``apps/web/lib/abschnittslink.ts`` builds the same links, and the
parity test compares them.
"""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from rag.domain import LinkRule
from rag.ingest.document import Document
from rag.ingest.markdown import CorpusError
from rag.ingest.sentences import SUPERSCRIPT

FRAGMENT_WORDS = 3
"""Words after the first one that end a text fragment: enough to be the section, short enough to
fit on the section's first line."""

_SUPERSCRIPTS = "0123456789".translate(SUPERSCRIPT)
_SAFE = re.compile(r"[A-Za-z0-9_.~]")


class LinkError(CorpusError):
    pass


def encode(text: str) -> str:
    """Percent-encode everything but letters, digits and ``_.~``. A text fragment gives ``-``,
    ``,`` and ``&`` a meaning, so they are encoded too (``quote`` and ``encodeURIComponent`` keep
    ``-``, and each keeps different characters: this is the one rule both readers use)."""
    return "".join(
        c if _SAFE.fullmatch(c) else "".join(f"%{b:02X}" for b in c.encode("utf-8")) for c in text
    )


def is_web_address(url: str) -> bool:
    return url.startswith(("https://", "http://"))


def page_of(doc: Document, label: str, order: list[str]) -> int:
    """The PDF page of section ``label``: the page of the last entry at or before it. ``order``
    is the document's sections in order; sections before the first entry share its page."""
    position = {section: i for i, section in enumerate(order)}
    unknown = [s for s, _ in doc.pages if s not in position]
    if unknown:
        raise LinkError(f"{doc.path.name}: pages listed for {unknown}, which are not sections")
    page = doc.pages[0][1]
    for section, entry_page in doc.pages:
        if position[section] > position[label]:
            break
        page = entry_page
    return page


def text_fragment(doc: Document, label_text: str, label_at: int, section_text: str) -> str:
    """``:~:text=`` from the section's label ("(2)") to the next few words.

    ``label_text`` is the label as the section starts with it, ``label_at`` where it is in the
    document, ``section_text`` the section after the label.
    """
    if doc.text.find(label_text) != label_at:
        raise LinkError(
            f'{doc.path.name}: "{label_text}" occurs before its section, a text fragment would '
            "stop there"
        )
    words = section_text.split("\n", 1)[0].split()
    end: list[str] = []
    for word in words[1 : 1 + FRAGMENT_WORDS]:
        if word[0] in _SUPERSCRIPTS:
            break  # the next sentence: its number is glued to its first word on some pages
        end.append(word)
    fragment = encode(label_text)
    if end:
        fragment += "," + encode(" ".join(end))
    return f":~:text={fragment}"


def section_url(
    doc: Document,
    rules: tuple[LinkRule, ...],
    label: str | None = None,
    label_text: str = "",
    label_at: int = 0,
    section_text: str = "",
    order: list[str] | None = None,
) -> str | None:
    """The link of one section of ``doc`` (``label`` "3"), or of the whole document (None).

    None when the source is not a web address. A section of a source without a rule links to
    the document.
    """
    if not is_web_address(doc.source_url):
        return None
    if label is None:
        return doc.source_url
    if doc.pages:
        return f"{doc.source_url}#page={page_of(doc, label, order or [label])}"
    host = urlsplit(doc.source_url).hostname
    rule = next((r for r in rules if r.host == host), None)
    if rule is None:
        return doc.source_url
    if rule.anchor is not None:
        return f"{doc.source_url}#{rule.anchor.format(n=label)}"
    return f"{doc.source_url}#{text_fragment(doc, label_text, label_at, section_text)}"
