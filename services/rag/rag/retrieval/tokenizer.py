"""Lexical tokenizer: text → the words BM25 compares.

BM25 only sees whether two tokens are equal, so everything that makes two spellings of one thing
equal happens here: folding letters ("ä" → "ae"), cutting endings ("Rechnungen" → "rechn"),
splitting compounds, joining amounts ("25 000" → "25000") and turning a paragraph reference into a
token of its own ("§ 19 UStG" → ``para:19:ustg``, "§ 19 Abs. 3 UStG" → also ``para:19:ustg:3``).

This is a port of ``apps/web/lib/german.ts``, function by function, and it must return the same
tokens: the app ranks with one and the Python service with the other. The words come from the
language (:mod:`rag.lang`) and the pack (``[tokenizer]`` in pack.toml); this module holds only the
algorithm.

JavaScript's and Python's regular expressions differ in ways that would change tokens silently:

- Python's ``\\d`` also matches digits of other scripts, so digits are written ``[0-9]``.
- Python's ``\\s`` matches a slightly different set of characters, hence ``JS_SPACE``.
- Ignoring case, Python lets ``[a-z]`` match the long s and the Kelvin sign, unless ``re.ASCII``
  is set.
"""

from __future__ import annotations

import re

from rag.domain import TokenizerRules

# The characters of JavaScript's \s, no-break spaces included: printed law writes "25 000" and
# "§ 19" with them. A character class, to be used inside a pattern.
JS_SPACE = r"[\t\n\v\f\r \u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff]"

REFERENCE = "para:"
"""How every token of a paragraph reference starts. No word can: words have no colon."""

# Compound splitting. A wrong split adds misleading tokens, so it is only trusted when the known
# parts cover most of a long word.
MIN_COMPOUND_LENGTH = 10
MIN_PART_LENGTH = 4
MAX_REST_LENGTH = 3  # a rest this short is an ending, not another part
MAX_ROUNDS = 8
MIN_COVERAGE = 0.7

_NOT_A_WORD = re.compile(r"[^a-z0-9]+")
_NUMBER = re.compile(r"[0-9]+")
_JS_SPACE = re.compile(JS_SPACE)
# One to three digits, then groups of exactly three: "40.000", "1 000 000".
_AMOUNT = re.compile(r"(?<![0-9])([0-9]{1,3})((?:[.\u00a0\u202f ][0-9]{3}(?![0-9]))+)")

# "19", "13b". A letter counts only if no other follows: "Abs. 2AO" is Absatz 2 of the AO.
_REFERENCE_NUMBER = r"[0-9]+(?:[a-z](?![a-z]))?"


def _alternatives(words: tuple[str, ...]) -> str:
    return "|".join(re.escape(word) for word in words)


class Tokenizer:
    """Cuts text into tokens with one language's and one pack's vocabulary."""

    def __init__(self, rules: TokenizerRules) -> None:
        self._rules = rules
        # Checked against folded words, so the list is folded too: "für" must match "fuer".
        self._stopwords = frozenset(self.fold(word) for word in rules.language.stopwords)
        self._suffixes = [
            (step.longer_than, re.compile(f"(?:{_alternatives(step.endings)})$"))
            for step in rules.language.suffixes
        ]
        # Longest first.
        self._parts = sorted(
            (part for part in rules.compounds if len(part) >= MIN_PART_LENGTH),
            key=len,
            reverse=True,
        )
        # "Absatz 1 Satz 8 ": any number of them, each a word, an optional stop and a number.
        subdivisions = (
            rf"(?:(?:{_alternatives(rules.subdivisions)})\.?{JS_SPACE}*{_REFERENCE_NUMBER}"
            rf"{JS_SPACE}*)*"
            if rules.subdivisions
            else ""
        )
        self._reference = re.compile(
            rf"§+{JS_SPACE}*({_REFERENCE_NUMBER}){JS_SPACE}*({subdivisions})"
            rf"({_alternatives(rules.law_abbreviations)})?",
            re.IGNORECASE | re.ASCII,
        )
        self._section = (
            re.compile(
                rf"(?:{_alternatives(rules.section_words)})\.?{JS_SPACE}*({_REFERENCE_NUMBER})",
                re.IGNORECASE | re.ASCII,
            )
            if rules.section_words
            else None
        )

    def fold(self, text: str) -> str:
        """Lower-case, with the language's special letters written out."""
        text = text.lower()
        for letter, replacement in self._rules.language.folding:
            text = text.replace(letter, replacement)
        return text

    def stem(self, word: str) -> str:
        """Cut endings so that inflected forms meet: each step removes at most one."""
        for longer_than, ending in self._suffixes:
            if len(word) > longer_than:
                word = ending.sub("", word, count=1)
        return word

    def split_compound(self, word: str) -> list[str]:
        """The known nouns a compound is built from, or ``[]`` if they do not explain the word.

        Greedy: at each position the longest known part wins. Linking letters between two parts
        ("Aufbewahrung-s-frist") are skipped.
        """
        if len(word) < MIN_COMPOUND_LENGTH:
            return []
        parts: list[str] = []
        rest = word
        for _ in range(MAX_ROUNDS):
            if len(rest) <= MAX_REST_LENGTH:
                break
            if part := next((p for p in self._parts if rest.startswith(p)), None):
                parts.append(part)
                rest = rest[len(part) :]
                continue
            links = self._rules.language.linking_morphemes
            link = next((m for m in links if rest.startswith(m)), None)
            if not link or not parts:
                break
            rest = rest[len(link) :]
        coverage = (len(word) - len(rest)) / len(word)
        return parts if len(parts) >= 2 and coverage > MIN_COVERAGE else []

    def references(self, text: str) -> list[str]:
        """Paragraph references as exact tokens, so that looking up a citation beats a topic.

        "§ 19 Abs. 3 UStG" gives four, from vague to exact: ``para:19``, ``para:19:ustg``,
        ``para:19:3`` and ``para:19:ustg:3``. The third is for a reference that leaves its law out,
        as statutes do when they cite themselves ("§ 15 Absatz 4a").
        """
        tokens: list[str] = []
        for match in self._reference.finditer(text):
            number, subdivisions, law = match.groups()
            targets = [f"{REFERENCE}{number.lower()}"]
            if law:
                targets.append(f"{targets[0]}:{law.lower()}")
            tokens += targets
            if self._section and (section := self._section.search(subdivisions)):
                tokens += [f"{target}:{section.group(1).lower()}" for target in targets]
        return tokens

    def without_references(self, text: str) -> str:
        """``text`` with every paragraph reference that :meth:`references` sees taken out."""
        return self._reference.sub("", text)

    def join_amounts(self, text: str) -> str:
        """Write amounts without separators: "40.000" and "25 000" → "40000" and "25000".

        A number right after a reference word is not the start of an amount: "absatz 2 200 000
        euro" is Absatz 2 and 200 000 euro. TypeScript says so with a lookbehind, which Python only
        allows for alternatives of equal length; here the text before the match is checked. After a
        blocked match the search resumes one character later, as a failed lookbehind would.
        """
        joined: list[str] = []
        copied = position = 0
        while match := _AMOUNT.search(text, position):
            if self._is_reference(text, match.start()):
                position = match.start() + 1
                continue
            joined += [text[copied : match.start()], match.group(1)]
            joined.append(re.sub(r"[^0-9]", "", match.group(2)))
            copied = position = match.end()
        return "".join(joined) + text[copied:]

    def _is_reference(self, text: str, start: int) -> bool:
        """Whether a reference word and one space stand right before ``start``."""
        return (
            start > 0
            and _JS_SPACE.match(text, start - 1) is not None
            and text.endswith(self._rules.amount_blockers, 0, start - 1)
        )

    def tokenize(self, text: str) -> list[str]:
        """References first, then every word that carries meaning, stemmed, with its parts."""
        tokens = self.references(text)
        for word in _NOT_A_WORD.split(self.join_amounts(self.fold(text))):
            if len(word) < 2 or word in self._stopwords:
                continue
            if _NUMBER.fullmatch(word):
                tokens.append(word)
                continue
            tokens.append(self.stem(word))
            tokens += [self.stem(part) for part in self.split_compound(word)]
        return tokens
