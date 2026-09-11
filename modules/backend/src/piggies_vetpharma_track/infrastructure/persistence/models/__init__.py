"""ORM models. Import this package so Alembic sees all tables on Base.metadata."""

from piggies_vetpharma_track.infrastructure.persistence.base import Base
from piggies_vetpharma_track.infrastructure.persistence.models.catalog import (
    FeedIngredient,
    InventoryItem,
    MedicalProduct,
    UomConversion,
)
from piggies_vetpharma_track.infrastructure.persistence.models.feed_mill import (
    FeedBatch,
    Ration,
    RationLine,
)
from piggies_vetpharma_track.infrastructure.persistence.models.identity import AppUser, Role, UserRole
from piggies_vetpharma_track.infrastructure.persistence.models.location import Barn, Bin, Pen, Site
from piggies_vetpharma_track.infrastructure.persistence.models.procurement import (
    PurchaseOrder,
    PurchaseOrderLine,
    Supplier,
)
from piggies_vetpharma_track.infrastructure.persistence.models.tenant import Tenant

__all__ = [
    "AppUser",
    "Barn",
    "Base",
    "Bin",
    "FeedBatch",
    "FeedIngredient",
    "InventoryItem",
    "MedicalProduct",
    "Pen",
    "PurchaseOrder",
    "PurchaseOrderLine",
    "Ration",
    "RationLine",
    "Role",
    "Site",
    "Supplier",
    "Tenant",
    "UomConversion",
    "UserRole",
]
