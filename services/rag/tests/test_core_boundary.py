"""ADR 0007: the core never imports a domain pack.

Packs are data read at startup. A static import of ``domains`` anywhere under ``rag/`` would let
tax knowledge leak into the core, so it fails the build.
"""

from __future__ import annotations

import ast
from pathlib import Path

CORE = Path(__file__).resolve().parents[1] / "rag"


def _imported_modules(path: Path) -> set[str]:
    modules: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
    return modules


def test_core_does_not_import_domain_packs() -> None:
    offenders = [
        f"{path.relative_to(CORE.parent)}: {module}"
        for path in sorted(CORE.rglob("*.py"))
        for module in _imported_modules(path)
        if module == "domains" or module.startswith("domains.")
    ]
    assert not offenders, offenders


def test_workers_run_without_this_repository() -> None:
    """They are copied alone to the compute machine, where ``rag`` does not exist (ADR 0012)."""
    workers = sorted([*CORE.rglob("worker.py"), *CORE.rglob("server.py")])
    assert [path.parent.name for path in workers] == ["embed", "models", "rerank", "rewrite"]
    for path in workers:
        imported = _imported_modules(path)
        assert not [m for m in imported if m == "rag" or m.startswith("rag.")], path
