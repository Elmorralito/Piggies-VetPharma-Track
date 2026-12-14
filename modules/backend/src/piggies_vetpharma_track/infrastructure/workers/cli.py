"""Process entrypoints for Docker/K8s worker containers."""

from __future__ import annotations

import argparse
import logging
import os
import signal
import sys
import time
from collections.abc import Callable

from sqlalchemy.orm import Session, sessionmaker

from piggies_vetpharma_track.infrastructure.config.settings import Settings, get_settings
from piggies_vetpharma_track.infrastructure.persistence.session import (
    build_session_factory,
    build_sync_engine,
)
from piggies_vetpharma_track.infrastructure.workers.lot_expiry_scan import (
    run_lot_expiry_scan_all_tenants,
)
from piggies_vetpharma_track.infrastructure.workers.outbox_relay import (
    run_outbox_relay_all_tenants,
)
from piggies_vetpharma_track.infrastructure.workers.receipt_extraction import (
    run_receipt_extraction_all_tenants,
)
from piggies_vetpharma_track.infrastructure.workers.reorder_policy_eval import (
    run_reorder_policy_eval_all_tenants,
)
from piggies_vetpharma_track.infrastructure.workers.stock_projector import (
    run_stock_projector_all_tenants,
)
from piggies_vetpharma_track.infrastructure.workers.vfd_expiry_scan import (
    run_vfd_expiry_scan_all_tenants,
)

logger = logging.getLogger(__name__)

# Mutable stop flag so signal handlers avoid a module-level ``global`` assignment.
_STOP: dict[str, bool] = {"value": False}


def _handle_stop(signum: int, _frame: object) -> None:
    logger.info("received signal %s; stopping after current cycle", signum)
    _STOP["value"] = True


def _poll_seconds(env_name: str, default: float) -> float:
    raw = os.environ.get(env_name, "").strip()
    if not raw:
        return default
    return max(0.1, float(raw))


def _run_loop(*, name: str, once: bool, interval_seconds: float, tick: Callable[[], None]) -> int:
    signal.signal(signal.SIGTERM, _handle_stop)
    signal.signal(signal.SIGINT, _handle_stop)
    while not _STOP["value"]:
        started = time.perf_counter()
        try:
            tick()
        except Exception:  # noqa: BLE001 — keep looping workers alive across transient failures
            logger.exception("%s cycle failed", name)
            if once:
                return 1
        if once or _STOP["value"]:
            break
        elapsed = time.perf_counter() - started
        time.sleep(max(0.0, interval_seconds - elapsed))
    return 0


def _session_factory(settings: Settings) -> sessionmaker[Session]:
    return build_session_factory(build_sync_engine(settings))


def run_outbox(*, once: bool) -> int:
    """function run_outbox."""
    settings = get_settings()
    factory = _session_factory(settings)
    interval = _poll_seconds("OUTBOX_RELAY_POLL_SECONDS", 2.0)
    from piggies_vetpharma_track.infrastructure.auth.cognito_admin import build_cognito_admin
    from piggies_vetpharma_track.infrastructure.workers.platform_identity_sink import (
        compose_outbox_sink,
    )

    sink = compose_outbox_sink(
        session_factory=factory,
        cognito_admin=build_cognito_admin(
            issuer_url=settings.cognito_issuer_url,
            user_pool_id=settings.cognito_user_pool_id,
            access_key_id=settings.cognito_admin_access_key_id,
            secret_access_key=settings.cognito_admin_secret_access_key.get_secret_value(),
        ),
        invite_tenant_slugs=settings.cognito_invite_allowed_slugs(),
    )

    def tick() -> None:
        outcomes = run_outbox_relay_all_tenants(session_factory=factory, sink=sink)
        claimed = sum(o.claimed for o in outcomes)
        published = sum(o.published for o in outcomes)
        failed = sum(o.failed for o in outcomes)
        if claimed or failed:
            logger.info(
                "outbox relay claimed=%s published=%s failed=%s tenants=%s",
                claimed,
                published,
                failed,
                len(outcomes),
            )

    return _run_loop(name="outbox", once=once, interval_seconds=interval, tick=tick)


def run_projector(*, once: bool) -> int:
    """function run_projector."""
    settings = get_settings()
    factory = _session_factory(settings)
    interval = _poll_seconds("PROJECTOR_POLL_SECONDS", 2.0)

    def tick() -> None:
        outcomes = run_stock_projector_all_tenants(session_factory=factory)
        processed = sum(o.processed for o in outcomes)
        if processed:
            logger.info("stock projector processed=%s tenants=%s", processed, len(outcomes))

    return _run_loop(name="projector", once=once, interval_seconds=interval, tick=tick)


def run_scans(*, once: bool) -> int:
    """function run_scans."""
    settings = get_settings()
    factory = _session_factory(settings)
    # Default: hourly; CronJob deployments should pass --once.
    interval = _poll_seconds(
        "WORKER_SCANS_INTERVAL_SECONDS",
        float(settings.lot_expiry_scan_interval_seconds),
    )

    def tick() -> None:
        lot = run_lot_expiry_scan_all_tenants(
            session_factory=factory,
            interval_seconds=settings.lot_expiry_scan_interval_seconds,
        )
        vfd = run_vfd_expiry_scan_all_tenants(
            session_factory=factory,
            interval_seconds=settings.vfd_expiry_scan_interval_seconds,
        )
        reorder = run_reorder_policy_eval_all_tenants(
            session_factory=factory,
            interval_seconds=settings.reorder_policy_eval_interval_seconds,
        )
        logger.info(
            "scans complete lot=%s vfd=%s reorder=%s",
            len(lot),
            len(vfd),
            len(reorder),
        )

    return _run_loop(name="scans", once=once, interval_seconds=interval, tick=tick)


def run_receipt_extract(*, once: bool) -> int:
    """Read queued supplier PDFs. Does not post stock."""
    settings = get_settings()
    factory = _session_factory(settings)
    interval = _poll_seconds("RECEIPT_EXTRACT_POLL_SECONDS", 2.0)

    def tick() -> None:
        processed = run_receipt_extraction_all_tenants(session_factory=factory)
        if processed:
            logger.info("receipt extraction cycle processed=%s", processed)

    return _run_loop(name="receipt-extract", once=once, interval_seconds=interval, tick=tick)


def run_orchestrator_heavy(*, once: bool) -> int:
    """Hatchet worker for PDF/OCR (and later Insights). Ignores ``--once``."""
    del once
    from piggies_vetpharma_track.infrastructure.orchestrator.receipt_extract import (
        run_orchestrator_heavy_worker,
    )

    settings = get_settings()
    return run_orchestrator_heavy_worker(slots=settings.orchestrator_heavy_worker_slots)


def run_orchestrator_realtime(*, once: bool) -> int:
    """Hatchet worker for cron scans + outbox/projector (#173/#174). Ignores ``--once``."""
    del once
    from piggies_vetpharma_track.infrastructure.orchestrator.realtime import (
        run_orchestrator_realtime_worker,
    )

    settings = get_settings()
    return run_orchestrator_realtime_worker(slots=settings.orchestrator_realtime_worker_slots)


def main(argv: list[str] | None = None) -> int:
    """function main."""
    logging.basicConfig(
        level=os.environ.get("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    parser = argparse.ArgumentParser(description="VetPharma Track background workers")
    parser.add_argument(
        "role",
        choices=(
            "outbox",
            "projector",
            "scans",
            "receipt-extract",
            "orchestrator-heavy",
            "orchestrator-realtime",
        ),
        help="Worker role to run",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Run a single cycle and exit (useful for CronJobs)",
    )
    args = parser.parse_args(argv)
    runners = {
        "outbox": run_outbox,
        "projector": run_projector,
        "scans": run_scans,
        "receipt-extract": run_receipt_extract,
        "orchestrator-heavy": run_orchestrator_heavy,
        "orchestrator-realtime": run_orchestrator_realtime,
    }
    return runners[args.role](once=args.once)


if __name__ == "__main__":
    sys.exit(main())
