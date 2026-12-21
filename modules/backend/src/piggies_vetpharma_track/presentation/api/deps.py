"""FastAPI dependencies that wire ports to use cases."""

# pylint: disable=too-many-lines

from __future__ import annotations

from collections.abc import Callable, Iterator
from functools import lru_cache
from typing import Annotated

import httpx
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session, sessionmaker

from piggies_vetpharma_track.application.ports.ai_cache import AiAnalysisCachePort
from piggies_vetpharma_track.application.ports.decision_model import DecisionModelPort
from piggies_vetpharma_track.application.ports.financial_aspect_model import FinancialAspectModelPort
from piggies_vetpharma_track.application.ports.orchestrator import (
    InsightsJobDispatcher,
    NoOpInsightsJobDispatcher,
    NoOpReceiptExtractionDispatcher,
    ReceiptExtractionDispatcher,
)
from piggies_vetpharma_track.application.ports.session_store import SessionStore
from piggies_vetpharma_track.application.use_cases.adjust_inventory_count_line import (
    AdjustInventoryCountLineHandler,
)
from piggies_vetpharma_track.application.use_cases.approve_replenishment_request import (
    ApproveReplenishmentRequestHandler,
)
from piggies_vetpharma_track.application.use_cases.assign_site_role_grant import AssignSiteRoleGrantHandler
from piggies_vetpharma_track.application.use_cases.authorize_site_scoped_action import (
    AuthorizeSiteScopedActionHandler,
)
from piggies_vetpharma_track.application.use_cases.cancel_stock_transfer import CancelStockTransferHandler
from piggies_vetpharma_track.application.use_cases.close_inventory_count import CloseInventoryCountHandler
from piggies_vetpharma_track.application.use_cases.complete_cognito_login import (
    CompleteCognitoLoginHandler,
)
from piggies_vetpharma_track.application.use_cases.complete_external_login import (
    CompleteExternalLoginHandler,
)
from piggies_vetpharma_track.application.use_cases.complete_inventory_count import (
    CompleteInventoryCountHandler,
)
from piggies_vetpharma_track.application.use_cases.complete_stock_transfer import (
    CompleteStockTransferHandler,
)
from piggies_vetpharma_track.application.use_cases.consume_inventory import ConsumeInventoryHandler
from piggies_vetpharma_track.application.use_cases.correct_ledger_entry import (
    CorrectLedgerEntryHandler,
)
from piggies_vetpharma_track.application.use_cases.correct_purchase_order_metadata import (
    CorrectPurchaseOrderMetadataHandler,
    RestorePurchaseOrderHandler,
    SearchPurchaseOrdersForCorrectionHandler,
    SoftDeletePurchaseOrderHandler,
)
from piggies_vetpharma_track.application.use_cases.corrections_phase2 import (
    CorrectPurchaseOrderLineHandler,
    CorrectStockTransferMetadataHandler,
    ListPurchaseOrderLinesForCorrectionHandler,
    SearchTransfersForCorrectionHandler,
)
from piggies_vetpharma_track.application.use_cases.create_inventory_item import (
    CreateInventoryItemHandler,
)
from piggies_vetpharma_track.application.use_cases.delete_inventory_item import (
    DeleteInventoryItemHandler,
)
from piggies_vetpharma_track.application.use_cases.dispatch_replenishment_request import (
    DispatchReplenishmentRequestHandler,
)
from piggies_vetpharma_track.application.use_cases.draft_receipt_purchase_order import (
    DraftReceiptPurchaseOrderHandler,
)
from piggies_vetpharma_track.application.use_cases.evaluate_reorder_policies import (
    EvaluateReorderPoliciesHandler,
)
from piggies_vetpharma_track.application.use_cases.get_inventory_item import GetInventoryItemHandler
from piggies_vetpharma_track.application.use_cases.initiate_stock_transfer import (
    InitiateStockTransferHandler,
)
from piggies_vetpharma_track.application.use_cases.insights_access import InsightsAccessResolver
from piggies_vetpharma_track.application.use_cases.insights_admin import (
    GetInsightsDisplayConfigHandler,
    GetInsightsScopeHandler,
    ListInsightsAuditHandler,
    ListInsightsSettingsHandler,
    ReplaceInsightsScopeHandler,
    RevokeInsightsOverrideHandler,
    SaveInsightsOverrideHandler,
)
from piggies_vetpharma_track.application.use_cases.insights_ai_triage import (
    EvaluateInsightsAiTriageHandler,
)
from piggies_vetpharma_track.application.use_cases.insights_deep_financial_analysis import (
    RunDeepFinancialAnalysisHandler,
)
from piggies_vetpharma_track.application.use_cases.insights_phase7 import (
    DeleteSavedViewHandler,
    ExportConfigurationHandler,
    FxPolicyHandler,
    ImportConfigurationHandler,
    ListSavedViewsHandler,
    SaveSavedViewHandler,
    UpdateSavedViewHandler,
)
from piggies_vetpharma_track.application.use_cases.insights_reads import (
    ExpiryHandler,
    OverviewHandler,
    PurchasingHandler,
    PurchasingMonthlyHandler,
    StockHandler,
    WasteHandler,
)
from piggies_vetpharma_track.application.use_cases.issue_access_token import IssueAccessTokenHandler
from piggies_vetpharma_track.application.use_cases.list_collection_reads import (
    GetCountHandler,
    GetReplenishmentRequestHandler,
    GetTransferHandler,
    ListCountsHandler,
    ListReplenishmentRequestsHandler,
    ListStockPoliciesHandler,
    ListTransfersHandler,
)
from piggies_vetpharma_track.application.use_cases.list_consumption_tracking import (
    ListConsumptionTrackingHandler,
)
from piggies_vetpharma_track.application.use_cases.list_correction_audits import (
    ListCorrectionAuditsHandler,
)
from piggies_vetpharma_track.application.use_cases.list_count_approvers import ListCountApproversHandler
from piggies_vetpharma_track.application.use_cases.list_count_reliability import (
    ListBinsDueForCountHandler,
    ListUnadjustedVariancesHandler,
)
from piggies_vetpharma_track.application.use_cases.list_inventory_items import ListInventoryItemsHandler
from piggies_vetpharma_track.application.use_cases.list_user_activity import ListUserActivityHandler
from piggies_vetpharma_track.application.use_cases.manage_api_access_tokens import (
    ManageApiAccessTokensHandler,
)
from piggies_vetpharma_track.application.use_cases.manage_compliance import (
    CreateAnimalGroupHandler,
    IssueVfdHandler,
    ListAnimalGroupsHandler,
    ListVfdsHandler,
    RevokeVfdHandler,
    UpdateAnimalGroupHandler,
)
from piggies_vetpharma_track.application.use_cases.manage_custom_codes import (
    ListCustomCodesHandler,
    SetCustomCodeHandler,
)
from piggies_vetpharma_track.application.use_cases.manage_custom_roles import ManageCustomRolesHandler
from piggies_vetpharma_track.application.use_cases.manage_feed_mill import (
    CreateFeedBatchHandler,
    CreateRationHandler,
    GetRationHandler,
    ListFeedBatchesHandler,
    ListRationsHandler,
)
from piggies_vetpharma_track.application.use_cases.manage_locations import (
    ActivateLocationHandler,
    CreateBarnHandler,
    CreateBinHandler,
    CreatePenHandler,
    CreateSiteHandler,
    DeactivateLocationHandler,
    EnsureBarnDefaultStorageHandler,
    GetLocationTreeHandler,
    UpdateBarnHandler,
    UpdateBinHandler,
    UpdatePenHandler,
    UpdateSiteHandler,
)
from piggies_vetpharma_track.application.use_cases.manage_procurement import (
    CancelPurchaseOrderHandler,
    CancelPurchaseOrderLineHandler,
    ConfirmPurchaseOrderHandler,
    CreatePurchaseOrderHandler,
    CreateSupplierHandler,
    DeleteSupplierHandler,
    GetPurchaseOrderHandler,
    ListPurchaseOrdersHandler,
    ListSuppliersHandler,
    UpdateDraftPurchaseOrderHandler,
    UpdateSupplierHandler,
)
from piggies_vetpharma_track.application.use_cases.manage_production_stages import (
    CreateProductionStageHandler,
    ListProductionStagesHandler,
    UpdateProductionStageHandler,
)
from piggies_vetpharma_track.application.use_cases.manage_purchase_order_attachments import (
    DeletePurchaseOrderAttachmentHandler,
    GetPurchaseOrderAttachmentHandler,
    ListPurchaseOrderAttachmentsHandler,
    UploadPurchaseOrderAttachmentHandler,
)
from piggies_vetpharma_track.application.use_cases.manage_purchase_requests import (
    ApprovePurchaseRequestHandler,
    CancelPurchaseRequestHandler,
    ConvertPurchaseRequestHandler,
    CreatePurchaseRequestHandler,
    GetPurchaseRequestHandler,
    ListPurchaseRequestsHandler,
    RejectPurchaseRequestHandler,
)
from piggies_vetpharma_track.application.use_cases.manage_receipt_imports import (
    AttachReceiptDocumentHandler,
    CancelReceiptImportHandler,
    ChangeReceiptDestinationHandler,
    ChangeReceiptSupplierHandler,
    CreateReceiptImportHandler,
    GetReceiptDocumentContentHandler,
    GetReceiptImportHandler,
    ListEligibleReceiptBinsHandler,
    ListReceiptImportsHandler,
    ReopenReceiptImportHandler,
    RequestExtractionHandler,
)
from piggies_vetpharma_track.application.use_cases.manage_reference_products import (
    CreateReferenceProductHandler,
    DeleteReferenceProductHandler,
    ListReferenceProductsHandler,
    ListReferenceProductTagsHandler,
    UpdateReferenceProductHandler,
)
from piggies_vetpharma_track.application.use_cases.manage_supplier_identifier_types import (
    CreateSupplierIdentifierTypeHandler,
    ListSupplierIdentifierTypesHandler,
    UpdateSupplierIdentifierTypeHandler,
)
from piggies_vetpharma_track.application.use_cases.manage_tenant_access_requests import (
    DecideTenantAccessRequestHandler,
    ListTenantAccessRequestsHandler,
)
from piggies_vetpharma_track.application.use_cases.manage_tenant_settings import (
    GetTenantSettingsHandler,
    UpdateTenantSettingsHandler,
)
from piggies_vetpharma_track.application.use_cases.manage_tenant_users import (
    CreateTenantUserHandler,
    DeactivateTenantUserHandler,
    ListTenantUsersHandler,
    UpdateTenantUserHandler,
)
from piggies_vetpharma_track.application.use_cases.manage_uom_catalog import (
    CreateUomTypeHandler,
    CreateUomUnitHandler,
    ListActiveUomUnitsHandler,
    ListUomCatalogHandler,
    SeedUomDefaultsHandler,
    UomCompatibilityService,
    UpdateUomTypeHandler,
    UpdateUomUnitHandler,
)
from piggies_vetpharma_track.application.use_cases.open_inventory_count import OpenInventoryCountHandler
from piggies_vetpharma_track.application.use_cases.prioritize_replenishment_drafts import (
    PrioritizeReplenishmentDraftsHandler,
)
from piggies_vetpharma_track.application.use_cases.provision_receipt_catalog import (
    ProvisionReceiptCatalogHandler,
)
from piggies_vetpharma_track.application.use_cases.query_feed_storage import (
    GetFeedControlSignalsHandler,
    GetFeedStorageSummaryHandler,
)
from piggies_vetpharma_track.application.use_cases.query_stock import QueryStockHandler
from piggies_vetpharma_track.application.use_cases.query_withdrawal_clearance import (
    QueryWithdrawalClearanceHandler,
)
from piggies_vetpharma_track.application.use_cases.receipt_ai_assist_feedback import (
    ExportDetachedReceiptAiAssistFeedbackHandler,
    ListDetachedReceiptAiAssistFeedbackHandler,
    ListReceiptAiAssistFeedbackHandler,
    SubmitReceiptAiAssistFeedbackHandler,
    UpdateDetachedReceiptAiAssistFeedbackHandler,
)
from piggies_vetpharma_track.application.use_cases.receive_purchase_order_line import (
    ReceivePurchaseOrderLineHandler,
)
from piggies_vetpharma_track.application.use_cases.reconstruct_vfd_evidence import (
    ReconstructVfdEvidenceHandler,
)
from piggies_vetpharma_track.application.use_cases.reject_replenishment_request import (
    RejectReplenishmentRequestHandler,
)
from piggies_vetpharma_track.application.use_cases.request_tenant_access import RequestTenantAccessHandler
from piggies_vetpharma_track.application.use_cases.resolve_api_access_token import (
    ResolveApiAccessTokenHandler,
)
from piggies_vetpharma_track.application.use_cases.resolve_auth_context import ResolveAuthContextHandler
from piggies_vetpharma_track.application.use_cases.review_purchase_order_receipt import (
    ReviewPurchaseOrderReceiptHandler,
)
from piggies_vetpharma_track.application.use_cases.search_everything import (
    SearchEverythingHandler,
)
from piggies_vetpharma_track.application.use_cases.search_inventory_items import (
    SearchInventoryItemsHandler,
)
from piggies_vetpharma_track.application.use_cases.search_ledger_transactions import (
    SearchLedgerTransactionsHandler,
)
from piggies_vetpharma_track.application.use_cases.select_external_tenant import (
    SelectExternalTenantHandler,
)
from piggies_vetpharma_track.application.use_cases.stage_receipt_pending_product import (
    DeleteReceiptPendingProductHandler,
    StageReceiptPendingProductHandler,
)
from piggies_vetpharma_track.application.use_cases.start_external_login import StartExternalLoginHandler
from piggies_vetpharma_track.application.use_cases.triage_receipt_import import (
    TriageReceiptImportHandler,
)
from piggies_vetpharma_track.application.use_cases.update_inventory_item import (
    UpdateInventoryItemHandler,
)
from piggies_vetpharma_track.application.use_cases.update_my_profile import UpdateMyProfileHandler
from piggies_vetpharma_track.application.use_cases.update_stock_transfer import (
    UpdateStockTransferHandler,
)
from piggies_vetpharma_track.application.use_cases.upsert_inventory_count_line import (
    UpsertInventoryCountLineHandler,
)
from piggies_vetpharma_track.application.use_cases.upsert_stock_policy import UpsertStockPolicyHandler
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.domain.platform import TenantModuleDisabledError
from piggies_vetpharma_track.infrastructure.auth.argon2_password_hasher import Argon2PasswordHasher
from piggies_vetpharma_track.infrastructure.auth.cognito_idp import CognitoIdpClient, region_from_cognito_issuer
from piggies_vetpharma_track.infrastructure.auth.cognito_jwt import CognitoIdTokenVerifier, cognito_verifier
from piggies_vetpharma_track.infrastructure.auth.jwt_token_service import JwtAccessTokenService
from piggies_vetpharma_track.infrastructure.auth.oauth_flow import (
    HttpxOAuthIdentityVerifier,
    ProviderAuthorizationUrlBuilder,
    oauth_provider_configs,
)
from piggies_vetpharma_track.infrastructure.auth.tenant_selection_token import JwtTenantSelectionTokenService
from piggies_vetpharma_track.infrastructure.cache.redis_session_store import build_session_store
from piggies_vetpharma_track.infrastructure.config.settings import Settings, get_settings
from piggies_vetpharma_track.infrastructure.observability.metrics import get_platform_metrics
from piggies_vetpharma_track.infrastructure.orchestrator.insights_jobs import (
    HatchetInsightsJobDispatcher,
)
from piggies_vetpharma_track.infrastructure.orchestrator.receipt_extract import (
    HatchetReceiptExtractionDispatcher,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.api_access_token_repository import (
    SqlAlchemyApiAccessTokenRepository,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.catalog_query import (
    SqlAlchemyCatalogQuery,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.compliance import (
    SqlAlchemyComplianceRepository,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.consumption_tracking import (
    SqlAlchemyConsumptionTrackingQuery,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.correction_audit_query import (
    SqlAlchemyCorrectionAuditQuery,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.custom_code import (
    SqlAlchemyCustomCodeRepository,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.document_store_factory import (
    build_purchase_order_attachment_repository,
    build_receipt_document_store,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.external_identity_repository import (
    SqlAlchemyExternalIdentityRepository,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.feed_mill import (
    SqlAlchemyFeedMillRepository,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.feed_storage import (
    SqlAlchemyFeedStorageQuery,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.global_search import (
    InventoryItemSearchSource,
    LedgerTransactionSearchSource,
    PurchaseOrderSearchSource,
    PurchaseRequestSearchSource,
    ReplenishmentRequestSearchSource,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.insights import SqlAlchemyInsightsQuery
from piggies_vetpharma_track.infrastructure.persistence.repositories.insights_admin import (
    SqlAlchemyInsightsAdminRepository,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.insights_config import (
    SqlAlchemyInsightsConfigRepository,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.insights_phase7 import (
    SqlAlchemyInsightsPhase7Repository,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.inventory_consumer import (
    SqlAlchemyInventoryConsumer,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.inventory_count import (
    SqlAlchemyInventoryCountWriter,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.inventory_item_query import (
    SqlAlchemyInventoryItemQuery,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.ledger_corrector import (
    SqlAlchemyLedgerCorrector,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.ledger_transaction_query import (
    SqlAlchemyLedgerTransactionQuery,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.location_site_resolver import (
    SqlAlchemyLocationSiteResolver,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.location_tree import (
    SqlAlchemyLocationTreeQuery,
    SqlAlchemyLocationWriter,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.membership_status import (
    SqlAlchemyMembershipStatusReader,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.procurement import (
    SqlAlchemyProcurementRepository,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.production_stage import (
    SqlAlchemyProductionStageRepository,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.purchase_order_auto_receiver import (
    SqlAlchemyPurchaseOrderAutoReceiver,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.purchase_order_line_metadata_correction import (
    SqlAlchemyPurchaseOrderLineCorrectionReader,
    SqlAlchemyPurchaseOrderLineMetadataCorrector,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.purchase_order_line_receiver import (
    SqlAlchemyPurchaseOrderLineReceiver,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.purchase_order_metadata_correction import (
    SqlAlchemyPurchaseOrderMetadataCorrectionQuery,
    SqlAlchemyPurchaseOrderMetadataCorrector,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.purchase_request import (
    SqlAlchemyPurchaseRequestRepository,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.receipt_ai_assist_feedback import (
    SqlAlchemyReceiptAiAssistFeedbackRepository,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.receipt_import import (
    SqlAlchemyReceiptImportRepository,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.reorder_policy_evaluator import (
    SqlAlchemyReorderPolicyEvaluator,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.replenishment_request import (
    SqlAlchemyReplenishmentRequestWriter,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.site_role_grant_repository import (
    SqlAlchemySiteRoleGrantRepository,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.stock_policy import (
    SqlAlchemyStockPolicyWriter,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.stock_query import (
    SqlAlchemyStockQuery,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.stock_transfer import (
    SqlAlchemyStockTransferWriter,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.stock_transfer_metadata_correction import (
    SqlAlchemyStockTransferMetadataCorrectionQuery,
    SqlAlchemyStockTransferMetadataCorrector,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.tenant_access_request_repository import (
    SqlAlchemyTenantAccessRequestRepository,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.tenant_settings_repository import (
    SqlAlchemyTenantSettingsRepository,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.tenant_user_repository import (
    SqlAlchemyTenantUserRepository,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.transaction_bin_lookup import (
    SqlAlchemyTransactionBinLookup,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.uom_catalog import (
    SqlAlchemyUomCatalogRepository,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.user_activity import (
    SqlAlchemyUserActivityRepository,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.user_auth_repository import (
    SqlAlchemyUserAuthRepository,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.vfd_evidence import (
    SqlAlchemyVfdEvidenceQuery,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.withdrawal_clearance import (
    SqlAlchemyWithdrawalClearanceQuery,
)
from piggies_vetpharma_track.infrastructure.persistence.session import set_tenant_rls_context
from piggies_vetpharma_track.infrastructure.persistence.unit_of_work import SqlAlchemyUnitOfWork
from piggies_vetpharma_track.presentation.api.idempotency import (
    IdempotencyGate,
    require_idempotency_key,
)

_bearer_scheme = HTTPBearer(auto_error=False)

_HTTP_UOW = "flush"


def get_app_settings() -> Settings:
    """Resolve process settings (overridable in tests via app.dependency_overrides)."""
    return get_settings()


def get_session_factory(request: Request) -> sessionmaker[Session]:
    """Return the session factory stored on the FastAPI application."""
    factory = request.app.state.session_factory
    if factory is None:
        msg = "session_factory is not configured on the application"
        raise RuntimeError(msg)
    return factory  # type: ignore[no-any-return]


def get_db_session(
    factory: Annotated[sessionmaker[Session], Depends(get_session_factory)],
) -> Iterator[Session]:
    """Yield an unscoped session (login bootstrap before tenant GUC is known)."""
    session = factory()
    try:
        yield session
    finally:
        session.close()


def get_token_service(
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> JwtAccessTokenService:
    """Build the owned JWT token service from settings."""
    return JwtAccessTokenService(settings)


@lru_cache(maxsize=1)
def _session_store_singleton(redis_url: str) -> SessionStore:
    return build_session_store(redis_url)


def get_session_store(
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> SessionStore:
    """Redis idle-session store when REDIS_URL is set; otherwise no-op."""
    return _session_store_singleton(settings.redis_url.strip())


def get_tenant_selection_token_service(
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> JwtTenantSelectionTokenService:
    """Sign the short-lived ticket used to choose among linked tenants."""
    return JwtTenantSelectionTokenService(settings)


def get_password_hasher() -> Argon2PasswordHasher:
    """Build the Argon2 password hasher."""
    return Argon2PasswordHasher()


def get_issue_access_token_handler(
    session: Annotated[Session, Depends(get_db_session)],
    passwords: Annotated[Argon2PasswordHasher, Depends(get_password_hasher)],
    selection_tokens: Annotated[JwtTenantSelectionTokenService, Depends(get_tenant_selection_token_service)],
) -> IssueAccessTokenHandler:
    """Compose password proof. The session is issued only after a tenant is chosen."""
    return IssueAccessTokenHandler(
        users=SqlAlchemyUserAuthRepository(session),
        passwords=passwords,
        selection_tokens=selection_tokens,
    )


def get_http_client() -> Iterator[httpx.Client]:
    """Short-lived HTTP client for one OAuth code exchange. No transaction state is kept."""
    with httpx.Client(timeout=httpx.Timeout(10.0)) as client:
        yield client


def get_start_external_login_handler(
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> StartExternalLoginHandler:
    """Compose the authorize-url use case. Disabled providers are absent from the map."""
    return StartExternalLoginHandler(
        providers=oauth_provider_configs(settings),
        urls=ProviderAuthorizationUrlBuilder(),
    )


def get_oauth_identity_verifier(
    settings: Annotated[Settings, Depends(get_app_settings)],
    client: Annotated[httpx.Client, Depends(get_http_client)],
) -> HttpxOAuthIdentityVerifier:
    """Exchange codes with Google or GitHub. Tests override this dependency."""
    return HttpxOAuthIdentityVerifier(providers=oauth_provider_configs(settings), client=client)


def get_complete_external_login_handler(
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    verifier: Annotated[HttpxOAuthIdentityVerifier, Depends(get_oauth_identity_verifier)],
    selection_tokens: Annotated[JwtTenantSelectionTokenService, Depends(get_tenant_selection_token_service)],
) -> CompleteExternalLoginHandler:
    """Compose social proof. Linking happens when the person picks a tenant."""
    return CompleteExternalLoginHandler(
        providers=oauth_provider_configs(settings),
        identities=SqlAlchemyExternalIdentityRepository(session),
        verifier=verifier,
        selection_tokens=selection_tokens,
    )


def get_cognito_id_token_verifier(
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> CognitoIdTokenVerifier | None:
    """JWKS verifier when Cognito env is fully set; otherwise None (disabled)."""
    if not settings.cognito_enabled():
        return None
    return cognito_verifier(settings.cognito_issuer_url.strip(), settings.cognito_app_client_id.strip())


def get_cognito_idp_client(
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> CognitoIdpClient | None:
    """Password + authorization-code client when secret and Hosted UI base are set."""
    if not settings.cognito_password_enabled():
        return None
    return CognitoIdpClient(
        region=region_from_cognito_issuer(settings.cognito_issuer_url.strip()),
        client_id=settings.cognito_app_client_id.strip(),
        client_secret=settings.cognito_app_client_secret.get_secret_value().strip(),
        hosted_ui_base_url=settings.cognito_hosted_ui_base_url.strip(),
    )


def get_complete_cognito_login_handler(
    session: Annotated[Session, Depends(get_db_session)],
    verifier: Annotated[CognitoIdTokenVerifier | None, Depends(get_cognito_id_token_verifier)],
    selection_tokens: Annotated[JwtTenantSelectionTokenService, Depends(get_tenant_selection_token_service)],
) -> CompleteCognitoLoginHandler:
    """Compose Cognito ID-token proof → tenant-choice ticket."""
    return CompleteCognitoLoginHandler(
        verifier=verifier,
        identities=SqlAlchemyExternalIdentityRepository(session),
        selection_tokens=selection_tokens,
    )


def get_select_external_tenant_handler(
    session: Annotated[Session, Depends(get_db_session)],
    tokens: Annotated[JwtAccessTokenService, Depends(get_token_service)],
    selection_tokens: Annotated[JwtTenantSelectionTokenService, Depends(get_tenant_selection_token_service)],
    sessions: Annotated[SessionStore, Depends(get_session_store)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> SelectExternalTenantHandler:
    """Compose the exchange of a tenant-choice ticket for a session."""
    return SelectExternalTenantHandler(
        identities=SqlAlchemyExternalIdentityRepository(session),
        users=SqlAlchemyTenantUserRepository(session),
        tokens=tokens,
        selection_tokens=selection_tokens,
        settings=SqlAlchemyTenantSettingsRepository(session),
        sessions=sessions,
        jwt_expire_minutes=settings.jwt_expire_minutes,
        session_max_concurrent=settings.session_max_concurrent,
    )


def get_request_tenant_access_handler(
    session: Annotated[Session, Depends(get_db_session)],
    selection_tokens: Annotated[JwtTenantSelectionTokenService, Depends(get_tenant_selection_token_service)],
) -> RequestTenantAccessHandler:
    """Compose access-request create (unscoped session; anti-enumeration)."""
    return RequestTenantAccessHandler(
        requests=SqlAlchemyTenantAccessRequestRepository(session),
        selection_tokens=selection_tokens,
        uow=SqlAlchemyUnitOfWork(session, commit_mode="flush"),
    )


def get_list_tenant_access_requests_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ListTenantAccessRequestsHandler:
    """Compose admin inbox for access requests."""
    return ListTenantAccessRequestsHandler(
        requests=SqlAlchemyTenantAccessRequestRepository(session),
        grants=SqlAlchemySiteRoleGrantRepository(session),
    )


def get_decide_tenant_access_request_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
    passwords: Annotated[Argon2PasswordHasher, Depends(get_password_hasher)],
) -> DecideTenantAccessRequestHandler:
    """Compose approve/reject for access requests."""
    grants = SqlAlchemySiteRoleGrantRepository(session)
    return DecideTenantAccessRequestHandler(
        requests=SqlAlchemyTenantAccessRequestRepository(session),
        users=SqlAlchemyTenantUserRepository(session),
        grants=grants,
        grant_writer=grants,
        passwords=passwords,
        uow=_http_uow(session),
    )


def get_membership_status_reader(
    factory: Annotated[sessionmaker[Session], Depends(get_session_factory)],
    sessions: Annotated[SessionStore, Depends(get_session_store)],
) -> SqlAlchemyMembershipStatusReader:
    """Live is_active + idle policy for JWT resolve (DB + short Redis cache)."""
    return SqlAlchemyMembershipStatusReader(session_factory=factory, sessions=sessions)


def get_resolve_auth_context_handler(
    tokens: Annotated[JwtAccessTokenService, Depends(get_token_service)],
    sessions: Annotated[SessionStore, Depends(get_session_store)],
    memberships: Annotated[SqlAlchemyMembershipStatusReader, Depends(get_membership_status_reader)],
) -> ResolveAuthContextHandler:
    """Compose the bearer-token resolution use case."""
    return ResolveAuthContextHandler(tokens=tokens, sessions=sessions, memberships=memberships)


def get_manage_api_access_tokens_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ManageApiAccessTokensHandler:
    """Compose create, list, and revoke for personal API tokens."""
    return ManageApiAccessTokensHandler(
        tokens=SqlAlchemyApiAccessTokenRepository(session),
        grants=SqlAlchemySiteRoleGrantRepository(session),
    )


def get_auth_context(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
    handler: Annotated[ResolveAuthContextHandler, Depends(get_resolve_auth_context_handler)],
    factory: Annotated[sessionmaker[Session], Depends(get_session_factory)],
    memberships: Annotated[SqlAlchemyMembershipStatusReader, Depends(get_membership_status_reader)],
) -> AuthContext:
    """Validate Authorization: Bearer. ``vpt_`` tokens are personal API tokens; anything else is a session JWT."""
    token = credentials.credentials if credentials is not None else None
    if token is not None and token.startswith("vpt_"):
        session = factory()
        try:
            resolver = ResolveApiAccessTokenHandler(
                tokens=SqlAlchemyApiAccessTokenRepository(session),
                grants=SqlAlchemySiteRoleGrantRepository(session),
                memberships=memberships,
                bind_tenant=lambda tenant_id: set_tenant_rls_context(session, tenant_id),
            )
            context = resolver.handle(token)
            session.commit()
            return context
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()
    return handler.handle(token)


def get_tenant_db_session(
    factory: Annotated[sessionmaker[Session], Depends(get_session_factory)],
    context: Annotated[AuthContext, Depends(get_auth_context)],
) -> Iterator[Session]:
    """Yield a request session bound to JWT tenant_id for PostgreSQL RLS."""
    session = factory()
    try:
        set_tenant_rls_context(session, context.tenant_id)
        yield session
    finally:
        session.close()


def get_idempotency_gate(
    request: Request,
    session: Annotated[Session, Depends(get_tenant_db_session)],
    context: Annotated[AuthContext, Depends(get_auth_context)],
) -> IdempotencyGate:
    """Require Idempotency-Key and bind a same-session replay/record gate."""
    return IdempotencyGate(
        session=session,
        tenant_id=context.tenant_id,
        request=request,
        idempotency_key=require_idempotency_key(request),
    )


def _http_uow(session: Session) -> SqlAlchemyUnitOfWork:
    """Flush-only UoW so the idempotency gate can commit with the domain write."""
    return SqlAlchemyUnitOfWork(session, commit_mode=_HTTP_UOW)


def get_authorize_site_scoped_action_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> AuthorizeSiteScopedActionHandler:
    """Compose live-grant authorization with location → site resolution."""
    grants = SqlAlchemySiteRoleGrantRepository(session)
    return AuthorizeSiteScopedActionHandler(
        grants=grants,
        locations=SqlAlchemyLocationSiteResolver(session),
    )


def _authorizer(session: Session) -> AuthorizeSiteScopedActionHandler:
    return AuthorizeSiteScopedActionHandler(
        grants=SqlAlchemySiteRoleGrantRepository(session),
        locations=SqlAlchemyLocationSiteResolver(session),
    )


def get_manage_custom_roles_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ManageCustomRolesHandler:
    """Compose custom-role list and create."""
    return ManageCustomRolesHandler(grants=SqlAlchemySiteRoleGrantRepository(session))


def get_assign_site_role_grant_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> AssignSiteRoleGrantHandler:
    """Compose admin site-role assignment (caller must hold inventory_manager)."""
    grants = SqlAlchemySiteRoleGrantRepository(session)
    return AssignSiteRoleGrantHandler(grants=grants, writer=grants)


def get_list_tenant_users_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ListTenantUsersHandler:
    """Compose tenant user directory listing (tenant_admin only)."""
    return ListTenantUsersHandler(
        users=SqlAlchemyTenantUserRepository(session),
        grants=SqlAlchemySiteRoleGrantRepository(session),
    )


def get_list_user_activity_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ListUserActivityHandler:
    """Compose per-user activity timeline (tenant_admin only; read-time projection)."""
    return ListUserActivityHandler(
        activity=SqlAlchemyUserActivityRepository(session),
        grants=SqlAlchemySiteRoleGrantRepository(session),
    )


def get_update_my_profile_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
    passwords: Annotated[Argon2PasswordHasher, Depends(get_password_hasher)],
) -> UpdateMyProfileHandler:
    """Compose self-service display name / local password updates."""
    return UpdateMyProfileHandler(
        users=SqlAlchemyTenantUserRepository(session),
        identities=SqlAlchemyExternalIdentityRepository(session),
        passwords=passwords,
        uow=_http_uow(session),
    )


def get_create_tenant_user_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
    passwords: Annotated[Argon2PasswordHasher, Depends(get_password_hasher)],
) -> CreateTenantUserHandler:
    """Compose tenant user creation (tenant_admin only)."""
    return CreateTenantUserHandler(
        users=SqlAlchemyTenantUserRepository(session),
        grants=SqlAlchemySiteRoleGrantRepository(session),
        passwords=passwords,
        uow=_http_uow(session),
    )


def get_update_tenant_user_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
    passwords: Annotated[Argon2PasswordHasher, Depends(get_password_hasher)],
) -> UpdateTenantUserHandler:
    """Compose tenant user profile/password updates (tenant_admin only)."""
    return UpdateTenantUserHandler(
        users=SqlAlchemyTenantUserRepository(session),
        grants=SqlAlchemySiteRoleGrantRepository(session),
        passwords=passwords,
        uow=_http_uow(session),
    )


def get_deactivate_tenant_user_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
    sessions: Annotated[SessionStore, Depends(get_session_store)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> DeactivateTenantUserHandler:
    """Compose tenant user soft-deactivate (tenant_admin only)."""
    return DeactivateTenantUserHandler(
        users=SqlAlchemyTenantUserRepository(session),
        grants=SqlAlchemySiteRoleGrantRepository(session),
        sessions=sessions,
        uow=_http_uow(session),
        jwt_expire_minutes=settings.jwt_expire_minutes,
    )


def get_tenant_settings_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> GetTenantSettingsHandler:
    """Compose tenant settings read for any authenticated caller."""
    return GetTenantSettingsHandler(settings=SqlAlchemyTenantSettingsRepository(session))


def get_update_tenant_settings_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
    sessions: Annotated[SessionStore, Depends(get_session_store)],
) -> UpdateTenantSettingsHandler:
    """Compose tenant settings update (tenant_admin only)."""
    return UpdateTenantSettingsHandler(
        settings=SqlAlchemyTenantSettingsRepository(session),
        grants=SqlAlchemySiteRoleGrantRepository(session),
        sessions=sessions,
        uom_catalog=SqlAlchemyUomCatalogRepository(session),
        uow=_http_uow(session),
    )


def require_compliance_module(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> None:
    """Reject compliance routes when the tenant module flag is off."""
    settings = SqlAlchemyTenantSettingsRepository(session).get(tenant_id=context.tenant_id)
    if not settings.compliance_module_enabled:
        raise TenantModuleDisabledError(module="compliance")


def require_replenishment_module(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> None:
    """Reject replenishment routes when the tenant module flag is off."""
    settings = SqlAlchemyTenantSettingsRepository(session).get(tenant_id=context.tenant_id)
    if not settings.replenishment_module_enabled:
        raise TenantModuleDisabledError(module="replenishment")


def require_procurement_requests(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> None:
    """Reject purchase-request routes when that Compras part is off."""
    settings = SqlAlchemyTenantSettingsRepository(session).get(tenant_id=context.tenant_id)
    if not settings.procurement_requests_enabled:
        raise TenantModuleDisabledError(module="procurement_requests")


def require_procurement_orders(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> None:
    """Reject purchase-order routes when that Compras part is off."""
    settings = SqlAlchemyTenantSettingsRepository(session).get(tenant_id=context.tenant_id)
    if not settings.procurement_orders_enabled:
        raise TenantModuleDisabledError(module="procurement_orders")


def require_procurement_receive(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> None:
    """Reject site-receiving routes when that Compras part is off."""
    settings = SqlAlchemyTenantSettingsRepository(session).get(tenant_id=context.tenant_id)
    if not settings.procurement_receive_enabled:
        raise TenantModuleDisabledError(module="procurement_receive")


def require_procurement_route(
    request: Request,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> None:
    """Gate purchase orders and site receiving. Supplier routes stay open."""
    path = request.url.path
    if "/receive-line" in path:
        require_procurement_receive(context, session)
        return
    if "/purchase-orders" in path:
        require_procurement_orders(context, session)


def require_consume_module(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> None:
    """Reject consume routes when the tenant module flag is off."""
    settings = SqlAlchemyTenantSettingsRepository(session).get(tenant_id=context.tenant_id)
    if not settings.consume_module_enabled:
        raise TenantModuleDisabledError(module="consume")


def require_transfers_module(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> None:
    """Reject transfer routes when the tenant module flag is off."""
    settings = SqlAlchemyTenantSettingsRepository(session).get(tenant_id=context.tenant_id)
    if not settings.transfers_module_enabled:
        raise TenantModuleDisabledError(module="transfers")


def require_ledger_module(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> None:
    """Reject ledger correction routes when the tenant module flag is off."""
    settings = SqlAlchemyTenantSettingsRepository(session).get(tenant_id=context.tenant_id)
    if not settings.ledger_module_enabled:
        raise TenantModuleDisabledError(module="ledger")


def require_feed_mill_module(
    context: Annotated[AuthContext, Depends(get_auth_context)],
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> None:
    """Reject feed-mill routes when the tenant module flag is off."""
    settings = SqlAlchemyTenantSettingsRepository(session).get(tenant_id=context.tenant_id)
    if not settings.feed_mill_module_enabled:
        raise TenantModuleDisabledError(module="feed_mill")


_latency_recorder = get_platform_metrics().as_query_latency_recorder()


def get_query_stock_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> QueryStockHandler:
    """Compose derived stock queries with site-scoped authZ + process-local p95 instrumentation."""
    return QueryStockHandler(
        stock=SqlAlchemyStockQuery(session),
        latency=_latency_recorder,
        authorizer=_authorizer(session),
    )


def get_search_inventory_items_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> SearchInventoryItemsHandler:
    """Compose holistic catalog/stock search with site-scoped authZ."""
    return SearchInventoryItemsHandler(
        items=SqlAlchemyInventoryItemQuery(session),
        authorizer=_authorizer(session),
    )


def get_search_everything_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> SearchEverythingHandler:
    """Compose unified search over txns, items, POs, and requests (grant-scoped)."""
    return SearchEverythingHandler(
        sources=(
            InventoryItemSearchSource(session),
            LedgerTransactionSearchSource(session),
            PurchaseOrderSearchSource(session),
            PurchaseRequestSearchSource(session),
            ReplenishmentRequestSearchSource(session),
        ),
        grants=SqlAlchemySiteRoleGrantRepository(session),
        settings=SqlAlchemyTenantSettingsRepository(session),
        locations=SqlAlchemyLocationSiteResolver(session),
    )


def get_list_inventory_items_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ListInventoryItemsHandler:
    """Compose cursor-paginated catalog listing."""
    return ListInventoryItemsHandler(catalog=SqlAlchemyCatalogQuery(session))


def get_location_tree_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> GetLocationTreeHandler:
    """Compose nested location tree listing."""
    return GetLocationTreeHandler(query=SqlAlchemyLocationTreeQuery(session))


def get_create_site_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> CreateSiteHandler:
    """Compose site creation (bootstrap when empty; else locations.manage)."""
    return CreateSiteHandler(
        writer=SqlAlchemyLocationWriter(session),
        uow=_http_uow(session),
        tree_query=SqlAlchemyLocationTreeQuery(session),
        authorizer=_authorizer(session),
    )


def get_create_barn_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> CreateBarnHandler:
    """Compose barn creation with site authZ + flush-only UoW."""
    return CreateBarnHandler(
        writer=SqlAlchemyLocationWriter(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_ensure_barn_default_storage_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> EnsureBarnDefaultStorageHandler:
    """Compose ensure-default-storage for barn-only working location."""
    return EnsureBarnDefaultStorageHandler(
        writer=SqlAlchemyLocationWriter(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_create_pen_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> CreatePenHandler:
    """Compose pen creation with site authZ + flush-only UoW."""
    return CreatePenHandler(
        writer=SqlAlchemyLocationWriter(session),
        authorizer=_authorizer(session),
        settings=SqlAlchemyTenantSettingsRepository(session),
        uow=_http_uow(session),
    )


def get_create_bin_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> CreateBinHandler:
    """Compose bin creation with site authZ + flush-only UoW."""
    return CreateBinHandler(
        writer=SqlAlchemyLocationWriter(session),
        authorizer=_authorizer(session),
        settings=SqlAlchemyTenantSettingsRepository(session),
        uow=_http_uow(session),
    )


def get_deactivate_location_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> DeactivateLocationHandler:
    """Compose location soft-deactivate with site authZ + flush-only UoW."""
    return DeactivateLocationHandler(
        writer=SqlAlchemyLocationWriter(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_activate_location_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ActivateLocationHandler:
    """Compose location soft-reactivate with site authZ + flush-only UoW."""
    return ActivateLocationHandler(
        writer=SqlAlchemyLocationWriter(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_update_site_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> UpdateSiteHandler:
    """Compose site update with site authZ + flush-only UoW."""
    return UpdateSiteHandler(
        writer=SqlAlchemyLocationWriter(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_update_barn_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> UpdateBarnHandler:
    """Compose barn update with site authZ + flush-only UoW."""
    return UpdateBarnHandler(
        writer=SqlAlchemyLocationWriter(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_update_pen_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> UpdatePenHandler:
    """Compose pen update with site authZ + flush-only UoW."""
    return UpdatePenHandler(
        writer=SqlAlchemyLocationWriter(session),
        authorizer=_authorizer(session),
        settings=SqlAlchemyTenantSettingsRepository(session),
        uow=_http_uow(session),
    )


def get_update_bin_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> UpdateBinHandler:
    """Compose bin update with site authZ + flush-only UoW."""
    return UpdateBinHandler(
        writer=SqlAlchemyLocationWriter(session),
        authorizer=_authorizer(session),
        settings=SqlAlchemyTenantSettingsRepository(session),
        uow=_http_uow(session),
    )


def _uom_compatibility(session: Session) -> UomCompatibilityService:
    return UomCompatibilityService(
        catalog=SqlAlchemyUomCatalogRepository(session),
        items=SqlAlchemyCatalogQuery(session),
        bins=SqlAlchemyLocationSiteResolver(session),
    )


def get_consume_inventory_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ConsumeInventoryHandler:
    """Compose consume with VFD/dose gating, site authZ, tenant FEFO flag, and Unit of Work."""
    return ConsumeInventoryHandler(
        consumer=SqlAlchemyInventoryConsumer(session),
        authorizer=_authorizer(session),
        uom=_uom_compatibility(session),
        settings=SqlAlchemyTenantSettingsRepository(session),
        uow=_http_uow(session),
    )


def get_receive_purchase_order_line_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ReceivePurchaseOrderLineHandler:
    """Compose PO-line receive with site authZ + SQLAlchemy receiver + UoW."""
    return ReceivePurchaseOrderLineHandler(
        receiver=SqlAlchemyPurchaseOrderLineReceiver(session),
        locations=SqlAlchemyLocationSiteResolver(session),
        uom=_uom_compatibility(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_correct_ledger_entry_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> CorrectLedgerEntryHandler:
    """Compose linked ledger correction with site authZ + SQLAlchemy corrector + UoW."""
    return CorrectLedgerEntryHandler(
        corrector=SqlAlchemyLedgerCorrector(session),
        authorizer=_authorizer(session),
        txn_bins=SqlAlchemyTransactionBinLookup(session),
        uow=_http_uow(session),
    )


def get_search_ledger_transactions_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> SearchLedgerTransactionsHandler:
    """Compose ledger search for correction typeahead (``ledger.correct`` sites)."""
    return SearchLedgerTransactionsHandler(
        ledger=SqlAlchemyLedgerTransactionQuery(session),
        authorizer=_authorizer(session),
    )


def get_list_correction_audits_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ListCorrectionAuditsHandler:
    """Compose site-scoped correction audit history for the ledger module table."""
    return ListCorrectionAuditsHandler(
        query=SqlAlchemyCorrectionAuditQuery(session),
        authorizer=_authorizer(session),
    )


def get_search_purchase_orders_for_correction_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> SearchPurchaseOrdersForCorrectionHandler:
    """PO metadata correction search (``ledger.correct`` at destination site)."""
    return SearchPurchaseOrdersForCorrectionHandler(
        query=SqlAlchemyPurchaseOrderMetadataCorrectionQuery(session),
        authorizer=_authorizer(session),
    )


def get_correct_purchase_order_metadata_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> CorrectPurchaseOrderMetadataHandler:
    """Audited PO header corrections under ledger.correct permission."""
    return CorrectPurchaseOrderMetadataHandler(
        corrector=SqlAlchemyPurchaseOrderMetadataCorrector(session),
        orders=SqlAlchemyProcurementRepository(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_soft_delete_purchase_order_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> SoftDeletePurchaseOrderHandler:
    """Audited soft-delete (cancel) of a purchase order under ledger.correct."""
    return SoftDeletePurchaseOrderHandler(
        corrector=SqlAlchemyPurchaseOrderMetadataCorrector(session),
        orders=SqlAlchemyProcurementRepository(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
        imports=SqlAlchemyReceiptImportRepository(session),
    )


def get_restore_purchase_order_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> RestorePurchaseOrderHandler:
    """Audited restore of a soft-deleted purchase order under ledger.correct."""
    return RestorePurchaseOrderHandler(
        corrector=SqlAlchemyPurchaseOrderMetadataCorrector(session),
        orders=SqlAlchemyProcurementRepository(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_list_purchase_order_lines_for_correction_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ListPurchaseOrderLinesForCorrectionHandler:
    return ListPurchaseOrderLinesForCorrectionHandler(
        reader=SqlAlchemyPurchaseOrderLineCorrectionReader(session),
        orders=SqlAlchemyProcurementRepository(session),
        authorizer=_authorizer(session),
    )


def get_correct_purchase_order_line_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> CorrectPurchaseOrderLineHandler:
    return CorrectPurchaseOrderLineHandler(
        corrector=SqlAlchemyPurchaseOrderLineMetadataCorrector(session),
        orders=SqlAlchemyProcurementRepository(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_search_transfers_for_correction_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> SearchTransfersForCorrectionHandler:
    return SearchTransfersForCorrectionHandler(
        query=SqlAlchemyStockTransferMetadataCorrectionQuery(session),
        authorizer=_authorizer(session),
    )


def get_correct_stock_transfer_metadata_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> CorrectStockTransferMetadataHandler:
    return CorrectStockTransferMetadataHandler(
        corrector=SqlAlchemyStockTransferMetadataCorrector(session),
        transfers=SqlAlchemyStockTransferWriter(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_query_withdrawal_clearance_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> QueryWithdrawalClearanceHandler:
    """Compose live withdrawal clearance from ledger treatment facts."""
    return QueryWithdrawalClearanceHandler(query=SqlAlchemyWithdrawalClearanceQuery(session))


def get_reconstruct_vfd_evidence_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ReconstructVfdEvidenceHandler:
    """Compose VFD evidence reconstruction from ledger + VFD facts."""
    return ReconstructVfdEvidenceHandler(query=SqlAlchemyVfdEvidenceQuery(session))


def get_initiate_stock_transfer_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> InitiateStockTransferHandler:
    """Compose initiate transfer with site authZ + UoM compatibility + SQLAlchemy writer + UoW."""
    return InitiateStockTransferHandler(
        writer=SqlAlchemyStockTransferWriter(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
        uom=_uom_compatibility(session),
    )


def get_update_stock_transfer_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> UpdateStockTransferHandler:
    """Compose update initiated transfer with site authZ + SQLAlchemy writer + UoW."""
    return UpdateStockTransferHandler(
        writer=SqlAlchemyStockTransferWriter(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_complete_stock_transfer_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> CompleteStockTransferHandler:
    """Compose complete transfer with site authZ + SQLAlchemy writer + UoW."""
    return CompleteStockTransferHandler(
        writer=SqlAlchemyStockTransferWriter(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_cancel_stock_transfer_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> CancelStockTransferHandler:
    """Compose cancel transfer with site authZ + SQLAlchemy writer + UoW."""
    return CancelStockTransferHandler(
        writer=SqlAlchemyStockTransferWriter(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_open_inventory_count_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> OpenInventoryCountHandler:
    """Compose open inventory count with site authZ + SQLAlchemy writer + UoW."""
    return OpenInventoryCountHandler(
        writer=SqlAlchemyInventoryCountWriter(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_upsert_inventory_count_line_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> UpsertInventoryCountLineHandler:
    """Compose upsert count line with site authZ + SQLAlchemy writer + UoW."""
    return UpsertInventoryCountLineHandler(
        writer=SqlAlchemyInventoryCountWriter(session),
        authorizer=_authorizer(session),
        uom=_uom_compatibility(session),
        uow=_http_uow(session),
    )


def get_close_inventory_count_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> CloseInventoryCountHandler:
    """Compose close inventory count with site authZ + SQLAlchemy writer + UoW."""
    return CloseInventoryCountHandler(
        writer=SqlAlchemyInventoryCountWriter(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_adjust_inventory_count_line_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> AdjustInventoryCountLineHandler:
    """Compose count-line adjustment with site authZ + SQLAlchemy writer + UoW."""
    return AdjustInventoryCountLineHandler(
        writer=SqlAlchemyInventoryCountWriter(session),
        authorizer=_authorizer(session),
        settings=SqlAlchemyTenantSettingsRepository(session),
        uow=_http_uow(session),
    )


def get_complete_inventory_count_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> CompleteInventoryCountHandler:
    """Compose one-shot complete count with site authZ + SQLAlchemy writer + UoW."""
    return CompleteInventoryCountHandler(
        writer=SqlAlchemyInventoryCountWriter(session),
        authorizer=_authorizer(session),
        uom=_uom_compatibility(session),
        settings=SqlAlchemyTenantSettingsRepository(session),
        uow=_http_uow(session),
    )


def get_upsert_stock_policy_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> UpsertStockPolicyHandler:
    """Compose stock-policy upsert with site authZ + SQLAlchemy writer + UoW."""
    return UpsertStockPolicyHandler(
        writer=SqlAlchemyStockPolicyWriter(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_approve_replenishment_request_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ApproveReplenishmentRequestHandler:
    """Compose versioned approval with live site-scoped authorizer."""
    grants = SqlAlchemySiteRoleGrantRepository(session)
    authorizer = AuthorizeSiteScopedActionHandler(
        grants=grants,
        locations=SqlAlchemyLocationSiteResolver(session),
    )
    return ApproveReplenishmentRequestHandler(
        writer=SqlAlchemyReplenishmentRequestWriter(session),
        authorizer=authorizer,
        uow=_http_uow(session),
    )


def get_reject_replenishment_request_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> RejectReplenishmentRequestHandler:
    """Compose versioned reject with live site-scoped authorizer."""
    grants = SqlAlchemySiteRoleGrantRepository(session)
    authorizer = AuthorizeSiteScopedActionHandler(
        grants=grants,
        locations=SqlAlchemyLocationSiteResolver(session),
    )
    return RejectReplenishmentRequestHandler(
        writer=SqlAlchemyReplenishmentRequestWriter(session),
        authorizer=authorizer,
        uow=_http_uow(session),
    )


def get_dispatch_replenishment_request_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> DispatchReplenishmentRequestHandler:
    """Compose dispatch with approval gate + inventory_manager authorizer."""
    grants = SqlAlchemySiteRoleGrantRepository(session)
    authorizer = AuthorizeSiteScopedActionHandler(
        grants=grants,
        locations=SqlAlchemyLocationSiteResolver(session),
    )
    return DispatchReplenishmentRequestHandler(
        writer=SqlAlchemyReplenishmentRequestWriter(session),
        authorizer=authorizer,
        uow=_http_uow(session),
    )


def get_evaluate_reorder_policies_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> EvaluateReorderPoliciesHandler:
    """Compose reorder evaluation with site authZ + SQLAlchemy evaluator + UoW."""
    return EvaluateReorderPoliciesHandler(
        evaluator=SqlAlchemyReorderPolicyEvaluator(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_get_inventory_item_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> GetInventoryItemHandler:
    """Compose single-item catalog get."""
    return GetInventoryItemHandler(catalog=SqlAlchemyCatalogQuery(session))


def get_create_inventory_item_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> CreateInventoryItemHandler:
    """Compose catalog create with any-site ledger write + flush-only UoW."""
    return CreateInventoryItemHandler(
        writer=SqlAlchemyCatalogQuery(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_update_inventory_item_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> UpdateInventoryItemHandler:
    """Compose catalog item update with any-site ledger write + flush-only UoW."""
    return UpdateInventoryItemHandler(
        writer=SqlAlchemyCatalogQuery(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_list_reference_products_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ListReferenceProductsHandler:
    """function get_list_reference_products_handler."""
    return ListReferenceProductsHandler(repo=SqlAlchemyCatalogQuery(session))


def get_list_reference_product_tags_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ListReferenceProductTagsHandler:
    """Compose distinct tag listing over tenant reference products."""
    return ListReferenceProductTagsHandler(repo=SqlAlchemyCatalogQuery(session))


def get_create_reference_product_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> CreateReferenceProductHandler:
    """function get_create_reference_product_handler."""
    return CreateReferenceProductHandler(
        repo=SqlAlchemyCatalogQuery(session),
        authorizer=_authorizer(session),
        uom=_uom_compatibility(session),
        uow=_http_uow(session),
    )


def get_update_reference_product_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> UpdateReferenceProductHandler:
    """Compose reference-product update with any-site ledger write + flush-only UoW."""
    return UpdateReferenceProductHandler(
        repo=SqlAlchemyCatalogQuery(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_delete_reference_product_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> DeleteReferenceProductHandler:
    """Compose reference-product hard-delete with any-site ledger write + flush-only UoW."""
    return DeleteReferenceProductHandler(
        repo=SqlAlchemyCatalogQuery(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_delete_inventory_item_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> DeleteInventoryItemHandler:
    """Compose catalog hard-delete with any-site ledger write + flush-only UoW."""
    return DeleteInventoryItemHandler(
        writer=SqlAlchemyCatalogQuery(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_list_suppliers_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ListSuppliersHandler:
    """Compose paginated supplier listing."""
    return ListSuppliersHandler(
        repo=SqlAlchemyProcurementRepository(session),
        authorizer=_authorizer(session),
    )


def get_create_supplier_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> CreateSupplierHandler:
    """Compose supplier create with any-site ledger write + flush-only UoW."""
    return CreateSupplierHandler(
        repo=SqlAlchemyProcurementRepository(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_update_supplier_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> UpdateSupplierHandler:
    """Compose supplier update with any-site ledger write + flush-only UoW."""
    return UpdateSupplierHandler(
        repo=SqlAlchemyProcurementRepository(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_delete_supplier_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> DeleteSupplierHandler:
    """Compose supplier hard-delete with suppliers.manage + flush-only UoW."""
    return DeleteSupplierHandler(
        repo=SqlAlchemyProcurementRepository(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_list_purchase_orders_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ListPurchaseOrdersHandler:
    """Compose paginated purchase-order listing."""
    return ListPurchaseOrdersHandler(
        repo=SqlAlchemyProcurementRepository(session),
        authorizer=_authorizer(session),
    )


def get_get_purchase_order_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> GetPurchaseOrderHandler:
    """Compose purchase-order detail get."""
    return GetPurchaseOrderHandler(
        repo=SqlAlchemyProcurementRepository(session),
        authorizer=_authorizer(session),
    )


def get_create_purchase_order_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> CreatePurchaseOrderHandler:
    """Compose purchase-order create with site authZ + flush-only UoW."""
    return CreatePurchaseOrderHandler(
        repo=SqlAlchemyProcurementRepository(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_update_draft_purchase_order_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> UpdateDraftPurchaseOrderHandler:
    """Compose draft purchase-order update with site authZ + flush-only UoW."""
    return UpdateDraftPurchaseOrderHandler(
        repo=SqlAlchemyProcurementRepository(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
        imports=SqlAlchemyReceiptImportRepository(session),
    )


def get_upload_purchase_order_attachment_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> UploadPurchaseOrderAttachmentHandler:
    """Compose PO receipt upload with site authZ + flush-only UoW."""
    return UploadPurchaseOrderAttachmentHandler(
        attachments=build_purchase_order_attachment_repository(session, settings),
        procurement=SqlAlchemyProcurementRepository(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_delete_purchase_order_attachment_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> DeletePurchaseOrderAttachmentHandler:
    """Compose PO receipt removal with site authZ + flush-only UoW."""
    return DeletePurchaseOrderAttachmentHandler(
        attachments=build_purchase_order_attachment_repository(session, settings),
        procurement=SqlAlchemyProcurementRepository(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_list_purchase_order_attachments_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> ListPurchaseOrderAttachmentsHandler:
    """Compose PO receipt listing."""
    return ListPurchaseOrderAttachmentsHandler(
        attachments=build_purchase_order_attachment_repository(session, settings),
        procurement=SqlAlchemyProcurementRepository(session),
        authorizer=_authorizer(session),
    )


def get_get_purchase_order_attachment_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> GetPurchaseOrderAttachmentHandler:
    """Compose PO receipt download."""
    return GetPurchaseOrderAttachmentHandler(
        attachments=build_purchase_order_attachment_repository(session, settings),
        procurement=SqlAlchemyProcurementRepository(session),
        authorizer=_authorizer(session),
    )


def get_confirm_purchase_order_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ConfirmPurchaseOrderHandler:
    """Compose purchase-order confirm with site authZ + flush-only UoW."""
    return ConfirmPurchaseOrderHandler(
        repo=SqlAlchemyProcurementRepository(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
        imports=SqlAlchemyReceiptImportRepository(session),
        settings=SqlAlchemyTenantSettingsRepository(session),
        auto_receiver=SqlAlchemyPurchaseOrderAutoReceiver(
            session,
            uom=_uom_compatibility(session),
        ),
        catalog=SqlAlchemyCatalogQuery(session),
    )


def get_cancel_purchase_order_line_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> CancelPurchaseOrderLineHandler:
    """Compose PO-line cancel with site authZ + flush-only UoW."""
    return CancelPurchaseOrderLineHandler(
        repo=SqlAlchemyProcurementRepository(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_cancel_purchase_order_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> CancelPurchaseOrderHandler:
    """function get_cancel_purchase_order_handler."""
    return CancelPurchaseOrderHandler(
        repo=SqlAlchemyProcurementRepository(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
        imports=SqlAlchemyReceiptImportRepository(session),
    )


def get_list_purchase_requests_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ListPurchaseRequestsHandler:
    """function get_list_purchase_requests_handler."""
    return ListPurchaseRequestsHandler(
        repo=SqlAlchemyPurchaseRequestRepository(session),
        authorizer=_authorizer(session),
    )


def get_get_purchase_request_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> GetPurchaseRequestHandler:
    """function get_get_purchase_request_handler."""
    return GetPurchaseRequestHandler(
        repo=SqlAlchemyPurchaseRequestRepository(session),
        authorizer=_authorizer(session),
    )


def get_create_purchase_request_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> CreatePurchaseRequestHandler:
    """function get_create_purchase_request_handler."""
    return CreatePurchaseRequestHandler(
        repo=SqlAlchemyPurchaseRequestRepository(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_approve_purchase_request_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ApprovePurchaseRequestHandler:
    """function get_approve_purchase_request_handler."""
    return ApprovePurchaseRequestHandler(
        repo=SqlAlchemyPurchaseRequestRepository(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_reject_purchase_request_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> RejectPurchaseRequestHandler:
    """function get_reject_purchase_request_handler."""
    return RejectPurchaseRequestHandler(
        repo=SqlAlchemyPurchaseRequestRepository(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_cancel_purchase_request_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> CancelPurchaseRequestHandler:
    """function get_cancel_purchase_request_handler."""
    return CancelPurchaseRequestHandler(
        repo=SqlAlchemyPurchaseRequestRepository(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_convert_purchase_request_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ConvertPurchaseRequestHandler:
    """function get_convert_purchase_request_handler."""
    return ConvertPurchaseRequestHandler(
        repo=SqlAlchemyPurchaseRequestRepository(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_list_animal_groups_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ListAnimalGroupsHandler:
    """Compose animal-group listing by site."""
    return ListAnimalGroupsHandler(
        repo=SqlAlchemyComplianceRepository(session),
        authorizer=_authorizer(session),
    )


def get_create_animal_group_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> CreateAnimalGroupHandler:
    """Compose animal-group create with VFD-manage authZ + flush-only UoW."""
    return CreateAnimalGroupHandler(
        repo=SqlAlchemyComplianceRepository(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_update_animal_group_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> UpdateAnimalGroupHandler:
    """Compose animal-group update with VFD-manage authZ + flush-only UoW."""
    return UpdateAnimalGroupHandler(
        repo=SqlAlchemyComplianceRepository(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_list_vfds_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ListVfdsHandler:
    """Compose VFD listing by animal group or site."""
    return ListVfdsHandler(
        repo=SqlAlchemyComplianceRepository(session),
        authorizer=_authorizer(session),
    )


def get_issue_vfd_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> IssueVfdHandler:
    """Compose VFD issue with VFD-manage authZ + flush-only UoW."""
    return IssueVfdHandler(
        repo=SqlAlchemyComplianceRepository(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_revoke_vfd_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> RevokeVfdHandler:
    """Compose VFD revoke with VFD-manage authZ + flush-only UoW."""
    return RevokeVfdHandler(
        repo=SqlAlchemyComplianceRepository(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_list_rations_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ListRationsHandler:
    """Compose paginated ration listing."""
    return ListRationsHandler(
        repo=SqlAlchemyFeedMillRepository(session),
        authorizer=_authorizer(session),
    )


def get_get_ration_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> GetRationHandler:
    """Compose ration detail get."""
    return GetRationHandler(
        repo=SqlAlchemyFeedMillRepository(session),
        authorizer=_authorizer(session),
    )


def get_create_ration_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> CreateRationHandler:
    """Compose ration create with any-site ledger write + flush-only UoW."""
    return CreateRationHandler(
        repo=SqlAlchemyFeedMillRepository(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_list_feed_batches_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ListFeedBatchesHandler:
    """Compose paginated feed-batch listing."""
    return ListFeedBatchesHandler(
        repo=SqlAlchemyFeedMillRepository(session),
        authorizer=_authorizer(session),
    )


def get_create_feed_batch_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> CreateFeedBatchHandler:
    """Compose feed-batch create with any-site ledger write + flush-only UoW."""
    return CreateFeedBatchHandler(
        repo=SqlAlchemyFeedMillRepository(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_list_transfers_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ListTransfersHandler:
    """Compose paginated transfer listing."""
    return ListTransfersHandler(
        writer=SqlAlchemyStockTransferWriter(session),
        authorizer=_authorizer(session),
    )


def get_get_transfer_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> GetTransferHandler:
    """Compose single transfer get."""
    return GetTransferHandler(
        writer=SqlAlchemyStockTransferWriter(session),
        authorizer=_authorizer(session),
    )


def get_list_counts_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ListCountsHandler:
    """Compose paginated inventory-count listing."""
    return ListCountsHandler(
        writer=SqlAlchemyInventoryCountWriter(session),
        authorizer=_authorizer(session),
    )


def get_list_unadjusted_variances_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ListUnadjustedVariancesHandler:
    """Compose unadjusted variance exception listing."""
    return ListUnadjustedVariancesHandler(
        writer=SqlAlchemyInventoryCountWriter(session),
        settings=SqlAlchemyTenantSettingsRepository(session),
        authorizer=_authorizer(session),
    )


def get_list_bins_due_for_count_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ListBinsDueForCountHandler:
    """Compose bins-due-for-count listing."""
    return ListBinsDueForCountHandler(
        writer=SqlAlchemyInventoryCountWriter(session),
        settings=SqlAlchemyTenantSettingsRepository(session),
        authorizer=_authorizer(session),
    )


def _insights_access(session: Session) -> InsightsAccessResolver:
    """Live grants, stored scope and rules, overrides, and tenant flags for one request."""
    return InsightsAccessResolver(
        grants=SqlAlchemySiteRoleGrantRepository(session),
        config=SqlAlchemyInsightsConfigRepository(session),
        tenant_settings=SqlAlchemyTenantSettingsRepository(session),
    )


def get_insights_overview_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> OverviewHandler:
    """Compose the management overview read."""
    query = SqlAlchemyInsightsQuery(session)
    access = _insights_access(session)
    fx = FxPolicyHandler(
        repo=SqlAlchemyInsightsPhase7Repository(session),
        grants=SqlAlchemySiteRoleGrantRepository(session),
        uow=_http_uow(session),
    )
    return OverviewHandler(access=access, query=query, expiry=ExpiryHandler(access=access, query=query), fx=fx)


def get_insights_stock_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> StockHandler:
    """Compose the stock and days-of-cover read."""
    return StockHandler(access=_insights_access(session), query=SqlAlchemyInsightsQuery(session))


def get_insights_waste_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> WasteHandler:
    """Compose the waste read."""
    return WasteHandler(access=_insights_access(session), query=SqlAlchemyInsightsQuery(session))


def get_insights_purchasing_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> PurchasingHandler:
    """Compose the purchasing read."""
    return PurchasingHandler(access=_insights_access(session), query=SqlAlchemyInsightsQuery(session))


def get_insights_purchasing_monthly_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> PurchasingMonthlyHandler:
    """Compose the month-by-month purchasing read."""
    return PurchasingMonthlyHandler(access=_insights_access(session), query=SqlAlchemyInsightsQuery(session))


def get_insights_expiry_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ExpiryHandler:
    """Compose the expiry exposure read."""
    return ExpiryHandler(access=_insights_access(session), query=SqlAlchemyInsightsQuery(session))


@lru_cache(maxsize=1)
def _ai_cache_singleton(redis_url: str) -> AiAnalysisCachePort:
    from piggies_vetpharma_track.infrastructure.cache.ai_analysis_cache import build_ai_cache

    return build_ai_cache(redis_url)


def get_ai_analysis_cache(
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> AiAnalysisCachePort:
    """Redis AI analysis cache when configured; bounded in-memory LRU fallback otherwise."""
    return _ai_cache_singleton(settings.redis_url.strip())


@lru_cache(maxsize=1)
def _decision_model_singleton(base_url: str, api_key: str, timeout_seconds: float) -> DecisionModelPort:
    from piggies_vetpharma_track.infrastructure.ai.kev_systemone_client import build_decision_model_port

    return build_decision_model_port(
        base_url=base_url,
        api_key=api_key,
        timeout_seconds=timeout_seconds,
    )


def get_decision_model_port(
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> DecisionModelPort:
    """Bind Kev-0.8B HTTP client when configured; non-fatal null client otherwise."""
    return _decision_model_singleton(
        settings.kev_base_url.strip(),
        settings.kev_api_key,
        settings.kev_timeout_seconds,
    )


@lru_cache(maxsize=1)
def _financial_aspect_model_singleton(
    base_url: str,
    api_key: str,
    score_head_path: str,
    timeout_seconds: float,
) -> FinancialAspectModelPort:
    from piggies_vetpharma_track.infrastructure.ai.finsentqwen_llama_client import (
        build_financial_aspect_model_port,
    )

    return build_financial_aspect_model_port(
        base_url=base_url,
        api_key=api_key,
        score_head_path=score_head_path,
        timeout_seconds=timeout_seconds,
    )


def get_financial_aspect_model_port(
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> FinancialAspectModelPort:
    """Bind FinSentQwen-14B client when URL & score head exist; non-fatal null client otherwise."""
    return _financial_aspect_model_singleton(
        settings.finsentqwen_base_url.strip(),
        settings.finsentqwen_api_key,
        settings.finsentqwen_score_head_path.strip(),
        settings.finsentqwen_timeout_seconds,
    )


def get_deep_financial_analysis_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    decision_model: Annotated[DecisionModelPort, Depends(get_decision_model_port)],
    financial_model: Annotated[FinancialAspectModelPort, Depends(get_financial_aspect_model_port)],
    cache: Annotated[AiAnalysisCachePort, Depends(get_ai_analysis_cache)],
) -> RunDeepFinancialAnalysisHandler:
    """Compose Phase 3 dual-model financial analysis."""
    query = SqlAlchemyInsightsQuery(session)
    access = _insights_access(session)
    fx = FxPolicyHandler(
        repo=SqlAlchemyInsightsPhase7Repository(session),
        grants=SqlAlchemySiteRoleGrantRepository(session),
        uow=_http_uow(session),
    )
    expiry = ExpiryHandler(access=access, query=query)
    return RunDeepFinancialAnalysisHandler(
        access=access,
        overview=OverviewHandler(access=access, query=query, expiry=expiry, fx=fx),
        stock=StockHandler(access=access, query=query),
        purchasing=PurchasingHandler(access=access, query=query),
        waste=WasteHandler(access=access, query=query),
        expiry=expiry,
        decision_model=decision_model,
        financial_model=financial_model,
        cache=cache,
        cache_ttl_seconds=settings.ai_cache_ttl_seconds,
    )


def get_insights_ai_triage_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    decision_model: Annotated[DecisionModelPort, Depends(get_decision_model_port)],
    cache: Annotated[AiAnalysisCachePort, Depends(get_ai_analysis_cache)],
) -> EvaluateInsightsAiTriageHandler:
    """Compose on-demand Phase 1 Insights AI triage."""
    query = SqlAlchemyInsightsQuery(session)
    access = _insights_access(session)
    fx = FxPolicyHandler(
        repo=SqlAlchemyInsightsPhase7Repository(session),
        grants=SqlAlchemySiteRoleGrantRepository(session),
        uow=_http_uow(session),
    )
    expiry = ExpiryHandler(access=access, query=query)
    return EvaluateInsightsAiTriageHandler(
        access=access,
        overview=OverviewHandler(access=access, query=query, expiry=expiry, fx=fx),
        stock=StockHandler(access=access, query=query),
        purchasing=PurchasingHandler(access=access, query=query),
        waste=WasteHandler(access=access, query=query),
        expiry=expiry,
        decision_model=decision_model,
        cache=cache,
        cache_ttl_seconds=settings.ai_cache_ttl_seconds,
    )


def get_triage_receipt_import_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
    decision_model: Annotated[DecisionModelPort, Depends(get_decision_model_port)],
) -> TriageReceiptImportHandler:
    """Compose on-demand Phase 2 Receipt Intelligence line triage."""
    authorizer = _authorizer(session)
    imports = SqlAlchemyReceiptImportRepository(session)
    return TriageReceiptImportHandler(
        imports=imports,
        authorizer=authorizer,
        decision_model=decision_model,
        feedback=ListReceiptAiAssistFeedbackHandler(
            feedback=SqlAlchemyReceiptAiAssistFeedbackRepository(session),
            imports=imports,
            authorizer=authorizer,
        ),
    )


def get_submit_receipt_ai_assist_feedback_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> SubmitReceiptAiAssistFeedbackHandler:
    """Compose store-and-review thumbs feedback for AI assist lines."""
    return SubmitReceiptAiAssistFeedbackHandler(
        feedback=SqlAlchemyReceiptAiAssistFeedbackRepository(session),
        imports=SqlAlchemyReceiptImportRepository(session),
        authorizer=_authorizer(session),
    )


def get_list_receipt_ai_assist_feedback_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ListReceiptAiAssistFeedbackHandler:
    """Compose review listing of AI assist thumbs feedback."""
    return ListReceiptAiAssistFeedbackHandler(
        feedback=SqlAlchemyReceiptAiAssistFeedbackRepository(session),
        imports=SqlAlchemyReceiptImportRepository(session),
        authorizer=_authorizer(session),
    )


def get_list_detached_receipt_ai_assist_feedback_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ListDetachedReceiptAiAssistFeedbackHandler:
    """Compose tenant-wide archive of AI assist votes after import purge."""
    return ListDetachedReceiptAiAssistFeedbackHandler(
        feedback=SqlAlchemyReceiptAiAssistFeedbackRepository(session),
        authorizer=_authorizer(session),
    )


def get_export_detached_receipt_ai_assist_feedback_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ExportDetachedReceiptAiAssistFeedbackHandler:
    """Compose tenant-admin CSV export of detached AI assist votes."""
    return ExportDetachedReceiptAiAssistFeedbackHandler(
        feedback=SqlAlchemyReceiptAiAssistFeedbackRepository(session),
        authorizer=_authorizer(session),
    )


def get_update_detached_receipt_ai_assist_feedback_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> UpdateDetachedReceiptAiAssistFeedbackHandler:
    """Compose update of detached AI assist votes (receipts.write on any site)."""
    return UpdateDetachedReceiptAiAssistFeedbackHandler(
        feedback=SqlAlchemyReceiptAiAssistFeedbackRepository(session),
        authorizer=_authorizer(session),
    )


def get_prioritize_replenishment_drafts_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
    decision_model: Annotated[DecisionModelPort, Depends(get_decision_model_port)],
) -> PrioritizeReplenishmentDraftsHandler:
    """Compose on-demand Phase 2 Replenishment draft prioritization."""
    return PrioritizeReplenishmentDraftsHandler(
        requests=SqlAlchemyReplenishmentRequestWriter(session),
        policies=SqlAlchemyStockPolicyWriter(session),
        stock=SqlAlchemyStockQuery(session),
        locations=SqlAlchemyLocationSiteResolver(session),
        grants=SqlAlchemySiteRoleGrantRepository(session),
        decision_model=decision_model,
    )


def get_list_consumption_tracking_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ListConsumptionTrackingHandler:
    """Compose the consumption & purchase tracker read."""
    return ListConsumptionTrackingHandler(
        query=SqlAlchemyConsumptionTrackingQuery(session),
        access=_insights_access(session),
        facts=SqlAlchemyInsightsQuery(session),
    )


def get_list_count_approvers_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ListCountApproversHandler:
    """Compose site approver listing for count adjust pickers."""
    return ListCountApproversHandler(
        authorizer=_authorizer(session),
        grants=SqlAlchemySiteRoleGrantRepository(session),
    )


def get_get_count_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> GetCountHandler:
    """Compose single inventory-count get."""
    return GetCountHandler(
        writer=SqlAlchemyInventoryCountWriter(session),
        authorizer=_authorizer(session),
    )


def get_list_replenishment_requests_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ListReplenishmentRequestsHandler:
    """Compose paginated replenishment-request listing."""
    return ListReplenishmentRequestsHandler(
        writer=SqlAlchemyReplenishmentRequestWriter(session),
        authorizer=_authorizer(session),
    )


def get_get_replenishment_request_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> GetReplenishmentRequestHandler:
    """Compose single replenishment-request get."""
    return GetReplenishmentRequestHandler(
        writer=SqlAlchemyReplenishmentRequestWriter(session),
        authorizer=_authorizer(session),
    )


def get_list_stock_policies_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ListStockPoliciesHandler:
    """Compose stock-policy listing."""
    return ListStockPoliciesHandler(
        writer=SqlAlchemyStockPolicyWriter(session),
        authorizer=_authorizer(session),
    )


def get_list_supplier_identifier_types_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ListSupplierIdentifierTypesHandler:
    """function get_list_supplier_identifier_types_handler."""
    return ListSupplierIdentifierTypesHandler(
        repo=SqlAlchemyProcurementRepository(session),
        grants=SqlAlchemySiteRoleGrantRepository(session),
    )


def get_create_supplier_identifier_type_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> CreateSupplierIdentifierTypeHandler:
    """function get_create_supplier_identifier_type_handler."""
    return CreateSupplierIdentifierTypeHandler(
        repo=SqlAlchemyProcurementRepository(session),
        grants=SqlAlchemySiteRoleGrantRepository(session),
        uow=_http_uow(session),
    )


def get_update_supplier_identifier_type_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> UpdateSupplierIdentifierTypeHandler:
    """function get_update_supplier_identifier_type_handler."""
    return UpdateSupplierIdentifierTypeHandler(
        repo=SqlAlchemyProcurementRepository(session),
        grants=SqlAlchemySiteRoleGrantRepository(session),
        uow=_http_uow(session),
    )


def get_list_production_stages_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ListProductionStagesHandler:
    """Compose production-stage listing."""
    return ListProductionStagesHandler(
        repo=SqlAlchemyProductionStageRepository(session),
        grants=SqlAlchemySiteRoleGrantRepository(session),
    )


def get_create_production_stage_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> CreateProductionStageHandler:
    """Compose production-stage create."""
    return CreateProductionStageHandler(
        repo=SqlAlchemyProductionStageRepository(session),
        grants=SqlAlchemySiteRoleGrantRepository(session),
        uow=_http_uow(session),
    )


def get_update_production_stage_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> UpdateProductionStageHandler:
    """Compose production-stage update."""
    return UpdateProductionStageHandler(
        repo=SqlAlchemyProductionStageRepository(session),
        grants=SqlAlchemySiteRoleGrantRepository(session),
        uow=_http_uow(session),
    )


def get_list_uom_catalog_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ListUomCatalogHandler:
    """function get_list_uom_catalog_handler."""
    return ListUomCatalogHandler(
        catalog=SqlAlchemyUomCatalogRepository(session),
        grants=SqlAlchemySiteRoleGrantRepository(session),
    )


def get_create_uom_type_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> CreateUomTypeHandler:
    """function get_create_uom_type_handler."""
    return CreateUomTypeHandler(
        catalog=SqlAlchemyUomCatalogRepository(session),
        grants=SqlAlchemySiteRoleGrantRepository(session),
        uow=_http_uow(session),
    )


def get_create_uom_unit_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> CreateUomUnitHandler:
    """function get_create_uom_unit_handler."""
    return CreateUomUnitHandler(
        catalog=SqlAlchemyUomCatalogRepository(session),
        grants=SqlAlchemySiteRoleGrantRepository(session),
        uow=_http_uow(session),
    )


def get_set_uom_type_active_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> UpdateUomTypeHandler:
    """Patch UoM type active flag and/or bilingual labels."""
    return UpdateUomTypeHandler(
        catalog=SqlAlchemyUomCatalogRepository(session),
        grants=SqlAlchemySiteRoleGrantRepository(session),
        uow=_http_uow(session),
    )


def get_set_uom_unit_active_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> UpdateUomUnitHandler:
    """Patch UoM unit active flag and/or bilingual labels."""
    return UpdateUomUnitHandler(
        catalog=SqlAlchemyUomCatalogRepository(session),
        grants=SqlAlchemySiteRoleGrantRepository(session),
        uow=_http_uow(session),
    )


def get_seed_uom_defaults_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> SeedUomDefaultsHandler:
    """function get_seed_uom_defaults_handler."""
    return SeedUomDefaultsHandler(
        catalog=SqlAlchemyUomCatalogRepository(session),
        grants=SqlAlchemySiteRoleGrantRepository(session),
        uow=_http_uow(session),
    )


def get_list_active_uom_units_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ListActiveUomUnitsHandler:
    """function get_list_active_uom_units_handler."""
    return ListActiveUomUnitsHandler(
        catalog=SqlAlchemyUomCatalogRepository(session),
        uow=SqlAlchemyUnitOfWork(session, commit_mode="commit"),
    )


def get_create_receipt_import_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> CreateReceiptImportHandler:
    """Compose receipt-import create with site ledger write and flush-only UoW."""
    return CreateReceiptImportHandler(
        repo=SqlAlchemyReceiptImportRepository(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_list_eligible_receipt_bins_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ListEligibleReceiptBinsHandler:
    """Compose eligible destination-bin query filtered by feed storage mode."""
    return ListEligibleReceiptBinsHandler(
        repo=SqlAlchemyReceiptImportRepository(session),
        authorizer=_authorizer(session),
    )


def get_draft_receipt_purchase_order_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> DraftReceiptPurchaseOrderHandler:
    """Compose receipt parsing with draft purchase-order create. No stock receive."""
    authorizer = _authorizer(session)
    procurement = SqlAlchemyProcurementRepository(session)
    attachments = build_purchase_order_attachment_repository(session, settings)
    uow = _http_uow(session)
    return DraftReceiptPurchaseOrderHandler(
        imports=SqlAlchemyReceiptImportRepository(session),
        orders=procurement,
        creator=CreatePurchaseOrderHandler(
            repo=procurement,
            authorizer=authorizer,
            uow=uow,
        ),
        authorizer=authorizer,
        documents=build_receipt_document_store(session, settings),
        attachments=attachments,
        settings=SqlAlchemyTenantSettingsRepository(session),
        uploader=UploadPurchaseOrderAttachmentHandler(
            attachments=attachments,
            procurement=procurement,
            authorizer=authorizer,
            uow=uow,
        ),
    )


def get_provision_receipt_catalog_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ProvisionReceiptCatalogHandler:
    """Compose receipt catalog registration (products + supplier items)."""
    authorizer = _authorizer(session)
    return ProvisionReceiptCatalogHandler(
        imports=SqlAlchemyReceiptImportRepository(session),
        orders=SqlAlchemyProcurementRepository(session),
        catalog=SqlAlchemyCatalogQuery(session),
        authorizer=authorizer,
        uom=_uom_compatibility(session),
        uow=_http_uow(session),
        settings=SqlAlchemyTenantSettingsRepository(session),
    )


def get_stage_receipt_pending_product_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> StageReceiptPendingProductHandler:
    """Compose receipt pending-product staging (no catalog writes until PO approval)."""
    return StageReceiptPendingProductHandler(
        imports=SqlAlchemyReceiptImportRepository(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
        settings=SqlAlchemyTenantSettingsRepository(session),
    )


def get_delete_receipt_pending_product_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> DeleteReceiptPendingProductHandler:
    """Compose removal of a staged pending-product proposal."""
    return DeleteReceiptPendingProductHandler(
        imports=SqlAlchemyReceiptImportRepository(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_list_custom_codes_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ListCustomCodesHandler:
    """Compose the custom-code list read."""
    return ListCustomCodesHandler(repo=SqlAlchemyCustomCodeRepository(session))


def get_set_custom_code_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> SetCustomCodeHandler:
    """Compose the custom-code write with a permission check per entity type."""
    return SetCustomCodeHandler(
        repo=SqlAlchemyCustomCodeRepository(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_review_purchase_order_receipt_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ReviewPurchaseOrderReceiptHandler:
    """Compose the read-only receipt review for one purchase order."""
    return ReviewPurchaseOrderReceiptHandler(
        imports=SqlAlchemyReceiptImportRepository(session),
        orders=SqlAlchemyProcurementRepository(session),
        authorizer=_authorizer(session),
        settings=SqlAlchemyTenantSettingsRepository(session),
    )


def get_list_receipt_imports_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ListReceiptImportsHandler:
    """Compose the receipt-import inbox with a live site grant check."""
    return ListReceiptImportsHandler(
        repo=SqlAlchemyReceiptImportRepository(session),
        authorizer=_authorizer(session),
    )


def get_get_receipt_import_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> GetReceiptImportHandler:
    """Compose receipt-import read with a live site grant check."""
    return GetReceiptImportHandler(
        repo=SqlAlchemyReceiptImportRepository(session),
        authorizer=_authorizer(session),
    )


def _receipt_extraction_dispatcher(
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> ReceiptExtractionDispatcher:
    """Hatchet dispatcher when offload is enabled; otherwise no-op (legacy poller)."""
    if not settings.orchestrator_receipt_extract_enabled:
        return NoOpReceiptExtractionDispatcher()
    return HatchetReceiptExtractionDispatcher()


def get_insights_job_dispatcher(
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> InsightsJobDispatcher:
    """Hatchet Insights job dispatcher when enabled; otherwise inline worker fallback uses no-op enqueue."""
    if not settings.orchestrator_insights_jobs_enabled:
        return NoOpInsightsJobDispatcher()
    return HatchetInsightsJobDispatcher()


def get_attach_receipt_document_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
    extraction_dispatcher: Annotated[ReceiptExtractionDispatcher, Depends(_receipt_extraction_dispatcher)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> AttachReceiptDocumentHandler:
    """Compose PDF attach. Queues extraction and does not receive stock."""
    return AttachReceiptDocumentHandler(
        repo=SqlAlchemyReceiptImportRepository(session),
        documents=build_receipt_document_store(session, settings),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
        extraction_dispatcher=extraction_dispatcher,
    )


def get_request_receipt_extraction_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
    extraction_dispatcher: Annotated[ReceiptExtractionDispatcher, Depends(_receipt_extraction_dispatcher)],
) -> RequestExtractionHandler:
    """Compose a re-queue of extraction. Does not receive stock."""
    return RequestExtractionHandler(
        repo=SqlAlchemyReceiptImportRepository(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
        extraction_dispatcher=extraction_dispatcher,
    )


def get_cancel_receipt_import_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> CancelReceiptImportHandler:
    """Compose import cancellation. Does not receive stock."""
    return CancelReceiptImportHandler(
        repo=SqlAlchemyReceiptImportRepository(session),
        documents=build_receipt_document_store(session, settings),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_reopen_receipt_import_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
    extraction_dispatcher: Annotated[ReceiptExtractionDispatcher, Depends(_receipt_extraction_dispatcher)],
) -> ReopenReceiptImportHandler:
    """Compose reopen + re-parse after approver cancel. Does not receive stock."""
    return ReopenReceiptImportHandler(
        repo=SqlAlchemyReceiptImportRepository(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
        extraction_dispatcher=extraction_dispatcher,
    )


def get_change_receipt_supplier_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ChangeReceiptSupplierHandler:
    """Compose a supplier correction on a receipt still in review. Does not receive stock."""
    return ChangeReceiptSupplierHandler(
        repo=SqlAlchemyReceiptImportRepository(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_change_receipt_destination_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ChangeReceiptDestinationHandler:
    """Compose a site/barn correction on a receipt still in review. Does not receive stock."""
    return ChangeReceiptDestinationHandler(
        repo=SqlAlchemyReceiptImportRepository(session),
        authorizer=_authorizer(session),
        uow=_http_uow(session),
    )


def get_get_receipt_document_content_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> GetReceiptDocumentContentHandler:
    """Compose an authorized read of the original PDF bytes."""
    return GetReceiptDocumentContentHandler(
        repo=SqlAlchemyReceiptImportRepository(session),
        documents=build_receipt_document_store(session, settings),
        authorizer=_authorizer(session),
    )


def _insights_admin[H](make: Callable[..., H], session: Session) -> H:
    """Build an Insights admin handler over live grants. The idempotency gate commits the write."""
    return make(
        repo=SqlAlchemyInsightsAdminRepository(session),
        grants=SqlAlchemySiteRoleGrantRepository(session),
        uow=_http_uow(session),
        tenant_settings=SqlAlchemyTenantSettingsRepository(session),
    )


def get_insights_settings_list_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ListInsightsSettingsHandler:
    """Compose the settings catalog read."""
    return _insights_admin(ListInsightsSettingsHandler, session)


def get_insights_settings_save_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> SaveInsightsOverrideHandler:
    """Compose the setting-value write."""
    return _insights_admin(SaveInsightsOverrideHandler, session)


def get_insights_settings_revoke_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> RevokeInsightsOverrideHandler:
    """Compose the setting-value revoke."""
    return _insights_admin(RevokeInsightsOverrideHandler, session)


def get_insights_audit_list_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ListInsightsAuditHandler:
    """Compose the configuration audit read."""
    return _insights_admin(ListInsightsAuditHandler, session)


def get_insights_display_config_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> GetInsightsDisplayConfigHandler:
    """Compose the public Insights display-config read (landing + KPI strips)."""
    return GetInsightsDisplayConfigHandler(
        config=SqlAlchemyInsightsConfigRepository(session),
        tenant_settings=SqlAlchemyTenantSettingsRepository(session),
    )


def get_insights_scope_get_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> GetInsightsScopeHandler:
    """Compose the per-user scope read."""
    return _insights_admin(GetInsightsScopeHandler, session)


def get_insights_scope_replace_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ReplaceInsightsScopeHandler:
    """Compose the per-user scope write."""
    return _insights_admin(ReplaceInsightsScopeHandler, session)


def _phase7(session: Session) -> tuple[SqlAlchemyInsightsPhase7Repository, SqlAlchemySiteRoleGrantRepository]:
    return SqlAlchemyInsightsPhase7Repository(session), SqlAlchemySiteRoleGrantRepository(session)


def get_insights_saved_view_list_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ListSavedViewsHandler:
    """Compose the saved-view list."""
    repo, grants = _phase7(session)
    return ListSavedViewsHandler(repo=repo, grants=grants, uow=_http_uow(session))


def get_insights_saved_view_save_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> SaveSavedViewHandler:
    """Compose the saved-view write."""
    repo, grants = _phase7(session)
    return SaveSavedViewHandler(repo=repo, grants=grants, uow=_http_uow(session))


def get_insights_saved_view_update_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> UpdateSavedViewHandler:
    """Compose the saved-view replace."""
    repo, grants = _phase7(session)
    return UpdateSavedViewHandler(repo=repo, grants=grants, uow=_http_uow(session))


def get_insights_saved_view_delete_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> DeleteSavedViewHandler:
    """Compose the saved-view delete."""
    repo, grants = _phase7(session)
    return DeleteSavedViewHandler(repo=repo, grants=grants, uow=_http_uow(session))


def get_insights_fx_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> FxPolicyHandler:
    """Compose reporting-currency and FX quote writes."""
    repo, grants = _phase7(session)
    return FxPolicyHandler(repo=repo, grants=grants, uow=_http_uow(session))


def get_insights_export_configuration_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ExportConfigurationHandler:
    """Compose the configuration JSON export."""
    return ExportConfigurationHandler(
        admin=SqlAlchemyInsightsAdminRepository(session),
        grants=SqlAlchemySiteRoleGrantRepository(session),
    )


def get_insights_import_configuration_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> ImportConfigurationHandler:
    """Compose the configuration JSON import."""
    return ImportConfigurationHandler(
        admin=SqlAlchemyInsightsAdminRepository(session),
        grants=SqlAlchemySiteRoleGrantRepository(session),
        uow=_http_uow(session),
    )


def get_feed_storage_summary_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> GetFeedStorageSummaryHandler:
    """Compose derived per-site/barn feed storage weight and hopper fill summary."""
    return GetFeedStorageSummaryHandler(
        query=SqlAlchemyFeedStorageQuery(session),
        access=_insights_access(session),
    )


def get_feed_control_signals_handler(
    session: Annotated[Session, Depends(get_tenant_db_session)],
) -> GetFeedControlSignalsHandler:
    """Compose derived feed ratio, cover days, over-receipts, and count variances."""
    return GetFeedControlSignalsHandler(
        query=SqlAlchemyFeedStorageQuery(session),
        access=_insights_access(session),
    )
