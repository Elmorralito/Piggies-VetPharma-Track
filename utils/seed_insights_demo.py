#!/usr/bin/env python3
# ruff: noqa: E501
# pylint: disable=line-too-long,too-many-instance-attributes,too-many-lines,too-many-locals,too-many-arguments,too-many-positional-arguments
"""Seed a wide, deterministic demo dataset for the Insights dashboards.

Simulates ~14 months of day-by-day operations for a multi-site pig operation so
every dashboard has something to show:

* 5 sites (two time zones), 3 barns each, with storage bins and barn bins.
* 10 suppliers invoicing in USD, COP, EUR, and MXN, with different lead times,
  reliability, and price levels.
* 40 products across medical, supply, and feed-ingredient classes. Each product
  follows a behaviour profile so dashboards have clear stories: steady, seasonal,
  hot (consumption spike), overbought, near stock-out, dormant, erratic, or new.
* Purchase orders (confirmed, partial, short-shipped, late, cancelled, still open),
  receipts with invoice price variance, FEFO consumption, expiry write-offs,
  damage/cold-chain waste, count adjustments, and site-to-site rebalancing.
* Demo users covering every scope case (director on all sites, per-site managers,
  an approver, a vet, a buyer, and a user with no grants).

Same ``--seed`` gives the same data. Create the tenant first::

    DATABASE_URL=postgresql+psycopg://piggies:piggies@localhost:5432/piggies \\
      python3 utils/bootstrap_tenant.py --slug insights-demo --name "Insights Demo" \\
      --admin-email admin@insights-demo.test --admin-password local-dev-password

    DATABASE_URL=... python3 utils/seed_insights_demo.py --slug insights-demo

The script refuses to run twice on a tenant that already has a catalog. To start
over, run it with ``--reset`` (deletes that tenant only), then bootstrap again.
"""

from __future__ import annotations

import argparse
import math
import os
import random
import sys
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection

_BACKEND_SRC = Path(__file__).resolve().parents[1] / "modules" / "backend" / "src"
if str(_BACKEND_SRC) not in sys.path:
    sys.path.insert(0, str(_BACKEND_SRC))

# App imports need the backend src on sys.path (see above).
from piggies_vetpharma_track.infrastructure.auth.argon2_password_hasher import (  # noqa: E402  # pylint: disable=wrong-import-position
    Argon2PasswordHasher,
)

DEFAULT_PASSWORD = "local-dev-password"
WARMUP_DAYS = 45
HISTORY_DAYS = 365
FX: dict[str, float] = {"USD": 1.0, "COP": 4100.0, "EUR": 0.92, "MXN": 17.5}


def _uid() -> uuid.UUID:
    return uuid.uuid4()


def _q(value: float | Decimal, places: int) -> Decimal:
    return Decimal(str(value)).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


# --------------------------------------------------------------------------------------
# Specs
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class SiteSpec:
    code: str
    name: str
    tz: str
    country: str
    weight: float
    barns: tuple[str, ...]
    stocks: frozenset[str]  # item classes held here


@dataclass(frozen=True)
class SupplierSpec:
    key: str
    name: str
    currency: str
    lead_days: int
    lead_sigma: float
    late_p: float
    price_factor: float
    industry: str


@dataclass(frozen=True)
class ItemSpec:  # pylint: disable=too-many-instance-attributes
    key: str
    name: str
    item_class: str
    uom: str
    price_usd: float
    shelf_days: int | None
    daily_use: float  # per site at weight 1.0
    profile: str
    suppliers: tuple[tuple[str, float], ...]  # (supplier key, share of orders)
    presentation: str
    medical: tuple[bool, int, str, str] | None = None  # vfd, withdrawal days, storage, active ingredient
    sites: frozenset[str] | None = None  # restrict to these site codes


ALL_CLASSES = frozenset({"medical_product", "supply", "feed_ingredient"})
SITES: tuple[SiteSpec, ...] = (
    SiteSpec(
        "HQ",
        "Oficina Central y Clínica",
        "America/Bogota",
        "CO",
        0.18,
        ("Clínica", "Cuarentena", "Bodega"),
        frozenset({"medical_product", "supply"}),
    ),
    SiteSpec("NORTE", "Granja Norte", "America/Bogota", "CO", 1.0, ("Maternidad", "Destete", "Engorde"), ALL_CLASSES),
    SiteSpec("SUR", "Granja Sur", "America/Bogota", "CO", 1.3, ("Cría", "Engorde A", "Engorde B"), ALL_CLASSES),
    SiteSpec(
        "PLANTA",
        "Planta de Alimento",
        "America/Bogota",
        "CO",
        0.9,
        ("Silos", "Premezclas", "Despacho"),
        frozenset({"feed_ingredient", "supply"}),
    ),
    SiteSpec(
        "JALISCO",
        "Unidad Jalisco",
        "America/Mexico_City",
        "MX",
        0.7,
        ("Gestación", "Lactancia", "Engorde"),
        ALL_CLASSES,
    ),
)

SUPPLIERS: tuple[SupplierSpec, ...] = (
    SupplierSpec("VETSUR", "VetSur Distribuciones", "USD", 5, 0.20, 0.06, 1.00, "Veterinary distribution"),
    SupplierSpec("FARMAGRO", "FarmaAgro Colombia", "COP", 7, 0.45, 0.28, 0.94, "Veterinary distribution"),
    SupplierSpec("BIOVALLE", "Biológicos del Valle", "USD", 9, 0.25, 0.10, 1.02, "Biologics and vaccines"),
    SupplierSpec("NUTRIMIX", "Nutrimix Alimentos", "USD", 4, 0.20, 0.05, 1.00, "Feed ingredients"),
    SupplierSpec("GRANOS", "Granos y Cereales del Caribe", "COP", 6, 0.35, 0.18, 0.92, "Grain and commodities"),
    SupplierSpec("NUTRIPRO", "Aditivos Nutri-Pro", "EUR", 21, 0.40, 0.22, 1.08, "Feed additives"),
    SupplierSpec("EXPRESS", "Insumos Pecuarios Express", "USD", 3, 0.15, 0.04, 1.13, "Farm supplies"),
    SupplierSpec("EUROVET", "EuroVet Imports", "EUR", 18, 0.30, 0.15, 1.10, "Imported biologics"),
    SupplierSpec("AGROQUIM", "Agroquímicos Bogotá", "COP", 5, 0.25, 0.09, 0.97, "Disinfection and hygiene"),
    SupplierSpec("JALAGRO", "Distribuidora Jalisco Agro", "MXN", 6, 0.30, 0.12, 0.99, "Regional supplier"),
)

MED, SUP, FEED = "medical_product", "supply", "feed_ingredient"
_VET = (("VETSUR", 0.55), ("FARMAGRO", 0.35), ("EXPRESS", 0.10))
_BIO = (("BIOVALLE", 0.60), ("EUROVET", 0.30), ("VETSUR", 0.10))
_FEED = (("NUTRIMIX", 0.60), ("GRANOS", 0.30), ("NUTRIPRO", 0.10))
_ADD = (("NUTRIPRO", 0.55), ("NUTRIMIX", 0.45))
_SUPPLY = (("EXPRESS", 0.45), ("VETSUR", 0.35), ("JALAGRO", 0.20))
_HYG = (("AGROQUIM", 0.70), ("EXPRESS", 0.30))
_REFR = "refrigerated"
_AMB = "ambient"

ITEMS: tuple[ItemSpec, ...] = (
    # Medical
    ItemSpec(
        "AMOXI100",
        "Amoxicilina 100 mg/mL inyectable",
        MED,
        "ea",
        18.5,
        700,
        0.6,
        "steady",
        _VET,
        "frasco 100 mL",
        (True, 28, _AMB, "Amoxicillin"),
    ),
    ItemSpec(
        "OXYTLA200",
        "Oxitetraciclina LA 200 mg/mL",
        MED,
        "ea",
        22.0,
        720,
        0.5,
        "seasonal",
        _VET,
        "frasco 100 mL",
        (True, 28, _AMB, "Oxytetracycline"),
    ),
    ItemSpec(
        "CEFTIO50",
        "Ceftiofur 50 mg/mL",
        MED,
        "ea",
        64.0,
        600,
        0.15,
        "steady",
        _VET,
        "frasco 100 mL",
        (True, 14, _AMB, "Ceftiofur"),
    ),
    ItemSpec(
        "TILMI300",
        "Tilmicosina 300 mg/mL",
        MED,
        "ea",
        95.0,
        540,
        0.08,
        "dormant",
        _VET,
        "frasco 100 mL",
        (True, 35, _AMB, "Tilmicosin"),
    ),
    ItemSpec(
        "IVERM1",
        "Ivermectina 1%",
        MED,
        "ea",
        14.0,
        720,
        0.3,
        "overbought",
        _VET,
        "frasco 500 mL",
        (False, 21, _AMB, "Ivermectin"),
    ),
    ItemSpec(
        "FLUNIX",
        "Flunixin meglumina",
        MED,
        "ea",
        17.0,
        700,
        0.25,
        "steady",
        _VET,
        "frasco 100 mL",
        (False, 12, _AMB, "Flunixin"),
    ),
    ItemSpec(
        "VACPCV2",
        "Vacuna PCV2 (50 dosis)",
        MED,
        "ea",
        85.0,
        240,
        0.5,
        "steady",
        _BIO,
        "frasco 50 dosis",
        (False, 0, _REFR, "PCV2 antigen"),
    ),
    ItemSpec(
        "VACMYCO",
        "Vacuna Mycoplasma (50 dosis)",
        MED,
        "ea",
        70.0,
        210,
        0.4,
        "hot",
        _BIO,
        "frasco 50 dosis",
        (False, 0, _REFR, "M. hyopneumoniae"),
    ),
    ItemSpec(
        "VACPRRS",
        "Vacuna PRRS (50 dosis)",
        MED,
        "ea",
        120.0,
        180,
        0.2,
        "overbought",
        _BIO,
        "frasco 50 dosis",
        (False, 0, _REFR, "PRRS virus"),
    ),
    ItemSpec(
        "VACPARVO",
        "Vacuna Parvovirus/Erisipela",
        MED,
        "ea",
        55.0,
        300,
        0.3,
        "steady",
        _BIO,
        "frasco 50 dosis",
        (False, 0, _REFR, "Parvovirus"),
    ),
    ItemSpec(
        "VITADE",
        "Vitamina AD3E inyectable",
        MED,
        "ea",
        12.0,
        540,
        0.35,
        "steady",
        _VET,
        "frasco 100 mL",
        (False, 0, _AMB, "Vitamins A D3 E"),
    ),
    ItemSpec(
        "IRONDEX",
        "Hierro dextrano 200 mg/mL",
        MED,
        "ea",
        9.5,
        720,
        0.7,
        "seasonal",
        _VET,
        "frasco 100 mL",
        (False, 0, _AMB, "Iron dextran"),
    ),
    ItemSpec(
        "OXYTOC",
        "Oxitocina 10 UI/mL",
        MED,
        "ea",
        11.0,
        365,
        0.1,
        "erratic",
        _VET,
        "frasco 50 mL",
        (False, 0, _REFR, "Oxytocin"),
    ),
    # Supplies
    ItemSpec("SYR10", "Jeringas 10 mL (caja 100)", SUP, "ea", 8.2, None, 0.8, "steady", _SUPPLY, "caja 100"),
    ItemSpec("NEEDLE18", "Agujas 18G (caja 100)", SUP, "ea", 6.4, None, 0.7, "steady", _SUPPLY, "caja 100"),
    ItemSpec("GLOVEL", "Guantes de nitrilo L (caja 100)", SUP, "ea", 9.0, 1095, 0.9, "steady", _SUPPLY, "caja 100"),
    ItemSpec(
        "EARTAG", "Aretes de identificación (pack 50)", SUP, "ea", 14.0, None, 0.5, "seasonal", _SUPPLY, "pack 50"
    ),
    ItemSpec("DISVK5", "Desinfectante oxidante 5 kg", SUP, "ea", 48.0, 730, 0.12, "steady", _HYG, "balde 5 kg"),
    ItemSpec(
        "DISQAC20", "Desinfectante cuaternario 20 L", SUP, "ea", 55.0, 730, 0.1, "overbought", _HYG, "garrafa 20 L"
    ),
    ItemSpec("BOOTCOV", "Cubrebotas (pack 100)", SUP, "ea", 7.0, None, 0.5, "steady", _SUPPLY, "pack 100"),
    ItemSpec("HEATBULB", "Bombillo calefactor lechones", SUP, "ea", 5.5, None, 0.15, "seasonal", _SUPPLY, "unidad"),
    ItemSpec(
        "USGEL",
        "Gel de ultrasonido 5 L",
        SUP,
        "ea",
        6.0,
        900,
        0.05,
        "dormant",
        _SUPPLY,
        "garrafa 5 L",
        sites=frozenset({"HQ", "NORTE"}),
    ),
    ItemSpec("MARKSPR", "Spray marcador", SUP, "ea", 4.8, 900, 0.4, "stockout", _SUPPLY, "unidad"),
    ItemSpec("TEMPSTRIP", "Tiras control temperatura vacunas", SUP, "ea", 3.2, 720, 0.12, "new", _SUPPLY, "pack 20"),
    # Feed ingredients
    ItemSpec("CORN", "Maíz amarillo", FEED, "kg", 0.38, 120, 450.0, "seasonal", _FEED, "granel"),
    ItemSpec("SOY46", "Torta de soya 46%", FEED, "kg", 0.62, 180, 210.0, "steady", _FEED, "granel"),
    ItemSpec("WBRAN", "Salvado de trigo", FEED, "kg", 0.28, 150, 90.0, "erratic", _FEED, "granel"),
    ItemSpec("FISHML", "Harina de pescado", FEED, "kg", 1.55, 180, 35.0, "steady", _FEED, "saco 25 kg"),
    ItemSpec("PMXGROW", "Premezcla levante", FEED, "kg", 2.8, 270, 18.0, "steady", _ADD, "saco 25 kg"),
    ItemSpec("PMXSOW", "Premezcla cerdas", FEED, "kg", 3.1, 270, 12.0, "stockout", _ADD, "saco 25 kg"),
    ItemSpec("LYSINE", "L-Lisina HCl", FEED, "kg", 1.95, 540, 9.0, "hot", _ADD, "saco 25 kg"),
    ItemSpec("METION", "DL-Metionina", FEED, "kg", 4.6, 540, 4.0, "steady", _ADD, "saco 25 kg"),
    ItemSpec("MCP", "Fosfato monocálcico", FEED, "kg", 0.95, 720, 22.0, "steady", _FEED, "saco 25 kg"),
    ItemSpec("LIMEST", "Carbonato de calcio", FEED, "kg", 0.12, 720, 40.0, "overbought", _FEED, "granel"),
    ItemSpec("SALT", "Sal común", FEED, "kg", 0.18, None, 15.0, "steady", _FEED, "saco 25 kg"),
    ItemSpec("SOYOIL", "Aceite de soya", FEED, "L", 1.35, 270, 28.0, "seasonal", _FEED, "tambor 200 L"),
    ItemSpec("ACIDIF", "Acidificante", FEED, "kg", 2.4, 365, 6.0, "steady", _ADD, "saco 25 kg"),
    ItemSpec("PHYTASE", "Fitasa", FEED, "kg", 6.8, 365, 1.5, "dormant", _ADD, "saco 25 kg"),
    ItemSpec("TOXBIND", "Secuestrante de micotoxinas", FEED, "kg", 3.9, 365, 3.0, "overbought", _ADD, "saco 25 kg"),
    ItemSpec("MILKREP", "Sustituto lácteo lechones", FEED, "kg", 3.2, 240, 7.0, "erratic", _FEED, "saco 25 kg"),
)

DEMO_USERS: tuple[tuple[str, str, tuple[tuple[str, tuple[str, ...]], ...]], ...] = (
    ("director", "Dirección General", (("director", ("HQ", "NORTE", "SUR", "PLANTA", "JALISCO")),)),
    ("norte.manager", "Gerente Granja Norte", (("inventory_manager", ("NORTE",)),)),
    ("sur.manager", "Gerente Granja Sur", (("inventory_manager", ("SUR",)),)),
    ("sur.approver", "Aprobador Granja Sur", (("approver", ("SUR",)),)),
    ("planta.manager", "Jefe de Planta", (("inventory_manager", ("PLANTA",)),)),
    ("jalisco.manager", "Gerente Jalisco", (("inventory_manager", ("JALISCO",)),)),
    ("vet", "Veterinaria", (("veterinarian", ("HQ", "NORTE")),)),
    ("buyer", "Compras", (("procurement_orders", ("HQ",)), ("procurement_requests", ("HQ",)))),
    ("nogrants", "Sin accesos", ()),
)


# --------------------------------------------------------------------------------------
# World (database ids) and simulation state
# --------------------------------------------------------------------------------------


@dataclass
class SiteRow:
    spec: SiteSpec
    id: uuid.UUID
    bins: list[uuid.UUID] = field(default_factory=list)  # storage bin first
    actor: uuid.UUID | None = None


@dataclass
class Lot:
    id: uuid.UUID
    site: str
    bin_id: uuid.UUID
    initial_bin: uuid.UUID
    rem: Decimal
    expiry: date | None
    received: date
    writeoff_lag: int = 2


@dataclass
class Shipment:
    arrive: date
    site: str
    qty: Decimal
    line_id: uuid.UUID
    cost: Decimal
    currency: str
    ordered_on: date


class Sink:
    """Rows to insert, grouped by table, in dependency order."""

    def __init__(self) -> None:
        self.po: dict[tuple[str, str, date], dict[str, Any]] = {}
        self.po_lines: list[dict[str, Any]] = []
        self.lots: list[dict[str, Any]] = []
        self.receipts: list[dict[str, Any]] = []
        self.txns: list[dict[str, Any]] = []
        self.transfers: list[dict[str, Any]] = []
        self.lot_bin_updates: list[dict[str, Any]] = []


def _at(day: date, rng: random.Random, *, receipt: bool = False) -> datetime:
    """UTC time that keeps the site-local date on ``day`` for Bogota and Mexico City.

    Receipts land in the early window and everything else later, so stock never
    leaves a lot before it arrives on the same day.
    """
    base = datetime(day.year, day.month, day.day, 13, 0, tzinfo=UTC)
    return base + timedelta(minutes=rng.randint(0, 120) if receipt else rng.randint(150, 390))


def _season(profile: str, day: date) -> float:
    if profile == "seasonal":
        return 1.0 + 0.4 * math.sin(2 * math.pi * (day.timetuple().tm_yday - 60) / 365)
    return 1.0 + 0.08 * math.sin(2 * math.pi * (day.timetuple().tm_yday - 30) / 365)


def _profile_mult(profile: str, day: date, end: date, rng: random.Random) -> float:
    age = (end - day).days
    if profile == "hot":
        return 2.8 if age <= 35 else 1.0
    if profile == "stockout":
        return 1.6 if age <= 60 else 1.0
    if profile == "dormant":
        return 0.0 if age <= 150 else 1.0
    if profile == "new":
        return 0.0 if age > 75 else 1.0
    if profile == "erratic":
        return 6.0 if rng.random() < 0.13 else 0.0
    return 1.0


def _weekday_factor(day: date) -> float:
    return {5: 0.7, 6: 0.3}.get(day.weekday(), 1.0)


def _round_order(item: ItemSpec, qty: float) -> Decimal:
    if item.uom == "ea":
        return Decimal(max(1, math.ceil(qty)))
    step = 20 if item.uom == "L" else 25
    return Decimal(max(step, int(math.ceil(qty / step) * step)))


def _unit_price(item: ItemSpec, supplier: SupplierSpec, day: date, end: date, walk: list[float]) -> Decimal:
    months = (day - (end - timedelta(days=HISTORY_DAYS + WARMUP_DAYS))).days / 30.0
    value = item.price_usd * supplier.price_factor * (1.0025**months) * walk[min(int(months), len(walk) - 1)]
    age = (end - day).days
    if item.key == "SOY46" and age <= 60:
        value *= 1.18
    if item.key == "AMOXI100" and supplier.key == "FARMAGRO" and age <= 45:
        value *= 1.14
    if item.key == "CORN" and day.month in (6, 7):
        value *= 0.9
    value *= FX[supplier.currency]
    return _q(value, 4 if value < 10 else 2)


def _pick_supplier(item: ItemSpec, rng: random.Random, by_key: dict[str, SupplierSpec]) -> SupplierSpec:
    roll, acc = rng.random(), 0.0
    for key, share in item.suppliers:
        acc += share
        if roll <= acc:
            return by_key[key]
    return by_key[item.suppliers[0][0]]


# --------------------------------------------------------------------------------------
# Simulation
# --------------------------------------------------------------------------------------


class ItemSim:  # pylint: disable=too-many-instance-attributes
    """One product across the sites that stock it, day by day."""

    def __init__(
        self,
        item: ItemSpec,
        item_id: uuid.UUID,
        sites: list[SiteRow],
        sink: Sink,
        rng: random.Random,
        suppliers: dict[str, SupplierSpec],
        end: date,
        admin_id: uuid.UUID,
    ) -> None:
        self.item, self.item_id, self.sink, self.rng = item, item_id, sink, rng
        self.sites = {s.spec.code: s for s in sites}
        self.suppliers, self.end, self.admin_id = suppliers, end, admin_id
        self.lots: list[Lot] = []
        self.pending: list[Shipment] = []
        self.carry: dict[str, float] = defaultdict(float)
        self.walk = self._price_walk()
        self.lot_seq = 0
        self.next_home: dict[str, int] = defaultdict(int)

    def _price_walk(self) -> list[float]:
        sigma = 0.035 if self.item.item_class == FEED else 0.012
        value, walk = 1.0, []
        for _ in range(20):
            value *= 1.0 + self.rng.gauss(0, sigma)
            walk.append(value)
        return walk

    # ---- helpers
    def on_hand(self, site: str) -> Decimal:
        return sum((lot.rem for lot in self.lots if lot.site == site), Decimal(0))

    def on_order(self, site: str) -> Decimal:
        return sum((s.qty for s in self.pending if s.site == site), Decimal(0))

    def _nominal_use(self, site: str) -> float:
        return self.item.daily_use * self.sites[site].spec.weight

    def _cover_and_safety(self) -> tuple[float, float]:
        base = {FEED: (21.0, 7.0), MED: (45.0, 14.0), SUP: (30.0, 10.0)}[self.item.item_class]
        if self.item.suppliers[0][0] == "NUTRIPRO":
            base = (base[0] * 1.75, base[1])
        if self.item.profile == "overbought":
            return base[0] * 3.0, base[1] * 2.5
        if self.item.profile == "stockout":
            return base[0] * 0.35, base[1] * 0.2
        return base

    def _ordering_allowed(self, day: date) -> bool:
        age = (self.end - day).days
        if self.item.profile == "dormant" and age <= 150:
            return False
        return not (self.item.profile == "new" and age > 80)

    # ---- events
    def _txn(self, **row: Any) -> uuid.UUID:
        txn_id = _uid()
        self.sink.txns.append({"id": txn_id, "item": self.item_id, "uom": self.item.uom, **row})
        return txn_id

    def _receive(self, ship: Shipment, day: date) -> None:
        site = self.sites[ship.site]
        self.lot_seq += 1
        home = site.bins[self.next_home[ship.site] % len(site.bins)]
        self.next_home[ship.site] += 1
        expiry = None
        if self.item.shelf_days:
            expiry = day + timedelta(days=int(self.item.shelf_days * self.rng.uniform(0.3, 1.0)))
        # Invoice price differs a little from the PO price; sometimes a lot.
        variance = self.rng.gauss(0, 0.015) + (self.rng.uniform(0.05, 0.10) if self.rng.random() < 0.05 else 0.0)
        cost = _q(ship.cost * Decimal(str(1 + variance)), 4 if ship.cost < 10 else 2)
        # Most expired stock is written off within days; some sits on the shelf for weeks.
        lag = 2 if self.rng.random() < 0.7 else self.rng.randint(25, 90)
        lot = Lot(_uid(), ship.site, home, home, ship.qty, expiry, day, lag)
        self.lots.append(lot)
        when = _at(day, self.rng, receipt=True)
        receipt_id = _uid()
        self.sink.lots.append(
            {
                "id": lot.id,
                "item": self.item_id,
                "bin": home,
                "line": ship.line_id,
                "code": f"{self.item.key}-{ship.site[:3]}-{day:%y%m%d}-{self.lot_seq}",
                "expiry": expiry,
                "at": when,
            }
        )
        self.sink.receipts.append(
            {
                "id": receipt_id,
                "line": ship.line_id,
                "lot": lot.id,
                "qty": ship.qty,
                "uom": self.item.uom,
                "cost": cost,
                "currency": ship.currency,
                "at": when,
            }
        )
        self._txn(
            bin=home,
            lot=lot.id,
            type="receipt",
            qty=ship.qty,
            cost=cost,
            currency=ship.currency,
            at=when,
            receipt=receipt_id,
            actor=site.actor,
            reason=None,
            corrects=None,
            approver=None,
        )

    def _stock_out(self, site: str, qty: Decimal, day: date, movement: str, reason: str | None = None) -> Decimal:
        """FEFO draw of up to ``qty`` from live lots at ``site``. Returns what was drawn."""
        remaining = qty
        usable = [
            lot for lot in self.lots if lot.site == site and lot.rem > 0 and (lot.expiry is None or lot.expiry >= day)
        ]
        usable.sort(key=lambda lot: (lot.expiry or date.max, lot.received))
        for lot in usable:
            if remaining <= 0:
                break
            take = min(lot.rem, remaining)
            lot.rem -= take
            remaining -= take
            self._txn(
                bin=lot.bin_id,
                lot=lot.id,
                type=movement,
                qty=-take,
                cost=None,
                currency=None,
                at=_at(day, self.rng),
                receipt=None,
                actor=self.sites[site].actor,
                reason=reason,
                corrects=None,
                approver=None,
            )
        return qty - remaining

    def _consume(self, day: date) -> None:
        for code, site in self.sites.items():
            if self.item.sites and code not in self.item.sites:
                continue
            if self.item.item_class not in site.spec.stocks:
                continue
            mult = _profile_mult(self.item.profile, day, self.end, self.rng)
            demand = self._nominal_use(code) * mult * _season(self.item.profile, day) * _weekday_factor(day)
            demand *= math.exp(self.rng.gauss(0, 0.25))
            if self.item.uom == "ea":
                self.carry[code] += demand
                whole = math.floor(self.carry[code])
                self.carry[code] -= whole
                qty = Decimal(whole)
            else:
                qty = _q(demand, 3)
            if qty > 0:
                self._stock_out(code, qty, day, "consumption")

    def _expire_and_waste(self, day: date) -> None:
        for lot in self.lots:
            if lot.expiry and lot.rem > 0 and day >= lot.expiry + timedelta(days=lot.writeoff_lag):
                self._txn(
                    bin=lot.bin_id,
                    lot=lot.id,
                    type="waste",
                    qty=-lot.rem,
                    cost=None,
                    currency=None,
                    at=_at(day, self.rng),
                    receipt=None,
                    actor=self.sites[lot.site].actor,
                    reason="expired",
                    corrects=None,
                    approver=None,
                )
                lot.rem = Decimal(0)
        # Random damage / cold-chain loss on live stock.
        if self.rng.random() < 0.012:
            code = self.rng.choice(list(self.sites))
            if self.on_hand(code) > 0:
                share = Decimal(str(self.rng.uniform(0.005, 0.03)))
                qty = (self.on_hand(code) * share).quantize(Decimal(1) if self.item.uom == "ea" else Decimal("0.001"))
                reason = (
                    "cold_chain_break"
                    if self.item.medical and self.item.medical[2] == _REFR
                    else self.rng.choice(["damaged", "spill", "contaminated"])
                )
                if qty > 0:
                    self._stock_out(code, qty, day, "waste", reason)

    def _adjust(self, day: date) -> None:
        if day.day != 15:
            return
        for code in self.sites:
            live = [lot for lot in self.lots if lot.site == code and lot.rem > 0]
            if not live or self.rng.random() > 0.12:
                continue
            lot = min(live, key=lambda row: row.expiry or date.max)
            delta = (lot.rem * Decimal(str(self.rng.uniform(0.01, 0.04)))).quantize(
                Decimal(1) if self.item.uom == "ea" else Decimal("0.001")
            )
            if delta == 0:
                continue
            sign = -1 if self.rng.random() < 0.7 else 1
            delta = min(delta, lot.rem) * sign
            if delta == 0:
                continue
            lot.rem += delta
            self._txn(
                bin=lot.bin_id,
                lot=lot.id,
                type="adjustment",
                qty=delta,
                cost=None,
                currency=None,
                at=_at(day, self.rng),
                receipt=None,
                actor=self.sites[code].actor,
                reason="count_correction",
                corrects=None,
                approver=self.admin_id,
            )

    def _rebalance(self, day: date) -> None:
        stocked = [
            c
            for c in self.sites
            if self.item.item_class in self.sites[c].spec.stocks and (not self.item.sites or c in self.item.sites)
        ]
        if len(stocked) < 2 or day.weekday() != 2:
            return
        cover = {c: float(self.on_hand(c)) / max(self._nominal_use(c), 1e-6) for c in stocked}
        src, dst = max(cover, key=cover.get), min(cover, key=cover.get)  # type: ignore[arg-type]
        if cover[src] < 90 or cover[dst] > 25 or src == dst:
            return
        lots = [
            lot
            for lot in self.lots
            if lot.site == src and lot.rem > 0 and (lot.expiry is None or lot.expiry > day + timedelta(days=20))
        ]
        if not lots:
            return
        lot = min(lots, key=lambda row: row.expiry or date.max)
        if float(lot.rem) < self._nominal_use(dst) * 10:
            return
        dest_row = self.sites[dst]
        dest_bin = dest_row.bins[self.rng.randrange(len(dest_row.bins))]
        started, done = _at(day, self.rng), _at(day, self.rng) + timedelta(hours=3)
        qty = lot.rem
        out_id = self._txn(
            bin=lot.bin_id,
            lot=lot.id,
            type="transfer_out",
            qty=-qty,
            cost=None,
            currency=None,
            at=done,
            receipt=None,
            actor=self.sites[src].actor,
            reason=None,
            corrects=None,
            approver=None,
        )
        in_id = self._txn(
            bin=dest_bin,
            lot=lot.id,
            type="transfer_in",
            qty=qty,
            cost=None,
            currency=None,
            at=done,
            receipt=None,
            actor=dest_row.actor,
            reason=None,
            corrects=None,
            approver=None,
        )
        self.sink.transfers.append(
            {
                "id": _uid(),
                "item": self.item_id,
                "lot": lot.id,
                "src": lot.bin_id,
                "dest": dest_bin,
                "qty": qty,
                "uom": self.item.uom,
                "outb": out_id,
                "inb": in_id,
                "actor": dest_row.actor,
                "init": started,
                "done": done,
            }
        )
        lot.site, lot.bin_id = dst, dest_bin

    def _reorder(self, day: date) -> None:
        if not self._ordering_allowed(day):
            return
        cover_days, safety_days = self._cover_and_safety()
        for code, site in self.sites.items():
            if self.item.sites and code not in self.item.sites:
                continue
            if self.item.item_class not in site.spec.stocks:
                continue
            supplier = _pick_supplier(self.item, self.rng, self.suppliers)
            use = self._nominal_use(code)
            reorder_point = use * (supplier.lead_days + safety_days)
            if float(self.on_hand(code) + self.on_order(code)) > reorder_point:
                continue
            qty = _round_order(self.item, use * cover_days * self.rng.uniform(0.85, 1.15))
            cost = _unit_price(self.item, supplier, day, self.end, self.walk)
            key = (code, supplier.key, day)
            if key not in self.sink.po:
                # Decided once per PO: 2% never confirmed, 3% of confirmed ones cancelled.
                confirmed_po = day if self.rng.random() > 0.02 else None
                cancelled_po = day + timedelta(days=2) if confirmed_po and self.rng.random() < 0.03 else None
                self.sink.po[key] = {
                    "site": site.id,
                    "supplier": supplier,
                    "day": day,
                    "confirmed": confirmed_po,
                    "cancelled": cancelled_po,
                    "lines": 0,
                    "actor": site.actor,
                }
            po = self.sink.po[key]
            confirmed, cancelled = po["confirmed"], po["cancelled"]
            po["lines"] += 1
            line_id = _uid()
            self.sink.po_lines.append(
                {
                    "id": line_id,
                    "po_key": key,
                    "line_number": po["lines"],
                    "item": self.item_id,
                    "qty": qty,
                    "uom": self.item.uom,
                    "cost": cost,
                    "currency": supplier.currency,
                    "cancelled": cancelled if po["cancelled"] else None,
                }
            )
            if not confirmed or cancelled:
                continue
            for shipment in self._plan_shipments(code, supplier, line_id, qty, cost, day):
                self.pending.append(shipment)

    def _plan_shipments(
        self, site: str, supplier: SupplierSpec, line_id: uuid.UUID, qty: Decimal, cost: Decimal, day: date
    ) -> list[Shipment]:
        lead = max(1, round(supplier.lead_days * math.exp(self.rng.gauss(0, supplier.lead_sigma))))
        if self.rng.random() < supplier.late_p:
            lead += self.rng.randint(3, 12)
        arrive = day + timedelta(days=lead)
        roll = self.rng.random()
        if roll < 0.12:  # two shipments
            first = (qty * Decimal(str(self.rng.uniform(0.55, 0.8)))).quantize(
                Decimal(1) if self.item.uom == "ea" else Decimal("0.001")
            )
            return [
                Shipment(arrive, site, first, line_id, cost, supplier.currency, day),
                Shipment(
                    arrive + timedelta(days=self.rng.randint(4, 14)),
                    site,
                    qty - first,
                    line_id,
                    cost,
                    supplier.currency,
                    day,
                ),
            ]
        if roll < 0.16:  # short-shipped: the rest never arrives
            short = (qty * Decimal(str(self.rng.uniform(0.6, 0.9)))).quantize(
                Decimal(1) if self.item.uom == "ea" else Decimal("0.001")
            )
            return [Shipment(arrive, site, short, line_id, cost, supplier.currency, day)]
        return [Shipment(arrive, site, qty, line_id, cost, supplier.currency, day)]

    def run(self, start: date) -> None:
        day = start
        while day <= self.end:
            due = [s for s in self.pending if s.arrive <= day]
            self.pending = [s for s in self.pending if s.arrive > day]
            for ship in due:
                if ship.qty > 0:
                    self._receive(ship, day)
            self._consume(day)
            self._expire_and_waste(day)
            self._adjust(day)
            self._rebalance(day)
            self._reorder(day)
            day += timedelta(days=1)
        for lot in self.lots:
            if lot.bin_id != lot.initial_bin:
                self.sink.lot_bin_updates.append({"id": lot.id, "bin": lot.bin_id})


# --------------------------------------------------------------------------------------
# Database writes
# --------------------------------------------------------------------------------------


def _bulk(conn: Connection, sql: str, rows: list[dict[str, Any]], chunk: int = 4000) -> None:
    for index in range(0, len(rows), chunk):
        conn.execute(text(sql), rows[index : index + chunk])


def _reset_tenant(conn: Connection, slug: str) -> None:
    """Delete one tenant and everything it owns. Development databases only.

    The ledger is append-only, so deletes are blocked by triggers. This switches
    the session to ``replica`` role (superuser only), which skips triggers and
    foreign-key checks, and deletes only rows whose ``tenant_id`` is this tenant's.
    """
    tenant = conn.execute(text("SELECT id FROM tenant WHERE slug = :s"), {"s": slug}).one_or_none()
    if tenant is None:
        print(f"tenant '{slug}' does not exist, nothing to reset")
        return
    conn.execute(text("SET LOCAL session_replication_role = replica"))
    tables = [
        row[0]
        for row in conn.execute(
            text(
                "SELECT c.table_name FROM information_schema.columns c "
                "JOIN information_schema.tables t ON t.table_schema = c.table_schema AND t.table_name = c.table_name "
                "WHERE c.table_schema = 'public' AND c.column_name = 'tenant_id' AND t.table_type = 'BASE TABLE'"
            )
        )
    ]
    for table in tables:
        conn.execute(text(f'DELETE FROM "{table}" WHERE tenant_id = :t'), {"t": tenant.id})
    conn.execute(text("DELETE FROM tenant WHERE id = :t"), {"t": tenant.id})
    print(f"reset tenant '{slug}' ({len(tables)} tables cleared)")


def _load_tenant(conn: Connection, slug: str) -> dict[str, Any]:
    tenant = conn.execute(text("SELECT id FROM tenant WHERE slug = :s"), {"s": slug}).one_or_none()
    if tenant is None:
        raise SystemExit(f"tenant '{slug}' not found. Run utils/bootstrap_tenant.py first.")
    existing = conn.execute(
        text("SELECT count(*) FROM inventory_item WHERE tenant_id = :t"), {"t": tenant.id}
    ).scalar_one()
    if existing:
        raise SystemExit(
            f"tenant '{slug}' already has {existing} items. Run with --reset first, or use another --slug."
        )
    admin = conn.execute(
        text(
            "SELECT u.id FROM app_user u JOIN user_role ur ON ur.tenant_id = u.tenant_id AND ur.user_id = u.id "
            "JOIN role r ON r.tenant_id = ur.tenant_id AND r.id = ur.role_id "
            "WHERE u.tenant_id = :t AND r.code = 'tenant_admin' ORDER BY u.email LIMIT 1"
        ),
        {"t": tenant.id},
    ).one_or_none()
    if admin is None:
        raise SystemExit("no tenant_admin user found. Bootstrap the tenant with --admin-email first.")
    return {"tenant_id": tenant.id, "admin_id": admin.id}


def _create_locations(conn: Connection, tenant_id: uuid.UUID) -> list[SiteRow]:
    rows: list[SiteRow] = []
    for spec in SITES:
        existing = conn.execute(
            text("SELECT id FROM site WHERE tenant_id = :t AND code = :c"), {"t": tenant_id, "c": spec.code}
        ).one_or_none()
        site_id = existing.id if existing else _uid()
        if existing:
            conn.execute(
                text("UPDATE site SET name = :n, timezone = :tz, country_code = :cc WHERE tenant_id = :t AND id = :id"),
                {"n": spec.name, "tz": spec.tz, "cc": spec.country, "t": tenant_id, "id": site_id},
            )
        else:
            conn.execute(
                text(
                    "INSERT INTO site (tenant_id, id, code, name, timezone, country_code, is_active) VALUES (:t, :id, :c, :n, :tz, :cc, true)"
                ),
                {"t": tenant_id, "id": site_id, "c": spec.code, "n": spec.name, "tz": spec.tz, "cc": spec.country},
            )
        row = SiteRow(spec, site_id)
        for barn_index, barn_name in enumerate(spec.barns, start=1):
            barn_id = _uid()
            conn.execute(
                text("INSERT INTO barn (tenant_id, id, site_id, code, name) VALUES (:t, :id, :s, :c, :n)"),
                {"t": tenant_id, "id": barn_id, "s": site_id, "c": f"{spec.code}-B{barn_index}", "n": barn_name},
            )
            for pen_index in (1, 2):
                pen_id, bin_id = _uid(), _uid()
                conn.execute(
                    text("INSERT INTO pen (tenant_id, id, barn_id, code, name) VALUES (:t, :id, :b, :c, :n)"),
                    {
                        "t": tenant_id,
                        "id": pen_id,
                        "b": barn_id,
                        "c": f"{spec.code}-B{barn_index}-P{pen_index}",
                        "n": f"{barn_name} corral {pen_index}",
                    },
                )
                conn.execute(
                    text("INSERT INTO bin (tenant_id, id, pen_id, code, name) VALUES (:t, :id, :p, :c, :n)"),
                    {
                        "t": tenant_id,
                        "id": bin_id,
                        "p": pen_id,
                        "c": f"{spec.code}-B{barn_index}-P{pen_index}-BIN",
                        "n": f"{barn_name} estante {pen_index}",
                    },
                )
                row.bins.append(bin_id)
        rows.append(row)
    return rows


def _create_users(
    conn: Connection, tenant_id: uuid.UUID, slug: str, sites: list[SiteRow], password: str
) -> dict[str, uuid.UUID]:
    hasher = Argon2PasswordHasher()
    pwd_hash = hasher.hash(password)
    by_site = {row.spec.code: row.id for row in sites}
    roles = {
        row.code: row.id
        for row in conn.execute(text("SELECT code, id FROM role WHERE tenant_id = :t"), {"t": tenant_id})
    }
    created: dict[str, uuid.UUID] = {}
    for local, display, grants in DEMO_USERS:
        user_id = _uid()
        email = f"{local}@{slug}.test"
        conn.execute(
            text(
                "INSERT INTO app_user (tenant_id, id, email, admin_label, display_name, display_name_provisional, password_hash) "
                "VALUES (:t, :id, :e, :n, :n, false, :h)"
            ),
            {"t": tenant_id, "id": user_id, "e": email, "n": display, "h": pwd_hash},
        )
        for role_code, site_codes in grants:
            for site_code in site_codes:
                conn.execute(
                    text("INSERT INTO user_role (tenant_id, user_id, role_id, site_id) VALUES (:t, :u, :r, :s)"),
                    {"t": tenant_id, "u": user_id, "r": roles[role_code], "s": by_site[site_code]},
                )
        created[local] = user_id
    return created


def _create_catalog(
    conn: Connection, tenant_id: uuid.UUID, admin_id: uuid.UUID
) -> tuple[dict[str, uuid.UUID], dict[str, uuid.UUID]]:
    supplier_ids: dict[str, uuid.UUID] = {}
    for spec in SUPPLIERS:
        supplier_ids[spec.key] = _uid()
        conn.execute(
            text(
                "INSERT INTO supplier (tenant_id, id, code, name, industry, is_active, created_by_user_id) VALUES (:t, :id, :c, :n, :i, true, :a)"
            ),
            {
                "t": tenant_id,
                "id": supplier_ids[spec.key],
                "c": f"SUP-{spec.key}",
                "n": spec.name,
                "i": spec.industry,
                "a": admin_id,
            },
        )
    item_ids: dict[str, uuid.UUID] = {}
    for item in ITEMS:
        ref_id, item_id = _uid(), _uid()
        item_ids[item.key] = item_id
        primary = SUPPLIERS_BY_KEY[item.suppliers[0][0]]
        med = item.medical
        conn.execute(
            text(
                "INSERT INTO reference_product (tenant_id, id, code, name, item_class, base_uom, is_active, presentation, characteristics, "
                "requires_vfd, withdrawal_days, storage_condition, active_ingredient) "
                "VALUES (:t, :id, :c, :n, :cls, :u, true, :p, :ch, :vfd, :wd, :sc, :ai)"
            ),
            {
                "t": tenant_id,
                "id": ref_id,
                "c": f"REF-{item.key}",
                "n": item.name,
                "cls": item.item_class,
                "u": item.uom,
                "p": item.presentation,
                "ch": f"Demo product ({item.profile})",
                "vfd": med[0] if med else None,
                "wd": med[1] if med else None,
                "sc": med[2] if med else None,
                "ai": med[3] if med else None,
            },
        )
        price = _unit_price(item, primary, date.today(), date.today(), [1.0])
        conn.execute(
            text(
                "INSERT INTO inventory_item (tenant_id, id, code, name, item_class, base_uom, is_active, presentation, reference_product_id, "
                "supplier_id, supplier_sku, unit_price, currency, created_by_user_id) "
                "VALUES (:t, :id, :c, :n, :cls, :u, true, :p, :ref, :sup, :sku, :price, :cur, :a)"
            ),
            {
                "t": tenant_id,
                "id": item_id,
                "c": item.key,
                "n": item.name,
                "cls": item.item_class,
                "u": item.uom,
                "p": item.presentation,
                "ref": ref_id,
                "sup": supplier_ids[primary.key],
                "sku": f"{primary.key[:3]}-{item.key}",
                "price": price,
                "cur": primary.currency,
                "a": admin_id,
            },
        )
        if item.item_class == FEED:
            conn.execute(
                text("INSERT INTO feed_ingredient (tenant_id, id, item_class) VALUES (:t, :id, 'feed_ingredient')"),
                {"t": tenant_id, "id": item_id},
            )
        if item.item_class == MED and med:
            conn.execute(
                text(
                    "INSERT INTO medical_product (tenant_id, id, item_class, requires_vfd, withdrawal_days, storage_condition, active_ingredient) "
                    "VALUES (:t, :id, 'medical_product', :vfd, :wd, :sc, :ai)"
                ),
                {"t": tenant_id, "id": item_id, "vfd": med[0], "wd": med[1], "sc": med[2], "ai": med[3]},
            )
    return supplier_ids, item_ids


def _write_orders_and_ledger(
    conn: Connection,
    tenant_id: uuid.UUID,
    sink: Sink,
    supplier_ids: dict[str, uuid.UUID],
    sites_by_code: dict[str, SiteRow],
) -> None:
    numbering: dict[tuple[str, int, int], int] = defaultdict(int)
    po_ids: dict[tuple[str, str, date], uuid.UUID] = {}
    po_rows = []
    for key in sorted(sink.po, key=lambda k: (k[2], k[0], k[1])):
        po = sink.po[key]
        site_code, _supplier_key, day = key
        numbering[(site_code, day.year, day.month)] += 1
        po_ids[key] = _uid()
        confirmed = _at(day, random.Random(f"{key}")) if po["confirmed"] else None
        cancelled = _at(po["cancelled"], random.Random(f"{key}c")) if po["cancelled"] else None
        po_rows.append(
            {
                "t": tenant_id,
                "id": po_ids[key],
                "supplier": supplier_ids[po["supplier"].key],
                "site": po["site"],
                "po": f"PO-{site_code}-{day:%Y%m}-{numbering[(site_code, day.year, day.month)]:03d}",
                "confirmed": confirmed,
                "cancelled": cancelled,
                "actor": po["actor"],
            }
        )
    _bulk(
        conn,
        "INSERT INTO purchase_order (tenant_id, id, supplier_id, destination_site_id, po_number, confirmed_at, cancelled_at, created_by_user_id) "
        "VALUES (:t, :id, :supplier, :site, :po, :confirmed, :cancelled, :actor)",
        po_rows,
    )
    _bulk(
        conn,
        "INSERT INTO purchase_order_line (tenant_id, id, purchase_order_id, line_number, item_id, qty_ordered, qty_uom, unit_cost, currency, cancelled_at) "
        "VALUES (:t, :id, :po, :n, :item, :qty, :uom, :cost, :cur, :cancelled)",
        [
            {
                "t": tenant_id,
                "id": ln["id"],
                "po": po_ids[ln["po_key"]],
                "n": ln["line_number"],
                "item": ln["item"],
                "qty": ln["qty"],
                "uom": ln["uom"],
                "cost": ln["cost"],
                "cur": ln["currency"],
                "cancelled": _at(ln["cancelled"], random.Random(str(ln["id"]))) if ln["cancelled"] else None,
            }
            for ln in sink.po_lines
        ],
    )
    _bulk(
        conn,
        "INSERT INTO inventory_lot (tenant_id, id, item_id, bin_id, purchase_order_line_id, lot_code, expiry_date, received_at) "
        "VALUES (:t, :id, :item, :bin, :line, :code, :expiry, :at)",
        [{"t": tenant_id, **row} for row in sink.lots],
    )
    _bulk(
        conn,
        "INSERT INTO purchase_order_line_receipt (tenant_id, id, purchase_order_line_id, inventory_lot_id, quantity, qty_uom, unit_cost, currency, received_at) "
        "VALUES (:t, :id, :line, :lot, :qty, :uom, :cost, :currency, :at)",
        [{"t": tenant_id, **row} for row in sink.receipts],
    )
    ordered = sorted(sink.txns, key=lambda row: row["at"])
    _bulk(
        conn,
        "INSERT INTO input_transaction (tenant_id, id, item_id, bin_id, lot_id, movement_type, quantity, quantity_uom, unit_cost, currency, "
        "occurred_at, purchase_order_line_receipt_id, actor_user_id, reason_code, approved_by_user_id) "
        "VALUES (:t, :id, :item, :bin, :lot, :type, :qty, :uom, :cost, :currency, :at, :receipt, :actor, :reason, :approver)",
        [{"t": tenant_id, **row} for row in ordered],
    )
    _bulk(
        conn,
        "INSERT INTO stock_transfer (tenant_id, id, status, item_id, lot_id, source_bin_id, destination_bin_id, quantity, quantity_uom, "
        "outbound_transaction_id, inbound_transaction_id, actor_user_id, initiated_at, completed_at) "
        "VALUES (:t, :id, 'completed', :item, :lot, :src, :dest, :qty, :uom, :outb, :inb, :actor, :init, :done)",
        [{"t": tenant_id, **row} for row in sink.transfers],
    )
    _bulk(
        conn,
        "UPDATE inventory_lot SET bin_id = :bin WHERE tenant_id = :t AND id = :id",
        [{"t": tenant_id, **row} for row in sink.lot_bin_updates],
    )


SUPPLIERS_BY_KEY: dict[str, SupplierSpec] = {s.key: s for s in SUPPLIERS}


def _summarise(conn: Connection, tenant_id: uuid.UUID) -> None:
    def one(sql: str) -> int:
        return int(conn.execute(text(sql), {"t": tenant_id}).scalar_one())

    print("seeded:")
    print(f"  sites           {one('SELECT count(*) FROM site WHERE tenant_id=:t')}")
    print(f"  suppliers       {one('SELECT count(*) FROM supplier WHERE tenant_id=:t')}")
    print(f"  items           {one('SELECT count(*) FROM inventory_item WHERE tenant_id=:t')}")
    print(
        f"  purchase orders {one('SELECT count(*) FROM purchase_order WHERE tenant_id=:t')}"
        f" (open: {one('SELECT count(*) FROM purchase_order po WHERE po.tenant_id=:t AND confirmed_at IS NOT NULL AND cancelled_at IS NULL AND EXISTS (SELECT 1 FROM purchase_order_line l WHERE l.tenant_id=po.tenant_id AND l.purchase_order_id=po.id AND l.qty_ordered > COALESCE((SELECT sum(r.quantity) FROM purchase_order_line_receipt r WHERE r.tenant_id=l.tenant_id AND r.purchase_order_line_id=l.id),0))')})"
    )
    print(f"  lots            {one('SELECT count(*) FROM inventory_lot WHERE tenant_id=:t')}")
    print(f"  ledger rows     {one('SELECT count(*) FROM input_transaction WHERE tenant_id=:t')}")
    rows = conn.execute(
        text("SELECT movement_type, count(*) FROM input_transaction WHERE tenant_id=:t GROUP BY 1 ORDER BY 2 DESC"),
        {"t": tenant_id},
    )
    print("  by movement     " + ", ".join(f"{r[0]}={r[1]}" for r in rows))
    first, last = conn.execute(
        text("SELECT min(occurred_at)::date, max(occurred_at)::date FROM input_transaction WHERE tenant_id=:t"),
        {"t": tenant_id},
    ).one()
    print(f"  date range      {first} .. {last}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed a wide demo dataset for the Insights dashboards.")
    parser.add_argument("--slug", default="insights-demo")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--password", default=DEFAULT_PASSWORD, help="Password for the demo users.")
    parser.add_argument(
        "--reset", action="store_true", help="Delete the tenant and all its data, then exit (dev only)."
    )
    parser.add_argument(
        "--end", type=date.fromisoformat, default=date.today(), help="Last simulated day (default today)."
    )
    parser.add_argument(
        "--start",
        type=date.fromisoformat,
        default=None,
        help="First day of operational history (default: end minus HISTORY_DAYS). Warmup starts WARMUP_DAYS earlier.",
    )
    args = parser.parse_args()
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        print("DATABASE_URL is required", file=sys.stderr)
        return 2

    if args.reset:
        with create_engine(database_url).begin() as conn:
            _reset_tenant(conn, args.slug)
        return 0

    rng = random.Random(args.seed)
    if args.start is not None:
        start = args.start - timedelta(days=WARMUP_DAYS)
    else:
        start = args.end - timedelta(days=HISTORY_DAYS + WARMUP_DAYS)
    engine = create_engine(database_url, pool_pre_ping=True)
    with engine.begin() as conn:
        ctx = _load_tenant(conn, args.slug)
        tenant_id, admin_id = ctx["tenant_id"], ctx["admin_id"]
        sites = _create_locations(conn, tenant_id)
        users = _create_users(conn, tenant_id, args.slug, sites, args.password)
        manager_for = {
            "HQ": admin_id,
            "NORTE": users["norte.manager"],
            "SUR": users["sur.manager"],
            "PLANTA": users["planta.manager"],
            "JALISCO": users["jalisco.manager"],
        }
        for site in sites:
            site.actor = manager_for[site.spec.code]
        supplier_ids, item_ids = _create_catalog(conn, tenant_id, admin_id)
        sink = Sink()
        for item in ITEMS:
            held = [
                s for s in sites if item.item_class in s.spec.stocks and (not item.sites or s.spec.code in item.sites)
            ]
            ItemSim(
                item, item_ids[item.key], held, sink, random.Random(rng.random()), SUPPLIERS_BY_KEY, args.end, admin_id
            ).run(start)
        _write_orders_and_ledger(conn, tenant_id, sink, supplier_ids, {s.spec.code: s for s in sites})
        _summarise(conn, tenant_id)

    print("\nlogin (password: " + args.password + ")")
    print(f"  admin@{args.slug}.test (tenant_admin, from bootstrap)")
    for local, display, grants in DEMO_USERS:
        scope = ", ".join(f"{role}@{'/'.join(codes)}" for role, codes in grants) or "no grants"
        print(f"  {local}@{args.slug}.test  {display}: {scope}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
