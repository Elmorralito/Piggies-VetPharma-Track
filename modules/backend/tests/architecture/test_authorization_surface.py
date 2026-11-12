"""Architecture: site authorization must not use display-only role_codes."""

from __future__ import annotations

import ast
from pathlib import Path

_SRC = Path(__file__).resolve().parents[2] / "src" / "piggies_vetpharma_track"


def _assert_no_role_codes_attr(path: Path, *, label: str) -> None:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr == "role_codes":
            msg = f"{label} must not read AuthContext.role_codes"
            raise AssertionError(msg)


def test_authorization_helpers_accept_grants_not_auth_context_role_codes() -> None:
    """Guard against reintroducing AuthContext.role_codes as an authz input."""
    path = _SRC / "domain" / "identity" / "authorization.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name.startswith(("has_", "assert_")):
            arg_names = [arg.arg for arg in node.args.args]
            assert "context" not in arg_names, f"{node.name} must not take AuthContext"
            assert "grants" in arg_names, f"{node.name} must authorize from grants"
        if isinstance(node, ast.Attribute) and node.attr == "role_codes":
            msg = "authorization.py must not read AuthContext.role_codes"
            raise AssertionError(msg)


def test_search_everything_uses_live_grants_not_jwt_role_codes() -> None:
    """Unified search must authorize from reloaded grants, never JWT role_codes."""
    path = _SRC / "application" / "use_cases" / "search_everything.py"
    source = path.read_text(encoding="utf-8")
    _assert_no_role_codes_attr(path, label="search_everything.py")
    assert "list_for_user" in source
    assert "site_scope_for_kind" in source
    assert "_hits_within_scope" in source


def test_insights_access_uses_live_grants_not_jwt_role_codes() -> None:
    """Insights / Balance horizon (#146) must resolve from DB grants, never JWT role_codes."""
    access = _SRC / "application" / "use_cases" / "insights_access.py"
    source = access.read_text(encoding="utf-8")
    _assert_no_role_codes_attr(access, label="insights_access.py")
    assert "list_for_user" in source
    assert "stored_permissions" in source
    assert "resolve_scope" in source
    assert "def resolve_balance" in source
    for relative in (
        Path("domain/insights/scope.py"),
        Path("domain/insights/capability.py"),
    ):
        _assert_no_role_codes_attr(_SRC / relative, label=relative.as_posix())
