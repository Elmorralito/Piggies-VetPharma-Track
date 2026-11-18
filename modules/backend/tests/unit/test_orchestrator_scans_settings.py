"""Cron defaults for orchestrator scan / relay offload (#173 / #174)."""

from __future__ import annotations

from piggies_vetpharma_track.infrastructure.config.settings import Settings
from piggies_vetpharma_track.infrastructure.orchestrator.scans import _outcome_counts


def test_scan_and_relay_cron_defaults_match_legacy_intervals() -> None:
    fields = Settings.model_fields
    assert fields["lot_expiry_scan_cron"].default == "0 * * * *"
    assert fields["vfd_expiry_scan_cron"].default == "5 * * * *"
    assert fields["reorder_policy_eval_cron"].default == "0 6 * * *"
    assert fields["outbox_relay_cron"].default == "*/60 * * * * *"
    assert fields["stock_projector_cron"].default == "*/60 * * * * *"
    assert fields["receipt_extract_reconcile_cron"].default == "*/5 * * * *"
    assert fields["orchestrator_realtime_worker_slots"].default == 2


def test_outcome_counts_tally_failures() -> None:
    class _O:
        def __init__(self, status: str) -> None:
            self.status = status

    assert _outcome_counts([_O("ok"), _O("failed"), _O("ok")]) == {
        "tenants": 3,
        "failed": 1,
    }
