"""Live withdrawal clearance from treatment (consumption) facts (FR-8.3)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo


@dataclass(frozen=True, slots=True)
class TreatmentFact:
    """One medicated consumption event used for withdrawal derivation."""

    occurred_at: datetime
    withdrawal_days: int


@dataclass(frozen=True, slots=True)
class WithdrawalClearance:
    """Latest clear date and whether the group is clear as of a farm-local day."""

    last_treatment_date: date | None
    clear_date: date | None
    is_clear_now: bool
    as_of_local_date: date


def _to_farm_local_date(occurred_at: datetime, *, timezone_name: str) -> date:
    """Read a timestamp as the farm-local calendar day; naive input is farm-local."""
    tz = ZoneInfo(timezone_name)
    localized = occurred_at.replace(tzinfo=tz) if occurred_at.tzinfo is None else occurred_at.astimezone(tz)
    return localized.date()


def derive_withdrawal_clearance(
    *,
    treatments: list[TreatmentFact],
    timezone_name: str,
    as_of: datetime,
) -> WithdrawalClearance:
    """Compute clearance live from ledger treatment facts (no cache).

    ``last_treatment_date`` comes from consumption timestamps, not VFD issuance.
    Clear date is the latest of (farm-local treatment date + withdrawal_days).
    """
    as_of_local = _to_farm_local_date(as_of, timezone_name=timezone_name)
    if not treatments:
        return WithdrawalClearance(
            last_treatment_date=None,
            clear_date=None,
            is_clear_now=True,
            as_of_local_date=as_of_local,
        )

    treatment_dates: list[date] = []
    clear_dates: list[date] = []
    for treatment in treatments:
        if treatment.withdrawal_days < 0:
            raise ValueError("withdrawal_days must be >= 0")
        local_date = _to_farm_local_date(treatment.occurred_at, timezone_name=timezone_name)
        treatment_dates.append(local_date)
        clear_dates.append(local_date + timedelta(days=treatment.withdrawal_days))

    last_treatment = max(treatment_dates)
    clear_date = max(clear_dates)
    return WithdrawalClearance(
        last_treatment_date=last_treatment,
        clear_date=clear_date,
        is_clear_now=as_of_local >= clear_date,
        as_of_local_date=as_of_local,
    )


def is_vfd_expiring_soon(
    *,
    valid_to: datetime,
    as_of: datetime,
    within_days: int,
) -> bool:
    """True when VFD ``valid_to`` falls in [as_of, as_of + within_days] (inclusive)."""
    if within_days < 0:
        raise ValueError("within_days must be >= 0")
    if valid_to < as_of:
        return False
    horizon = as_of + timedelta(days=within_days)
    return valid_to <= horizon
