"""Reading references: "§ 14 Absatz 4 UStG" in a text → § 14 UStG, section 4.

Statutes and official letters point to each other all the time, and always in the same few shapes.
This module finds those shapes and says which document and section each one means. It needs only the
text, not the corpus: whether the target is indexed is decided later (:mod:`rag.retrieval.graph`),
so a reference to a document that is added next year is already there.

It reads a reference piece by piece, from left to right, the way a person does:

    §§ 14 Absatz 4 Satz 1 und 14a UStG
    ^^                                   a sign: a chain starts
       ^^                   ^^^          paragraphs
          ^^^^^^^^^                      a section of the paragraph before it
                    ^^^^^^               a detail, read over
                           ^^^           joins the next piece
                                ^^^^     the law, for everything before it that has none

What the words are is the pack's knowledge (``[references]`` in pack.toml). What a chain means when
something is left out is decided here:

- In a statute, a paragraph without a law is one of the same law, and "Absatz 2" alone one of the
  same paragraph. Elsewhere, a paragraph without a law is not a reference anybody could follow.
- After "§ 14a Absatz 1 Satz 3, Absatz 3" the second Absatz is of § 14a too. After "§ 16 und von den
  Absätzen 1 bis 4" it is not: "von den" starts anew.
- "§ 4 Absatz 7 und § 41 EStG": an abbreviation counts for the whole chain. "§ 10 und § 162 der
  Abgabenordnung", in a statute: a name with its article counts for the last sign only.

The tokenizer of BM25 reads references too, but only their first number, and must keep giving the
same tokens as the app (``rag/retrieval/tokenizer.py``).
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from rag.domain import DomainPack, ReferenceRules
from rag.ingest.document import Document

UNKNOWN_LAW, NO_LAW, FOREIGN, OUTDATED = "unknown law", "no law", "foreign", "outdated"
"""Why something that looks like a reference is none we can follow."""

# "19", "13b". In "2AO" the letters are not part of the number.
_NUMBER = r"[0-9]+(?:[a-z](?![a-z]))?(?![0-9])"
_PLURAL_SIGN = "§§"

type Range = tuple[str, str | None]
"""First and last, or one alone."""


@dataclass(frozen=True)
class Reference:
    document: str
    """Citation of the document it means: "§ 19 UStG", "GoBD"."""
    section: str | None
    """"3", "4a", "78"; None means the whole document."""
    upto: str | None
    """The last section of a range. Which ones lie between, only the index knows ("2a")."""
    start: int
    end: int


@dataclass(frozen=True)
class Reading:
    references: tuple[Reference, ...]
    left_out: Mapping[str, int]
    """Reason → how many paragraphs or sections were not taken for it."""


@dataclass
class _Paragraph:
    """One paragraph of a chain while it is being read."""

    number: str
    sign: int
    """Which "§" of the chain it stands behind."""
    start: int
    end: int
    sections: list[Range] = field(default_factory=list)
    law: str | None = None
    outdated: bool = False


def own_law(document: Document, pack: DomainPack) -> str | None:
    """The law a statute belongs to ("UStG" for § 19 UStG); None for other documents."""
    if pack.references is None or document.tier not in pack.references.own_tiers:
        return None
    marker = pack.marker_for(document.tier)
    parts = marker.citation_split.match(document.citation) if marker else None
    return parts.groupdict().get("law") if parts else None


class ReferenceReader:
    def __init__(self, rules: ReferenceRules) -> None:
        self._rules = rules
        words = _any_of
        section, margin = words(rules.section_words), words(rules.margin_words)
        self._start = re.compile(
            rf"(?P<sign>§+)|(?<!\w)(?:(?P<section>{section})|(?P<margin>{margin})"
            rf"|(?P<foreign>{words(rules.foreign)}))(?=\s*[0-9])"
        )
        self._sign = re.compile(r"\s*(§+)")
        self._section = re.compile(rf"\s*{section}(?=\s*[0-9])")
        self._first = re.compile(rf"\s*({_NUMBER})")
        # A number further on in a list is none if it starts an amount ("2, 25 000 Euro"), an
        # ordinal ("Nummer 1, 2. Halbsatz") or the next item of an enumeration ("und 10. in").
        details = words(rules.detail_words)
        self._next = re.compile(
            rf"\s*({_NUMBER})(?!\s[0-9]{{3}}(?![0-9]))(?!\.\s*(?:{details}|[a-zäöü]))"
        )
        self._letter = re.compile(r"\s*(?:([a-z])\1?)(?!\w)")  # Buchstabe a, aa
        self._detail = re.compile(rf"\s*(?:[0-9]+\.\s*)?{details}(?!\w)")
        self._following = re.compile(rf"\s*{words(rules.following)}")
        joined, small = words(rules.and_words), words((*rules.articles, *rules.prepositions))
        self._and = re.compile(rf"\s*(?:,\s*{joined}(?!\w)|,|{joined}(?!\w))")
        self._range = re.compile(rf"\s*{words(rules.range_words)}(?!\w)")
        self._small = re.compile(rf"\s*{small}(?!\w)")
        self._article = re.compile(rf"\s*{words(rules.articles)}(?!\w)")
        self._outdated = re.compile(rf"\s*{words(rules.outdated)}")
        self._foreign_number = re.compile(r"\s*[0-9][0-9a-z]*(?:\.[0-9][0-9a-z]*)*")

        names = {name: law for law, names in rules.laws.items() for name in (law, *names)}
        self._names = names
        self._known = re.compile(rf"\s*({words(names)})(?!\w)")
        self._abbreviation = re.compile(
            r"\s*[A-ZÄÖÜ][A-Za-zÄÖÜäöüß]*[A-ZÄÖÜ][A-Za-zÄÖÜäöüß]*(?!\w)"
        )
        # "Bürgerlichen Gesetzbuchs": up to three capitalised words, the last one with the ending.
        self._noun = re.compile(
            rf"\s*(?:[A-ZÄÖÜ][\w-]*\s+){{0,3}}?((?=[A-ZÄÖÜ])[\w-]*(?i:{words(rules.law_endings)}))(?!\w)"
        )
        documents = words(rules.documents)
        self._document_after = re.compile(rf"\s*(?:{words(rules.articles)}\s+)?({documents})(?!\w)")
        self._document_before = re.compile(rf"({documents})(?!\w)[^()\n]{{0,40}}$")

    def read(self, text: str, tier: str, citation: str, law: str | None = None) -> Reading:
        """Every reference in ``text``, in order.

        ``citation`` is that of the document the text is from, ``law`` the law it belongs to, None
        outside statutes.
        """
        found: list[Reference] = []
        left_out: Counter[str] = Counter()
        position = 0
        while start := self._start.search(text, position):
            if start["sign"]:
                chain, position = self._chain(text, start.start())
                for paragraph in chain:
                    self._keep(paragraph, law, found, left_out)
            elif start["foreign"]:
                position = self._skip_foreign(text, start.end())
                left_out[FOREIGN] += 1
            elif start["section"]:
                position = self._own_sections(
                    text, start, citation if law else None, found, left_out
                )
            else:
                own = citation if tier in self._rules.margin_tiers else None
                position = self._margins(text, start, own, found, left_out)
            position = max(position, start.end())
        return Reading(tuple(found), dict(left_out))

    def _keep(
        self,
        paragraph: _Paragraph,
        own: str | None,
        found: list[Reference],
        left_out: Counter[str],
    ) -> None:
        law = paragraph.law or own
        if paragraph.outdated:
            left_out[OUTDATED] += 1
        elif law is None:
            left_out[NO_LAW] += 1
        elif law not in self._rules.laws:
            left_out[UNKNOWN_LAW] += 1
        else:
            document = self._rules.paragraph.format(n=paragraph.number, law=law)
            place = paragraph.start, paragraph.end
            if not paragraph.sections:
                found.append(Reference(document, None, None, *place))
            found += [Reference(document, s, upto, *place) for s, upto in paragraph.sections]

    def _chain(self, text: str, position: int) -> tuple[list[_Paragraph], int]:
        """Everything from one "§" that belongs together, and where it ends."""
        chain: list[_Paragraph] = []
        sign, sign_start, plural = 0, position, False
        while True:
            if opened := self._sign.match(text, position):
                sign, plural = sign + 1, opened[1] == _PLURAL_SIGN
                sign_start = opened.start(1)
                first = len(chain)
                numbers, end = self._numbers(text, opened.end())
                if not numbers:
                    break
                chain += _paragraphs(numbers, sign, sign_start, end)
                position = end
            # "§§ 14 Absatz 4 und 14a": the plural promises more paragraphs, so as long as there is
            # one, a number after "und" is the next paragraph and not the next Absatz.
            alone = plural and len(chain) - first == 1
            position = self._sections_and_details(text, position, chain[-1], alone)
            law_end = self._law(text, position, chain, sign)
            if law_end is not None:
                return chain, law_end
            joined = self._join(text, position)
            if joined is None:
                break
            after, anew = joined
            if self._sign.match(text, after):
                position = after
                continue
            if not anew and self._section.match(text, after) and chain[-1].sections:
                position = after
                continue
            if not anew and self._detail.match(text, after):
                position = after
                continue
            if alone and not anew:
                numbers, end = self._numbers(text, after)
                if numbers:
                    chain += _paragraphs(numbers, sign, sign_start, end)
                    position = end
                    continue
            break
        return chain, position

    def _sections_and_details(
        self, text: str, position: int, paragraph: _Paragraph, single: bool
    ) -> int:
        """ "Absatz 4 Satz 1 Nummer 2 bis 4 ff." after a paragraph."""
        while True:
            if section := self._section.match(text, position):
                ranges, position = self._numbers(text, section.end(), single)
                paragraph.sections += ranges
            elif following := self._following.match(text, position):
                position = following.end()
            else:
                after = self._skip_detail(text, position, single)
                if after is None:
                    paragraph.end = max(paragraph.end, position)
                    return position
                position = after

    def _law(self, text: str, position: int, chain: list[_Paragraph], sign: int) -> int | None:
        """Read the law behind a chain and give it to the paragraphs it counts for."""
        named = self._named_law(text, position)
        if named is None:
            if outdated := self._outdated.match(text, position):
                chain[-1].outdated = True
                return outdated.end()
            return None
        law, end, with_article = named
        for paragraph in chain:
            if paragraph.sign == sign or not with_article:
                paragraph.law = paragraph.law or law
                if outdated := self._outdated.match(text, end):
                    paragraph.outdated = True
        chain[-1].end = end
        return outdated.end() if (outdated := self._outdated.match(text, end)) else end

    def _named_law(self, text: str, position: int) -> tuple[str, int, bool] | None:
        """The law's abbreviation if we know it, else its name as written."""
        article = self._article.match(text, position)
        position = article.end() if article else position
        if known := self._known.match(text, position):
            return self._names[known[1]], known.end(), article is not None
        if not article and (short := self._abbreviation.match(text, position)):
            return short[0].strip(), short.end(), False
        noun = self._noun.match(text, position)
        if noun and noun[1] not in self._rules.not_laws:
            return noun[0].strip(), noun.end(), article is not None
        return None

    def _own_sections(
        self,
        text: str,
        start: re.Match[str],
        own: str | None,
        found: list[Reference],
        left_out: Counter[str],
    ) -> int:
        """ "Absatz 2" without a paragraph: of the one the text is from, in a statute."""
        paragraph = _Paragraph("", 0, start.start(), start.end())
        position = self._sections_and_details(text, start.start(), paragraph, single=False)
        if named := self._named_law(text, position):  # "Absatz 2 der Verordnung"
            left_out[UNKNOWN_LAW] += 1
            return named[1]
        if own is not None:
            found += [
                Reference(own, section, upto, paragraph.start, paragraph.end)
                for section, upto in paragraph.sections
            ]
        return position

    def _margins(
        self,
        text: str,
        start: re.Match[str],
        own: str | None,
        found: list[Reference],
        left_out: Counter[str],
    ) -> int:
        """ "Rz. 78": of the letter named right behind or before it, else of the own one."""
        ranges, position = self._numbers(text, start.end())
        document, end = own, position
        if following := self._following.match(text, position):
            end = following.end()
        if after := self._document_after.match(text, end):
            document, end = self._rules.documents[after[1]], after.end()
        elif before := self._document_before.search(text, 0, start.start()):
            document = self._rules.documents[before[1]]
        elif named := self._named_law(text, end):
            left_out[UNKNOWN_LAW] += 1
            return named[1]
        if document is None:
            left_out[NO_LAW] += 1
        else:
            found += [Reference(document, s, upto, start.start(), end) for s, upto in ranges]
        return end

    def _skip_foreign(self, text: str, position: int) -> int:
        """ "Artikel 199b Absatz 3": its Absatz must not be taken for one of ours."""
        if number := self._foreign_number.match(text, position):
            position = number.end()
        read_over = _Paragraph("", 0, position, position)
        position = self._sections_and_details(text, position, read_over, single=False)
        named = self._named_law(text, position)
        return named[1] if named else position

    def _numbers(self, text: str, position: int, single: bool = False) -> tuple[list[Range], int]:
        """ "1", "2 und 4a", "3 bis 5, 7": every number of a list, or only its first entry."""
        ranges: list[Range] = []
        pattern = self._first
        while number := pattern.match(text, position):
            position, upto = number.end(), None
            word = self._range.match(text, position)
            if word and (last := self._next.match(text, word.end())):
                position, upto = last.end(), last[1]
            ranges.append((number[1], upto))
            joined = self._and.match(text, position)
            if single or joined is None or not self._next.match(text, joined.end()):
                break
            position, pattern = joined.end(), self._next
        return ranges, position

    def _skip_detail(self, text: str, position: int, single: bool) -> int | None:
        """Behind "Satz 1 und 2", "Buchstabe a", "2. Halbsatz"; None if there is no detail."""
        detail = self._detail.match(text, position)
        if detail is None:
            return None
        numbers, end = self._numbers(text, detail.end(), single)
        if numbers:
            return end
        position = detail.end()
        while letter := self._letter.match(text, position):
            position = letter.end()
            joined = self._and.match(text, position) or self._range.match(text, position)
            if joined is None or not self._letter.match(text, joined.end()):
                break
            position = joined.end()
        return position

    def _join(self, text: str, position: int) -> tuple[int, bool] | None:
        """Behind "und", "und nach den"; and whether small words start something new."""
        joined = self._and.match(text, position)
        if joined is None:
            return None
        position, anew = joined.end(), False
        while small := self._small.match(text, position):
            position, anew = small.end(), True
        return position, anew


def _paragraphs(ranges: Iterable[Range], sign: int, start: int, end: int) -> list[_Paragraph]:
    return [
        _Paragraph(number, sign, start, end)
        for first, last in ranges
        for number in _written_out(first, last)
    ]


def _written_out(first: str, last: str | None) -> list[str]:
    """ "145 bis 147" → 145, 146, 147. Paragraphs with a letter in between ("146a") are not known
    here, and a range of whole paragraphs is counted, not followed."""
    if last is None:
        return [first]
    low, high = (int(number.rstrip("abcdefghijklmnopqrstuvwxyz")) for number in (first, last))
    return [first, *map(str, range(low + 1, high)), last]


def _any_of(words: Iterable[str]) -> str:
    """A pattern for any of the words, the longest first; it never matches if there are none.
    A space in a word stands for any white space, as printed law uses several kinds."""
    escaped = [
        r"\s*".join(re.escape(part) for part in word.split())
        for word in sorted(words, key=len, reverse=True)
    ]
    return f"(?:{'|'.join(escaped)})" if escaped else r"(?!)"
