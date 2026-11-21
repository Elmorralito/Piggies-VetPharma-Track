"""Architecture guard: Alembic revision IDs must fit alembic_version.version_num."""

from __future__ import annotations

import ast
from pathlib import Path

VERSIONS_ROOT = Path(__file__).resolve().parents[2] / "alembic" / "versions"
PRE_0099_MAX_LEN = 32
POST_0099_MAX_LEN = 64


def _extract_revision(path: Path) -> str:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if (
                    isinstance(target, ast.Name)
                    and target.id == "revision"
                    and isinstance(node.value, ast.Constant)
                    and isinstance(node.value.value, str)
                ):
                    return node.value.value
        if (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == "revision"
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        ):
            return node.value.value
    msg = f"Missing string `revision` assignment in {path.name}"
    raise AssertionError(msg)


def test_alembic_revision_ids_are_unique_and_fit_version_num_column() -> None:
    files = sorted(p for p in VERSIONS_ROOT.glob("*.py") if p.name != "__init__.py")
    assert files, f"No Alembic migrations found in {VERSIONS_ROOT}"

    seen: dict[str, str] = {}
    too_long: list[str] = []
    for path in files:
        rev = _extract_revision(path)
        assert rev, f"Empty revision in {path.name}"
        assert rev not in seen, f"Duplicate Alembic revision {rev!r} in {path.name} and {seen[rev]}"
        seen[rev] = path.name

        prefix = rev.split("_", 1)[0]
        limit = PRE_0099_MAX_LEN if (prefix.isdigit() and int(prefix) <= 99) else POST_0099_MAX_LEN
        if len(rev) > limit:
            too_long.append(f"{path.name}: len({rev!r})={len(rev)} > {limit}")

    assert too_long == [], "Alembic revision IDs exceed column width: " + ", ".join(too_long)
