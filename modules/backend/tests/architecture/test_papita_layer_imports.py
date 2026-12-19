"""Papita layer boundaries (PVT-002 step 6a).

``assert_layer_imports`` has no exemption parameter, and it parses source with the
running interpreter. This repo's code uses Python 3.14 ``except`` syntax, so the
check must run on 3.14. Known leftovers are listed with a reason and must shrink;
a new outward import fails the test.
"""

from __future__ import annotations

from pathlib import Path

from papita.testing.architecture import FRAMEWORK_MODULES, HEXAGONAL_LAYERS, find_import_violations

_PACKAGE = "piggies_vetpharma_track"
_ROOT = Path(__file__).resolve().parents[2] / "src" / _PACKAGE

# (path relative to the package root, imported module) -> why it is still allowed.
_EXEMPTIONS: dict[tuple[str, str], str] = {
    (
        "application/use_cases/receipt_ai_assist_feedback.py",
        "piggies_vetpharma_track.infrastructure.persistence.models.receipt_intelligence",
    ): "use case queries the feedback ORM directly; needs a repository port",
}


def _forbidden() -> dict[str, list[str]]:
    """Same map as ``assert_layer_imports`` so exemptions stay comparable to it."""
    forbidden: dict[str, list[str]] = {}
    for index, layer in enumerate(HEXAGONAL_LAYERS):
        outer = [f"{_PACKAGE}.{name}" for name in HEXAGONAL_LAYERS[index + 1 :]]
        if index == 0:
            outer.extend(FRAMEWORK_MODULES)
            outer.extend(("papita.web", "papita.data", "papita.redis", "papita.auth"))
        forbidden[layer] = outer
    return forbidden


def test_layer_imports_match_documented_exemptions() -> None:
    violations = find_import_violations(_ROOT, _PACKAGE, _forbidden())
    found = {(str(item.path.relative_to(_ROOT)), item.module): f"{item.path}:{item.line}" for item in violations}
    unexpected = sorted(set(found) - set(_EXEMPTIONS))
    stale = sorted(set(_EXEMPTIONS) - set(found))
    assert unexpected == [], "new outward imports:\n" + "\n".join(found[key] for key in unexpected)
    assert stale == [], "exemptions no longer needed (remove them):\n" + "\n".join(map(str, stale))
    assert all(reason.strip() for reason in _EXEMPTIONS.values())
