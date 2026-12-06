"""Sentence numbers ("Satz") inside a paragraph: count them, write them, read them back.

A German lawyer cites below the Absatz: "§ 19 Abs. 3 Satz 2 UStG". Official statute pages
(gesetze-im-internet.de) number sentences only inside list items; editors such as dejure.org
print a small number before every sentence of a paragraph that has more than one. The corpus
writes them as printed law does, superscript digits glued to the first word::

    (3) ¹Ein Unternehmer nach Absatz 1 Satz 1 kann ... verzichtet. ²Der Verzicht wird ...

A superscript is not an ASCII digit, so the tokenizers split on it and index "ein", where the
plain digit of a dejure copy ("1Ein") made a token "1ein" that no question ever contains.

Counting sentences the way the law counts them is not "split at every full stop":

- An abbreviation ends with a full stop and no sentence: "Abs.", "Nr.", "z. B.", "S. 98".
  Single letters are abbreviations in any language; the longer ones come from the pack.
- A number before a full stop is an ordinal, "vom 19. Oktober", "bis zum 10. Tag", unless the
  word before it makes it a reference: "... nach Absatz 2 Satz 1." ends a sentence.
- A full stop inside brackets ends nothing: "(ABl. L 133 vom 6.5.2014, S. 1)".
- A numbered list belongs to the sentence that introduces it ("... wenn\\n1. ...\\n2. ...").
  A list item, and every line indented under it, is part of that sentence: sentences inside an
  item are the item's own ("Nummer 5 Satz 2") and keep the numbers the source gives them.
- A line after a list that starts with a capital letter or "§" starts the next sentence; one in
  lower case ends the sentence the list belongs to.

The rules are hand-written, not a sentence-splitting library: each is one German legislative
drafting follows, and each is visible here. ``tests/test_sentences.py`` measures them against
dejure.org's numbering of the corpus statutes, and records where the two disagree and why.
"""

from __future__ import annotations

import re

from rag.domain import SentenceRules

SUPERSCRIPT = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
_PLAIN = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")
_MARK = re.compile(r"[⁰¹²³⁴⁵⁶⁷⁸⁹]+")

_ITEM = re.compile(r"(?:\d+[a-z]?\.|[a-z]{1,2}\)|[-\u2013•])[ \t]")
"""A list item: "1. ", "4a. ", "a) ", "aa) ", "• "."""

_END = re.compile(r"\.(?=[ \t\u00a0]+[\"„(]?[⁰¹²³⁴⁵⁶⁷⁸⁹]*[A-ZÄÖÜ§])")
"""A full stop, a space, then what can open a sentence: a capital letter or "§"."""


def mark(n: int) -> str:
    """The superscript of a sentence number: 12 → "¹²"."""
    return str(n).translate(SUPERSCRIPT)


def unmark(text: str) -> str:
    """The text without sentence numbers."""
    return _MARK.sub("", text)


def is_nested(line: str) -> bool:
    """A list item, or a line indented under one: its sentences are the item's, not the
    paragraph's."""
    return line[:1] in (" ", "\t") or bool(_ITEM.match(line))


def _is_boundary(line: str, dot: int, rules: SentenceRules) -> bool:
    before = line[:dot].split()
    if not before:
        return False
    token = unmark(before[-1]).lstrip('("„')
    if len(token) == 1 and token.isalpha():
        return False  # "z. B.", "S. 98", "i. S. d."
    if token in rules.abbreviations:
        return False
    if token.isdigit():
        following = line[dot + 1 :].split(maxsplit=1)
        if following and unmark(following[0]).strip('("„,') in rules.months:
            return False  # "vom 19. Oktober 1994"
        previous = before[-2] if len(before) > 1 else ""
        if previous.rstrip(".,") not in rules.reference_words:
            return False  # "bis zum 10. Tag nach Ablauf"
    # A full stop inside brackets ends no sentence of the paragraph: "(ABl. L 133 ... S. 1)".
    return line.count("(", 0, dot) <= line.count(")", 0, dot)


def sentence_starts(paragraph: str, rules: SentenceRules) -> list[int]:
    """Offsets in ``paragraph`` where its own sentences start; the first is always 0.

    ``paragraph`` is the text of one Absatz without its label ("(3) "). Numbers already in it
    are ignored, so a numbered paragraph gives the same starts as the plain one (but at the
    numbers).
    """
    starts = [0]
    offset = 0
    after_list = False
    for line in paragraph.split("\n"):
        if is_nested(line):
            after_list = True
        else:
            opener = unmark(line)[:1]
            if after_list and offset and (opener.isupper() or opener == "§"):
                starts.append(offset)
            after_list = False
            for found in _END.finditer(line):
                if _is_boundary(line, found.start(), rules):
                    nxt = found.end()
                    while line[nxt] in " \t\u00a0":
                        nxt += 1
                    starts.append(offset + nxt)
        offset += len(line) + 1
    return starts


def number(paragraph: str, rules: SentenceRules) -> str:
    """``paragraph`` with a superscript number before each of its own sentences, if it has more
    than one. One sentence gets no number, as in printed law. Already numbered → unchanged."""
    if own_numbers(paragraph):
        return paragraph
    starts = sentence_starts(paragraph, rules)
    if len(starts) < 2:
        return paragraph
    ends = [*starts[1:], len(paragraph)]
    pieces = zip(starts, ends, strict=True)
    return "".join(mark(n) + paragraph[s:e] for n, (s, e) in enumerate(pieces, 1))


def own_numbers(text: str) -> list[re.Match[str]]:
    """The superscripts that number ``text``'s own sentences: not those in list items."""
    found = []
    offset = 0
    for line in text.split("\n"):
        if not is_nested(line):
            found += [m for m in _MARK.finditer(text, offset, offset + len(line))]
        offset += len(line) + 1
    return found


def spans(text: str) -> list[tuple[int, int]]:
    """(start, end) of sentence 1, 2, 3 ... of ``text``, read from its superscripts.

    ``start`` is at the number; ``end`` at the next number or the end of ``text``, trailing
    whitespace left out. An unnumbered text is one sentence: the result is empty. Numbers must
    run 1, 2, 3 ... from the first; ``ValueError`` says where they do not.
    """
    marks = own_numbers(text)
    out = []
    for i, m in enumerate(marks):
        n = int(m.group().translate(_PLAIN))
        if n != i + 1:
            where = text[m.start() :][:40]
            raise ValueError(f"Satz {n} where Satz {i + 1} was expected: {where!r}")
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        out.append((m.start(), len(text[:end].rstrip())))
    if len(out) == 1:
        raise ValueError(f"a lone Satz 1: {text[:40]!r}")
    return out


def number_sections(text: str, marker: re.Pattern[str], rules: SentenceRules) -> str:
    """``text`` with the sentences of every section numbered (:func:`number`).

    ``marker`` finds where a section starts ("(3) "); the numbers go after it. A text without
    markers is one section. A section the source already numbers keeps its numbers.
    """
    matches = list(marker.finditer(text))
    if not matches:
        return number(text, rules)
    out = []
    cursor = 0
    for i, m in enumerate(matches):
        out.append(text[cursor : m.end()])
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[m.end() : end]
        core = body.rstrip()
        out.append(number(core, rules) + body[len(core) :])
        cursor = end
    return "".join(out)
