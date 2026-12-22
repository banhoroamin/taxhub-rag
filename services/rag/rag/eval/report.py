"""Writing a generated report without losing what a person added to it."""

from __future__ import annotations

from pathlib import Path

READING = "\n## Reading\n"
"""Everything from this heading on is written by hand."""


def write_report(path: Path, generated: str) -> None:
    """Replace the generated part of a report; keep the reading below it, if there is one."""
    old = path.read_text(encoding="utf-8") if path.is_file() else ""
    _, heading, reading = old.partition(READING)
    path.write_text(generated + heading + reading, encoding="utf-8")
