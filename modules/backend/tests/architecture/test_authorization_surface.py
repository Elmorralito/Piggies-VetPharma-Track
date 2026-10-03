"""Architecture: site authorization must not use display-only role_codes."""

from __future__ import annotations

import ast
from pathlib import Path


def test_authorization_helpers_accept_grants_not_auth_context_role_codes() -> None:
    """Guard against reintroducing AuthContext.role_codes as an authz input."""
    path = (
        Path(__file__).resolve().parents[2]
        / "src"
        / "piggies_vetpharma_track"
        / "domain"
        / "identity"
        / "authorization.py"
    )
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
    path = (
        Path(__file__).resolve().parents[2]
        / "src"
        / "piggies_vetpharma_track"
        / "application"
        / "use_cases"
        / "search_everything.py"
    )
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr == "role_codes":
            msg = "search_everything.py must not read AuthContext.role_codes"
            raise AssertionError(msg)
    assert "list_for_user" in source
    assert "site_scope_for_kind" in source
    assert "_hits_within_scope" in source
