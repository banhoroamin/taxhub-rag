"""Apply amending instructions to a text with numbered paragraphs: a consolidated reading version.

Guidance is often amended by later letters that do not restate the text. They list instructions
instead: "in paragraph 11, sentence 3, the word X is replaced by Y", "paragraph 124 is repealed",
"paragraph 185 is added". A corpus that holds only the original answers with wording that is no
longer in force; one that holds only the amending letters cannot be read at all. So the importer
applies the instructions, and the result is a consolidated reading version (not an official text).

Every instruction is data in the source file (``sources/<id>.toml``), with the letter and item
number it comes from. Each one is checked while it is applied, so a wrong transcription fails the
import instead of silently changing nothing:

- ``replace`` needs ``old`` to occur exactly ``count`` times (default 1) in the target,
- ``set`` (a paragraph is given new wording), ``append``, ``prepend`` need the target to exist,
- ``add`` needs the new number to be free and the previous one to exist,
- every item of every letter must be accounted for, either applied or skipped with a reason
  (a table of contents, an annex the corpus does not hold). A forgotten item is an error.

A target is a numbered paragraph (``rz = 76``) or a heading line (``heading = "1.6"``). A
paragraph is its numbered line and the lines after it, up to the next paragraph, without the
headings that introduce the next one. A letter may insert paragraphs between two numbers without
renumbering: ``rz = "6a"`` comes after 6, ``"6b"`` after ``"6a"``, and both before 7.

Each changed paragraph ends with a note line naming what changed it (``note`` in the source
file, e.g. "[Geändert durch ...]"), so a reader and the model can see the wording is
consolidated. Headings get no note.

The engine knows nothing about tax law: the words of the note, the letters and their wording are
all in the source file.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

ACTIONS = ("replace", "set", "append", "prepend", "add")
_PARAGRAPH = re.compile(r"(\d{1,3})([a-z]?) ")
_LABEL = re.compile(r"(\d{1,3})([a-z]?)")


class AmendmentError(ValueError):
    pass


@dataclass(frozen=True)
class Letter:
    key: str
    cite: str
    """How the note names it: "BMF-Schreiben vom 11.03.2024"."""
    items: tuple[str, ...]
    """Every item number of the letter; each must be applied or skipped."""


@dataclass(frozen=True)
class Amendment:
    letter: str
    nr: str
    """Item of the letter: "3 a". The part before the first space is the item number."""
    action: str
    rz: str | None = None
    """Paragraph label: "76", or "6a" for one inserted after 6."""
    heading: str | None = None
    old: str | None = None
    new: str | None = None
    count: int = 1
    text: str | None = None
    new_paragraph: bool = False
    """For append: the text is a new paragraph (a new line), not a sentence of the last one."""

    @property
    def label(self) -> str:
        target = f"Rz. {self.rz}" if self.rz is not None else f"heading {self.heading}"
        return f"{self.letter} Nr. {self.nr} ({self.action} in {target})"


@dataclass(frozen=True)
class Amendments:
    letters: tuple[Letter, ...]
    amendments: tuple[Amendment, ...]
    skipped: tuple[tuple[str, str, str], ...]
    """(letter, item, reason) for items deliberately not applied."""
    note: str
    """Template of the note line, with ``{changes}``."""


def _str(entry: dict[str, Any], key: str, where: str, required: bool = True) -> str | None:
    value = entry.get(key)
    if value is None and not required:
        return None
    if not isinstance(value, str) or not value:
        raise AmendmentError(f"{where}: {key} must be a non-empty string")
    return value


def parse(raw: dict[str, Any]) -> Amendments:
    """Read ``[[letter]]``, ``[[amendment]]``, ``[[skipped]]`` and ``note`` of a source file."""
    letters = []
    for i, entry in enumerate(raw.get("letter", [])):
        where = f"letter[{i}]"
        items = entry.get("items")
        if not isinstance(items, list) or not items:
            raise AmendmentError(f"{where}: items must list the letter's item numbers")
        letters.append(
            Letter(
                key=str(_str(entry, "key", where)),
                cite=str(_str(entry, "cite", where)),
                items=tuple(str(item) for item in items),
            )
        )
    keys = {letter.key for letter in letters}

    amendments = []
    for i, entry in enumerate(raw.get("amendment", [])):
        where = f"amendment[{i}]"
        known = {"letter", "nr", "action", "rz", "heading", "old", "new", "count", "text",
                 "new_paragraph"}  # fmt: skip
        if set(entry) - known:
            raise AmendmentError(f"{where}: unknown keys {sorted(set(entry) - known)}")
        amendment = Amendment(
            letter=str(_str(entry, "letter", where)),
            nr=str(_str(entry, "nr", where)),
            action=str(_str(entry, "action", where)),
            rz=None if entry.get("rz") is None else str(entry["rz"]),
            heading=_str(entry, "heading", where, required=False),
            old=_str(entry, "old", where, required=False),
            new=entry.get("new"),
            count=entry.get("count", 1),
            text=_str(entry, "text", where, required=False),
            new_paragraph=bool(entry.get("new_paragraph", False)),
        )
        where = f"{where} ({amendment.label})"
        if amendment.letter not in keys:
            raise AmendmentError(f"{where}: unknown letter {amendment.letter!r}")
        if amendment.action not in ACTIONS:
            raise AmendmentError(f"{where}: action must be one of {ACTIONS}")
        if (amendment.rz is None) == (amendment.heading is None):
            raise AmendmentError(f"{where}: give exactly one target, rz or heading")
        raw_rz = entry.get("rz")
        if raw_rz is not None and not (
            (isinstance(raw_rz, int) and not isinstance(raw_rz, bool))
            or (isinstance(raw_rz, str) and _LABEL.fullmatch(raw_rz))
        ):
            raise AmendmentError(f"{where}: rz must be a number or a number and letter, 6a")
        if amendment.action == "replace":
            if amendment.old is None or not isinstance(amendment.new, str):
                raise AmendmentError(f"{where}: replace needs old and new")
        elif amendment.text is None:
            raise AmendmentError(f"{where}: {amendment.action} needs text")
        if amendment.heading is not None and amendment.action != "replace":
            raise AmendmentError(f"{where}: a heading can only be changed by replace")
        amendments.append(amendment)

    skipped = []
    for i, entry in enumerate(raw.get("skipped", [])):
        where = f"skipped[{i}]"
        skipped.append(
            (
                str(_str(entry, "letter", where)),
                str(_str(entry, "nr", where)),
                str(_str(entry, "reason", where)),
            )
        )

    # Completeness: every item of every letter is applied or skipped, and nothing else is.
    for letter in letters:
        done = {a.nr.split()[0] for a in amendments if a.letter == letter.key}
        done |= {nr for key, nr, _ in skipped if key == letter.key}
        missing = [item for item in letter.items if item not in done]
        unknown = sorted(done - set(letter.items))
        if missing or unknown:
            raise AmendmentError(
                f"letter {letter.key}: items not accounted for {missing}, unknown items {unknown}"
            )
    note = str(_str(raw, "note", "note")) if letters else "{changes}"
    if letters and "{changes}" not in note:
        raise AmendmentError("note must contain {changes}")
    return Amendments(tuple(letters), tuple(amendments), tuple(skipped), note)


class _Text:
    """The document as lines, with paragraph and heading lookup."""

    def __init__(self, text: str, heading_patterns: Sequence[str]) -> None:
        self.lines = text.split("\n")
        self.headings = [re.compile(p) for p in heading_patterns]

    def _is_heading(self, line: str) -> bool:
        return any(p.match(line) for p in self.headings)

    def paragraphs(self) -> dict[str, int]:
        """Paragraph label → index of its line, in document order.

        Labels are counted, as the PDF reader does: after "6" comes "7" or "6a", after "6a"
        comes "7" or "6b". A line starting "12 " where 12 is not expected is text, not a
        paragraph.
        """
        found: dict[str, int] = {}
        number, letter = 0, ""
        for i, line in enumerate(self.lines):
            match = _PARAGRAPH.match(line)
            if not match:
                continue
            n, suffix = int(match.group(1)), match.group(2)
            next_letter = chr(ord(letter) + 1) if letter else "a"
            if (n == number + 1 and not suffix) or (n == number and suffix == next_letter):
                number, letter = n, suffix
                found[f"{n}{suffix}"] = i
        return found

    def span(self, rz: str) -> tuple[int, int]:
        """Lines [start, end) of paragraph ``rz``, without the headings of the next one."""
        paragraphs = self.paragraphs()
        if rz not in paragraphs:
            raise KeyError(rz)
        start = paragraphs[rz]
        following = [i for i in paragraphs.values() if i > start]
        end = min(following, default=len(self.lines))
        while end - 1 > start and self._is_heading(self.lines[end - 1]):
            end -= 1
        return start, end

    def heading(self, label: str) -> int:
        found = [
            i
            for i, line in enumerate(self.lines)
            if line.startswith(f"{label} ") and self._is_heading(line)
        ]
        if len(found) != 1:
            raise KeyError(label)
        return found[0]


def _replace(target: str, amendment: Amendment) -> str:
    assert amendment.old is not None and amendment.new is not None
    found = target.count(amendment.old)
    if found != amendment.count:
        raise AmendmentError(
            f"{amendment.label}: {amendment.old!r} occurs {found} times, expected "
            f"{amendment.count}. Target text: {target[:300]!r}..."
        )
    return target.replace(amendment.old, amendment.new)


def _previous(label: str) -> str:
    """The paragraph a new one is added after: 185 → 184, 6a → 6, 6b → 6a."""
    match = _LABEL.fullmatch(label)
    assert match is not None
    n, suffix = int(match.group(1)), match.group(2)
    if not suffix:
        return str(n - 1)
    return f"{n}{chr(ord(suffix) - 1)}" if suffix != "a" else str(n)


def _apply_one(doc: _Text, amendment: Amendment) -> str | None:
    """Apply one instruction; return the paragraph number it changed (None for a heading)."""
    if amendment.heading is not None:
        try:
            i = doc.heading(amendment.heading)
        except KeyError:
            raise AmendmentError(f"{amendment.label}: heading not found once") from None
        doc.lines[i] = _replace(doc.lines[i], amendment)
        return None

    assert amendment.rz is not None
    rz = amendment.rz
    if amendment.action == "add":
        if rz in doc.paragraphs():
            raise AmendmentError(f"{amendment.label}: Rz. {rz} already exists")
        previous = _previous(rz)
        try:
            _, end = doc.span(previous)
        except KeyError:
            raise AmendmentError(f"{amendment.label}: Rz. {previous} not found") from None
        doc.lines[end:end] = f"{rz} {amendment.text}".split("\n")
        return rz

    try:
        start, end = doc.span(rz)
    except KeyError:
        raise AmendmentError(f"{amendment.label}: Rz. {rz} not found") from None
    prefix = f"{rz} "
    body = "\n".join(doc.lines[start:end])[len(prefix) :]
    if amendment.action == "replace":
        body = _replace(body, amendment)
    elif amendment.action == "set":
        body = str(amendment.text)
    elif amendment.action == "prepend":
        body = f"{amendment.text} {body}"
    elif amendment.action == "append":
        body = f"{body}{chr(10) if amendment.new_paragraph else ' '}{amendment.text}"
    doc.lines[start:end] = (prefix + body).split("\n")
    return rz


def apply(text: str, amendments: Amendments, heading_patterns: Sequence[str] = ()) -> str:
    """The text with every amendment applied in order, and a note under each changed paragraph."""
    doc = _Text(text, heading_patterns)
    changed: dict[str, list[Amendment]] = {}
    for amendment in amendments.amendments:
        rz = _apply_one(doc, amendment)
        if rz is not None:
            changed.setdefault(rz, []).append(amendment)

    cites = {letter.key: letter.cite for letter in amendments.letters}
    # Notes go in from the last paragraph up, so earlier line indexes stay valid.
    position = doc.paragraphs()
    for rz in sorted(changed, key=position.__getitem__, reverse=True):
        by_letter: dict[str, list[str]] = {}
        for amendment in changed[rz]:
            numbers = by_letter.setdefault(amendment.letter, [])
            if amendment.nr not in numbers:
                numbers.append(amendment.nr)
        changes = "; ".join(
            f"{cites[key]} (Nr. {', '.join(numbers)})" for key, numbers in by_letter.items()
        )
        _, end = doc.span(rz)
        doc.lines.insert(end, amendments.note.format(changes=changes))
    return "\n".join(doc.lines)
