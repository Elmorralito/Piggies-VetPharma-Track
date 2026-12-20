"""Papita jobs facade for Hatchet settings, adapter, and cron concurrency."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from typing import Any
from uuid import UUID

from papita.jobs import HatchetAdapter, HatchetSettings, InvalidJobInputError
from pydantic import BaseModel, ConfigDict

_CLUSTER_LOCAL_HOST = re.compile(r"^[a-z0-9-]+(?:\.[a-z0-9-]+)*\.svc(?:\.cluster\.local)?$")
_HOST_PORT = re.compile(r"^(?P<host>[A-Za-z0-9.-]+|\[[0-9A-Fa-f:]+\]):(?P<port>[0-9]{1,5})$")


class CronTaskInput(BaseModel):
    """Empty input model for scheduled Hatchet cron tasks (hatchet-sdk v2+)."""

    model_config = ConfigDict(frozen=True, extra="ignore")


def require_uuid_str(value: Any, *, task_name: str, field_name: str) -> str:
    """Validate that ``value`` is a UUID string, raising ``InvalidJobInputError`` otherwise."""
    try:
        return str(UUID(str(value)))
    except TypeError, ValueError:
        raise InvalidJobInputError(f"{task_name} requires UUID {field_name}") from None


def _env_value(env: Mapping[str, str], primary: str, fallback: str | None = None) -> str | None:
    raw = env.get(primary, "").strip()
    if raw:
        return raw
    if fallback is not None:
        legacy = env.get(fallback, "").strip()
        if legacy:
            return legacy
    return None


def _is_cluster_local_host_port(host_port: str | None) -> bool:
    if not host_port:
        return False
    match = _HOST_PORT.fullmatch(host_port)
    if match is None or not 1 <= int(match["port"]) <= 65535:
        return False
    host = match["host"].strip("[]").rstrip(".").lower()
    return bool(_CLUSTER_LOCAL_HOST.fullmatch(host))


def _parse_bool(raw: str) -> bool:
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def build_hatchet_settings(
    *,
    environ: Mapping[str, str] | None = None,
    worker_slots: int | None = None,
) -> HatchetSettings:
    """Build validated ``HatchetSettings`` from ``PAPITA_HATCHET_*`` with legacy fallback.

    Prefers ``PAPITA_HATCHET_*`` variables. Falls back to ``HATCHET_CLIENT_*`` so existing
    Helm secrets and Compose environments stay compatible while enforcing every
    ``HatchetSettings`` TLS and host invariant.
    """
    env = os.environ if environ is None else environ
    kwargs: dict[str, Any] = {}

    for field, primary, fallback in (
        ("token", "PAPITA_HATCHET_TOKEN", "HATCHET_CLIENT_TOKEN"),
        ("host_port", "PAPITA_HATCHET_HOST_PORT", "HATCHET_CLIENT_HOST_PORT"),
        ("server_url", "PAPITA_HATCHET_SERVER_URL", "HATCHET_CLIENT_SERVER_URL"),
        ("namespace", "PAPITA_HATCHET_NAMESPACE", "HATCHET_CLIENT_NAMESPACE"),
        ("tls_strategy", "PAPITA_HATCHET_TLS_STRATEGY", "HATCHET_CLIENT_TLS_STRATEGY"),
        ("tls_root_ca_file", "PAPITA_HATCHET_TLS_ROOT_CA_FILE", "HATCHET_CLIENT_TLS_ROOT_CA"),
        ("tls_cert_file", "PAPITA_HATCHET_TLS_CERT_FILE", "HATCHET_CLIENT_TLS_CERT_FILE"),
        ("tls_key_file", "PAPITA_HATCHET_TLS_KEY_FILE", "HATCHET_CLIENT_TLS_KEY_FILE"),
        ("tls_server_name", "PAPITA_HATCHET_TLS_SERVER_NAME", "HATCHET_CLIENT_TLS_SERVER_NAME"),
    ):
        value = _env_value(env, primary, fallback)
        if value is not None:
            kwargs[field] = value

    explicit_plaintext = _env_value(env, "PAPITA_HATCHET_ALLOW_CLUSTER_PLAINTEXT")
    if explicit_plaintext is not None:
        kwargs["allow_cluster_plaintext"] = _parse_bool(explicit_plaintext)
    elif kwargs.get("tls_strategy") == "none" and _is_cluster_local_host_port(kwargs.get("host_port")):
        kwargs["allow_cluster_plaintext"] = True

    if worker_slots is not None:
        kwargs["worker_slots"] = worker_slots
    else:
        slots_raw = _env_value(env, "PAPITA_HATCHET_WORKER_SLOTS")
        if slots_raw is not None:
            kwargs["worker_slots"] = int(slots_raw)

    return HatchetSettings(**kwargs)


def build_hatchet_adapter(
    *,
    settings: HatchetSettings | None = None,
    environ: Mapping[str, str] | None = None,
    worker_slots: int | None = None,
    client: Any | None = None,
    sdk: Any | None = None,
) -> HatchetAdapter:
    """Create a ``HatchetAdapter`` using validated ``HatchetSettings`` (or an injected client)."""
    if client is not None and settings is None:
        return HatchetAdapter(client=client, sdk=sdk)
    resolved = settings if settings is not None else build_hatchet_settings(environ=environ, worker_slots=worker_slots)
    return HatchetAdapter(resolved, client=client, sdk=sdk)


def singleton_cron_concurrency(
    hatchet: HatchetAdapter,
    *,
    strategy: str = "CANCEL_NEWEST",
) -> Any:
    """Return a single-flight ``ConcurrencyStrategy`` for cross-tenant cron tasks."""
    return hatchet.sdk.ConcurrencyStrategy(
        expression="'constant'",
        max_runs=1,
        strategy=strategy,
    )
