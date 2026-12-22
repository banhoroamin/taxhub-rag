"""Generated reports and the reading somebody wrote into them."""

from __future__ import annotations

from pathlib import Path

from rag.eval.report import write_report


def test_a_first_report_is_written_as_it_is(tmp_path: Path) -> None:
    write_report(tmp_path / "r.md", "# T\n\ntable\n")
    assert (tmp_path / "r.md").read_text(encoding="utf-8") == "# T\n\ntable\n"


def test_the_reading_written_by_hand_survives_a_second_run(tmp_path: Path) -> None:
    path = tmp_path / "r.md"
    write_report(path, "# T\n\nold table\n")
    path.write_text(path.read_text(encoding="utf-8") + "\n## Reading\n\nBy hand: §.\n", "utf-8")
    write_report(path, "# T\n\nnew table\n")
    assert path.read_text(encoding="utf-8") == "# T\n\nnew table\n\n## Reading\n\nBy hand: §.\n"
