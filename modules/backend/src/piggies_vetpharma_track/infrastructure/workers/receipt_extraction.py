"""Text-first receipt extraction. One tenant at a time. No stock writes.

Logs name the import and the blocking-code count. They do not include PDF
bytes, page text, or invoice numbers. Kev line triage runs inline after OCR
assembly so ``needs_review`` already includes AI suggestions.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import replace
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from piggies_vetpharma_track.application.ports.receipt_intelligence import CompletedExtraction
from piggies_vetpharma_track.application.ports.receipt_ocr import ReceiptPageOcr, UnavailableReceiptOcr
from piggies_vetpharma_track.application.use_cases.extract_receipt_document import (
    ReceiptPageReader,
    extract_document,
)
from piggies_vetpharma_track.application.use_cases.triage_receipt_import import (
    evaluate_receipt_ai_assist,
    serialize_receipt_ai_assist,
)
from piggies_vetpharma_track.domain.receipt_intelligence.kev_triage import (
    ReceiptCandidateInput,
    ReceiptLineInput,
)
from piggies_vetpharma_track.infrastructure.ai.kev_systemone_client import build_decision_model_port
from piggies_vetpharma_track.infrastructure.config.settings import Settings, get_settings
from piggies_vetpharma_track.infrastructure.pdf.receipt_pages import PypdfReceiptPageReader
from piggies_vetpharma_track.infrastructure.persistence.models.receipt_intelligence import ReceiptImport
from piggies_vetpharma_track.infrastructure.persistence.models.tenant import Tenant
from piggies_vetpharma_track.infrastructure.persistence.repositories.document_store_factory import (
    build_receipt_document_store,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.receipt_import import (
    SqlAlchemyReceiptImportRepository,
)
from piggies_vetpharma_track.infrastructure.persistence.session import set_tenant_rls_context

logger = logging.getLogger(__name__)

ExtractFn = Callable[[bytes, ReceiptPageOcr, ReceiptPageReader], CompletedExtraction]


def _with_inline_ai_assist(
    *,
    session: Session,
    tenant_id: UUID,
    receipt_import_id: UUID,
    prepared: CompletedExtraction,
    settings: Settings | None = None,
) -> CompletedExtraction:
    """Classify extracted lines against the supplier catalog; never fails the extraction."""
    receipt_import = session.get(ReceiptImport, (tenant_id, receipt_import_id))
    if receipt_import is None:
        return prepared
    resolved_settings = settings if settings is not None else get_settings()
    decision_model = build_decision_model_port(
        base_url=resolved_settings.kev_base_url,
        api_key=resolved_settings.kev_api_key,
        timeout_seconds=resolved_settings.kev_timeout_seconds,
    )
    repo = SqlAlchemyReceiptImportRepository(session)
    candidates = tuple(
        ReceiptCandidateInput(
            item_id=cand.item_id,
            name=cand.name,
            base_uom=cand.base_uom,
            reference_product_id=cand.reference_product_id,
            item_class=cand.item_class,
            sack_weight=cand.sack_weight,
        )
        for cand in repo.list_supplier_catalog_candidates(
            tenant_id=tenant_id,
            supplier_id=receipt_import.supplier_id,
        )
    )
    extracted = tuple(
        ReceiptLineInput(line_index=line.line_index, page_number=line.page_number, raw_text=line.raw_text)
        for line in prepared.lines
    )
    try:
        assist = evaluate_receipt_ai_assist(
            decision_model=decision_model,
            receipt_import_id=receipt_import_id,
            extracted_lines=extracted,
            candidates=candidates,
            intake_context=receipt_import.intake_context,
        )
        return replace(prepared, ai_assist=serialize_receipt_ai_assist(assist))
    except Exception:
        logger.exception(
            "receipt ai assist failed during extraction import_id=%s; continuing without suggestions",
            receipt_import_id,
        )
        return prepared


def run_receipt_extraction_for_tenant(  # pylint: disable=too-many-arguments
    *,
    session: Session,
    tenant_id: UUID,
    receipt_import_id: UUID | None = None,
    ocr: ReceiptPageOcr | None = None,
    extract: ExtractFn = extract_document,
    settings: Settings | None = None,
) -> int:
    """Lease one pending run, store artifacts (+ AI assist), and stop at ``needs_review``.

    When ``receipt_import_id`` is set, only that import is leased (API/Hatchet handoff).
    Returns 1 when a run finishes, including a failed run. Returns 0 when the
    tenant has nothing pending. Failure writes no purchase order, lot, or ledger row.
    """
    set_tenant_rls_context(session, tenant_id)
    repo = SqlAlchemyReceiptImportRepository(session)
    resolved_settings = settings if settings is not None else get_settings()
    documents = build_receipt_document_store(session, resolved_settings)
    leased = repo.lease_next(tenant_id=tenant_id, receipt_import_id=receipt_import_id)
    if leased.run is None:
        if leased.abandoned:
            session.commit()
            return 1
        session.rollback()
        return 0
    run = leased.run
    ocr_reader = ocr if ocr is not None else UnavailableReceiptOcr()
    try:
        pdf = documents.open(tenant_id=tenant_id, storage_key=run.storage_key)
        prepared = extract(pdf, ocr_reader, PypdfReceiptPageReader())
        prepared = _with_inline_ai_assist(
            session=session,
            tenant_id=tenant_id,
            receipt_import_id=run.receipt_import_id,
            prepared=prepared,
            settings=resolved_settings,
        )
        repo.complete(tenant_id=tenant_id, run_id=run.run_id, extraction=prepared)
        session.commit()
    except Exception:
        logger.exception("receipt extraction failed import_id=%s", run.receipt_import_id)
        session.rollback()
        set_tenant_rls_context(session, tenant_id)
        SqlAlchemyReceiptImportRepository(session).fail(tenant_id=tenant_id, run_id=run.run_id)
        session.commit()
        return 1
    logger.info(
        "receipt extraction finished import_id=%s blocking_count=%s ai_lines=%s",
        run.receipt_import_id,
        len(prepared.blocking_codes),
        (prepared.ai_assist or {}).get("lines_evaluated", 0) if prepared.ai_assist else 0,
    )
    return 1


def run_receipt_extraction_all_tenants(
    *,
    session_factory: sessionmaker[Session],
    ocr: ReceiptPageOcr | None = None,
) -> int:
    """Drain pending runs for every active tenant. Each tenant uses its own session."""
    listing = session_factory()
    try:
        tenant_ids = list(
            listing.execute(select(Tenant.id).where(Tenant.is_active.is_(True)).order_by(Tenant.id)).scalars()
        )
    finally:
        listing.close()

    processed = 0
    for tenant_id in tenant_ids:
        session = session_factory()
        try:
            while True:
                count = run_receipt_extraction_for_tenant(session=session, tenant_id=tenant_id, ocr=ocr)
                processed += count
                if count == 0:
                    break
        finally:
            session.close()
    if processed:
        logger.info("receipt extraction processed=%s", processed)
    return processed
