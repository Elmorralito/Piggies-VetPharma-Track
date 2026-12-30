"""Architecture guard: mutating HTTP routes require Idempotency-Key (FR-9.1).

The app gate is ``get_idempotency_gate``, not ``papita.web.idempotency_key``.
``assert_unsafe_routes_use_dependency`` matches the dependency callable by identity,
so it stays unused until routes depend on that framework callable. This AST check
is the route-policy stand-in, including the allowlist below.
"""

from __future__ import annotations

import ast
from pathlib import Path

ROUTERS_ROOT = (
    Path(__file__).resolve().parents[2] / "src" / "piggies_vetpharma_track" / "presentation" / "api" / "routers"
)

# State-changing methods that must wire get_idempotency_gate.
MUTATING_DECORATORS = frozenset({"post", "put", "patch", "delete"})

# Endpoints that intentionally skip Idempotency-Key.
ALLOWLIST: frozenset[tuple[str, str]] = frozenset(
    {
        ("auth.py", "issue_token"),  # POST /api/v1/auth/token — proof, no tenant yet
        ("auth.py", "exchange_cognito_identity"),  # POST /api/v1/auth/cognito/exchange
        ("auth.py", "start_cognito_authorize"),  # POST /api/v1/auth/cognito/authorize — Hosted UI URL
        ("auth.py", "complete_cognito_code"),  # POST /api/v1/auth/cognito/callback — PKCE code
        ("auth.py", "start_oauth"),  # POST /api/v1/auth/oauth/authorize
        ("auth.py", "complete_oauth"),  # POST /api/v1/auth/oauth/callback
        ("auth.py", "select_oauth_tenant"),  # POST /api/v1/auth/oauth/select-tenant
        ("auth.py", "logout"),  # POST /api/v1/auth/logout — naturally idempotent session revoke
        # Selection-ticket join request — no tenant JWT; gate needs AuthContext.
        ("access_requests.py", "create_tenant_access_request"),
        ("authorization.py", "authorize_approval"),  # read-only probe
        ("authorization.py", "authorize_dispatch"),  # read-only probe
    }
)


def _decorator_methods(decorator: ast.AST) -> set[str]:
    """Return HTTP methods named by a FastAPI route decorator, if any."""
    call = decorator
    if isinstance(decorator, ast.Call):
        call = decorator.func
    names: set[str] = set()
    if isinstance(call, ast.Attribute) and call.attr in MUTATING_DECORATORS:
        names.add(call.attr)
    return names


def _uses_idempotency_gate(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    for arg in fn.args.args + fn.args.kwonlyargs:
        if arg.annotation is None:
            continue
        text = ast.unparse(arg.annotation)
        if "get_idempotency_gate" in text or "IdempotencyGate" in text:
            return True
    return False


def _find_offenders_in_tree(
    tree: ast.AST,
    *,
    router_name: str,
    allowlist: frozenset[tuple[str, str]] = ALLOWLIST,
) -> list[str]:
    offenders: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        mutating: set[str] = set()
        for decorator in node.decorator_list:
            mutating |= _decorator_methods(decorator)
        if not mutating:
            continue
        if (router_name, node.name) in allowlist:
            continue
        if not _uses_idempotency_gate(node):
            offenders.append(f"{router_name}:{node.name}")
    return offenders


def test_mutating_routes_require_idempotency_gate() -> None:
    offenders: list[str] = []
    for path in sorted(ROUTERS_ROOT.glob("*.py")):
        if path.name == "__init__.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        offenders.extend(_find_offenders_in_tree(tree, router_name=path.name))
    assert offenders == [], "mutating routes missing get_idempotency_gate / IdempotencyGate: " + ", ".join(offenders)


def test_async_mutating_routes_are_checked_by_guard() -> None:
    sample = ast.parse(
        """
@router.post("/missing")
async def create_without_gate() -> None:
    pass

@router.delete("/guarded")
async def delete_with_gate(gate: Annotated[IdempotencyGate, Depends(get_idempotency_gate)]) -> None:
    pass
""",
    )
    assert _find_offenders_in_tree(sample, router_name="sample.py") == ["sample.py:create_without_gate"]
