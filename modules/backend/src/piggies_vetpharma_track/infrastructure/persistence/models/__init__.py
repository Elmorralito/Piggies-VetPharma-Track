"""ORM models. Import this package so Alembic sees all tables on Base.metadata."""

from piggies_vetpharma_track.infrastructure.persistence.base import Base
from piggies_vetpharma_track.infrastructure.persistence.models.catalog import (
    FeedIngredient,
    InventoryItem,
    MedicalProduct,
    ProductionStage,
    ReferenceProduct,
    ReferenceProductTag,
    UomConversion,
    UomType,
    UomUnit,
)
from piggies_vetpharma_track.infrastructure.persistence.models.compliance import AnimalGroup, Vfd
from piggies_vetpharma_track.infrastructure.persistence.models.counts import (
    InventoryCount,
    InventoryCountLine,
)
from piggies_vetpharma_track.infrastructure.persistence.models.custom_code import EntityCustomCode
from piggies_vetpharma_track.infrastructure.persistence.models.feed_mill import (
    FeedBatch,
    Ration,
    RationLine,
)
from piggies_vetpharma_track.infrastructure.persistence.models.identity import (
    ApiAccessToken,
    AppUser,
    ExternalIdentity,
    Role,
    TenantAccessRequest,
    UserRole,
)
from piggies_vetpharma_track.infrastructure.persistence.models.insights import (
    ConfigurationOverride,
    FxRate,
    InsightsAsyncJob,
    InsightsFxPolicy,
    InsightsSavedView,
    InsightsScopeRule,
    InsightsUserScope,
)
from piggies_vetpharma_track.infrastructure.persistence.models.ledger import InputTransaction
from piggies_vetpharma_track.infrastructure.persistence.models.location import Barn, Bin, Pen, Site
from piggies_vetpharma_track.infrastructure.persistence.models.lots import InventoryLot
from piggies_vetpharma_track.infrastructure.persistence.models.platform import (
    DoseLimitAlert,
    LotExpiryAlert,
    ScheduledJobRun,
    VfdExpiryAlert,
)
from piggies_vetpharma_track.infrastructure.persistence.models.procurement import (
    PurchaseOrder,
    PurchaseOrderLine,
    PurchaseOrderLineReceipt,
    Supplier,
    SupplierContact,
    SupplierIdentifierType,
)
from piggies_vetpharma_track.infrastructure.persistence.models.purchase_request import (
    PurchaseRequest,
    PurchaseRequestLine,
)
from piggies_vetpharma_track.infrastructure.persistence.models.receipt_intelligence import (
    ReceiptAiAssistFeedback,
    ReceiptDocumentBundle,
    ReceiptExtractionRun,
    ReceiptImport,
    ReceiptImportLineFragment,
    ReceiptInvoiceSegment,
    ReceiptPageArtifact,
    ReceiptPendingProduct,
    ReceiptTableSegment,
    ReceiptTotalComponent,
)
from piggies_vetpharma_track.infrastructure.persistence.models.reliability import (
    IdempotencyRecord,
    OutboxEvent,
)
from piggies_vetpharma_track.infrastructure.persistence.models.replenishment import (
    ReplenishmentRequest,
    StockPolicy,
)
from piggies_vetpharma_track.infrastructure.persistence.models.reporting import (
    ProjectorCheckpoint,
    ReadModelStockOnHand,
)
from piggies_vetpharma_track.infrastructure.persistence.models.tenant import Tenant
from piggies_vetpharma_track.infrastructure.persistence.models.transfers import StockTransfer

__all__ = [
    "ApiAccessToken",
    "AnimalGroup",
    "ConfigurationOverride",
    "InsightsAsyncJob",
    "InsightsFxPolicy",
    "InsightsSavedView",
    "InsightsScopeRule",
    "InsightsUserScope",
    "EntityCustomCode",
    "AppUser",
    "Barn",
    "Base",
    "Bin",
    "DoseLimitAlert",
    "ExternalIdentity",
    "TenantAccessRequest",
    "FeedBatch",
    "FeedIngredient",
    "FxRate",
    "IdempotencyRecord",
    "InputTransaction",
    "InventoryCount",
    "InventoryCountLine",
    "InventoryItem",
    "InventoryLot",
    "LotExpiryAlert",
    "MedicalProduct",
    "OutboxEvent",
    "Pen",
    "ProjectorCheckpoint",
    "PurchaseOrder",
    "PurchaseOrderLine",
    "PurchaseOrderLineReceipt",
    "PurchaseRequest",
    "PurchaseRequestLine",
    "Ration",
    "RationLine",
    "ReadModelStockOnHand",
    "ReceiptAiAssistFeedback",
    "ReceiptPendingProduct",
    "ReceiptDocumentBundle",
    "ReceiptExtractionRun",
    "ReceiptImport",
    "ReceiptImportLineFragment",
    "ReceiptInvoiceSegment",
    "ReceiptPageArtifact",
    "ReceiptTableSegment",
    "ReceiptTotalComponent",
    "ProductionStage",
    "ReferenceProduct",
    "ReferenceProductTag",
    "ReplenishmentRequest",
    "Role",
    "ScheduledJobRun",
    "Site",
    "StockPolicy",
    "StockTransfer",
    "Supplier",
    "SupplierContact",
    "SupplierIdentifierType",
    "Tenant",
    "UomConversion",
    "UomType",
    "UomUnit",
    "UserRole",
    "Vfd",
    "VfdExpiryAlert",
]
