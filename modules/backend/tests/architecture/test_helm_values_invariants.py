"""Architecture guard: Helm overlays with Hatchet enabled must keep legacy workers disabled."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

HELM_DIR = Path(__file__).resolve().parents[4] / "deploy" / "helm" / "piggies-vetpharma"


def _load_yaml(path: Path) -> dict[str, Any]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict), f"Expected mapping in {path}"
    return data


def test_hatchet_overlays_keep_legacy_pollers_disabled() -> None:
    base = _load_yaml(HELM_DIR / "values.yaml")
    assert base["workerOutbox"]["enabled"] is False
    for role in ("projector", "scans", "receiptExtract"):
        assert base["workers"][role]["enabled"] is False

    for overlay_name in ("values.public.yaml", "values.preprod.yaml"):
        overlay = _load_yaml(HELM_DIR / overlay_name)
        orch = overlay.get("orchestrator", {})
        assert orch.get("heavy", {}).get("enabled") is True, f"{overlay_name} must enable orchestrator.heavy"
        assert orch.get("realtime", {}).get("enabled") is True, f"{overlay_name} must enable orchestrator.realtime"
        assert overlay.get("workerOutbox", {}).get("enabled", False) is False, (
            f"{overlay_name} must not enable legacy workerOutbox alongside orchestrator.realtime"
        )
        workers = overlay.get("workers", {})
        for role in ("projector", "scans", "receiptExtract"):
            assert workers.get(role, {}).get("enabled", False) is False, (
                f"{overlay_name} must not enable legacy workers.{role} alongside Hatchet orchestrator"
            )


def test_gitops_image_overlays_pin_explicit_tags() -> None:
    for overlay_name in ("values.prod.image.yaml", "values.preprod.image.yaml"):
        overlay = _load_yaml(HELM_DIR / overlay_name)
        for component in ("backend", "frontend"):
            tag = overlay.get(component, {}).get("image", {}).get("tag")
            assert isinstance(tag, str) and tag.strip(), f"{overlay_name} must set {component}.image.tag"
            if overlay_name == "values.preprod.image.yaml":
                assert tag != "latest", f"{overlay_name} must not use mutable 'latest' tag for {component}"
        assert "workerOutbox" not in overlay and "workers" not in overlay, (
            f"{overlay_name} must only pin image tags, not override worker flags"
        )


def test_public_overlay_enforces_prod_ha_and_pdb() -> None:
    public = _load_yaml(HELM_DIR / "values.public.yaml")
    frontend = public.get("frontend", {})
    assert frontend.get("replicas", 0) >= 2, "values.public.yaml must run at least 2 frontend replicas"
    pdb = frontend.get("podDisruptionBudget", {})
    assert pdb.get("enabled") is True, "values.public.yaml must enable frontend.podDisruptionBudget"
    assert pdb.get("minAvailable", 0) >= 1, "values.public.yaml must set frontend PDB minAvailable >= 1"
    backend = public.get("backend", {})
    assert backend.get("replicas", 0) >= 2, "values.public.yaml must pin backend.replicas >= 2 for Argo CD"
