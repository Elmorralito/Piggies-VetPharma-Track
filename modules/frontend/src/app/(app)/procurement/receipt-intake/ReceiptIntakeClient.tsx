"use client";


import { Select } from "@/components/Select";
import Link from "next/link";
import { FormEvent, useEffect, useMemo, useRef, useState } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { StatusToneChip } from "@/components/StatusToneChip";
import {
  ApproveIcon,
  CloseIcon,
  EyeIcon,
  PlusIcon,
  ThumbDownIcon,
  ThumbUpIcon,
  TrashIcon,
} from "@/components/icons/NavIcons";
import { hasPermission, hasTenantAdmin } from "@/lib/acl";
import { DetailDialog } from "@/components/DetailDialog";
import { ErrorPanel } from "@/components/ErrorPanel";
import { FocusAlert } from "@/components/FocusAlert";
import {
  StatusNotice,
  statusNotice,
  type StatusNoticeModel,
} from "@/components/StatusNotice";
import { FormField } from "@/components/FormField";
import { ModuleTitle } from "@/components/ModuleTitle";
import {
  CalculatedTotalCell,
  EditableNumberCell,
  EditablePrefsTable,
  PrefsTable,
  PrefsTablePanel,
  productTagsFilterColumn,
  uniqueSortedTags,
  usePagedList,
  useTablePrefs,
  type TableColumnDef,
} from "@/components/table-prefs";
import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import { apiFetch, apiFetchBlob, formatApiError, newIdempotencyKey } from "@/lib/api";
import { ApiClientError } from "@/lib/errors";
import { parseDeliveryWeightKg, type DeliveryWeightUnit } from "@/lib/feedStorage";
import { formatDate, formatDateTime } from "@/lib/formatDate";
import { locationLabel } from "@/lib/locationLabel";
import {
  normalizeProcurementStatusHighlightMode,
  statusChipTone,
  statusTableRowClass,
} from "@/lib/procurementStatusVisual";
import {
  mergeReceiptStatusRowTones,
  RECEIPT_IMPORT_STATES,
  type ReceiptImportState,
} from "@/lib/receiptStatusTones";
import {
  getInventoryItems,
  getReferenceProducts,
  getSuppliers,
} from "@/lib/referenceData";
import type { InventoryItem } from "@/lib/types";
import { downloadBlob } from "@/lib/tabularDownload";

const MAX_PDF_BYTES = 10 * 1024 * 1024;

function stampCellClass(empty: boolean): string {
  return `px-3 py-2 whitespace-nowrap tabular-nums ${empty ? "text-ink-muted" : "text-ink"}`;
}

function receiptFieldClass(tone: "ok" | "missing" | "pending"): string {
  if (tone === "missing") return "vp-receipt-field vp-receipt-field--missing";
  if (tone === "pending") return "vp-receipt-field vp-receipt-field--pending";
  return "vp-receipt-field";
}

function receiptStateBadgeClass(state: string): string {
  if (state === "needs_review" || state === "pending_approval" || state === "extracting") {
    return "vp-badge-warn";
  }
  if (state === "failed" || state === "cancelled" || state === "cancelled_by_approver") {
    return "vp-badge-warn";
  }
  if (state === "approved_for_apply" || state === "finalized") return "vp-badge-ok";
  return "vp-badge-info";
}

type Supplier = { id: string; code: string; name: string; is_active?: boolean };

type ReceiptDocument = {
  bundle_id: string;
  sha256: string;
  byte_size: number;
  page_count: number;
  original_filename: string;
};

type ExtractionLine = { page_number: number; line_index: number; raw_text: string };
type ExtractionTotal = { label: string; amount_text: string; scope: string };

type DocumentContent = { content_base64: string; mime_type: string };

type ReceiptAiNearMatch = {
  name: string;
  score: string;
  item_id?: string | null;
  reference_product_id?: string | null;
};

type ReceiptAiLineSuggestion = {
  line_index: number;
  page_number: number;
  raw_text: string;
  kind: string;
  kind_confidence: string;
  suggested_item_id: string | null;
  suggested_item_name: string | null;
  suggested_reference_product_id?: string | null;
  match_confidence: string;
  requires_medical_compliance_review: boolean;
  medical_compliance_score: string;
  parser_miss?: boolean;
  pending_new_product?: boolean;
  suggested_item_class?: string | null;
  suggested_uom?: string | null;
  suggested_sack_weight?: string | null;
  near_matches?: ReceiptAiNearMatch[];
};

type ReceiptAiAssistFeedbackRow = {
  id: string;
  receipt_import_id: string | null;
  source_receipt_import_id: string | null;
  line_index: number;
  page_number: number;
  raw_text: string;
  kind_shown: string;
  vote: string;
  reason: string | null;
  assist_source: string;
  parser_miss: boolean;
  updated_at: string;
};

type ReceiptAiAssistPayload = {
  receipt_import_id: string;
  source: string;
  degraded: boolean;
  degraded_reason?: string | null;
  lines_evaluated: number;
  lines: ReceiptAiLineSuggestion[];
  latency_ms?: number;
};

type FeedbackReason =
  | "should_be_noise"
  | "should_be_merchandise"
  | "wrong_catalog"
  | "other"
  | "catalog_linked";

type FeedbackDraftReason = FeedbackReason | "create_product";

type ReceiptAiFeedbackItem = {
  id: string;
  receipt_import_id: string;
  line_index: number;
  page_number: number;
  raw_text: string;
  kind_shown: string;
  vote: "up" | "down";
  reason: FeedbackReason | null;
  chosen_catalog_name?: string | null;
  assist_source: string;
  parser_miss: boolean;
  created_by_user_id: string;
  created_at: string;
  updated_at: string;
};

type ExtractionSummary = {
  status: string;
  blocking_codes: string[];
  submission_blocked: boolean;
  invoice_numbers: string[];
  lines: ExtractionLine[];
  totals: ExtractionTotal[];
  ai_assist?: ReceiptAiAssistPayload | null;
};

/** States where cancel/delete removes the import + PDF (matches backend state machine). */
const CANCELLABLE = new Set([
  "uploaded",
  "extracting",
  "needs_review",
  "pending_approval",
  "failed",
]);

type ReceiptImport = {
  id: string;
  supplier_id: string;
  destination_site_id: string;
  destination_barn_id: string;
  destination_bin_id?: string | null;
  intake_context?: string;
  created_by_user_id: string;
  state: string;
  uploaded_at: string;
  document: ReceiptDocument | null;
  extraction: ExtractionSummary | null;
  receipt_date?: string | null;
  approved_at?: string | null;
  cancelled_at?: string | null;
};

function receiptStateLabel(
  state: string,
  labels: {
    receiptStateUploaded: string;
    receiptStateExtracting: string;
    receiptStateNeedsReview: string;
    receiptStatePendingApproval: string;
    receiptStateApprovedForApply: string;
    receiptStateFinalized: string;
    receiptStateFailed: string;
    receiptStateCancelled: string;
    receiptStateCancelledByApprover: string;
  },
): string {
  switch (state) {
    case "uploaded":
      return labels.receiptStateUploaded;
    case "extracting":
      return labels.receiptStateExtracting;
    case "needs_review":
      return labels.receiptStateNeedsReview;
    case "pending_approval":
      return labels.receiptStatePendingApproval;
    case "approved_for_apply":
      return labels.receiptStateApprovedForApply;
    case "finalized":
      return labels.receiptStateFinalized;
    case "failed":
      return labels.receiptStateFailed;
    case "cancelled":
      return labels.receiptStateCancelled;
    case "cancelled_by_approver":
      return labels.receiptStateCancelledByApprover;
    default:
      return state;
  }
}

type DraftLine = {
  description: string;
  quantity: string;
  unit_cost: string | null;
  included: boolean;
  reason: string;
  /** Weight of the row in kg (sacks × sack weight for a row counted in sacks). */
  total_weight_kg?: string | null;
  /** How the price was settled when the row did not print it. */
  price_note?: string | null;
  /** Per-line discount % read from the receipt (0 when absent). */
  discount_percent?: string | null;
  /** Per-line IVA % read from the receipt (0 when absent). */
  iva_percent?: string | null;
};

type CatalogProduct = { id: string; code: string; name: string };

type PendingProductProposal = {
  id: string;
  receipt_import_id: string;
  line_index: number;
  raw_text: string;
  name: string;
  item_class: string;
  base_uom: string;
  sack_weight?: string | null;
  bulk_density?: string | null;
  requires_vfd: boolean;
  withdrawal_days: number;
  storage_condition: string;
  active_ingredient?: string | null;
  qty_ordered: string;
  qty_uom: string;
  unit_cost: string;
  currency: string;
  status: string;
};

type ReconciliationSummary = {
  lines_sum: string;
  printed_base?: string | null;
  printed_iva?: string | null;
  printed_payable?: string | null;
  printed_additive?: string;
  printed_subtractive?: string;
  printed_units?: number | null;
  lines_units?: string;
  printed_weight_kg?: string | null;
  lines_weight_kg?: string | null;
  money_delta?: string | null;
  used_manual_totals?: boolean;
};

type LineCorrectionDraft = {
  quantity?: string;
  unitCost?: string;
  discountPercent?: string;
  ivaPercent?: string;
};

type ManualLineDraft = {
  id: string;
  itemId: string;
  description: string;
  quantity: string;
  unitCost: string;
  discountPercent: string;
  ivaPercent: string;
};

type IndexedDraftLine =
  | { kind: "parsed"; key: string; index: number; line: DraftLine }
  | { kind: "manual"; key: string; index: number; manual: ManualLineDraft };

function normalizePercentInput(raw: string | null | undefined): string {
  if (raw == null || raw.trim() === "") return "0";
  const parsed = Number(raw);
  if (!Number.isFinite(parsed) || parsed < 0) return "0";
  return String(Number(parsed.toFixed(4)));
}

function grossUnitPriceFromLine(line: DraftLine): number | null {
  if (line.unit_cost == null) return null;
  const net = Number(line.unit_cost);
  if (!Number.isFinite(net)) return null;
  const disc = Number(line.discount_percent ?? 0);
  if (Number.isFinite(disc) && disc > 0 && disc < 100) {
    return Math.round((net / (1 - disc / 100)) * 100) / 100;
  }
  return net;
}

function formatEditableDecimal(value: number | null): string {
  if (value === null || !Number.isFinite(value)) return "";
  return String(Number(value.toFixed(4)));
}

function computeDraftLineTotals(
  qty: number | null,
  unit: number | null,
  discountPct: number | null,
  ivaPct: number | null,
): { total: number; netSubtotal: number } | null {
  if (
    qty === null ||
    qty <= 0 ||
    unit === null ||
    unit < 0 ||
    discountPct === null ||
    discountPct < 0 ||
    discountPct > 100 ||
    ivaPct === null ||
    ivaPct < 0 ||
    ivaPct > 100
  ) {
    return null;
  }
  const netSubtotal = qty * unit * (1 - discountPct / 100);
  const total = netSubtotal * (1 + ivaPct / 100);
  return { total, netSubtotal };
}

function parseFlexibleNumber(raw: string): number | null {
  const cleaned = raw.trim().replace(/[$\s]/g, "");
  if (!cleaned) return null;
  if (!/^\d[\d.,]*$/.test(cleaned)) return null;
  let normalized = cleaned;
  if (cleaned.includes(",") && cleaned.includes(".")) {
    normalized =
      cleaned.lastIndexOf(",") > cleaned.lastIndexOf(".")
        ? cleaned.replace(/\./g, "").replace(",", ".")
        : cleaned.replace(/,/g, "");
  } else if (cleaned.includes(",")) {
    const parts = cleaned.split(",");
    const tail = parts[parts.length - 1];
    normalized =
      tail.length === 3 && parts.slice(1).every((part) => part.length === 3)
        ? cleaned.replace(/,/g, "")
        : cleaned.replace(",", ".");
  } else if (cleaned.includes(".")) {
    const parts = cleaned.split(".");
    if (parts.slice(1).every((part) => part.length === 3)) {
      normalized = cleaned.replace(/\./g, "");
    }
  }
  const value = Number(normalized);
  return Number.isFinite(value) ? value : null;
}

type DraftOrder = {
  purchase_order_id: string | null;
  po_number: string | null;
  created: boolean;
  lines: DraftLine[];
  invoice_date?: string | null;
  /** Totals checks that stopped the order from opening. */
  blocking_codes?: string[];
  /** Checks that did not stop the order but need the user's review. */
  review_codes?: string[];
  total_weight_kg?: string | null;
  estimated_iva?: string | null;
  /** Rows with no unit whose weight per unit is about one sack size. Needs the user's confirmation. */
  sack_suggestion?: { sack_weight_kg: string; units: string; weight_kg: string } | null;
  reconciliation?: ReconciliationSummary | null;
  pending_products?: PendingProductProposal[];
};

type ProvisionCatalogResult = {
  products_created: number;
  items_created: number;
  products_reused: number;
  items_reused: number;
  lines_registered: number;
  registered_names?: string[];
  created_product_names?: string[];
  reused_product_names?: string[];
};

function formatProvisionSummary(
  result: ProvisionCatalogResult,
  labels: {
    receiptProvisionDone: string;
    receiptProvisionSummary: string;
  },
): string {
  if (!result.lines_registered) return labels.receiptProvisionDone;
  return labels.receiptProvisionSummary
    .replace("{registered}", String(result.lines_registered))
    .replace("{created}", String(result.products_created))
    .replace("{reused}", String(result.products_reused))
    .replace("{items}", String(result.items_created));
}

function aiKindLabel(
  kind: string,
  labels: {
    receiptAiKindMerchandise: string;
    receiptAiKindCharge: string;
    receiptAiKindTax: string;
    receiptAiKindDiscount: string;
    receiptAiKindNoise: string;
    receiptAiKindUnknown: string;
  },
): string {
  switch (kind) {
    case "merchandise_item":
      return labels.receiptAiKindMerchandise;
    case "non_inventory_charge":
      return labels.receiptAiKindCharge;
    case "tax_or_retention":
      return labels.receiptAiKindTax;
    case "discount":
      return labels.receiptAiKindDiscount;
    case "noise":
      return labels.receiptAiKindNoise;
    default:
      return labels.receiptAiKindUnknown;
  }
}

function fileToBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(reader.error ?? new Error("File read failed"));
    reader.onload = () => {
      const dataUrl = String(reader.result ?? "");
      resolve(dataUrl.slice(dataUrl.indexOf(",") + 1));
    };
    reader.readAsDataURL(file);
  });
}

export function ReceiptIntakeClient() {
  const t = useMessages();
  const p = t.procurement;
  const cat = t.catalog;
  const c = t.common;
  const { locale } = useLocale();
  const { sites, auth, settings, selectedBinId } = useSelectedBin();
  const statusTones = useMemo(
    () => mergeReceiptStatusRowTones(settings.receipt_status_row_tones),
    [settings.receipt_status_row_tones],
  );
  const statusHighlightMode = useMemo(
    () => normalizeProcurementStatusHighlightMode(settings.procurement_status_highlight_mode),
    [settings.procurement_status_highlight_mode],
  );
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);
  const [supplierId, setSupplierId] = useState("");
  const [siteId, setSiteId] = useState("");
  const [barnId, setBarnId] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [result, setResult] = useState<ReceiptImport | null>(null);
  const [history, setHistory] = useState<ReceiptImport[]>([]);
  const [historyRefreshing, setHistoryRefreshing] = useState(false);
  /** Product tags resolved from the SHA-linked PO lines (client join). */
  const [receiptTagsById, setReceiptTagsById] = useState<Record<string, string[]>>({});
  const [catalogTagOptions, setCatalogTagOptions] = useState<string[]>([]);
  const [detachedFeedback, setDetachedFeedback] = useState<ReceiptAiAssistFeedbackRow[]>([]);
  const [detachedFeedbackBusy, setDetachedFeedbackBusy] = useState(false);
  const [detachedFeedbackExportBusy, setDetachedFeedbackExportBusy] = useState(false);
  const [detachedNextCursor, setDetachedNextCursor] = useState<string | null>(null);
  const [detachedFeedbackBusyId, setDetachedFeedbackBusyId] = useState<string | null>(null);
  const [detachedFeedbackDraft, setDetachedFeedbackDraft] = useState<{
    id: string;
    reason: FeedbackReason;
  } | null>(null);
  const [notice, setNotice] = useState<StatusNoticeModel | null>(null);

  function existingOrderNotice(purchaseOrderId: string): StatusNoticeModel {
    return statusNotice(p.receiptDraftExisting, {
      tone: "info",
      actionHref: `/procurement?tab=orders&po_id=${encodeURIComponent(purchaseOrderId)}`,
      actionLabel: p.receiptDraftExistingAction,
    });
  }
  const [draftOrder, setDraftOrder] = useState<DraftOrder | null>(null);
  /** Purchase / invoice date for the OC opened from this receipt (parsed or operator override). */
  const [purchaseDate, setPurchaseDate] = useState("");
  /** Free-text factura number when PDF parse missed it (no pattern validation). */
  const [invoiceNumber, setInvoiceNumber] = useState("");
  const draftSeq = useRef(0);
  /** One auto-catalog pass per opened import (avoids re-provision loops on draft refresh). */
  const autoProvisionedForId = useRef<string | null>(null);
  // Delivery weight the user typed and the sack size they confirmed. Refs mirror the state so that a
  // request made in the same tick as the change still sends the new value.
  const weightRef = useRef("");
  const weightUnitRef = useRef<DeliveryWeightUnit>("kg");
  const sackKgRef = useRef<number | null>(null);
  const checkInputsFor = useRef<string | null>(null);
  const lastDraftQuery = useRef("");
  const [deliveryWeight, setDeliveryWeight] = useState("");
  const [deliveryWeightUnit, setDeliveryWeightUnit] = useState<DeliveryWeightUnit>("kg");
  const [confirmedSackKg, setConfirmedSackKg] = useState<number | null>(null);
  const manualSubtotalRef = useRef("");
  const manualIvaRef = useRef("");
  const manualDiscountsRef = useRef("");
  const manualPayableRef = useRef("");
  const lineCorrectionsRef = useRef<Record<number, LineCorrectionDraft>>({});
  const [manualSubtotal, setManualSubtotal] = useState("");
  const [manualIva, setManualIva] = useState("");
  const [manualDiscounts, setManualDiscounts] = useState("");
  const [manualPayable, setManualPayable] = useState("");
  const [lineCorrections, setLineCorrections] = useState<Record<number, LineCorrectionDraft>>({});
  const [manualLines, setManualLines] = useState<ManualLineDraft[]>([]);
  const manualLinesRef = useRef<ManualLineDraft[]>([]);
  const submittedManualCountRef = useRef(0);
  const [inventoryItems, setInventoryItems] = useState<InventoryItem[]>([]);
  const [showTotalsEditor, setShowTotalsEditor] = useState(false);
  const [checkingCorrections, setCheckingCorrections] = useState(false);
  const [correctionInputError, setCorrectionInputError] = useState<string | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [cancelling, setCancelling] = useState(false);
  const [reopening, setReopening] = useState(false);
  const [aiAssisting, setAiAssisting] = useState(false);
  const [historyCancellingId, setHistoryCancellingId] = useState<string | null>(null);
  const [changingSupplier, setChangingSupplier] = useState(false);
  const [changingDestination, setChangingDestination] = useState(false);
  const [provisioning, setProvisioning] = useState(false);
  const [products, setProducts] = useState<CatalogProduct[]>([]);
  const [lineProduct, setLineProduct] = useState<Record<number, string>>({});
  const [lineName, setLineName] = useState<Record<number, string>>({});
  const [loadingOrder, setLoadingOrder] = useState(false);
  const [aiFeedbackByLine, setAiFeedbackByLine] = useState<Record<number, ReceiptAiFeedbackItem>>({});
  type AiCatalogChoice = {
    itemId: string | null;
    name: string;
    referenceProductId: string | null;
    /** True only after the choice is attached to an unmatched draft line. */
    draftLinked: boolean;
  };
  /** Operator catalog choice from AI near-match / suggestion chips (per AI line_index). */
  const [aiCatalogChoiceByLine, setAiCatalogChoiceByLine] = useState<Record<number, AiCatalogChoice>>({});
  /** AI line indices whose product was newly created in this intake session (keeps button disabled with status). */
  const [createdProductByLine, setCreatedProductByLine] = useState<Record<number, string>>({});
  const [feedbackDraft, setFeedbackDraft] = useState<{ line_index: number; reason: FeedbackDraftReason } | null>(
    null,
  );
  const [feedbackBusyLine, setFeedbackBusyLine] = useState<number | null>(null);
  const [feedbackNotice, setFeedbackNotice] = useState<string | null>(null);
  const [pendingProductRow, setPendingProductRow] = useState<ReceiptAiLineSuggestion | null>(null);
  const [pendingProductEditOpen, setPendingProductEditOpen] = useState(false);
  const [pendingProductConfirmed, setPendingProductConfirmed] = useState(false);
  const [pendingProductError, setPendingProductError] = useState<{ title: string; guidance: string } | null>(null);
  const [pendingProductName, setPendingProductName] = useState("");
  const [pendingItemClass, setPendingItemClass] = useState("supply");
  const [pendingBaseUom, setPendingBaseUom] = useState("ea");
  const [pendingBulkDensity, setPendingBulkDensity] = useState("");
  const [pendingSackWeight, setPendingSackWeight] = useState("");
  const [pendingActiveIngredient, setPendingActiveIngredient] = useState("");
  const [pendingRequiresVfd, setPendingRequiresVfd] = useState(false);
  const [pendingWithdrawalDays, setPendingWithdrawalDays] = useState("0");
  const [pendingStorageCondition, setPendingStorageCondition] = useState("ambient");
  const [pendingUnits, setPendingUnits] = useState<{ code: string; name: string; type_code: string }[]>([]);
  const [pendingUnitsStatus, setPendingUnitsStatus] = useState<"idle" | "loading" | "ready" | "error">(
    "idle",
  );
  const [pendingUnitsRetry, setPendingUnitsRetry] = useState(0);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const pendingCreateButtonRef = useRef<HTMLButtonElement | null>(null);

  const supplierById = useMemo(() => {
    const map: Record<string, Supplier> = {};
    for (const supplier of suppliers) map[supplier.id] = supplier;
    return map;
  }, [suppliers]);

  const barnById = useMemo(() => {
    const map: Record<string, { label: string; siteId: string }> = {};
    for (const site of sites) {
      for (const barn of site.barns) {
        map[barn.id] = { label: locationLabel(barn), siteId: site.id };
      }
    }
    return map;
  }, [sites]);

  const siteById = useMemo(() => {
    const map: Record<string, string> = {};
    for (const site of sites) {
      if (site.is_active) map[site.id] = locationLabel(site);
    }
    return map;
  }, [sites]);

  const historyColumns = useMemo<TableColumnDef[]>(
    () => [
      { id: "file", label: p.receiptIntakeFile, defaultOrder: 0, dataType: "text" },
      { id: "supplier", label: p.receiptIntakeSupplier, defaultOrder: 1, dataType: "text" },
      { id: "location", label: p.receiptIntakeLocation, defaultOrder: 2, dataType: "text" },
      {
        id: "state",
        label: p.receiptIntakeState,
        defaultOrder: 3,
        dataType: "select",
        filterOptions: RECEIPT_IMPORT_STATES.map((state) => ({
          value: state,
          label: receiptStateLabel(state, p),
        })),
      },
      { id: "receipt_date", label: p.receiptIntakeReceiptDate, defaultOrder: 4, dataType: "date" },
      { id: "uploaded_at", label: p.receiptIntakeUploadedAt, defaultOrder: 5, dataType: "date" },
      { id: "approved_at", label: p.receiptIntakeApprovedAt, defaultOrder: 6, dataType: "date" },
      { id: "cancelled_at", label: p.receiptIntakeCancelledAt, defaultOrder: 7, dataType: "date" },
      { id: "pages", label: p.receiptIntakePages, defaultOrder: 8, dataType: "number" },
      productTagsFilterColumn(cat.tags, catalogTagOptions, { defaultOrder: 9 }),
      {
        id: "actions",
        label: p.receiptIntakeOpen,
        pinned: "last",
        sortable: false,
        filterable: false,
      },
    ],
    [cat.tags, catalogTagOptions, p],
  );
  // v2: merged location column + Estado before dates (reset saved column order).
  const historyPrefs = useTablePrefs("procurement.receipt-intake.v2", historyColumns, {
    userId: auth.user_id,
  });
  const draftLineColumns = useMemo<TableColumnDef[]>(
    () => [
      { id: "product", label: p.receiptLineProductColumn },
      { id: "qty", label: p.receiptLineEditQuantity },
      { id: "unit_price", label: p.receiptLineEditUnitPrice },
      { id: "discount", label: p.receiptLineEditDiscount },
      { id: "iva", label: p.receiptLineEditIva },
      { id: "total", label: p.receiptLineCalculatedTotal },
    ],
    [p],
  );
  const draftLinesPrefs = useTablePrefs(
    "procurement.receipt-intake.draft-lines.v1",
    draftLineColumns,
    { userId: auth.user_id },
  );
  const supplierCatalogItems = useMemo(
    () =>
      result
        ? inventoryItems.filter(
            (item) => item.supplier_id === result.supplier_id && item.is_active !== false,
          )
        : [],
    [inventoryItems, result],
  );
  const parsedDraftLines = useMemo(() => {
    const all = draftOrder?.lines ?? [];
    const trailingManual = submittedManualCountRef.current;
    if (trailingManual > 0 && trailingManual <= all.length) {
      return all.slice(0, all.length - trailingManual);
    }
    return all;
  }, [draftOrder?.lines]);
  const indexedDraftLines = useMemo<IndexedDraftLine[]>(() => {
    const base: IndexedDraftLine[] = parsedDraftLines.map((line, index) => ({
      kind: "parsed",
      key: `${result?.id ?? "draft"}-${index}`,
      index,
      line,
    }));
    const added: IndexedDraftLine[] = manualLines.map((manual, offset) => ({
      kind: "manual",
      key: `manual-${manual.id}`,
      index: parsedDraftLines.length + offset,
      manual,
    }));
    return [...base, ...added];
  }, [manualLines, parsedDraftLines, result?.id]);
  const sortedDraftLines = useMemo(
    () =>
      draftLinesPrefs.sortRows(indexedDraftLines, (row, columnId) => {
        const isManual = row.kind === "manual";
        const draft = !isManual ? lineCorrections[row.index] : undefined;
        const qty = parseFlexibleNumber(
          isManual ? row.manual.quantity : (draft?.quantity ?? String(row.line.quantity)),
        );
        const unit = parseFlexibleNumber(
          isManual
            ? row.manual.unitCost
            : (draft?.unitCost ?? formatEditableDecimal(grossUnitPriceFromLine(row.line))),
        );
        const disc = parseFlexibleNumber(
          isManual
            ? row.manual.discountPercent
            : (draft?.discountPercent ?? normalizePercentInput(row.line.discount_percent)),
        );
        const iva = parseFlexibleNumber(
          isManual
            ? row.manual.ivaPercent
            : (draft?.ivaPercent ?? normalizePercentInput(row.line.iva_percent)),
        );
        const label = isManual
          ? row.manual.description
          : (lineName[row.index] ?? row.line.description);
        switch (columnId) {
          case "product":
            return label.toLowerCase();
          case "qty":
            return qty ?? -1;
          case "unit_price":
            return unit ?? -1;
          case "discount":
            return disc ?? -1;
          case "iva":
            return iva ?? -1;
          case "total":
            return computeDraftLineTotals(qty, unit, disc, iva)?.total ?? -1;
          default:
            return row.index;
        }
      }),
    [draftLinesPrefs, indexedDraftLines, lineCorrections, lineName],
  );
  const calculatedDraftGrandTotal = useMemo(() => {
    let sum = 0;
    let hasValue = false;
    for (const row of indexedDraftLines) {
      const isManual = row.kind === "manual";
      const draft = !isManual ? lineCorrections[row.index] : undefined;
      const qty = parseFlexibleNumber(
        isManual ? row.manual.quantity : (draft?.quantity ?? String(row.line.quantity)),
      );
      const unit = parseFlexibleNumber(
        isManual
          ? row.manual.unitCost
          : (draft?.unitCost ?? formatEditableDecimal(grossUnitPriceFromLine(row.line))),
      );
      const disc = parseFlexibleNumber(
        isManual
          ? row.manual.discountPercent
          : (draft?.discountPercent ?? normalizePercentInput(row.line.discount_percent)),
      );
      const iva = parseFlexibleNumber(
        isManual
          ? row.manual.ivaPercent
          : (draft?.ivaPercent ?? normalizePercentInput(row.line.iva_percent)),
      );
      const calc = computeDraftLineTotals(qty, unit, disc, iva);
      if (calc !== null) {
        sum += calc.total;
        hasValue = true;
      }
    }
    return hasValue ? sum : null;
  }, [indexedDraftLines, lineCorrections]);
  const sortedHistory = useMemo(
    () =>
      historyPrefs.filterAndSortRows(
        history,
        (item, columnId) => {
          switch (columnId) {
            case "file":
              return item.document?.original_filename ?? item.id;
            case "supplier":
              return supplierById[item.supplier_id]?.name ?? "";
            case "location":
              return `${siteById[item.destination_site_id] ?? ""} ${barnById[item.destination_barn_id]?.label ?? ""}`;
            case "state":
              return receiptStateLabel(item.state, p);
            case "receipt_date":
              return item.receipt_date ?? "";
            case "uploaded_at":
              return item.uploaded_at ?? "";
            case "approved_at":
              return item.approved_at ?? "";
            case "cancelled_at":
              return item.cancelled_at ?? "";
            case "pages":
              return item.document?.page_count ?? 0;
            case "tags":
              return (receiptTagsById[item.id] ?? []).join(", ");
            default:
              return "";
          }
        },
        (item, columnId) => {
          switch (columnId) {
            case "file":
              return item.document?.original_filename ?? item.id;
            case "supplier":
              return supplierById[item.supplier_id]?.name ?? "";
            case "location":
              return `${siteById[item.destination_site_id] ?? ""} ${barnById[item.destination_barn_id]?.label ?? ""}`;
            case "state":
              return item.state;
            case "receipt_date":
              return item.receipt_date ?? null;
            case "uploaded_at":
              return item.uploaded_at ?? null;
            case "approved_at":
              return item.approved_at ?? null;
            case "cancelled_at":
              return item.cancelled_at ?? null;
            case "pages":
              return item.document?.page_count ?? null;
            case "tags":
              return receiptTagsById[item.id] ?? [];
            default:
              return "";
          }
        },
      ),
    [barnById, history, historyPrefs, p, receiptTagsById, siteById, supplierById],
  );
  const historyPaging = usePagedList(sortedHistory, historyPrefs.pageSize);

  const activeSites = useMemo(() => sites.filter((site) => site.is_active), [sites]);
  const canReviewDetachedFeedback = useMemo(
    () =>
      hasTenantAdmin(auth) ||
      activeSites.some((site) => hasPermission(auth, "receipts.write", site.id)),
    [auth, activeSites],
  );
  const detachedFeedbackColumns = useMemo<TableColumnDef[]>(
    () => [
      {
        id: "import",
        label: p.receiptAiDetachedFeedbackImport,
        defaultOrder: 0,
        dataType: "text",
      },
      {
        id: "lines",
        label: p.receiptIntakeLines,
        defaultOrder: 1,
        dataType: "text",
      },
      {
        id: "vote",
        label: p.receiptAiFeedbackGroup,
        defaultOrder: 2,
        dataType: "select",
        filterOptions: [
          { value: "up", label: p.receiptAiFeedbackUp },
          { value: "down", label: p.receiptAiFeedbackDown },
        ],
      },
      {
        id: "when",
        label: p.receiptAiDetachedFeedbackWhen,
        defaultOrder: 3,
        dataType: "date",
      },
    ],
    [p],
  );
  const detachedFeedbackPrefs = useTablePrefs(
    "procurement.receipt-intake.detached-feedback",
    detachedFeedbackColumns,
    { userId: auth.user_id },
  );
  const sortedDetachedFeedback = useMemo(
    () =>
      detachedFeedbackPrefs.filterAndSortRows(
        detachedFeedback,
        (row, columnId) => {
          switch (columnId) {
            case "import":
              return row.source_receipt_import_id ?? row.receipt_import_id ?? "";
            case "lines":
              return row.raw_text;
            case "vote":
              return row.vote === "up" ? p.receiptAiFeedbackUp : p.receiptAiFeedbackDown;
            case "when":
              return row.updated_at ?? "";
            default:
              return "";
          }
        },
        (row, columnId) => {
          switch (columnId) {
            case "import":
              return row.source_receipt_import_id ?? row.receipt_import_id ?? "";
            case "lines":
              return row.raw_text;
            case "vote":
              return row.vote;
            case "when":
              return row.updated_at ?? null;
            default:
              return "";
          }
        },
      ),
    [detachedFeedback, detachedFeedbackPrefs, p],
  );
  const detachedFeedbackPaging = usePagedList(
    sortedDetachedFeedback,
    detachedFeedbackPrefs.pageSize,
  );
  const barns = useMemo(() => {
    const site = activeSites.find((item) => item.id === siteId);
    return (site?.barns ?? []).filter((barn) => barn.is_active);
  }, [activeSites, siteId]);

  /** Site + barn that own the workbench header selection (bin → pen → barn → site). */
  const spineDestination = useMemo(() => {
    if (!selectedBinId) return null;
    for (const site of sites) {
      for (const barn of site.barns) {
        for (const pen of barn.pens) {
          if (pen.bins.some((bin) => bin.id === selectedBinId)) {
            return { siteId: site.id, barnId: barn.id };
          }
        }
      }
    }
    return null;
  }, [sites, selectedBinId]);

  function syncFormFromImport(item: ReceiptImport) {
    setSupplierId(item.supplier_id);
    setSiteId(item.destination_site_id);
    setBarnId(item.destination_barn_id);
    setPurchaseDate(item.receipt_date ?? "");
    setInvoiceNumber(item.extraction?.invoice_numbers?.[0] ?? "");
  }

  function applyDraft(seq: number, body: DraftOrder, announce: "preview" | "commit") {
    if (draftSeq.current !== seq) return;
    setDraftOrder(body);
    if (body.invoice_date) setPurchaseDate(body.invoice_date);
    if (announce === "preview") {
      if (body.purchase_order_id) setNotice(existingOrderNotice(body.purchase_order_id));
      return;
    }
    if (body.created) {
      setNotice(
        statusNotice(p.receiptDraftCreated, {
          tone: "ok",
          actionHref: body.purchase_order_id
            ? `/procurement?tab=orders&po_id=${encodeURIComponent(body.purchase_order_id)}`
            : "/procurement?tab=orders",
          actionLabel: p.receiptDraftExistingAction,
        }),
      );
    } else if (body.purchase_order_id) {
      setNotice(existingOrderNotice(body.purchase_order_id));
    } else if ((body.blocking_codes?.length ?? 0) > 0) {
      setNotice(statusNotice(p.receiptCheckBlockedNotice, { tone: "warn" }));
    } else if (body.lines.length > 0) {
      setNotice(statusNotice(p.receiptDraftNone, { tone: "warn" }));
    }
  }

  function enteredWeightKg(): number | null {
    return parseDeliveryWeightKg(weightRef.current, weightUnitRef.current);
  }

  function draftQuery(): string {
    const params = new URLSearchParams();
    const weight = enteredWeightKg();
    if (weight !== null) params.set("total_weight_kg", String(weight));
    if (sackKgRef.current !== null) params.set("confirmed_sack_weight_kg", String(sackKgRef.current));
    const query = params.toString();
    return query ? `?${query}` : "";
  }

  function buildManualTotalsPayload(): {
    merchandise_base: number | null;
    iva: number | null;
    payable: number | null;
    subtractive: number | null;
  } | null {
    const subRaw = manualSubtotalRef.current.trim();
    const ivaRaw = manualIvaRef.current.trim();
    const discRaw = manualDiscountsRef.current.trim();
    const payRaw = manualPayableRef.current.trim();
    if (!subRaw && !ivaRaw && !discRaw && !payRaw) return null;
    const sub = subRaw ? parseFlexibleNumber(subRaw) : null;
    const iva = ivaRaw ? parseFlexibleNumber(ivaRaw) : null;
    const disc = discRaw ? parseFlexibleNumber(discRaw) : null;
    const pay = payRaw ? parseFlexibleNumber(payRaw) : null;
    if (
      (subRaw && (sub === null || sub < 0)) ||
      (ivaRaw && (iva === null || iva < 0)) ||
      (discRaw && (disc === null || disc < 0)) ||
      (payRaw && (pay === null || pay < 0))
    ) {
      return null;
    }
    return { merchandise_base: sub, iva, payable: pay, subtractive: disc };
  }

  function hasInvalidCorrectionInput(): boolean {
    for (const raw of [
      manualSubtotalRef.current,
      manualIvaRef.current,
      manualDiscountsRef.current,
      manualPayableRef.current,
    ]) {
      const trimmed = raw.trim();
      if (!trimmed) continue;
      const parsed = parseFlexibleNumber(trimmed);
      if (parsed === null || parsed < 0) return true;
    }
    for (const draft of Object.values(lineCorrectionsRef.current)) {
      if (draft.quantity !== undefined && draft.quantity.trim() !== "") {
        const parsedQty = parseFlexibleNumber(draft.quantity);
        if (parsedQty === null || parsedQty <= 0) return true;
      }
      if (draft.unitCost !== undefined && draft.unitCost.trim() !== "") {
        const parsedCost = parseFlexibleNumber(draft.unitCost);
        if (parsedCost === null || parsedCost < 0) return true;
      }
      if (draft.discountPercent !== undefined && draft.discountPercent.trim() !== "") {
        const parsedDiscount = parseFlexibleNumber(draft.discountPercent);
        if (parsedDiscount === null || parsedDiscount < 0 || parsedDiscount > 100) return true;
      }
      if (draft.ivaPercent !== undefined && draft.ivaPercent.trim() !== "") {
        const parsedIva = parseFlexibleNumber(draft.ivaPercent);
        if (parsedIva === null || parsedIva < 0 || parsedIva > 100) return true;
      }
    }
    for (const manual of manualLinesRef.current) {
      if (!manual.itemId && !manual.description.trim()) return true;
      const qty = parseFlexibleNumber(manual.quantity);
      const cost = parseFlexibleNumber(manual.unitCost);
      const disc = parseFlexibleNumber(manual.discountPercent);
      const iva = parseFlexibleNumber(manual.ivaPercent);
      if (
        qty === null ||
        qty <= 0 ||
        cost === null ||
        cost < 0 ||
        disc === null ||
        disc < 0 ||
        disc > 100 ||
        iva === null ||
        iva < 0 ||
        iva > 100
      ) {
        return true;
      }
    }
    return false;
  }

  function buildManualLinesPayload(): Array<{
    item_id: string | null;
    description: string;
    quantity: number;
    unit_cost: number;
    discount_percent: number;
    iva_percent: number;
  }> {
    const items: Array<{
      item_id: string | null;
      description: string;
      quantity: number;
      unit_cost: number;
      discount_percent: number;
      iva_percent: number;
    }> = [];
    for (const manual of manualLinesRef.current) {
      const qty = parseFlexibleNumber(manual.quantity);
      const cost = parseFlexibleNumber(manual.unitCost);
      const disc = parseFlexibleNumber(manual.discountPercent) ?? 0;
      const iva = parseFlexibleNumber(manual.ivaPercent) ?? 0;
      if (!manual.itemId && !manual.description.trim()) continue;
      if (qty === null || qty <= 0 || cost === null || cost < 0) continue;
      if (disc < 0 || disc > 100 || iva < 0 || iva > 100) continue;
      items.push({
        item_id: manual.itemId || null,
        description: manual.description.trim(),
        quantity: qty,
        unit_cost: cost,
        discount_percent: disc,
        iva_percent: iva,
      });
    }
    return items;
  }

  function buildLineCorrectionsPayload(): Array<{
    line_index: number;
    quantity: number | null;
    unit_cost: number | null;
    discount_percent: number | null;
    iva_percent: number | null;
  }> {
    const items: Array<{
      line_index: number;
      quantity: number | null;
      unit_cost: number | null;
      discount_percent: number | null;
      iva_percent: number | null;
    }> = [];
    for (const [key, draft] of Object.entries(lineCorrectionsRef.current)) {
      const idx = Number(key);
      const qtyRaw = (draft.quantity ?? "").trim();
      const costRaw = (draft.unitCost ?? "").trim();
      const discRaw = (draft.discountPercent ?? "").trim();
      const ivaRaw = (draft.ivaPercent ?? "").trim();
      if (!qtyRaw && !costRaw && !discRaw && !ivaRaw) continue;
      const qty = qtyRaw ? parseFlexibleNumber(qtyRaw) : null;
      const cost = costRaw ? parseFlexibleNumber(costRaw) : null;
      const disc = discRaw ? parseFlexibleNumber(discRaw) : null;
      const iva = ivaRaw ? parseFlexibleNumber(ivaRaw) : null;
      if (
        (qtyRaw && (qty === null || qty <= 0)) ||
        (costRaw && (cost === null || cost < 0)) ||
        (discRaw && (disc === null || disc < 0 || disc > 100)) ||
        (ivaRaw && (iva === null || iva < 0 || iva > 100))
      ) {
        continue;
      }
      items.push({
        line_index: idx,
        quantity: qty,
        unit_cost: cost,
        discount_percent: disc,
        iva_percent: iva,
      });
    }
    return items;
  }

  function hasActiveCorrections(): boolean {
    return (
      buildManualTotalsPayload() !== null ||
      buildLineCorrectionsPayload().length > 0 ||
      buildManualLinesPayload().length > 0
    );
  }

  function resetCheckInputs() {
    weightRef.current = "";
    weightUnitRef.current = "kg";
    sackKgRef.current = null;
    manualSubtotalRef.current = "";
    manualIvaRef.current = "";
    manualDiscountsRef.current = "";
    manualPayableRef.current = "";
    lineCorrectionsRef.current = {};
    manualLinesRef.current = [];
    submittedManualCountRef.current = 0;
    checkInputsFor.current = null;
    setDeliveryWeight("");
    setDeliveryWeightUnit("kg");
    setConfirmedSackKg(null);
    setManualSubtotal("");
    setManualIva("");
    setManualDiscounts("");
    setManualPayable("");
    setLineCorrections({});
    setManualLines([]);
    setShowTotalsEditor(false);
    setCorrectionInputError(null);
    setCreatedProductByLine({});
  }

  async function loadDraftPreview(importId: string) {
    if (checkInputsFor.current !== importId) {
      // A different receipt: the weight and the confirmation belonged to the previous one.
      resetCheckInputs();
      checkInputsFor.current = importId;
    }
    const seq = ++draftSeq.current;
    const manualTotals = buildManualTotalsPayload();
    const corrections = buildLineCorrectionsPayload();
    const manualPayload = buildManualLinesPayload();
    if (manualTotals !== null || corrections.length > 0 || manualPayload.length > 0) {
      lastDraftQuery.current = "";
      const body = await apiFetch<DraftOrder>(`procurement/receipt-imports/${importId}/purchase-order/preview`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {
          invoice_date: purchaseDate.trim() || null,
          supplier_invoice_ref: invoiceNumber.trim() || null,
          total_weight_kg: enteredWeightKg(),
          confirmed_sack_weight_kg: sackKgRef.current,
          manual_totals: manualTotals,
          line_corrections: corrections,
          manual_lines: manualPayload,
        },
      });
      submittedManualCountRef.current = manualPayload.length;
      applyDraft(seq, body, "preview");
      return;
    }
    submittedManualCountRef.current = 0;
    const query = draftQuery();
    lastDraftQuery.current = query;
    const body = await apiFetch<DraftOrder>(`procurement/receipt-imports/${importId}/purchase-order${query}`);
    applyDraft(seq, body, "preview");
  }

  async function onApplyTotalsCorrections() {
    if (!result) return;
    if (hasInvalidCorrectionInput()) {
      setCorrectionInputError(p.receiptCheckManualInvalid);
      return;
    }
    setCorrectionInputError(null);
    setCheckingCorrections(true);
    setError(null);
    try {
      await loadDraftPreview(result.id);
    } catch (err) {
      setError(formatApiError(err));
    } finally {
      setCheckingCorrections(false);
    }
  }

  async function onResetTotalsCorrections() {
    if (!result) return;
    manualSubtotalRef.current = "";
    manualIvaRef.current = "";
    manualDiscountsRef.current = "";
    manualPayableRef.current = "";
    lineCorrectionsRef.current = {};
    manualLinesRef.current = [];
    submittedManualCountRef.current = 0;
    setManualSubtotal("");
    setManualIva("");
    setManualDiscounts("");
    setManualPayable("");
    setLineCorrections({});
    setManualLines([]);
    setCorrectionInputError(null);
    setCheckingCorrections(true);
    setError(null);
    try {
      await loadDraftPreview(result.id);
    } catch (err) {
      setError(formatApiError(err));
    } finally {
      setCheckingCorrections(false);
    }
  }

  function updateLineCorrection(
    index: number,
    field: "quantity" | "unitCost" | "discountPercent" | "ivaPercent",
    value: string,
  ) {
    const next: Record<number, LineCorrectionDraft> = {
      ...lineCorrectionsRef.current,
      [index]: { ...lineCorrectionsRef.current[index], [field]: value },
    };
    lineCorrectionsRef.current = next;
    setLineCorrections(next);
  }

  function addManualLine() {
    const next: ManualLineDraft[] = [
      ...manualLinesRef.current,
      {
        id: newIdempotencyKey(),
        itemId: "",
        description: "",
        quantity: "1",
        unitCost: "",
        discountPercent: "0",
        ivaPercent: "0",
      },
    ];
    manualLinesRef.current = next;
    setManualLines(next);
  }

  function updateManualLine(id: string, patch: Partial<Omit<ManualLineDraft, "id">>) {
    const next = manualLinesRef.current.map((row) => (row.id === id ? { ...row, ...patch } : row));
    manualLinesRef.current = next;
    setManualLines(next);
  }

  function removeManualLine(id: string) {
    const next = manualLinesRef.current.filter((row) => row.id !== id);
    manualLinesRef.current = next;
    setManualLines(next);
  }

  async function onDeliveryWeightCommit() {
    if (!result || draftQuery() === lastDraftQuery.current) return;
    setError(null);
    try {
      await loadDraftPreview(result.id);
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  function onDeliveryWeightChange(value: string) {
    weightRef.current = value;
    // A confirmation was for the weight that suggested it.
    sackKgRef.current = null;
    setDeliveryWeight(value);
    setConfirmedSackKg(null);
  }

  function onDeliveryWeightUnitChange(unit: DeliveryWeightUnit) {
    weightUnitRef.current = unit;
    sackKgRef.current = null;
    setDeliveryWeightUnit(unit);
    setConfirmedSackKg(null);
  }

  async function onConfirmSacks(sackKg: number) {
    if (!result) return;
    sackKgRef.current = sackKg;
    setConfirmedSackKg(sackKg);
    setError(null);
    try {
      await loadDraftPreview(result.id);
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  function dismissStored() {
    draftSeq.current += 1;
    autoProvisionedForId.current = null;
    resetCheckInputs();
    setResult(null);
    setDraftOrder(null);
    setLineProduct({});
    setLineName({});
  }

  async function onFileChosen(next: File | null) {
    setFile(next);
    const openSha = result?.document?.sha256;
    const storedName = result?.document?.original_filename;
    if (!next || !openSha || !storedName) return;
    const digest = await crypto.subtle.digest("SHA-256", await next.arrayBuffer());
    const sha = Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, "0")).join("");
    if (sha !== openSha) {
      dismissStored();
      setNotice(null);
      return;
    }
    setNotice(
      statusNotice(
        p.receiptIntakeSameFile.replace("{chosen}", next.name).replace("{stored}", storedName),
        { tone: "info" },
      ),
    );
  }

  function cleanView() {
    draftSeq.current += 1;
    autoProvisionedForId.current = null;
    resetCheckInputs();
    setResult(null);
    setDraftOrder(null);
    setPurchaseDate("");
    setInvoiceNumber("");
    setLineProduct({});
    setLineName({});
    setFile(null);
    if (fileInputRef.current) fileInputRef.current.value = "";
  }

  async function loadOrder() {
    if (!result) return;
    if (hasInvalidCorrectionInput()) {
      setCorrectionInputError(p.receiptCheckManualInvalid);
      return;
    }
    setCorrectionInputError(null);
    const seq = ++draftSeq.current;
    setLoadingOrder(true);
    setError(null);
    try {
      // Ensure unmatched merchandise is in the supplier catalog before opening the PO.
      if (draftOrder?.lines.some((line) => line.reason === "unmatched")) {
        await apiFetch(`procurement/receipt-imports/${result.id}/catalog-lines`, {
          method: "POST",
          idempotencyKey: newIdempotencyKey(),
          body: { confirmed_sack_weight_kg: sackKgRef.current },
        });
        autoProvisionedForId.current = result.id;
      }
      const body = await apiFetch<DraftOrder>(`procurement/receipt-imports/${result.id}/purchase-order`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {
          invoice_date: purchaseDate.trim() || null,
          supplier_invoice_ref: invoiceNumber.trim() || null,
          total_weight_kg: enteredWeightKg(),
          confirmed_sack_weight_kg: sackKgRef.current,
          manual_totals: buildManualTotalsPayload(),
          line_corrections: buildLineCorrectionsPayload(),
          manual_lines: buildManualLinesPayload(),
        },
      });
      applyDraft(seq, body, "commit");
      if (body.purchase_order_id || body.created) {
        cleanView();
        loadHistory();
      }
    } catch (err) {
      if (draftSeq.current === seq) setError(formatApiError(err));
    } finally {
      // The request is over whichever view is showing, so the flag always clears.
      // cleanView() bumps draftSeq after a successful load, which used to leave it set.
      setLoadingOrder(false);
    }
  }

  function openSavedImport(item: ReceiptImport) {
    setError(null);
    setNotice(null);
    draftSeq.current += 1;
    autoProvisionedForId.current = null;
    setDraftOrder(null);
    setLineProduct({});
    setLineName({});
    syncFormFromImport(item);
    setResult(item);
  }

  async function provisionCatalog(
    lineIndex?: number,
    itemNameOverride?: string,
    referenceProductIdOverride?: string | null,
  ) {
    if (!result) return;
    setProvisioning(true);
    setError(null);
    const productId =
      referenceProductIdOverride ??
      (lineIndex === undefined ? "" : (lineProduct[lineIndex] ?? ""));
    const typed =
      itemNameOverride?.trim() ||
      (lineIndex === undefined ? "" : (lineName[lineIndex] ?? "").trim());
    const parsedName = lineIndex === undefined ? "" : (draftOrder?.lines[lineIndex]?.description ?? "").trim();
    try {
      const provisioned = await apiFetch<ProvisionCatalogResult>(
        `procurement/receipt-imports/${result.id}/catalog-lines`,
        {
          method: "POST",
          idempotencyKey: newIdempotencyKey(),
          body:
            lineIndex === undefined
              ? { confirmed_sack_weight_kg: sackKgRef.current }
              : {
                  line_index: lineIndex,
                  reference_product_id: productId || null,
                  item_name: typed && typed !== parsedName ? typed : typed || null,
                  confirmed_sack_weight_kg: sackKgRef.current,
                },
        },
      );
      setNotice(statusNotice(formatProvisionSummary(provisioned, p)));
      setLineName({});
      setLineProduct({});
      await loadDraftPreview(result.id);
    } catch (err) {
      setError(formatApiError(err));
    } finally {
      setProvisioning(false);
    }
  }

  function catalogMatchTokens(...parts: Array<string | null | undefined>): string[] {
    const raw = parts.filter(Boolean).join(" ").toLowerCase();
    return raw
      .split(/[^a-z0-9áéíóúñü]+/i)
      .map((tok) => tok.trim())
      .filter((tok) => tok.length >= 3 && !/^\d+$/.test(tok));
  }

  function findUnmatchedDraftIndex(
    row: ReceiptAiLineSuggestion,
    lines: DraftLine[] | undefined = draftOrder?.lines,
    hintName?: string | null,
  ): number | null {
    const unmatched = (lines ?? [])
      .map((d, idx) => ({ d, idx }))
      .filter(({ d }) => d.reason === "unmatched");
    if (unmatched.length === 0) return null;
    if (unmatched.length === 1) return unmatched[0].idx;

    // Prefer the operator hint / OCR line only — Similar names skewed multi-line matching.
    const tokens = catalogMatchTokens(row.raw_text, hintName, row.suggested_item_name);
    if (tokens.length === 0) return null;

    let bestIdx: number | null = null;
    let bestScore = 0;
    for (const { d, idx } of unmatched) {
      const desc = d.description.toLowerCase();
      let score = 0;
      for (const tok of tokens) {
        if (desc.includes(tok)) score += tok.length >= 5 ? 2 : 1;
      }
      if (score > bestScore) {
        bestScore = score;
        bestIdx = idx;
      }
    }
    return bestScore > 0 ? bestIdx : null;
  }

  function strongAiCatalogLink(row: ReceiptAiLineSuggestion): { name: string; productId: string } | null {
    if (row.suggested_reference_product_id && row.suggested_item_name) {
      return { name: row.suggested_item_name, productId: row.suggested_reference_product_id };
    }
    const best = row.near_matches?.[0];
    if (!best?.reference_product_id) return null;
    if (Number(best.score) < 0.72) return null;
    return { name: best.name, productId: best.reference_product_id };
  }

  async function persistCatalogChoiceFeedback(row: ReceiptAiLineSuggestion, name: string) {
    const assist = result?.extraction?.ai_assist;
    if (!result || !assist) return;
    try {
      const saved = await apiFetch<ReceiptAiFeedbackItem>(
        `procurement/receipt-imports/${result.id}/ai-assist/feedback`,
        {
          method: "POST",
          idempotencyKey: newIdempotencyKey(),
          body: {
            line_index: row.line_index,
            page_number: row.page_number,
            raw_text: row.raw_text,
            kind_shown: row.kind === "noise" ? "merchandise_item" : row.kind,
            vote: "up",
            assist_source: assist.source,
            parser_miss: false,
            reason: "catalog_linked",
            chosen_catalog_name: name,
          },
        },
      );
      setAiFeedbackByLine((cur) => ({ ...cur, [row.line_index]: saved }));
    } catch {
      // Draft link still proceeds; store-and-review hint is best-effort for next Kev run.
    }
  }

  async function applyAiCatalogMatch(
    row: ReceiptAiLineSuggestion,
    name: string,
    referenceProductId: string | null | undefined,
    itemId?: string | null,
  ): Promise<boolean> {
    // Record the chip press immediately; draftLinked flips only after a draft line binds.
    setAiCatalogChoiceByLine((cur) => ({
      ...cur,
      [row.line_index]: {
        itemId: itemId ?? null,
        name,
        referenceProductId: referenceProductId ?? null,
        draftLinked: false,
      },
    }));
    setError(null);
    void persistCatalogChoiceFeedback(row, name);

    const idx = findUnmatchedDraftIndex(row, draftOrder?.lines, name);
    if (idx === null) {
      setFeedbackNotice(p.receiptAiCatalogLinkFailed.replace("{name}", name));
      return false;
    }
    setAiCatalogChoiceByLine((cur) => ({
      ...cur,
      [row.line_index]: {
        itemId: itemId ?? null,
        name,
        referenceProductId: referenceProductId ?? null,
        draftLinked: true,
      },
    }));
    setFeedbackNotice(p.receiptAiCatalogLinked.replace("{name}", name));
    setLineName((cur) => ({ ...cur, [idx]: name }));
    if (referenceProductId) {
      setLineProduct((cur) => ({ ...cur, [idx]: referenceProductId }));
      await provisionCatalog(idx, name, referenceProductId);
      return true;
    }
    setLineProduct((cur) => {
      const next = { ...cur };
      delete next[idx];
      return next;
    });
    return true;
  }

  async function loadAiFeedback(importId: string) {
    try {
      const body = await apiFetch<{ items: ReceiptAiFeedbackItem[] }>(
        `procurement/receipt-imports/${importId}/ai-assist/feedback`,
      );
      // API returns newest-first per line; keep the first row seen for each line_index.
      const map: Record<number, ReceiptAiFeedbackItem> = {};
      const catalogChoices: Record<number, AiCatalogChoice> = {};
      for (const item of body.items) {
        if (map[item.line_index] === undefined) {
          map[item.line_index] = item;
          if (item.reason === "catalog_linked" && item.chosen_catalog_name) {
            catalogChoices[item.line_index] = {
              itemId: null,
              name: item.chosen_catalog_name,
              referenceProductId: null,
              // Prior feedback is advisory only — do not hide Create until this session links.
              draftLinked: false,
            };
          }
        }
      }
      setAiFeedbackByLine(map);
      if (Object.keys(catalogChoices).length > 0) {
        setAiCatalogChoiceByLine((cur) => ({ ...catalogChoices, ...cur }));
      }
    } catch {
      setAiFeedbackByLine({});
    }
  }

  function inferParserMiss(row: ReceiptAiLineSuggestion, reason: FeedbackReason | null | undefined): boolean {
    if (!reason) return Boolean(row.parser_miss);
    if (reason === "should_be_merchandise" && row.kind === "noise") return true;
    if (reason === "should_be_noise" && row.kind === "merchandise_item") return true;
    return Boolean(row.parser_miss);
  }

  function reasonLabel(reason: string | null | undefined): string {
    switch (reason) {
      case "should_be_noise":
        return p.receiptAiFeedbackReasonNoise;
      case "should_be_merchandise":
        return p.receiptAiFeedbackReasonMerchandise;
      case "wrong_catalog":
        return p.receiptAiFeedbackReasonCatalog;
      case "other":
        return p.receiptAiFeedbackReasonOther;
      default:
        return reason ?? "—";
    }
  }

  async function submitAiFeedback(
    row: ReceiptAiLineSuggestion,
    vote: "up" | "down",
    reason?: FeedbackReason | null,
  ) {
    const assist = result?.extraction?.ai_assist;
    if (!result || !assist) return;
    if (vote === "down" && !reason) {
      const defaultReason: FeedbackReason =
        row.kind === "merchandise_item" ? "should_be_noise" : "should_be_merchandise";
      setFeedbackDraft({ line_index: row.line_index, reason: defaultReason });
      return;
    }
    setFeedbackBusyLine(row.line_index);
    setError(null);
    try {
      const downReason = vote === "down" ? reason ?? null : null;
      const saved = await apiFetch<ReceiptAiFeedbackItem>(
        `procurement/receipt-imports/${result.id}/ai-assist/feedback`,
        {
          method: "POST",
          idempotencyKey: newIdempotencyKey(),
          body: {
            line_index: row.line_index,
            page_number: row.page_number,
            raw_text: row.raw_text,
            kind_shown: row.kind,
            vote,
            assist_source: assist.source,
            parser_miss: vote === "down" ? inferParserMiss(row, downReason) : false,
            reason: downReason,
          },
        },
      );
      setAiFeedbackByLine((cur) => ({ ...cur, [row.line_index]: saved }));
      setFeedbackDraft(null);
      const voteLabel = vote === "up" ? p.receiptAiFeedbackUp : p.receiptAiFeedbackDown;
      setFeedbackNotice(
        p.receiptAiFeedbackSavedLine
          .replace("{line}", String(row.line_index))
          .replace("{vote}", voteLabel),
      );
    } catch (err) {
      setError(formatApiError(err));
    } finally {
      setFeedbackBusyLine(null);
    }
  }

  function pendingItemClassLabel(itemClass: string): string {
    switch (itemClass) {
      case "feed_ingredient":
        return cat.itemClassFeedIngredient;
      case "supervised_supply":
        return cat.itemClassSupervisedSupply;
      case "medical_product":
        return cat.itemClassMedicalProduct;
      default:
        return cat.itemClassSupply;
    }
  }

  function findStagedProposalName(row: ReceiptAiLineSuggestion): string | null {
    const local = createdProductByLine[row.line_index];
    if (local) return local;
    const normalizedRowRaw = row.raw_text.trim().replace(/\s+/g, " ");
    const proposals = draftOrder?.pending_products ?? [];
    for (const proposal of proposals) {
      const normalizedProposalRaw = proposal.raw_text.trim().replace(/\s+/g, " ");
      if (normalizedProposalRaw && normalizedProposalRaw === normalizedRowRaw) {
        return proposal.name;
      }
      if (!normalizedProposalRaw && proposal.line_index === row.line_index) {
        return proposal.name;
      }
    }
    return null;
  }

  function openPendingProductDialog(row: ReceiptAiLineSuggestion) {
    if (findStagedProposalName(row) !== null) return;
    const idx = findUnmatchedDraftIndex(row);
    const draftName = idx !== null ? (lineName[idx] ?? draftOrder?.lines[idx]?.description ?? "") : "";
    setPendingProductName(
      ((row.suggested_item_name ?? draftName) || row.raw_text).trim() || row.raw_text.trim(),
    );
    const inferredFeed = row.suggested_item_class === "feed_ingredient" || result?.intake_context === "feed_mill";
    const nextClass = row.requires_medical_compliance_review
      ? "medical_product"
      : inferredFeed
        ? "feed_ingredient"
        : row.suggested_item_class === "supervised_supply"
          ? "supervised_supply"
          : "supply";
    setPendingItemClass(nextClass);
    setPendingBaseUom(inferredFeed ? "kg" : "ea");
    setPendingBulkDensity("");
    setPendingSackWeight(row.suggested_sack_weight ?? "");
    setPendingActiveIngredient("");
    setPendingRequiresVfd(Boolean(row.requires_medical_compliance_review));
    setPendingWithdrawalDays("0");
    setPendingStorageCondition("ambient");
    // Supply lines confirm-and-create; medical / feed / supervised start with attributes open.
    setPendingProductEditOpen(
      nextClass === "medical_product" ||
        nextClass === "supervised_supply" ||
        nextClass === "feed_ingredient" ||
        Boolean(row.requires_medical_compliance_review),
    );
    setPendingProductConfirmed(false);
    setPendingProductError(null);
    setPendingProductRow(row);
  }

  function closePendingProductDialog() {
    setPendingProductRow(null);
    setPendingProductEditOpen(false);
    setPendingProductConfirmed(false);
    setPendingProductError(null);
  }

  async function createProductFromAiLine(row: ReceiptAiLineSuggestion) {
    if (!result || !pendingProductConfirmed) return;
    const name = pendingProductName.trim();
    if (!name || !pendingBaseUom || pendingUnitsStatus !== "ready") return;
    const idx = findUnmatchedDraftIndex(row, draftOrder?.lines, name);
    if (idx === null) {
      setPendingProductError({ title: p.receiptAiPendingAlreadyRegistered, guidance: "" });
      setFeedbackNotice(p.receiptAiPendingAlreadyRegistered);
      return;
    }

    setProvisioning(true);
    setError(null);
    setPendingProductError(null);
    try {
      let importId = result.id;
      if (supplierId && supplierId !== result.supplier_id) {
        const updated = await apiFetch<ReceiptImport>(`procurement/receipt-imports/${result.id}/supplier`, {
          method: "POST",
          idempotencyKey: newIdempotencyKey(),
          body: { supplier_id: supplierId },
        });
        setResult(updated);
        importId = updated.id;
        setNotice(statusNotice(p.receiptSupplierChanged, { tone: "info" }));
      }

      const staged = await apiFetch<PendingProductProposal>(
        `procurement/receipt-imports/${importId}/pending-products`,
        {
          method: "POST",
          idempotencyKey: newIdempotencyKey(),
          body: {
            line_index: idx,
            name,
            item_class: pendingItemClass,
            base_uom: pendingBaseUom,
            ...(pendingItemClass === "feed_ingredient" && pendingBulkDensity.trim()
              ? { bulk_density: pendingBulkDensity.trim() }
              : {}),
            ...(pendingItemClass === "feed_ingredient" && pendingSackWeight.trim()
              ? { sack_weight: pendingSackWeight.trim() }
              : {}),
            requires_vfd: pendingRequiresVfd,
            withdrawal_days: Number(pendingWithdrawalDays || 0),
            storage_condition: pendingStorageCondition || "ambient",
            ...(pendingActiveIngredient.trim()
              ? { active_ingredient: pendingActiveIngredient.trim() }
              : {}),
            raw_text: row.raw_text,
          },
        },
      );

      const stagedMsg = p.receiptAiProductStagedNotice.replace("{name}", staged.name);
      setAiCatalogChoiceByLine((cur) => ({
        ...cur,
        [row.line_index]: {
          itemId: null,
          name: staged.name,
          referenceProductId: null,
          draftLinked: true,
        },
      }));
      setCreatedProductByLine((cur) => ({
        ...cur,
        [row.line_index]: staged.name,
      }));
      void persistCatalogChoiceFeedback(row, staged.name);
      setFeedbackNotice(stagedMsg);
      setLineName({});
      setLineProduct({});
      closePendingProductDialog();
      try {
        await loadDraftPreview(importId);
      } catch (refreshErr) {
        setError(formatApiError(refreshErr));
      }
      setNotice(statusNotice(stagedMsg));
    } catch (err) {
      setPendingProductError(formatApiError(err));
    } finally {
      setProvisioning(false);
    }
  }

  const canProvision = result?.state === "needs_review" || result?.state === "pending_approval";
  const hasUnmatchedLines = draftOrder?.lines.some((line) => line.reason === "unmatched") ?? false;

  useEffect(() => {
    if (!hasUnmatchedLines || products.length) return;
    getReferenceProducts()
      .then((items) => setProducts(items.map((prod) => ({ id: prod.id, code: prod.code, name: prod.name }))))
      .catch(() => setProducts([]));
  }, [hasUnmatchedLines, products.length]);

  useEffect(() => {
    if (!pendingProductRow) {
      setPendingUnitsStatus("idle");
      return;
    }
    if (pendingUnitsRetry === 0 && pendingUnits.length > 0) {
      setPendingUnitsStatus("ready");
      setPendingBaseUom((cur) => {
        if (pendingUnits.some((unit) => unit.code === cur)) return cur;
        return pendingUnits.some((unit) => unit.code === "ea") ? "ea" : (pendingUnits[0]?.code ?? "");
      });
      return;
    }
    let cancelled = false;
    setPendingUnitsStatus("loading");
    apiFetch<{ items: { code: string; name: string; type_code: string }[] }>("uom/units")
      .then((data) => {
        if (cancelled) return;
        const units = data.items ?? [];
        setPendingUnits(units);
        setPendingBaseUom((cur) => {
          if (units.some((unit) => unit.code === cur)) return cur;
          return units.some((unit) => unit.code === "ea") ? "ea" : (units[0]?.code ?? "");
        });
        setPendingUnitsStatus(units.length ? "ready" : "error");
      })
      .catch(() => {
        if (cancelled) return;
        setPendingUnits([]);
        setPendingUnitsStatus("error");
      });
    return () => {
      cancelled = true;
    };
    // pendingUnits intentionally omitted: cache hit uses length check; retry bumps fetch.
    // eslint-disable-next-line react-hooks/exhaustive-deps -- see above
  }, [pendingProductRow, pendingUnitsRetry]);

  useEffect(() => {
    if (!pendingProductRow || pendingProductEditOpen || pendingUnitsStatus !== "ready") return;
    const id = window.requestAnimationFrame(() => pendingCreateButtonRef.current?.focus());
    return () => window.cancelAnimationFrame(id);
  }, [pendingProductRow, pendingProductEditOpen, pendingUnitsStatus]);
  const isReceiptUploader = !result?.created_by_user_id || result.created_by_user_id === auth.user_id;
  const blockingCodes = result?.extraction?.blocking_codes ?? [];
  const visibleBlockingCodes = invoiceNumber.trim()
    ? blockingCodes.filter((code) => code !== "INVOICE_NUMBER_MISSING")
    : blockingCodes;
  const submissionStillBlocked = (() => {
    if (!result?.extraction?.submission_blocked) return false;
    const remaining = blockingCodes.filter((code) => code !== "INVOICE_NUMBER_MISSING");
    if (remaining.length > 0) return true;
    if (blockingCodes.includes("INVOICE_NUMBER_MISSING")) return !invoiceNumber.trim();
    return true;
  })();
  const draftBlockingCodes = draftOrder?.blocking_codes ?? [];
  const draftReviewCodes = draftOrder?.review_codes ?? [];
  const totalsBlocked = draftBlockingCodes.length > 0;
  const hasUserCorrections =
    Boolean(draftOrder?.reconciliation?.used_manual_totals) || hasActiveCorrections();
  const canLoadOrder =
    result?.state === "needs_review" &&
    isReceiptUploader &&
    !submissionStillBlocked &&
    (!totalsBlocked || hasUserCorrections);
  const evidenceReviewable = Boolean(result && canProvision);
  const evidenceSupplierPending =
    evidenceReviewable && Boolean(result && supplierId !== result.supplier_id);
  const evidenceDestinationPending =
    evidenceReviewable &&
    Boolean(
      result &&
        (siteId !== result.destination_site_id || barnId !== result.destination_barn_id),
    );
  const evidenceDateMissing = evidenceReviewable && !purchaseDate.trim();
  const evidenceInvoiceMissing = evidenceReviewable && !invoiceNumber.trim();
  const evidenceNeedsAttention =
    evidenceDateMissing ||
    evidenceInvoiceMissing ||
    evidenceSupplierPending ||
    evidenceDestinationPending ||
    submissionStillBlocked ||
    totalsBlocked ||
    hasUnmatchedLines;

  function loadDetachedFeedback(options?: { append?: boolean; cursor?: string | null }) {
    if (!canReviewDetachedFeedback) {
      setDetachedFeedback([]);
      setDetachedNextCursor(null);
      return;
    }
    const append = options?.append === true;
    setDetachedFeedbackBusy(true);
    apiFetch<{ items: ReceiptAiAssistFeedbackRow[]; next_cursor: string | null }>(
      "procurement/receipt-ai-assist/detached-feedback",
      {
        searchParams: {
          limit: "25",
          ...(options?.cursor ? { cursor: options.cursor } : {}),
        },
      },
    )
      .then((body) => {
        setDetachedFeedback((prev) => (append ? [...prev, ...body.items] : body.items));
        setDetachedNextCursor(body.next_cursor);
      })
      .catch((err: unknown) => {
        if (err instanceof ApiClientError && err.status === 403) {
          setDetachedFeedback([]);
          setDetachedNextCursor(null);
          return;
        }
        if (!append) {
          setDetachedFeedback([]);
          setDetachedNextCursor(null);
        }
      })
      .finally(() => setDetachedFeedbackBusy(false));
  }

  async function exportDetachedFeedbackCsv() {
    if (!hasTenantAdmin(auth) || detachedFeedbackExportBusy) return;
    setDetachedFeedbackExportBusy(true);
    setError(null);
    try {
      const { blob, filename } = await apiFetchBlob("procurement/receipt-ai-assist/detached-feedback/export");
      downloadBlob(blob, filename ?? "receipt-ai-detached-feedback.csv");
      setNotice(statusNotice(p.receiptAiDetachedFeedbackExport, { tone: "info" }));
    } catch (err) {
      setError(formatApiError(err));
    } finally {
      setDetachedFeedbackExportBusy(false);
    }
  }

  function inferDetachedParserMiss(
    row: ReceiptAiAssistFeedbackRow,
    reason: FeedbackReason | null | undefined,
  ): boolean {
    if (!reason) return false;
    if (reason === "should_be_merchandise" && row.kind_shown === "noise") return true;
    if (reason === "should_be_noise" && row.kind_shown === "merchandise_item") return true;
    return Boolean(row.parser_miss);
  }

  async function updateDetachedFeedback(
    row: ReceiptAiAssistFeedbackRow,
    vote: "up" | "down",
    reason?: FeedbackReason | null,
  ) {
    if (!canReviewDetachedFeedback) return;
    if (vote === "down" && !reason) {
      const defaultReason: FeedbackReason =
        row.kind_shown === "merchandise_item" ? "should_be_noise" : "should_be_merchandise";
      setDetachedFeedbackDraft({
        id: row.id,
        reason: (row.reason as FeedbackReason | null) ?? defaultReason,
      });
      return;
    }
    setDetachedFeedbackBusyId(row.id);
    setError(null);
    try {
      const downReason = vote === "down" ? reason ?? null : null;
      const saved = await apiFetch<ReceiptAiAssistFeedbackRow>(
        `procurement/receipt-ai-assist/detached-feedback/${row.id}`,
        {
          method: "PATCH",
          idempotencyKey: newIdempotencyKey(),
          body: {
            vote,
            reason: downReason,
            parser_miss: vote === "down" ? inferDetachedParserMiss(row, downReason) : false,
          },
        },
      );
      setDetachedFeedback((prev) => prev.map((item) => (item.id === saved.id ? saved : item)));
      setDetachedFeedbackDraft(null);
      const voteLabel = vote === "up" ? p.receiptAiFeedbackUp : p.receiptAiFeedbackDown;
      setNotice(
        statusNotice(
          p.receiptAiFeedbackSavedLine
            .replace("{line}", String(row.line_index))
            .replace("{vote}", voteLabel),
          { tone: "ok" },
        ),
      );
    } catch (err) {
      setError(formatApiError(err));
    } finally {
      setDetachedFeedbackBusyId(null);
    }
  }

  function loadHistory() {
    setHistoryRefreshing(true);
    Promise.all([
      apiFetch<{ items: ReceiptImport[] }>("procurement/receipt-imports", {
        searchParams: { limit: "50" },
      }),
      getInventoryItems(),
      apiFetch<{
        items: { po_number: string; lines?: { item_id: string }[] | null }[];
      }>("procurement/purchase-orders", {
        searchParams: { limit: "50", include_lines: "true" },
      }),
      apiFetch<{ tags: string[] }>("products/tags").catch(() => ({ tags: [] as string[] })),
    ])
      .then(([historyBody, inventory, poList, tagsBody]) => {
        setHistory(historyBody.items);
        setInventoryItems(inventory);
        const itemById: Record<string, InventoryItem> = {};
        for (const item of inventory) itemById[item.id] = item;
        const tagsByPo = new Map<string, string[]>();
        for (const po of poList.items ?? []) {
          tagsByPo.set(
            po.po_number,
            uniqueSortedTags((po.lines ?? []).map((line) => itemById[line.item_id]?.tags)),
          );
        }
        const byId: Record<string, string[]> = {};
        for (const item of historyBody.items) {
          const sha = item.document?.sha256;
          byId[item.id] = sha ? (tagsByPo.get(sha) ?? []) : [];
        }
        setReceiptTagsById(byId);
        setCatalogTagOptions(
          uniqueSortedTags([
            tagsBody.tags,
            ...inventory.map((item) => item.tags),
            ...Object.values(byId),
          ]),
        );
      })
      .catch((err: unknown) => setError(formatApiError(err)))
      .finally(() => {
        setHistoryRefreshing(false);
        loadDetachedFeedback();
      });
  }

  useEffect(() => {
    loadHistory();
    const targetId = new URLSearchParams(window.location.search).get("import_id");
    if (!targetId) return;
    let cancelled = false;
    apiFetch<ReceiptImport>(`procurement/receipt-imports/${targetId}`)
      .then((item) => {
        if (cancelled) return;
        syncFormFromImport(item);
        setResult(item);
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(formatApiError(err));
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!canReviewDetachedFeedback) {
      setDetachedFeedback([]);
    }
  }, [canReviewDetachedFeedback]);

  useEffect(() => {
    let cancelled = false;
    getSuppliers()
      .then((items) => {
        if (!cancelled) setSuppliers(items.filter((item) => item.is_active !== false));
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(formatApiError(err));
      });
    return () => {
      cancelled = true;
    };
  }, []);

  // New intake: default site/barn from the header working location. Keep an open
  // import's destination when reviewing history / in-progress extraction.
  useEffect(() => {
    if (result || !spineDestination) return;
    if (new URLSearchParams(window.location.search).get("import_id")) return;
    setSiteId(spineDestination.siteId);
    setBarnId(spineDestination.barnId);
  }, [result, spineDestination?.siteId, spineDestination?.barnId]);

  useEffect(() => {
    if (!siteId || barns.length === 0) return;
    if (!barns.some((barn) => barn.id === barnId)) setBarnId(barns[0]?.id ?? "");
  }, [barns, barnId, siteId]);

  function receiptCheckMessage(code: string): string {
    switch (code) {
      case "TOTALS_NOT_RECONCILED":
        return p.receiptCheckTotalsNotReconciled;
      case "UNITS_NOT_RECONCILED":
        return p.receiptCheckUnitsNotReconciled;
      case "WEIGHT_NOT_RECONCILED":
        return p.receiptCheckWeightNotReconciled;
      case "TOTALS_NOT_PRINTED":
        return p.receiptCheckTotalsNotPrinted;
      case "UNPRICED_LINES":
        return p.receiptCheckUnpricedLines;
      case "PRICE_FROM_TOTALS":
        return p.receiptCheckPriceFromTotals;
      case "PRICE_ZERO_ASSUMED":
        return p.receiptCheckPriceZeroAssumed;
      case "IVA_ESTIMATED":
        return p.receiptCheckIvaEstimated;
      case "IVA_NOT_CONFIRMED":
        return p.receiptCheckIvaNotConfirmed;
      case "WEIGHT_NOT_VERIFIED":
        return p.receiptCheckWeightNotVerified;
      case "SACKS_SUGGESTED":
        return p.receiptCheckSacksSuggested;
      case "WEIGHT_PER_UNIT_NOT_SACK":
        return p.receiptCheckWeightPerUnitNotSack;
      case "MANUAL_TOTALS_APPLIED":
        return p.receiptCheckManualTotalsApplied;
      default:
        return code;
    }
  }

  function priceNoteLabel(note: string | null | undefined): string | null {
    switch (note) {
      case "from_totals":
        return p.receiptLinePriceFromTotals;
      case "zero":
        return p.receiptLinePriceZero;
      case "iva_removed":
        return p.receiptLinePriceIvaRemoved;
      default:
        return null;
    }
  }

  const unitPriceFormat = useMemo(
    () =>
      new Intl.NumberFormat(locale === "es_LATAM" ? "es-CO" : "en-US", {
        style: "currency",
        currency: "COP",
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      }),
    [locale],
  );
  const previewId =
    result?.state === "needs_review" || result?.state === "pending_approval" ? result.id : null;
  const reviewUploaderId = result?.created_by_user_id ?? null;

  useEffect(() => {
    if (!previewId) return;
    if (checkInputsFor.current !== previewId) {
      resetCheckInputs();
      checkInputsFor.current = previewId;
    }
    let cancelled = false;
    const seq = ++draftSeq.current;
    const existingNoticeFor = (purchaseOrderId: string) =>
      statusNotice(p.receiptDraftExisting, {
        tone: "info",
        actionHref: `/procurement?tab=orders&po_id=${encodeURIComponent(purchaseOrderId)}`,
        actionLabel: p.receiptDraftExistingAction,
      });
    const canAutoProvision =
      result?.state === "needs_review" || result?.state === "pending_approval";

    async function loadDraftAndProvision() {
      try {
        let body = await apiFetch<DraftOrder>(`procurement/receipt-imports/${previewId}/purchase-order`);
        if (cancelled || draftSeq.current !== seq) return;
        setDraftOrder(body);
        if (body.invoice_date) setPurchaseDate(body.invoice_date);

        const hasUnmatched = body.lines.some((line) => line.reason === "unmatched");
        if (
          canAutoProvision &&
          hasUnmatched &&
          autoProvisionedForId.current !== previewId
        ) {
          autoProvisionedForId.current = previewId;
          setProvisioning(true);
          try {
            // Prefer strong AI near-matches (link existing products) before creating new ones.
            const assistLines = result?.extraction?.ai_assist?.lines ?? [];
            const linkedNames: string[] = [];
            for (const row of assistLines) {
              const link = strongAiCatalogLink(row);
              if (!link) continue;
              const idx = findUnmatchedDraftIndex(row, body.lines);
              if (idx === null) continue;
              await apiFetch<ProvisionCatalogResult>(
                `procurement/receipt-imports/${previewId}/catalog-lines`,
                {
                  method: "POST",
                  idempotencyKey: newIdempotencyKey(),
                  body: {
                    line_index: idx,
                    reference_product_id: link.productId,
                    item_name: link.name,
                  },
                },
              );
              linkedNames.push(link.name);
            }
            if (linkedNames.length > 0) {
              body = await apiFetch<DraftOrder>(`procurement/receipt-imports/${previewId}/purchase-order`);
              if (cancelled || draftSeq.current !== seq) return;
              setDraftOrder(body);
              if (body.invoice_date) setPurchaseDate(body.invoice_date);
              setNotice(
                statusNotice(
                  p.receiptProvisionLinked.replace("{name}", linkedNames.join(", ")),
                ),
              );
            }
          } catch (err: unknown) {
            // Keep unmatched rows editable; operator can retry via the catalog button.
            if (!cancelled && draftSeq.current === seq) setError(formatApiError(err));
          } finally {
            if (!cancelled) setProvisioning(false);
          }
        } else if (body.purchase_order_id) {
          setNotice(existingNoticeFor(body.purchase_order_id));
        }
      } catch (err: unknown) {
        if (cancelled || draftSeq.current !== seq) return;
        if (reviewUploaderId === auth.user_id) setError(formatApiError(err));
      }
    }

    void loadDraftAndProvision();
    return () => {
      cancelled = true;
    };
  }, [
    auth.user_id,
    p.receiptDraftExisting,
    p.receiptDraftExistingAction,
    p.receiptProvisionDone,
    p.receiptProvisionLinked,
    p.receiptProvisionSummary,
    previewId,
    result?.extraction?.ai_assist?.lines,
    result?.state,
    reviewUploaderId,
  ]);

  const importId = result?.id ?? null;
  const importState = result?.state ?? null;
  const bundleId = result?.document?.bundle_id ?? null;
  const hasAiAssistLines = Boolean(result?.extraction?.ai_assist?.lines?.length);

  // Reset per-import only. Do not clear on state transitions (e.g. extracting →
  // needs_review) or the operator's Similar-chip / pending resolution vanishes.
  useEffect(() => {
    setAiFeedbackByLine({});
    setAiCatalogChoiceByLine({});
    setCreatedProductByLine({});
    setFeedbackDraft(null);
    setFeedbackNotice(null);
  }, [result?.id]);

  // Hydrate staged new-product proposals from backend draft preview so the disabled
  // button state persists across page reloads and draft refreshes.
  useEffect(() => {
    const proposals = draftOrder?.pending_products ?? [];
    const aiLines = result?.extraction?.ai_assist?.lines ?? [];
    if (!proposals.length || !aiLines.length) return;
    setCreatedProductByLine((cur) => {
      const next = { ...cur };
      let changed = false;
      for (const proposal of proposals) {
        const matchedRow =
          aiLines.find((line) => line.raw_text.trim() === proposal.raw_text.trim()) ??
          aiLines.find((line) => line.line_index === proposal.line_index);
        if (matchedRow && next[matchedRow.line_index] !== proposal.name) {
          next[matchedRow.line_index] = proposal.name;
          changed = true;
        }
      }
      return changed ? next : cur;
    });
  }, [draftOrder?.pending_products, result?.extraction?.ai_assist?.lines]);

  useEffect(() => {
    if (!importId || !hasAiAssistLines) return;
    void loadAiFeedback(importId);
  }, [importId, hasAiAssistLines]);

  useEffect(() => {
    if (!importId || importState !== "extracting") return;
    let cancelled = false;
    const timer = window.setInterval(() => {
      apiFetch<ReceiptImport>(`procurement/receipt-imports/${importId}`)
        .then((body) => {
          if (cancelled) return;
          setResult(body);
          const parsedInvoice = body.extraction?.invoice_numbers?.[0];
          if (parsedInvoice) setInvoiceNumber((cur) => cur || parsedInvoice);
          if (body.receipt_date) setPurchaseDate((cur) => cur || body.receipt_date || "");
        })
        .catch((err: unknown) => {
          if (!cancelled) setError(formatApiError(err));
        });
    }, 1500);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [importId, importState]);

  useEffect(() => {
    if (!importId || !bundleId) {
      setPreviewUrl((current) => {
        if (current) URL.revokeObjectURL(current);
        return null;
      });
      return;
    }
    let objectUrl = "";
    let cancelled = false;
    apiFetch<DocumentContent>(`procurement/receipt-imports/${importId}/document/content`)
      .then((body) => {
        if (cancelled) return;
        const bytes = Uint8Array.from(atob(body.content_base64), (char) => char.charCodeAt(0));
        objectUrl = URL.createObjectURL(new Blob([bytes], { type: body.mime_type || "application/pdf" }));
        setPreviewUrl(objectUrl);
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(formatApiError(err));
      });
    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [importId, bundleId]);

  async function onChangeSupplier() {
    if (!result || supplierId === result.supplier_id) return;
    setChangingSupplier(true);
    setError(null);
    try {
      const body = await apiFetch<ReceiptImport>(`procurement/receipt-imports/${result.id}/supplier`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: { supplier_id: supplierId },
      });
      setResult(body);
      setNotice(statusNotice(p.receiptSupplierChanged, { tone: "info" }));
      await loadDraftPreview(body.id);
      loadHistory();
    } catch (err) {
      setError(formatApiError(err));
    } finally {
      setChangingSupplier(false);
    }
  }

  async function onChangeDestination() {
    if (!result || !siteId || !barnId) return;
    if (siteId === result.destination_site_id && barnId === result.destination_barn_id) return;
    setChangingDestination(true);
    setError(null);
    try {
      const body = await apiFetch<ReceiptImport>(`procurement/receipt-imports/${result.id}/destination`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: { destination_site_id: siteId, destination_barn_id: barnId },
      });
      setResult(body);
      setSiteId(body.destination_site_id);
      setBarnId(body.destination_barn_id);
      setNotice(statusNotice(p.receiptDestinationChanged, { tone: "info" }));
      await loadDraftPreview(body.id);
      loadHistory();
    } catch (err) {
      setError(formatApiError(err));
    } finally {
      setChangingDestination(false);
    }
  }

  function canDeleteReceipt(
    item: Pick<ReceiptImport, "state" | "destination_site_id" | "created_by_user_id">,
  ): boolean {
    if (!CANCELLABLE.has(item.state)) return false;
    // ``receipts.write`` (or expanded ``receipts.intake``) — read-only cannot delete.
    if (!hasPermission(auth, "receipts.write", item.destination_site_id)) return false;
    return item.created_by_user_id === auth.user_id || hasTenantAdmin(auth);
  }

  function canReopenReceipt(
    item: Pick<ReceiptImport, "state" | "destination_site_id" | "created_by_user_id">,
  ): boolean {
    if (item.state !== "cancelled_by_approver") return false;
    if (!hasPermission(auth, "receipts.write", item.destination_site_id)) return false;
    return item.created_by_user_id === auth.user_id || hasTenantAdmin(auth);
  }

  async function onReopen() {
    if (!result || !canReopenReceipt(result)) return;
    setReopening(true);
    setError(null);
    try {
      const body = await apiFetch<ReceiptImport>(`procurement/receipt-imports/${result.id}/reopen`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
      });
      setResult(body);
      setDraftOrder(null);
      setNotice(statusNotice(p.receiptIntakeReopened, { tone: "info" }));
      loadHistory();
    } catch (err) {
      setError(formatApiError(err));
    } finally {
      setReopening(false);
    }
  }

  async function onRetryAiAssist() {
    if (
      !result ||
      (result.state !== "needs_review" && result.state !== "pending_approval") ||
      aiAssisting
    ) {
      return;
    }
    setAiAssisting(true);
    setError(null);
    try {
      const assist = await apiFetch<ReceiptAiAssistPayload>(
        `procurement/receipt-imports/${result.id}/ai-assist`,
        {
          method: "POST",
          idempotencyKey: newIdempotencyKey(),
        },
      );
      setResult((prev) => {
        if (!prev?.extraction) return prev;
        return {
          ...prev,
          extraction: {
            ...prev.extraction,
            ai_assist: assist,
          },
        };
      });
      void loadAiFeedback(result.id);
    } catch (err) {
      setError(formatApiError(err));
    } finally {
      setAiAssisting(false);
    }
  }

  async function onCancel() {
    if (!result || !canDeleteReceipt(result)) return;
    if (!window.confirm(p.receiptIntakeCancelConfirm)) return;
    setCancelling(true);
    setError(null);
    try {
      await apiFetch<ReceiptImport>(`procurement/receipt-imports/${result.id}/cancel`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
      });
      setNotice(statusNotice(p.receiptIntakeDeleted, { tone: "info" }));
      cleanView();
      loadHistory();
    } catch (err) {
      setError(formatApiError(err));
    } finally {
      setCancelling(false);
    }
  }

  async function cancelFromHistory(item: ReceiptImport) {
    if (!canDeleteReceipt(item) || historyCancellingId) return;
    if (!window.confirm(p.receiptIntakeCancelConfirm)) return;
    setHistoryCancellingId(item.id);
    setError(null);
    try {
      await apiFetch<ReceiptImport>(`procurement/receipt-imports/${item.id}/cancel`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
      });
      if (result?.id === item.id) cleanView();
      setNotice(statusNotice(p.receiptIntakeDeleted, { tone: "info" }));
      loadHistory();
    } catch (err) {
      setError(formatApiError(err));
    } finally {
      setHistoryCancellingId(null);
    }
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    if (!file) return;
    if (file.size > MAX_PDF_BYTES) {
      setError({ title: p.receiptIntakeTooLarge, guidance: p.receiptIntakePdfHelp });
      return;
    }
    setBusy(true);
    setNotice(null);
    let draftId: string | null = null;
    try {
      const created = await apiFetch<ReceiptImport>("procurement/receipt-imports", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {
          supplier_id: supplierId,
          destination_site_id: siteId,
          destination_barn_id: barnId,
        },
      });
      draftId = created.id;
      const content_base64 = await fileToBase64(file);
      const attached = await apiFetch<ReceiptImport>(`procurement/receipt-imports/${created.id}/document`, {
        method: "PUT",
        idempotencyKey: newIdempotencyKey(),
        body: { filename: file.name, content_base64 },
      });
      setResult(attached);
      loadHistory();
    } catch (err) {
      const existingId =
        err instanceof ApiClientError && err.errorCode === "DUPLICATE_RECEIPT_DOCUMENT"
          ? err.details.receipt_import_id
          : null;
      if (typeof existingId === "string" && existingId) {
        try {
          const existing = await apiFetch<ReceiptImport>(`procurement/receipt-imports/${existingId}`);
          syncFormFromImport(existing);
          setResult(existing);
          setFile(null);
          if (fileInputRef.current) fileInputRef.current.value = "";
          const storedName = existing.document?.original_filename ?? "";
          setNotice(
            statusNotice(p.receiptIntakeDuplicateOpened.replace("{filename}", storedName), {
              tone: "info",
            }),
          );
          loadHistory();
        } catch (openErr) {
          setError(formatApiError(openErr));
        }
      }
      if (draftId) {
        try {
          await apiFetch<ReceiptImport>(`procurement/receipt-imports/${draftId}/cancel`, {
            method: "POST",
            idempotencyKey: newIdempotencyKey(),
          });
        } catch {
          /* attach failure already cancelled an empty draft */
        }
      }
      if (typeof existingId !== "string") setError(formatApiError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-8 w-full min-w-0">
      <header className="max-w-3xl">
        <p className="text-sm">
          <Link href="/procurement" className="font-medium text-teal-deep underline underline-offset-2">
            {p.title}
          </Link>
        </p>
        <ModuleTitle title={p.receiptIntakeTitle} helpSlug="receipt-intake" className="mt-2" />
        <p className="text-ink-muted mt-1.5 leading-relaxed text-pretty">{p.receiptIntakeSubtitle}</p>
      </header>

      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}
      {notice ? <StatusNotice notice={notice} /> : null}

      <form
        onSubmit={onSubmit}
        className="grid w-full min-w-0 gap-x-4 gap-y-5 vp-panel sm:grid-cols-2 lg:grid-cols-3"
      >
        <FormField label={p.receiptIntakeSupplier} description={p.receiptIntakeSupplierHelp}>
          <Select
            required
            value={supplierId}
            onChange={(event) => setSupplierId(event.target.value)}
            className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
          >
            <option value="">{p.receiptIntakeSupplier}</option>
            {suppliers.map((supplier) => (
              <option key={supplier.id} value={supplier.id}>
                {supplier.code} — {supplier.name}
              </option>
            ))}
          </Select>
        </FormField>
        <FormField label={p.receiptIntakeSite} description={p.receiptIntakeSiteHelp}>
          <Select
            required
            value={siteId}
            onChange={(event) => setSiteId(event.target.value)}
            className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
          >
            <option value="">{p.receiptIntakeSite}</option>
            {activeSites.map((site) => (
              <option key={site.id} value={site.id}>
                {locationLabel(site)}
              </option>
            ))}
          </Select>
        </FormField>
        <FormField label={p.receiptIntakeBarn} description={p.receiptIntakeBarnHelp}>
          <Select
            required
            value={barnId}
            onChange={(event) => setBarnId(event.target.value)}
            className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
          >
            <option value="">{p.receiptIntakeBarn}</option>
            {barns.map((barn) => (
              <option key={barn.id} value={barn.id}>
                {locationLabel(barn)}
              </option>
            ))}
          </Select>
        </FormField>
        <div className="sm:col-span-2 lg:col-span-3">
          <FormField label={p.receiptIntakePdf} description={p.receiptIntakePdfHelp}>
            <input
              ref={fileInputRef}
              required
              type="file"
              accept="application/pdf,.pdf"
              className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm file:mr-3 file:border-0 file:bg-teal-soft file:px-2.5 file:py-1 file:text-teal-deep"
              onChange={(event) => void onFileChosen(event.target.files?.[0] ?? null)}
            />
          </FormField>
        </div>
        <div className="flex items-center gap-3 border-t border-line/70 pt-4 sm:col-span-2 lg:col-span-3">
          <button
            type="submit"
            disabled={busy || suppliers.length === 0}
            className="vp-btn-primary min-h-11 px-5 py-2 text-sm font-medium disabled:opacity-40"
          >
            {busy ? p.receiptIntakeWorking : p.receiptIntakeSubmit}
          </button>
          {file ? <span className="min-w-0 truncate text-xs text-ink-muted">{file.name}</span> : null}
        </div>
      </form>

      {result?.document ? (
        <div className="grid items-start gap-4 lg:grid-cols-2 lg:gap-5">
          <section className="vp-panel min-w-0 space-y-3 text-sm">
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="font-medium tracking-tight">{p.receiptIntakeResult}</h3>
              <span className={receiptStateBadgeClass(result.state)}>
                {receiptStateLabel(result.state, p)}
              </span>
            </div>
            <p className="text-xs text-ink-muted text-pretty">{p.receiptIntakeOpenSync}</p>
            {evidenceNeedsAttention ? (
              <FocusAlert
                focusKey={`receipt-evidence:${result.id}`}
                className="vp-callout-warn vp-inline-warn px-2.5 py-1.5 text-[0.8125rem] leading-snug text-pretty"
              >
                {p.receiptEvidenceAttention}
              </FocusAlert>
            ) : null}
            <div className={receiptFieldClass(evidenceSupplierPending ? "pending" : "ok")}>
              <div className="vp-receipt-field__head">
                <span className="vp-receipt-field__label">{p.receiptIntakeSupplier}</span>
                {evidenceSupplierPending ? (
                  <span className="vp-badge-info">{p.receiptFieldPending}</span>
                ) : null}
              </div>
              {evidenceReviewable ? (
                <span className="mt-1 flex flex-wrap items-center gap-2">
                  <Select
                    value={supplierId}
                    disabled={changingSupplier || cancelling}
                    onChange={(event) => setSupplierId(event.target.value)}
                    className="vp-input min-h-9 min-w-0 flex-1 px-2 py-1 text-sm"
                  >
                    {suppliers.map((supplier) => (
                      <option key={supplier.id} value={supplier.id}>
                        {supplier.name}
                      </option>
                    ))}
                  </Select>
                  <button
                    type="button"
                    disabled={changingSupplier || cancelling || supplierId === result.supplier_id}
                    className="min-h-9 border border-line px-3 py-1.5 text-xs disabled:opacity-40"
                    onClick={() => void onChangeSupplier()}
                  >
                    {changingSupplier ? p.receiptChangeSupplierWorking : p.receiptChangeSupplier}
                  </button>
                </span>
              ) : (
                <span className="text-ink">{supplierById[result.supplier_id]?.name ?? "—"}</span>
              )}
            </div>
            <div className={receiptFieldClass(evidenceDestinationPending ? "pending" : "ok")}>
              <div className="vp-receipt-field__head">
                <span className="vp-receipt-field__label">
                  {p.receiptIntakeSite} / {p.receiptIntakeBarn}
                </span>
                {evidenceDestinationPending ? (
                  <span className="vp-badge-info">{p.receiptFieldPending}</span>
                ) : null}
              </div>
              {evidenceReviewable ? (
                <span className="mt-1 flex flex-col gap-2">
                  <Select
                    value={siteId}
                    disabled={changingDestination || changingSupplier || cancelling}
                    onChange={(event) => {
                      setSiteId(event.target.value);
                      setBarnId("");
                    }}
                    className="vp-input min-h-9 w-full px-2 py-1 text-sm"
                    aria-label={p.receiptIntakeSite}
                  >
                    {activeSites.map((site) => (
                      <option key={site.id} value={site.id}>
                        {locationLabel(site)}
                      </option>
                    ))}
                  </Select>
                  <span className="flex flex-wrap items-center gap-2">
                    <Select
                      value={barnId}
                      disabled={changingDestination || changingSupplier || cancelling || !siteId}
                      onChange={(event) => setBarnId(event.target.value)}
                      className="vp-input min-h-9 min-w-0 flex-1 px-2 py-1 text-sm"
                      aria-label={p.receiptIntakeBarn}
                    >
                      {barns.map((barn) => (
                        <option key={barn.id} value={barn.id}>
                          {locationLabel(barn)}
                        </option>
                      ))}
                    </Select>
                    <button
                      type="button"
                      disabled={
                        changingDestination ||
                        changingSupplier ||
                        cancelling ||
                        !siteId ||
                        !barnId ||
                        (siteId === result.destination_site_id && barnId === result.destination_barn_id)
                      }
                      className="min-h-9 border border-line px-3 py-1.5 text-xs disabled:opacity-40"
                      onClick={() => void onChangeDestination()}
                    >
                      {changingDestination ? p.receiptChangeDestinationWorking : p.receiptChangeDestination}
                    </button>
                  </span>
                </span>
              ) : (
                <span className="text-ink">
                  {siteById[result.destination_site_id] ?? "—"} ·{" "}
                  {barnById[result.destination_barn_id]?.label ?? "—"}
                </span>
              )}
            </div>
            <div className={receiptFieldClass(evidenceDateMissing ? "missing" : "ok")}>
              <div className="vp-receipt-field__head">
                <span className="vp-receipt-field__label">{p.purchaseDate}</span>
                {evidenceDateMissing ? (
                  <span className="vp-badge-warn">{p.receiptFieldMissing}</span>
                ) : null}
              </div>
              {evidenceReviewable ? (
                <span className="mt-1 block space-y-1">
                  <input
                    type="date"
                    value={purchaseDate}
                    disabled={loadingOrder || busy || provisioning || cancelling}
                    aria-label={p.purchaseDate}
                    aria-invalid={evidenceDateMissing || undefined}
                    title={p.purchaseDateHelp}
                    className={`vp-input min-h-9 w-full max-w-xs px-2 py-1 text-sm tabular-nums${
                      evidenceDateMissing ? " vp-input--attention" : ""
                    }`}
                    onChange={(event) => setPurchaseDate(event.target.value)}
                  />
                  <span className="block text-xs text-ink-muted text-pretty">{p.purchaseDateHelp}</span>
                </span>
              ) : (
                <span className="text-ink tabular-nums">
                  {purchaseDate || result.receipt_date
                    ? formatDate(purchaseDate || result.receipt_date, locale)
                    : "—"}
                </span>
              )}
            </div>
            <div className={receiptFieldClass(evidenceInvoiceMissing ? "missing" : "ok")}>
              <div className="vp-receipt-field__head">
                <span className="vp-receipt-field__label">{p.supplierInvoiceRef}</span>
                {evidenceInvoiceMissing ? (
                  <span className="vp-badge-warn">{p.receiptFieldMissing}</span>
                ) : null}
              </div>
              {evidenceReviewable ? (
                <span className="mt-1 block space-y-1">
                  <input
                    type="text"
                    value={invoiceNumber}
                    maxLength={128}
                    disabled={loadingOrder || busy || provisioning || cancelling}
                    aria-label={p.supplierInvoiceRef}
                    aria-invalid={evidenceInvoiceMissing || undefined}
                    title={p.receiptIntakeInvoiceNumberHelp}
                    placeholder={p.supplierInvoiceRefPlaceholder}
                    className={`vp-input min-h-9 w-full max-w-md px-2 py-1 font-mono text-sm${
                      evidenceInvoiceMissing ? " vp-input--attention" : ""
                    }`}
                    onChange={(event) => setInvoiceNumber(event.target.value)}
                  />
                  <span className="block text-xs text-ink-muted text-pretty">
                    {p.receiptIntakeInvoiceNumberHelp}
                  </span>
                </span>
              ) : (
                <span className="font-mono text-ink">{invoiceNumber || "—"}</span>
              )}
            </div>
            <div className="space-y-1 border-t border-line/70 pt-2 text-xs text-ink-muted">
              <p className="truncate text-ink" title={result.document.original_filename}>
                {result.document.original_filename}
              </p>
              <p>
                {p.receiptIntakePages}: {result.document.page_count}
                {" · "}
                {p.receiptIntakeChecksumShort}:{" "}
                <span className="font-mono text-ink" title={result.document.sha256}>
                  {result.document.sha256.slice(0, 12)}…
                </span>
              </p>
            </div>
            {result.state === "extracting" ? (
              <p className="vp-badge-info w-fit">{p.receiptIntakeReading}</p>
            ) : null}
            {submissionStillBlocked ? (
              <FocusAlert
                focusKey={`receipt-blocked:${result.id}`}
                className="vp-callout-warn space-y-1 px-2.5 py-2 text-[0.8125rem] leading-snug text-pretty"
              >
                <p className="font-medium text-[color:var(--warn)]">{p.receiptIntakeBlocked}</p>
                {visibleBlockingCodes.length > 0 ? (
                  <p>
                    {p.receiptIntakeCodes}:{" "}
                    <span className="font-mono">{visibleBlockingCodes.join(", ")}</span>
                  </p>
                ) : null}
                {hasUnmatchedLines && canProvision ? (
                  <p className="text-ink-muted">{p.receiptIntakeBlockedCatalogOk}</p>
                ) : null}
              </FocusAlert>
            ) : visibleBlockingCodes.length > 0 ? (
              <p className="text-xs">
                {p.receiptIntakeCodes}:{" "}
                <span className="font-mono text-ink">{visibleBlockingCodes.join(", ")}</span>
              </p>
            ) : null}
            {totalsBlocked ? (
              <FocusAlert
                focusKey={`receipt-totals-blocked:${result.id}:${draftBlockingCodes.join(",")}`}
                className="vp-callout-warn space-y-2 px-2.5 py-2 text-[0.8125rem] leading-snug text-pretty"
              >
                <p className="font-medium text-[color:var(--warn)]">{p.receiptCheckBlockedTitle}</p>
                <ul className="list-disc space-y-0.5 pl-4">
                  {draftBlockingCodes.map((code) => (
                    <li key={code}>{receiptCheckMessage(code)}</li>
                  ))}
                </ul>
              </FocusAlert>
            ) : null}
            {draftOrder?.reconciliation ? (
              <div className="space-y-2 border border-line bg-[color:var(--surface-1)] px-3 py-2.5 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="font-medium text-ink">{p.receiptCheckSummaryHeading}</p>
                  {!totalsBlocked ? (
                    <button
                      type="button"
                      className="border border-line px-2 py-1 text-xs text-ink hover:bg-[color:var(--surface-2)]"
                      onClick={() => setShowTotalsEditor((open) => !open)}
                    >
                      {showTotalsEditor ? p.receiptCheckManualToggleClose : p.receiptCheckManualToggleOpen}
                    </button>
                  ) : null}
                </div>
                <dl className="grid grid-cols-2 gap-x-4 gap-y-1 sm:grid-cols-3">
                  <div>
                    <dt className="text-ink-muted">{p.receiptCheckLinesSum}</dt>
                    <dd className="font-mono text-ink tabular-nums">
                      {unitPriceFormat.format(Number(draftOrder.reconciliation.lines_sum))}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-ink-muted">{p.receiptCheckPrintedBase}</dt>
                    <dd className="font-mono text-ink tabular-nums">
                      {draftOrder.reconciliation.printed_base != null
                        ? unitPriceFormat.format(Number(draftOrder.reconciliation.printed_base))
                        : p.receiptCheckNotRead}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-ink-muted">{p.receiptCheckPrintedIva}</dt>
                    <dd className="font-mono text-ink tabular-nums">
                      {draftOrder.reconciliation.printed_iva != null
                        ? unitPriceFormat.format(Number(draftOrder.reconciliation.printed_iva))
                        : p.receiptCheckNotRead}
                    </dd>
                  </div>
                  {Number(draftOrder.reconciliation.printed_subtractive ?? 0) > 0 ? (
                    <div>
                      <dt className="text-ink-muted">{p.receiptCheckPrintedDiscounts}</dt>
                      <dd className="font-mono text-ink tabular-nums">
                        {unitPriceFormat.format(Number(draftOrder.reconciliation.printed_subtractive))}
                      </dd>
                    </div>
                  ) : null}
                  <div>
                    <dt className="text-ink-muted">{p.receiptCheckPrintedPayable}</dt>
                    <dd className="font-mono text-ink tabular-nums">
                      {draftOrder.reconciliation.printed_payable != null
                        ? unitPriceFormat.format(Number(draftOrder.reconciliation.printed_payable))
                        : p.receiptCheckNotRead}
                    </dd>
                  </div>
                  {draftOrder.reconciliation.money_delta != null ? (
                    <div>
                      <dt className="text-ink-muted">{p.receiptCheckDifference}</dt>
                      <dd
                        className={
                          Math.round(Number(draftOrder.reconciliation.money_delta)) !== 0
                            ? "font-mono font-medium text-[color:var(--warn)] tabular-nums"
                            : "font-mono font-medium text-[color:var(--ok)] tabular-nums"
                        }
                      >
                        {unitPriceFormat.format(Number(draftOrder.reconciliation.money_delta))}
                      </dd>
                    </div>
                  ) : null}
                </dl>
                {totalsBlocked || showTotalsEditor ? (
                  <div className="space-y-2 border-t border-line pt-2">
                    <p className="font-medium text-ink">{p.receiptCheckManualSectionTitle}</p>
                    <p className="text-ink-muted">{p.receiptCheckManualSectionHelp}</p>
                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
                      <label className="flex flex-col gap-1 text-ink-muted">
                        <span>{p.receiptCheckManualSubtotal}</span>
                        <input
                          type="text"
                          inputMode="decimal"
                          className="vp-input min-h-9 w-full px-2 py-1 font-mono text-sm text-ink"
                          placeholder={
                            draftOrder.reconciliation.printed_base != null
                              ? String(draftOrder.reconciliation.printed_base)
                              : String(draftOrder.reconciliation.lines_sum)
                          }
                          value={manualSubtotal}
                          disabled={checkingCorrections || loadingOrder || busy}
                          onChange={(event) => {
                            manualSubtotalRef.current = event.target.value;
                            setManualSubtotal(event.target.value);
                          }}
                          onKeyDown={(event) => {
                            if (event.key === "Enter") void onApplyTotalsCorrections();
                          }}
                        />
                      </label>
                      <label className="flex flex-col gap-1 text-ink-muted">
                        <span>{p.receiptCheckManualIva}</span>
                        <input
                          type="text"
                          inputMode="decimal"
                          className="vp-input min-h-9 w-full px-2 py-1 font-mono text-sm text-ink"
                          placeholder={
                            draftOrder.reconciliation.printed_iva != null
                              ? String(draftOrder.reconciliation.printed_iva)
                              : "0"
                          }
                          value={manualIva}
                          disabled={checkingCorrections || loadingOrder || busy}
                          onChange={(event) => {
                            manualIvaRef.current = event.target.value;
                            setManualIva(event.target.value);
                          }}
                          onKeyDown={(event) => {
                            if (event.key === "Enter") void onApplyTotalsCorrections();
                          }}
                        />
                      </label>
                      <label className="flex flex-col gap-1 text-ink-muted">
                        <span>{p.receiptCheckManualDiscounts}</span>
                        <input
                          type="text"
                          inputMode="decimal"
                          className="vp-input min-h-9 w-full px-2 py-1 font-mono text-sm text-ink"
                          placeholder={
                            Number(draftOrder.reconciliation.printed_subtractive ?? 0) > 0
                              ? String(draftOrder.reconciliation.printed_subtractive)
                              : "0"
                          }
                          value={manualDiscounts}
                          disabled={checkingCorrections || loadingOrder || busy}
                          onChange={(event) => {
                            manualDiscountsRef.current = event.target.value;
                            setManualDiscounts(event.target.value);
                          }}
                          onKeyDown={(event) => {
                            if (event.key === "Enter") void onApplyTotalsCorrections();
                          }}
                        />
                      </label>
                      <label className="flex flex-col gap-1 text-ink-muted">
                        <span>{p.receiptCheckManualPayable}</span>
                        <input
                          type="text"
                          inputMode="decimal"
                          className="vp-input min-h-9 w-full px-2 py-1 font-mono text-sm text-ink"
                          placeholder={
                            draftOrder.reconciliation.printed_payable != null
                              ? String(draftOrder.reconciliation.printed_payable)
                              : ""
                          }
                          value={manualPayable}
                          disabled={checkingCorrections || loadingOrder || busy}
                          onChange={(event) => {
                            manualPayableRef.current = event.target.value;
                            setManualPayable(event.target.value);
                          }}
                          onKeyDown={(event) => {
                            if (event.key === "Enter") void onApplyTotalsCorrections();
                          }}
                        />
                      </label>
                    </div>
                    {correctionInputError ? (
                      <p role="alert" className="text-[color:var(--warn)]">
                        {correctionInputError}
                      </p>
                    ) : null}
                    <div className="flex flex-wrap items-center gap-2">
                      <button
                        type="button"
                        disabled={checkingCorrections || loadingOrder || busy}
                        className="min-h-9 border border-line bg-[color:var(--surface-2)] px-3 py-1.5 text-xs font-medium text-ink disabled:opacity-40"
                        onClick={() => void onApplyTotalsCorrections()}
                      >
                        {checkingCorrections ? p.receiptIntakeWorking : p.receiptCheckManualApply}
                      </button>
                      {hasActiveCorrections() || draftOrder.reconciliation.used_manual_totals ? (
                        <button
                          type="button"
                          disabled={checkingCorrections || loadingOrder || busy}
                          className="min-h-9 border border-line px-3 py-1.5 text-xs text-ink-muted disabled:opacity-40"
                          onClick={() => void onResetTotalsCorrections()}
                        >
                          {p.receiptCheckManualReset}
                        </button>
                      ) : null}
                    </div>
                  </div>
                ) : null}
              </div>
            ) : null}
            {draftReviewCodes.length > 0 ? (
              <div
                role="status"
                className="vp-callout-warn space-y-1 px-2.5 py-2 text-[0.8125rem] leading-snug text-pretty"
              >
                <p className="font-medium">{p.receiptCheckReviewTitle}</p>
                <ul className="list-disc space-y-0.5 pl-4">
                  {draftReviewCodes.map((code) => (
                    <li key={code}>{receiptCheckMessage(code)}</li>
                  ))}
                </ul>
                {draftOrder?.estimated_iva ? (
                  <p className="text-ink-muted">
                    {p.receiptCheckEstimatedIva}:{" "}
                    <span className="font-mono text-ink">
                      {unitPriceFormat.format(Number(draftOrder.estimated_iva))}
                    </span>
                  </p>
                ) : null}
              </div>
            ) : null}
            {draftOrder &&
            (draftOrder.lines.length > 0 ||
              manualLines.length > 0 ||
              (!draftOrder.purchase_order_id &&
                (result.state === "needs_review" || result.state === "pending_approval"))) ? (
              <div>
                <p className="font-medium">{p.receiptDraftLines}</p>
                {draftOrder.total_weight_kg ? (
                  <p className="text-xs text-ink-muted">
                    {p.receiptCheckTotalWeight}:{" "}
                    <span className="font-mono text-ink">{draftOrder.total_weight_kg} kg</span>
                  </p>
                ) : null}
                {result.intake_context === "feed_mill" ? (
                  <div className="mt-2 space-y-2">
                    <label className="flex w-fit flex-col gap-1 text-xs text-ink-muted">
                      {p.receiptCheckDeliveryWeight}
                      <span className="flex items-center gap-2">
                        <input
                          type="text"
                          inputMode="decimal"
                          className="vp-input min-h-9 w-40 px-2 py-1 text-sm"
                          value={deliveryWeight}
                          disabled={loadingOrder || busy || provisioning}
                          onChange={(event) => onDeliveryWeightChange(event.target.value)}
                          onBlur={() => void onDeliveryWeightCommit()}
                          onKeyDown={(event) => {
                            if (event.key === "Enter") void onDeliveryWeightCommit();
                          }}
                        />
                        <Select
                          className="vp-input min-h-9 w-20 px-2 py-1 text-sm"
                          value={deliveryWeightUnit}
                          disabled={loadingOrder || busy || provisioning}
                          onChange={(event) => {
                            onDeliveryWeightUnitChange(event.target.value as DeliveryWeightUnit);
                            void onDeliveryWeightCommit();
                          }}
                          aria-label={p.receiptCheckDeliveryWeightUnit}
                        >
                          <option value="kg">kg</option>
                          <option value="lb">lb</option>
                          <option value="ton">ton</option>
                        </Select>
                      </span>
                    </label>
                    {deliveryWeight.trim() !== "" &&
                    parseDeliveryWeightKg(deliveryWeight, deliveryWeightUnit) === null ? (
                      <p role="status" className="text-xs text-[color:var(--warn)]">
                        {p.receiptCheckDeliveryWeightInvalid}
                      </p>
                    ) : null}
                    {draftOrder.sack_suggestion && confirmedSackKg === null ? (
                      <div
                        role="status"
                        className="vp-callout-warn space-y-2 px-2.5 py-2 text-[0.8125rem] leading-snug text-pretty"
                      >
                        <p>
                          {p.receiptCheckSackSuggestion
                            .replace("{units}", draftOrder.sack_suggestion.units)
                            .replace("{weight}", draftOrder.sack_suggestion.weight_kg)
                            .replace("{size}", draftOrder.sack_suggestion.sack_weight_kg)}
                        </p>
                        <button
                          type="button"
                          disabled={loadingOrder || busy || provisioning}
                          className="w-fit min-h-9 border border-line px-3 py-1.5 text-xs disabled:opacity-40"
                          onClick={() => void onConfirmSacks(Number(draftOrder.sack_suggestion?.sack_weight_kg))}
                        >
                          {p.receiptCheckSackConfirm.replace("{size}", draftOrder.sack_suggestion.sack_weight_kg)}
                        </button>
                      </div>
                    ) : null}
                    {confirmedSackKg !== null ? (
                      <p className="text-xs text-ink-muted">
                        {p.receiptCheckSackConfirmed.replace("{size}", String(confirmedSackKg))}
                      </p>
                    ) : null}
                  </div>
                ) : null}
                {hasUnmatchedLines && canProvision ? (
                  <div className="mt-2 space-y-1">
                    <p className="text-xs text-ink-muted">
                      {hasAiAssistLines ? p.receiptDraftResolveInAi : p.receiptProvisionCatalogHelp}
                    </p>
                    <button
                      type="button"
                      disabled={provisioning || busy}
                      className="w-fit min-h-9 border border-line px-3 py-1.5 text-xs disabled:opacity-40"
                      onClick={() => void provisionCatalog()}
                    >
                      {provisioning ? p.receiptIntakeWorking : p.receiptProvisionCatalog}
                    </button>
                  </div>
                ) : null}
                <div className="mt-3">
                  <EditablePrefsTable<IndexedDraftLine>
                    prefs={draftLinesPrefs}
                    prefsLabels={t.tablePrefs}
                    aria-label={p.receiptDraftLines}
                    title={
                      <p className="text-xs text-ink-muted">{p.receiptLineFormulaHint}</p>
                    }
                    toolbarEnd={
                      !draftOrder?.purchase_order_id &&
                      (result.state === "needs_review" || result.state === "pending_approval") ? (
                        <button
                          type="button"
                          disabled={checkingCorrections || loadingOrder || busy || provisioning}
                          className="inline-flex min-h-8 items-center gap-1.5 border border-line bg-surface-raised px-2.5 py-1 text-xs font-medium text-ink hover:bg-teal-soft/70 disabled:opacity-40"
                          onClick={addManualLine}
                        >
                          <PlusIcon className="size-3.5" aria-hidden="true" />
                          {p.receiptLineAddMissing}
                        </button>
                      ) : null
                    }
                    rows={sortedDraftLines}
                    getRowKey={(row) => row.key}
                    getRowClassName={(row) =>
                      row.kind === "parsed" &&
                      (row.line.reason === "unmatched" || row.line.reason === "no_price")
                        ? "vp-prefs-row--attention"
                        : undefined
                    }
                    headerClassName={(col) =>
                      col.id === "product" ? "min-w-[16rem]" : "text-right"
                    }
                    cellClassName={(col) =>
                      col.id === "product" ? "align-top" : "text-right whitespace-nowrap"
                    }
                    renderCell={(col, row) => {
                      const inputDisabled = checkingCorrections || loadingOrder || busy;
                      if (row.kind === "manual") {
                        const { index, manual } = row;
                        const qtyNum = parseFlexibleNumber(manual.quantity);
                        const unitNum = parseFlexibleNumber(manual.unitCost);
                        const discNum = parseFlexibleNumber(manual.discountPercent);
                        const ivaNum = parseFlexibleNumber(manual.ivaPercent);
                        const missingProduct = !manual.itemId && !manual.description.trim();
                        switch (col.id) {
                          case "product":
                            return (
                              <div className="min-w-[14rem] space-y-1.5 text-xs">
                                <div className="flex items-start gap-2">
                                  <span
                                    className="mt-0.5 shrink-0 font-mono text-ink-muted tabular-nums"
                                    aria-hidden="true"
                                  >
                                    {index + 1}.
                                  </span>
                                  <div className="min-w-0 flex-1 space-y-1.5">
                                    <Select
                                      aria-label={`${index + 1}. ${p.receiptLineManualItemSelect}`}
                                      className="vp-input min-h-8 w-full px-2 py-1 text-xs"
                                      value={manual.itemId}
                                      disabled={inputDisabled}
                                      onChange={(event) => {
                                        const chosenId = event.target.value;
                                        const chosen = supplierCatalogItems.find(
                                          (item) => item.id === chosenId,
                                        );
                                        updateManualLine(manual.id, {
                                          itemId: chosenId,
                                          description: chosen ? chosen.name : manual.description,
                                          ivaPercent:
                                            chosen?.iva_percent != null
                                              ? normalizePercentInput(chosen.iva_percent)
                                              : manual.ivaPercent,
                                        });
                                      }}
                                    >
                                      <option value="">{p.receiptLineManualCustomOption}</option>
                                      {supplierCatalogItems.map((item) => (
                                        <option key={item.id} value={item.id}>
                                          {item.name}
                                        </option>
                                      ))}
                                    </Select>
                                    {!manual.itemId ? (
                                      <input
                                        type="text"
                                        maxLength={255}
                                        aria-label={`${index + 1}. ${p.receiptLineName}`}
                                        placeholder={p.receiptLineName}
                                        className={`vp-input min-h-8 w-full px-2 py-1 text-xs font-medium ${
                                          missingProduct ? "vp-input--attention" : ""
                                        }`.trim()}
                                        value={manual.description}
                                        disabled={inputDisabled}
                                        onChange={(event) =>
                                          updateManualLine(manual.id, {
                                            description: event.target.value,
                                          })
                                        }
                                      />
                                    ) : null}
                                    <div className="flex flex-wrap items-center gap-1.5">
                                      <span className="vp-badge-warn">
                                        {p.receiptLineManualBadge}
                                      </span>
                                      <button
                                        type="button"
                                        aria-label={`${index + 1}. ${p.receiptLineRemoveManual}`}
                                        disabled={inputDisabled}
                                        className="inline-flex items-center gap-1 text-[0.7rem] text-ink-muted hover:text-[color:var(--block)] disabled:opacity-40"
                                        onClick={() => removeManualLine(manual.id)}
                                      >
                                        <TrashIcon className="size-3" aria-hidden="true" />
                                        {p.receiptLineRemoveManual}
                                      </button>
                                    </div>
                                  </div>
                                </div>
                              </div>
                            );
                          case "qty":
                            return (
                              <EditableNumberCell
                                value={manual.quantity}
                                ariaLabel={`${index + 1}. ${p.receiptLineEditQuantity}`}
                                widthClassName="w-20"
                                disabled={inputDisabled}
                                dirty
                                invalid={qtyNum === null || qtyNum <= 0}
                                onChange={(val) =>
                                  updateManualLine(manual.id, { quantity: val })
                                }
                                onCommit={() => void onApplyTotalsCorrections()}
                              />
                            );
                          case "unit_price":
                            return (
                              <EditableNumberCell
                                value={manual.unitCost}
                                ariaLabel={`${index + 1}. ${p.receiptLineEditUnitPrice}`}
                                widthClassName="w-28"
                                disabled={inputDisabled}
                                dirty={manual.unitCost.trim() !== ""}
                                invalid={
                                  manual.unitCost.trim() === "" ||
                                  unitNum === null ||
                                  unitNum < 0
                                }
                                onChange={(val) =>
                                  updateManualLine(manual.id, { unitCost: val })
                                }
                                onCommit={() => void onApplyTotalsCorrections()}
                              />
                            );
                          case "discount":
                            return (
                              <EditableNumberCell
                                value={manual.discountPercent}
                                ariaLabel={`${index + 1}. ${p.receiptLineEditDiscount}`}
                                widthClassName="w-20"
                                suffix="%"
                                disabled={inputDisabled}
                                dirty={manual.discountPercent !== "0"}
                                invalid={discNum === null || discNum < 0 || discNum > 100}
                                onChange={(val) =>
                                  updateManualLine(manual.id, { discountPercent: val })
                                }
                                onCommit={() => void onApplyTotalsCorrections()}
                              />
                            );
                          case "iva":
                            return (
                              <EditableNumberCell
                                value={manual.ivaPercent}
                                ariaLabel={`${index + 1}. ${p.receiptLineEditIva}`}
                                widthClassName="w-20"
                                suffix="%"
                                disabled={inputDisabled}
                                dirty={manual.ivaPercent !== "0"}
                                invalid={ivaNum === null || ivaNum < 0 || ivaNum > 100}
                                onChange={(val) =>
                                  updateManualLine(manual.id, { ivaPercent: val })
                                }
                                onCommit={() => void onApplyTotalsCorrections()}
                              />
                            );
                          case "total": {
                            const calc = computeDraftLineTotals(
                              qtyNum,
                              unitNum,
                              discNum,
                              ivaNum,
                            );
                            return (
                              <CalculatedTotalCell
                                formatted={
                                  calc !== null ? unitPriceFormat.format(calc.total) : "—"
                                }
                                muted={calc === null}
                              />
                            );
                          }
                          default:
                            return null;
                        }
                      }

                      const { index, line } = row;
                      const unmatched = line.reason === "unmatched" && canProvision;
                      const editableInline = unmatched;
                      const lineNeedsWork = line.reason === "unmatched" || line.reason === "no_price";
                      const status =
                        line.reason === "included"
                          ? p.receiptDraftIncluded
                          : line.reason === "staged_new_product"
                            ? p.receiptDraftStagedNewProduct
                            : line.reason === "no_price"
                              ? p.receiptDraftNoPrice
                              : p.receiptDraftUnmatched;
                      const draft = lineCorrections[index];
                      const baseQty = String(line.quantity);
                      const baseUnit = formatEditableDecimal(grossUnitPriceFromLine(line));
                      const baseDiscount = normalizePercentInput(line.discount_percent);
                      const baseIva = normalizePercentInput(line.iva_percent);

                      const qtyRaw = draft?.quantity ?? baseQty;
                      const unitRaw = draft?.unitCost ?? baseUnit;
                      const discRaw = draft?.discountPercent ?? baseDiscount;
                      const ivaRaw = draft?.ivaPercent ?? baseIva;

                      const qtyNum = parseFlexibleNumber(qtyRaw);
                      const unitNum = parseFlexibleNumber(unitRaw);
                      const discNum = parseFlexibleNumber(discRaw);
                      const ivaNum = parseFlexibleNumber(ivaRaw);

                      switch (col.id) {
                        case "product":
                          return (
                            <div className="min-w-[14rem] space-y-1.5 text-xs">
                              <div className="flex items-start gap-2">
                                <span
                                  className="mt-0.5 shrink-0 font-mono text-ink-muted tabular-nums"
                                  aria-hidden="true"
                                >
                                  {index + 1}.
                                </span>
                                <div className="min-w-0 flex-1 space-y-1.5">
                                  {editableInline ? (
                                    <input
                                      type="text"
                                      maxLength={255}
                                      aria-label={`${index + 1}. ${p.receiptLineName}`}
                                      placeholder={p.receiptLineName}
                                      className="vp-input vp-input--attention min-h-8 w-full px-2 py-1 text-xs font-medium"
                                      value={lineName[index] ?? line.description}
                                      disabled={provisioning || busy}
                                      onChange={(event) =>
                                        setLineName((current) => ({
                                          ...current,
                                          [index]: event.target.value,
                                        }))
                                      }
                                    />
                                  ) : (
                                    <p className="text-[0.8125rem] font-medium leading-snug text-ink">
                                      <span className="sr-only">{index + 1}. </span>
                                      {line.description}
                                    </p>
                                  )}
                                  <div className="flex flex-wrap items-center gap-1.5">
                                    <span className={lineNeedsWork ? "vp-badge-warn" : "vp-badge-ok"}>
                                      {status}
                                    </span>
                                    {line.total_weight_kg ? (
                                      <span className="font-mono text-[0.7rem] text-ink-muted tabular-nums">
                                        {line.total_weight_kg} kg
                                      </span>
                                    ) : null}
                                    {priceNoteLabel(line.price_note) ? (
                                      <span className="vp-badge-warn">
                                        {priceNoteLabel(line.price_note)}
                                      </span>
                                    ) : null}
                                  </div>
                                  {editableInline ? (
                                    <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
                                      <Select
                                        aria-label={`${index + 1}. ${p.receiptLineProduct}`}
                                        className="vp-input min-h-8 min-w-[11rem] flex-1 px-2 py-1 text-xs"
                                        value={lineProduct[index] ?? ""}
                                        disabled={provisioning || busy}
                                        onChange={(event) =>
                                          setLineProduct((current) => ({
                                            ...current,
                                            [index]: event.target.value,
                                          }))
                                        }
                                      >
                                        <option value="">{p.receiptLineProductNew}</option>
                                        {products.map((product) => (
                                          <option key={product.id} value={product.id}>
                                            {product.name}
                                          </option>
                                        ))}
                                      </Select>
                                      <button
                                        type="button"
                                        disabled={provisioning || busy}
                                        className="min-h-8 shrink-0 border border-line bg-surface-raised px-2.5 py-1 text-xs font-medium text-ink hover:bg-teal-soft/70 disabled:opacity-40"
                                        onClick={() => void provisionCatalog(index)}
                                      >
                                        {p.receiptLineCreateItem}
                                      </button>
                                    </div>
                                  ) : null}
                                </div>
                              </div>
                            </div>
                          );
                        case "qty":
                          return (
                            <EditableNumberCell
                              value={qtyRaw}
                              ariaLabel={`${index + 1}. ${p.receiptLineEditQuantity}`}
                              widthClassName="w-20"
                              disabled={inputDisabled}
                              dirty={draft?.quantity !== undefined && draft.quantity !== baseQty}
                              invalid={qtyRaw.trim() !== "" && (qtyNum === null || qtyNum <= 0)}
                              onChange={(val) => updateLineCorrection(index, "quantity", val)}
                              onCommit={() => void onApplyTotalsCorrections()}
                            />
                          );
                        case "unit_price":
                          return (
                            <EditableNumberCell
                              value={unitRaw}
                              ariaLabel={`${index + 1}. ${p.receiptLineEditUnitPrice}`}
                              widthClassName="w-28"
                              disabled={inputDisabled}
                              dirty={draft?.unitCost !== undefined && draft.unitCost !== baseUnit}
                              invalid={unitRaw.trim() !== "" && (unitNum === null || unitNum < 0)}
                              onChange={(val) => updateLineCorrection(index, "unitCost", val)}
                              onCommit={() => void onApplyTotalsCorrections()}
                            />
                          );
                        case "discount":
                          return (
                            <EditableNumberCell
                              value={discRaw}
                              ariaLabel={`${index + 1}. ${p.receiptLineEditDiscount}`}
                              widthClassName="w-20"
                              suffix="%"
                              disabled={inputDisabled}
                              dirty={
                                draft?.discountPercent !== undefined &&
                                draft.discountPercent !== baseDiscount
                              }
                              invalid={
                                discRaw.trim() !== "" &&
                                (discNum === null || discNum < 0 || discNum > 100)
                              }
                              onChange={(val) => updateLineCorrection(index, "discountPercent", val)}
                              onCommit={() => void onApplyTotalsCorrections()}
                            />
                          );
                        case "iva":
                          return (
                            <EditableNumberCell
                              value={ivaRaw}
                              ariaLabel={`${index + 1}. ${p.receiptLineEditIva}`}
                              widthClassName="w-20"
                              suffix="%"
                              disabled={inputDisabled}
                              dirty={
                                draft?.ivaPercent !== undefined && draft.ivaPercent !== baseIva
                              }
                              invalid={
                                ivaRaw.trim() !== "" &&
                                (ivaNum === null || ivaNum < 0 || ivaNum > 100)
                              }
                              onChange={(val) => updateLineCorrection(index, "ivaPercent", val)}
                              onCommit={() => void onApplyTotalsCorrections()}
                            />
                          );
                        case "total": {
                          const calc = computeDraftLineTotals(qtyNum, unitNum, discNum, ivaNum);
                          return (
                            <CalculatedTotalCell
                              formatted={calc !== null ? unitPriceFormat.format(calc.total) : "—"}
                              muted={calc === null}
                            />
                          );
                        }
                        default:
                          return null;
                      }
                    }}
                    renderFooter={({ columns }) => {
                      const totalColIndex = columns.findIndex((c) => c.id === "total");
                      if (totalColIndex === -1) return null;
                      const formattedTotal =
                        calculatedDraftGrandTotal !== null
                          ? unitPriceFormat.format(calculatedDraftGrandTotal)
                          : "—";
                      const trailingSpan = columns.length - totalColIndex - 1;
                      if (totalColIndex === 0) {
                        return (
                          <tr>
                            <td className="text-right font-mono tabular-nums whitespace-nowrap">
                              <span className="mr-2 font-sans text-xs font-medium text-ink-muted">
                                {p.receiptLineSubtotalLabel}
                              </span>
                              {formattedTotal}
                            </td>
                            {trailingSpan > 0 ? <td colSpan={trailingSpan} /> : null}
                          </tr>
                        );
                      }
                      return (
                        <tr>
                          <td colSpan={totalColIndex} className="text-right text-xs text-ink-muted">
                            {p.receiptLineSubtotalLabel}
                          </td>
                          <td className="text-right font-mono tabular-nums whitespace-nowrap">
                            {formattedTotal}
                          </td>
                          {trailingSpan > 0 ? <td colSpan={trailingSpan} /> : null}
                        </tr>
                      );
                    }}
                  />
                  {(Object.keys(lineCorrections).length > 0 || manualLines.length > 0) &&
                  !totalsBlocked &&
                  !showTotalsEditor ? (
                    <div className="mt-2 flex flex-wrap items-center gap-2">
                      <button
                        type="button"
                        disabled={checkingCorrections || loadingOrder || busy}
                        className="min-h-8 bg-ink px-3 py-1 text-xs font-medium text-surface-raised disabled:opacity-40"
                        onClick={() => void onApplyTotalsCorrections()}
                      >
                        {checkingCorrections ? p.receiptIntakeWorking : p.receiptCheckManualApply}
                      </button>
                      <button
                        type="button"
                        disabled={checkingCorrections || loadingOrder || busy}
                        className="min-h-8 border border-line bg-surface-raised px-2.5 py-1 text-xs text-ink hover:bg-teal-soft/70 disabled:opacity-40"
                        onClick={() => void onResetTotalsCorrections()}
                      >
                        {p.receiptCheckManualReset}
                      </button>
                      {correctionInputError ? (
                        <span role="alert" className="text-xs text-[color:var(--block)]">
                          {correctionInputError}
                        </span>
                      ) : null}
                    </div>
                  ) : null}
                </div>
              </div>
            ) : null}
            {result.extraction?.lines?.length ? (
              <div>
                <p className="font-medium">{p.receiptIntakeLines}</p>
                {result.extraction.ai_assist?.lines?.length ? (
                  <div className="vp-ai-assist-panel space-y-2 text-xs">
                    <div className="vp-ai-assist-head">
                      <span className="font-semibold text-ink">{p.receiptAiAssistTitle}</span>
                      {result.extraction.ai_assist.degraded ? (
                        <span
                          className="border border-line px-2 py-0.5 text-ink-muted"
                          title={result.extraction.ai_assist.degraded_reason ?? undefined}
                        >
                          {result.extraction.ai_assist.source.includes("kev")
                            ? p.receiptAiPartialBadge
                            : p.receiptAiFallbackBadge}
                          {result.extraction.ai_assist.degraded_reason
                            ? ` · ${result.extraction.ai_assist.degraded_reason}`
                            : ""}
                        </span>
                      ) : null}
                      {result.extraction.ai_assist.degraded &&
                      (result.state === "needs_review" || result.state === "pending_approval") ? (
                        <button
                          type="button"
                          disabled={aiAssisting || busy || provisioning || cancelling || reopening}
                          title={p.receiptAiAssistRetryHelp}
                          className="min-h-8 border border-line px-2.5 py-1 text-xs disabled:opacity-40"
                          onClick={() => void onRetryAiAssist()}
                        >
                          {aiAssisting ? p.receiptAiAssistWorking : p.receiptAiAssistRetry}
                        </button>
                      ) : null}
                      {feedbackNotice ? (
                        <span className="vp-ai-assist-notice" role="status" aria-live="polite">
                          {feedbackNotice}
                        </span>
                      ) : null}
                    </div>
                    <p className="text-ink-muted">{p.receiptAiFeedbackHint}</p>
                    {result.extraction.ai_assist.lines.some((row) => row.requires_medical_compliance_review) ? (
                      <FocusAlert
                        focusKey={`ai-medical:${result.id}`}
                        className="vp-callout-warn vp-inline-warn px-2.5 py-1.5 text-[0.8125rem] leading-snug text-pretty"
                      >
                        {p.receiptAiMedicalWarning}
                      </FocusAlert>
                    ) : null}
                    <ul className="max-h-56 space-y-0.5 overflow-y-auto">
                      {result.extraction.ai_assist.lines.map((row) => {
                        const vote = aiFeedbackByLine[row.line_index]?.vote;
                        const drafting = feedbackDraft?.line_index === row.line_index;
                        const busy = feedbackBusyLine === row.line_index;
                        const catalogChoice = aiCatalogChoiceByLine[row.line_index];
                        const draftLinked = Boolean(catalogChoice?.draftLinked);
                        const hasNearMatches = (row.near_matches?.length ?? 0) > 0;
                        const hasCatalogSuggestion = Boolean(
                          row.suggested_item_id || row.suggested_reference_product_id,
                        );
                        const createdProductName = findStagedProposalName(row);
                        const isCreatedNewProduct = createdProductName !== null;
                        const isPendingDialogForRow =
                          pendingProductRow?.line_index === row.line_index &&
                          pendingProductRow?.page_number === row.page_number;
                        // Offer Create until a draft line is linked. Hide when AI already
                        // points at an org product / SKU unless explicitly flagged as new.
                        const canCreateProduct =
                          !draftLinked &&
                          !isCreatedNewProduct &&
                          (Boolean(row.pending_new_product) ||
                            (!hasCatalogSuggestion &&
                              ((row.kind === "merchandise_item" && !row.suggested_item_id) ||
                                hasNearMatches ||
                                Boolean(catalogChoice))));
                        // Unified Create action inside the line actions bar for both
                        // extracted lines without near matches and lines with Similar chips.
                        const showCreateAction = canCreateProduct || isCreatedNewProduct;
                        const upLabel = vote === "up" ? p.receiptAiFeedbackUpSaved : p.receiptAiFeedbackUp;
                        const downLabel =
                          vote === "down" ? p.receiptAiFeedbackDownSaved : p.receiptAiFeedbackDown;
                        return (
                        <li
                          key={`${row.page_number}-${row.line_index}`}
                          className="vp-ai-line"
                          data-vote={vote ?? undefined}
                          data-catalog={draftLinked ? "linked" : undefined}
                        >
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-mono text-ink-muted">L{row.line_index}</span>
                            <span className="border border-line px-1.5 py-0.5 font-medium">
                              {aiKindLabel(row.kind, p)}
                            </span>
                            {row.parser_miss ? (
                              <span className="border border-line px-1.5 py-0.5 text-ink-muted">
                                {p.receiptAiParserMissBadge}
                              </span>
                            ) : null}
                            {draftLinked && catalogChoice ? (
                              <span
                                key={`linked-${row.line_index}-${catalogChoice.itemId ?? catalogChoice.referenceProductId ?? catalogChoice.name}`}
                                className="vp-ai-catalog-linked"
                                title={p.receiptAiNearMatchSelectedHint}
                              >
                                <ApproveIcon className="vp-ai-near-mark" />
                                {p.receiptAiCatalogLinked.replace("{name}", catalogChoice.name)}
                              </span>
                            ) : catalogChoice && !hasNearMatches ? (
                              <span
                                className="vp-ai-catalog-selected"
                                title={p.receiptAiNearMatchSelectedHint}
                              >
                                {p.receiptAiCatalogSelectedUnlinked.replace("{name}", catalogChoice.name)}
                              </span>
                            ) : null}
                            {row.requires_medical_compliance_review ? (
                              <span
                                className="vp-badge-decision"
                                title={p.receiptAiDecisionCodeTitle}
                              >
                                {p.receiptAiDecisionCode}
                              </span>
                            ) : null}
                            {row.suggested_item_name ? (
                              <button
                                type="button"
                                disabled={provisioning || busy}
                                aria-pressed={
                                  catalogChoice?.name === row.suggested_item_name ||
                                  catalogChoice?.itemId === row.suggested_item_id
                                }
                                className="vp-ai-suggest-chip"
                                onClick={() =>
                                  void applyAiCatalogMatch(
                                    row,
                                    row.suggested_item_name ?? "",
                                    row.suggested_reference_product_id ??
                                      row.near_matches?.find((m) => m.item_id === row.suggested_item_id)
                                        ?.reference_product_id ??
                                      null,
                                    row.suggested_item_id ?? null,
                                  )
                                }
                              >
                                {p.receiptAiApplyChip.replace("{name}", row.suggested_item_name)}
                              </button>
                            ) : null}
                            <div className="vp-ai-line-actions">
                              {showCreateAction ? (
                                <button
                                  type="button"
                                  className="vp-ai-create-chip"
                                  data-created={isCreatedNewProduct ? "true" : undefined}
                                  disabled={
                                    isCreatedNewProduct ||
                                    isPendingDialogForRow ||
                                    busy ||
                                    provisioning ||
                                    !canProvision
                                  }
                                  aria-disabled={isCreatedNewProduct || isPendingDialogForRow || undefined}
                                  title={
                                    isCreatedNewProduct
                                      ? p.receiptAiProductCreatedHint.replace("{name}", createdProductName)
                                      : p.receiptAiPendingDialogTitle
                                  }
                                  aria-haspopup={isCreatedNewProduct ? undefined : "dialog"}
                                  onClick={
                                    isCreatedNewProduct || isPendingDialogForRow
                                      ? undefined
                                      : () => openPendingProductDialog(row)
                                  }
                                >
                                  {isCreatedNewProduct ? (
                                    <ApproveIcon className="vp-ai-create-icon" />
                                  ) : (
                                    <PlusIcon className="vp-ai-create-icon" />
                                  )}
                                  <span className="vp-ai-create-label">
                                    {isCreatedNewProduct ? p.receiptAiProductCreated : p.receiptAiCreateProduct}
                                  </span>
                                </button>
                              ) : null}
                              <span
                                className="vp-ai-vote-group"
                                role="group"
                                aria-label={p.receiptAiFeedbackGroup}
                                data-voted={vote ?? undefined}
                              >
                                <button
                                  type="button"
                                  disabled={busy || !canProvision}
                                  aria-label={upLabel}
                                  aria-pressed={vote === "up"}
                                  aria-busy={busy || undefined}
                                  title={upLabel}
                                  className="vp-ai-vote-btn vp-ai-vote-btn--up"
                                  onClick={() => void submitAiFeedback(row, "up")}
                                >
                                  <ThumbUpIcon />
                                  <span className="vp-ai-vote-label">{upLabel}</span>
                                </button>
                                <button
                                  type="button"
                                  disabled={busy || !canProvision}
                                  aria-label={downLabel}
                                  aria-pressed={vote === "down"}
                                  aria-busy={busy || undefined}
                                  title={downLabel}
                                  className="vp-ai-vote-btn vp-ai-vote-btn--down"
                                  onClick={() => void submitAiFeedback(row, "down")}
                                >
                                  <ThumbDownIcon />
                                  <span className="vp-ai-vote-label">{downLabel}</span>
                                </button>
                              </span>
                            </div>
                          </div>
                          <p className="font-mono text-ink-muted truncate">{row.raw_text}</p>
                          {vote === "up" ? (
                            <p className="vp-ai-feedback-prior" data-vote="up" role="status">
                              {p.receiptAiFeedbackPriorUp}
                            </p>
                          ) : null}
                          {vote === "down" ? (
                            <p className="vp-ai-feedback-prior" data-vote="down" role="status">
                              {p.receiptAiFeedbackPriorDown.replace(
                                "{reason}",
                                reasonLabel(aiFeedbackByLine[row.line_index]?.reason),
                              )}
                              {aiFeedbackByLine[row.line_index]?.parser_miss
                                ? ` · ${p.receiptAiFeedbackParserMiss}`
                                : ""}
                            </p>
                          ) : null}
                          {drafting ? (
                            <div className="vp-ai-feedback-draft">
                              <label className="flex min-w-0 flex-1 items-center gap-2">
                                <span className="shrink-0 text-ink-muted">{p.receiptAiFeedbackReasonLabel}</span>
                                <Select
                                  className="min-h-8 min-w-0 flex-1 border border-line bg-surface px-2 py-1"
                                  value={feedbackDraft.reason}
                                  onChange={(ev) =>
                                    setFeedbackDraft({
                                      line_index: row.line_index,
                                      reason: ev.target.value as FeedbackDraftReason,
                                    })
                                  }
                                >
                                  <option value="should_be_noise">{p.receiptAiFeedbackReasonNoise}</option>
                                  <option value="should_be_merchandise">{p.receiptAiFeedbackReasonMerchandise}</option>
                                  <option value="wrong_catalog">{p.receiptAiFeedbackReasonCatalog}</option>
                                  {canCreateProduct && canProvision ? (
                                    <option value="create_product">
                                      {p.receiptAiFeedbackReasonCreateProduct}
                                    </option>
                                  ) : null}
                                  <option value="other">{p.receiptAiFeedbackReasonOther}</option>
                                </Select>
                              </label>
                              {feedbackDraft.reason === "create_product" ? (
                                <button
                                  type="button"
                                  data-created={isCreatedNewProduct ? "true" : undefined}
                                  disabled={
                                    isCreatedNewProduct ||
                                    isPendingDialogForRow ||
                                    busy ||
                                    provisioning ||
                                    !canProvision
                                  }
                                  aria-disabled={isCreatedNewProduct || isPendingDialogForRow || undefined}
                                  className="vp-ai-create-chip vp-ai-create-chip--compact"
                                  onClick={
                                    isCreatedNewProduct || isPendingDialogForRow
                                      ? undefined
                                      : () => {
                                          setFeedbackDraft(null);
                                          openPendingProductDialog(row);
                                        }
                                  }
                                >
                                  {isCreatedNewProduct ? (
                                    <ApproveIcon className="vp-ai-create-icon" />
                                  ) : (
                                    <PlusIcon className="vp-ai-create-icon" />
                                  )}
                                  <span className="vp-ai-create-label">
                                    {isCreatedNewProduct ? p.receiptAiProductCreated : p.receiptAiCreateProduct}
                                  </span>
                                </button>
                              ) : (
                                <button
                                  type="button"
                                  disabled={busy}
                                  className="min-h-8 border border-teal/60 bg-teal-soft/40 px-2.5 py-1 text-teal-deep disabled:opacity-40"
                                  onClick={() => {
                                    if (feedbackDraft.reason !== "create_product") {
                                      void submitAiFeedback(row, "down", feedbackDraft.reason);
                                    }
                                  }}
                                >
                                  {p.receiptAiFeedbackDown}
                                </button>
                              )}
                              <button
                                type="button"
                                className="min-h-8 border border-line px-2.5 py-1 text-ink-muted"
                                onClick={() => setFeedbackDraft(null)}
                              >
                                {p.receiptIntakeClose}
                              </button>
                            </div>
                          ) : null}
                          {hasNearMatches ? (
                            <div
                              className="vp-ai-near-group"
                              role="group"
                              aria-label={p.receiptAiNearMatchGroup}
                              data-has-selection={catalogChoice ? "true" : undefined}
                            >
                              {row.near_matches!.map((near) => {
                                const pct = Math.round(Number(near.score) * 100);
                                const scoreLabel = Number.isFinite(pct)
                                  ? p.receiptAiNearMatchScore.replace("{pct}", String(pct))
                                  : near.score;
                                const selected =
                                  (near.item_id != null && catalogChoice?.itemId === near.item_id) ||
                                  (catalogChoice?.referenceProductId != null &&
                                    catalogChoice.referenceProductId === near.reference_product_id) ||
                                  catalogChoice?.name === near.name;
                                const chipLabel = selected
                                  ? p.receiptAiNearMatchSelected.replace("{name}", near.name)
                                  : p.receiptAiNearMatch.replace("{name}", near.name);
                                const nearKey =
                                  near.item_id ?? near.reference_product_id ?? near.name;
                                return (
                                  <button
                                    key={nearKey}
                                    type="button"
                                    disabled={provisioning || busy}
                                    aria-pressed={selected}
                                    className="vp-ai-near"
                                    title={selected ? p.receiptAiNearMatchSelectedHint : scoreLabel}
                                    onClick={() =>
                                      void applyAiCatalogMatch(
                                        row,
                                        near.name,
                                        near.reference_product_id ?? null,
                                        near.item_id ?? null,
                                      )
                                    }
                                  >
                                    {selected ? <ApproveIcon className="vp-ai-near-mark" /> : null}
                                    <span>{chipLabel}</span>
                                    <span className="vp-ai-near-score">({scoreLabel})</span>
                                  </button>
                                );
                              })}
                            </div>
                          ) : null}
                        </li>
                        );
                      })}
                    </ul>
                  </div>
                ) : null}
                <details className="mt-2 group">
                  <summary className="cursor-pointer text-sm font-medium text-ink-muted hover:text-ink">
                    {p.receiptIntakeLinesRaw}
                  </summary>
                  <ul className="mt-1 max-h-40 space-y-1 overflow-y-auto border border-line p-2">
                    {result.extraction.lines.map((line) => (
                      <li key={`${line.page_number}-${line.line_index}`} className="font-mono text-xs">
                        <span className="text-ink-muted">p{line.page_number}</span> {line.raw_text}
                      </li>
                    ))}
                  </ul>
                </details>
              </div>
            ) : null}
            {result.extraction?.totals?.some((total) => total.amount_text) ? (
              <div>
                <p className="font-medium">{p.receiptIntakeTotals}</p>
                <ul className="mt-1 space-y-1">
                  {result.extraction.totals
                    .filter((total) => total.amount_text)
                    .map((total, index) => (
                      <li key={`${total.scope}-${total.label}-${index}`}>
                        {total.label} <span className="font-mono">{total.amount_text}</span>
                      </li>
                    ))}
                </ul>
              </div>
            ) : null}
            {canLoadOrder ? <p className="text-xs text-ink-muted">{p.receiptLoadOrderPurpose}</p> : null}
            <div className="flex flex-wrap items-center gap-2">
              {canDeleteReceipt(result) ? (
                <button
                  type="button"
                  onClick={() => void onCancel()}
                  disabled={cancelling || loadingOrder || reopening}
                  className="w-fit border border-line px-4 py-2 disabled:opacity-40"
                >
                  {cancelling ? p.receiptIntakeCancelling : p.receiptIntakeCancel}
                </button>
              ) : null}
              {canReopenReceipt(result) ? (
                <button
                  type="button"
                  disabled={reopening || cancelling || loadingOrder}
                  title={p.receiptIntakeReopenHelp}
                  className="w-fit vp-btn-primary px-4 py-2 text-sm font-medium disabled:opacity-40"
                  onClick={() => void onReopen()}
                >
                  {reopening ? p.receiptIntakeReopening : p.receiptIntakeReopen}
                </button>
              ) : null}
              {canLoadOrder ? (
                <button
                  type="button"
                  disabled={loadingOrder || busy || provisioning || cancelling || reopening}
                  title={p.receiptLoadOrderHelp}
                  className="w-fit vp-btn-primary px-4 py-2 text-sm font-medium disabled:opacity-40"
                  onClick={() => void loadOrder()}
                >
                  {loadingOrder ? p.receiptLoadOrderWorking : p.receiptLoadOrder}
                </button>
              ) : null}
              <button
                type="button"
                onClick={cleanView}
                disabled={loadingOrder || cancelling || reopening}
                className="w-fit border border-line px-4 py-2 text-sm disabled:opacity-40"
              >
                {p.receiptIntakeClose}
              </button>
            </div>
          </section>
          <section
            className="vp-panel flex min-w-0 flex-col gap-2 lg:sticky lg:top-20 lg:h-[calc(100dvh-5.5rem)]"
            aria-labelledby="receipt-intake-preview-heading"
          >
            <div className="flex shrink-0 flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
              <div className="min-w-0">
                <h3 id="receipt-intake-preview-heading" className="font-medium text-sm">
                  {p.receiptIntakePreview}
                </h3>
                {result.document.original_filename ? (
                  <p
                    className="mt-0.5 truncate font-mono text-xs text-ink-muted"
                    title={result.document.original_filename}
                  >
                    {result.document.original_filename}
                  </p>
                ) : null}
              </div>
              {previewUrl ? (
                <a
                  href={previewUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="vp-help-link shrink-0 underline"
                >
                  {p.receiptIntakePreviewOpen}
                </a>
              ) : null}
            </div>
            {previewUrl ? (
              <>
                <div className="vp-receipt-pdf-frame">
                  <iframe
                    title={p.receiptIntakePreview}
                    src={previewUrl}
                    className="h-full w-full border-0"
                  />
                </div>
                <p className="hidden shrink-0 text-xs text-ink-muted sm:block lg:hidden">
                  {p.receiptIntakePreviewResizeHint}
                </p>
              </>
            ) : (
              <p className="text-sm text-ink-muted text-pretty">{p.receiptIntakeQueued}</p>
            )}
          </section>
        </div>
      ) : null}

      <PrefsTablePanel
        title={p.receiptIntakeHistory}
        prefs={historyPrefs}
        prefsLabels={t.tablePrefs}
        showPrefs={history.length > 0}
        showFilters={history.length > 0}
        className="w-full min-w-0"
        refresh={{
          label: t.common.refresh,
          busyLabel: t.common.refreshing,
          busy: historyRefreshing,
          onClick: () => void loadHistory(),
        }}
      >
        <PrefsTable
          prefs={historyPrefs}
          rows={historyPaging.pageRows}
          getRowKey={(item) => item.id}
          tableClassName="vp-receipt-history min-w-[48rem] lg:min-w-[60rem]"
          getRowClassName={(item) => {
            const open = result?.id === item.id;
            const tone = statusTones[item.state as ReceiptImportState] ?? statusTones.uploaded;
            return statusTableRowClass(tone, statusHighlightMode, open);
          }}
          headerClassName={(col) => (col.pinned === "last" ? "text-right" : "whitespace-nowrap")}
          cellClassName={(col, item) => {
            if (col.id === "file") return "min-w-[12rem] max-w-[28rem]";
            if (col.id === "supplier") return "text-ink min-w-[10rem] max-w-[22rem]";
            if (col.id === "location") return "text-ink min-w-[10rem] max-w-[20rem]";
            if (col.id === "receipt_date") return stampCellClass(!item.receipt_date);
            if (col.id === "uploaded_at") return stampCellClass(!item.uploaded_at);
            if (col.id === "approved_at") return stampCellClass(!item.approved_at);
            if (col.id === "cancelled_at") return stampCellClass(!item.cancelled_at);
            if (col.id === "pages") return "text-ink tabular-nums";
            return undefined;
          }}
          empty={
            <p className="text-sm text-ink-muted text-pretty leading-relaxed max-w-prose">
              {p.receiptIntakeHistoryEmpty}
            </p>
          }
          renderCell={(col, item) => {
            const filename = item.document?.original_filename;
            const supplier = supplierById[item.supplier_id];
            const open = result?.id === item.id;
            const tone = statusTones[item.state as ReceiptImportState] ?? statusTones.uploaded;
            if (col.id === "file") {
              return filename ? (
                <p className="font-medium text-ink break-words">{filename}</p>
              ) : (
                <p className="code text-ink">{item.id.slice(0, 8)}</p>
              );
            }
            if (col.id === "supplier") {
              return <p className="break-words">{supplier ? supplier.name : "—"}</p>;
            }
            if (col.id === "location") {
              const site = siteById[item.destination_site_id];
              const barn = barnById[item.destination_barn_id]?.label;
              return (
                <>
                  {site ? (
                    <p className="break-words">{site}</p>
                  ) : (
                    <p className="text-ink-muted">—</p>
                  )}
                  {barn ? (
                    <span className="block text-xs text-ink-muted break-words">{barn}</span>
                  ) : null}
                </>
              );
            }
            if (col.id === "state") {
              return (
                <StatusToneChip
                  label={receiptStateLabel(item.state, p)}
                  tone={statusChipTone(tone, statusHighlightMode)}
                />
              );
            }
            if (col.id === "receipt_date") {
              return formatDate(item.receipt_date, locale);
            }
            if (col.id === "uploaded_at") {
              return formatDateTime(item.uploaded_at, locale);
            }
            if (col.id === "approved_at") {
              return formatDateTime(item.approved_at, locale);
            }
            if (col.id === "cancelled_at") {
              return formatDateTime(item.cancelled_at, locale);
            }
            if (col.id === "pages") {
              return item.document ? item.document.page_count : "—";
            }
            if (col.id === "tags") {
              const tags = receiptTagsById[item.id] ?? [];
              if (tags.length === 0) return <span className="text-ink-muted">—</span>;
              return (
                <div className="flex flex-wrap gap-1">
                  {tags.map((tag) => (
                    <span
                      key={tag}
                      className="rounded-sm border border-line bg-surface-raised/70 px-1.5 py-0.5 text-[11px] text-ink-muted"
                    >
                      {tag}
                    </span>
                  ))}
                </div>
              );
            }
            if (col.id === "actions") {
              const rowDeleting = historyCancellingId === item.id;
              const showDelete = canDeleteReceipt(item);
              return (
                <div className="ml-auto flex items-center justify-end gap-1.5">
                  {showDelete ? (
                    <button
                      type="button"
                      aria-label={rowDeleting ? p.receiptIntakeDeleting : p.receiptIntakeDelete}
                      title={rowDeleting ? p.receiptIntakeDeleting : p.receiptIntakeDelete}
                      disabled={rowDeleting || Boolean(historyCancellingId)}
                      className="flex h-9 w-9 items-center justify-center rounded-sm border border-line/80 bg-surface-raised/70 text-ink transition-[background-color,border-color] duration-150 hover:bg-warn-soft/80 hover:border-line-strong focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal disabled:opacity-40"
                      onClick={() => void cancelFromHistory(item)}
                    >
                      <TrashIcon className="h-4 w-4" />
                    </button>
                  ) : null}
                  <button
                    type="button"
                    aria-label={open ? p.receiptIntakeClose : p.receiptIntakeOpen}
                    title={open ? p.receiptIntakeClose : p.receiptIntakeOpen}
                    disabled={rowDeleting}
                    className="flex h-9 w-9 items-center justify-center rounded-sm border border-line/80 bg-surface-raised/70 text-ink transition-[background-color,border-color] duration-150 hover:bg-teal-soft/70 hover:border-line-strong focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal disabled:opacity-40"
                    onClick={() => {
                      if (open) {
                        cleanView();
                        return;
                      }
                      apiFetch<ReceiptImport>(`procurement/receipt-imports/${item.id}`)
                        .then((body) => openSavedImport(body))
                        .catch((err: unknown) => setError(formatApiError(err)));
                    }}
                  >
                    {open ? <CloseIcon className="h-4 w-4" /> : <EyeIcon className="h-4 w-4" />}
                  </button>
                </div>
              );
            }
            return null;
          }}
          pagination={{
            labels: t.tablePagination,
            pageIndex: historyPaging.pageIndex,
            pageCount: historyPaging.pageCount,
            total: historyPaging.total,
            pageSize: historyPaging.pageSize,
            onPageChange: historyPaging.setPageIndex,
          }}
        />
      </PrefsTablePanel>

      {canReviewDetachedFeedback ? (
        <PrefsTablePanel
          title={p.receiptAiDetachedFeedbackTitle}
          description={p.receiptAiDetachedFeedbackHelp}
          prefs={detachedFeedbackPrefs}
          prefsLabels={t.tablePrefs}
          showPrefs={detachedFeedback.length > 0}
          showFilters={detachedFeedback.length > 0}
          className="w-full min-w-0"
          aria-busy={detachedFeedbackBusy || undefined}
          toolbarStart={
            <>
              {hasTenantAdmin(auth) ? (
                <button
                  type="button"
                  className="vp-btn-ghost border border-line min-h-9 px-3 text-sm disabled:opacity-50"
                  disabled={detachedFeedbackExportBusy}
                  onClick={() => void exportDetachedFeedbackCsv()}
                >
                  {detachedFeedbackExportBusy ? t.common.refreshing : p.receiptAiDetachedFeedbackExport}
                </button>
              ) : null}
              {detachedNextCursor ? (
                <button
                  type="button"
                  className="vp-btn-ghost border border-line min-h-9 px-3 text-sm disabled:opacity-50"
                  disabled={detachedFeedbackBusy}
                  onClick={() =>
                    loadDetachedFeedback({ append: true, cursor: detachedNextCursor })
                  }
                >
                  {detachedFeedbackBusy ? t.common.refreshing : p.receiptAiDetachedFeedbackLoadMore}
                </button>
              ) : null}
            </>
          }
          refresh={{
            label: t.common.refresh,
            busyLabel: t.common.refreshing,
            busy: detachedFeedbackBusy,
            onClick: () => loadDetachedFeedback(),
          }}
        >
          <PrefsTable
            prefs={detachedFeedbackPrefs}
            rows={detachedFeedbackPaging.pageRows}
            getRowKey={(row) => row.id}
            tableClassName="min-w-[40rem]"
            loading={detachedFeedbackBusy && detachedFeedback.length === 0}
            loadingLabel={
              <p className="text-sm text-ink-muted text-pretty leading-relaxed">
                {t.common.refreshing}
              </p>
            }
            empty={
              <p className="text-sm text-ink-muted text-pretty leading-relaxed max-w-prose">
                {p.receiptAiDetachedFeedbackEmpty}
              </p>
            }
            headerClassName={() => "whitespace-nowrap"}
            cellClassName={(col) => {
              if (col.id === "import") return "whitespace-nowrap";
              if (col.id === "lines") return "max-w-md";
              if (col.id === "vote") return "min-w-[14rem] text-ink";
              if (col.id === "when") return `${stampCellClass(false)} text-xs`;
              return undefined;
            }}
            renderCell={(col, row) => {
              if (col.id === "import") {
                const id = row.source_receipt_import_id ?? row.receipt_import_id;
                return (
                  <span className="code text-xs text-ink-muted">
                    {id ? id.slice(0, 8) : "—"}
                  </span>
                );
              }
              if (col.id === "lines") {
                return (
                  <>
                    <p className="code text-xs text-ink break-words">{row.raw_text}</p>
                    <span className="text-xs text-ink-muted">
                      P{row.page_number} · L{row.line_index} · {aiKindLabel(row.kind_shown, p)}
                    </span>
                  </>
                );
              }
              if (col.id === "vote") {
                const rowBusy = detachedFeedbackBusyId === row.id;
                const drafting = detachedFeedbackDraft?.id === row.id;
                const upLabel =
                  row.vote === "up" ? p.receiptAiFeedbackUpSaved : p.receiptAiFeedbackUp;
                const downLabel =
                  row.vote === "down" ? p.receiptAiFeedbackDownSaved : p.receiptAiFeedbackDown;
                return (
                  <div className="space-y-1.5">
                    <span
                      className="vp-ai-vote-group"
                      role="group"
                      aria-label={p.receiptAiFeedbackGroup}
                      data-voted={row.vote}
                    >
                      <button
                        type="button"
                        disabled={rowBusy}
                        aria-label={upLabel}
                        aria-pressed={row.vote === "up"}
                        aria-busy={rowBusy || undefined}
                        title={upLabel}
                        className="vp-ai-vote-btn vp-ai-vote-btn--up"
                        onClick={() => void updateDetachedFeedback(row, "up")}
                      >
                        <ThumbUpIcon />
                        <span className="vp-ai-vote-label">{upLabel}</span>
                      </button>
                      <button
                        type="button"
                        disabled={rowBusy}
                        aria-label={downLabel}
                        aria-pressed={row.vote === "down"}
                        aria-busy={rowBusy || undefined}
                        title={downLabel}
                        className="vp-ai-vote-btn vp-ai-vote-btn--down"
                        onClick={() => void updateDetachedFeedback(row, "down")}
                      >
                        <ThumbDownIcon />
                        <span className="vp-ai-vote-label">{downLabel}</span>
                      </button>
                    </span>
                    {row.vote === "down" && row.reason && !drafting ? (
                      <span className="block text-xs text-ink-muted">{reasonLabel(row.reason)}</span>
                    ) : null}
                    {drafting && detachedFeedbackDraft ? (
                      <div className="vp-ai-feedback-draft">
                        <label className="flex min-w-0 flex-1 items-center gap-2">
                          <span className="shrink-0 text-ink-muted">{p.receiptAiFeedbackReasonLabel}</span>
                          <Select
                            className="min-h-8 min-w-0 flex-1 border border-line bg-surface px-2 py-1"
                            value={detachedFeedbackDraft.reason}
                            disabled={rowBusy}
                            onChange={(ev) =>
                              setDetachedFeedbackDraft({
                                id: row.id,
                                reason: ev.target.value as FeedbackReason,
                              })
                            }
                          >
                            <option value="should_be_noise">{p.receiptAiFeedbackReasonNoise}</option>
                            <option value="should_be_merchandise">
                              {p.receiptAiFeedbackReasonMerchandise}
                            </option>
                            <option value="wrong_catalog">{p.receiptAiFeedbackReasonCatalog}</option>
                            <option value="other">{p.receiptAiFeedbackReasonOther}</option>
                          </Select>
                        </label>
                        <button
                          type="button"
                          disabled={rowBusy}
                          className="min-h-8 border border-teal/60 bg-teal-soft/40 px-2.5 py-1 text-teal-deep disabled:opacity-40"
                          onClick={() =>
                            void updateDetachedFeedback(row, "down", detachedFeedbackDraft.reason)
                          }
                        >
                          {p.receiptAiFeedbackDown}
                        </button>
                        <button
                          type="button"
                          className="min-h-8 border border-line px-2.5 py-1 text-ink-muted"
                          onClick={() => setDetachedFeedbackDraft(null)}
                        >
                          {p.receiptIntakeClose}
                        </button>
                      </div>
                    ) : null}
                  </div>
                );
              }
              if (col.id === "when") {
                return formatDateTime(row.updated_at, locale);
              }
              return null;
            }}
            pagination={
              detachedFeedbackPaging.total > 0
                ? {
                    labels: t.tablePagination,
                    pageIndex: detachedFeedbackPaging.pageIndex,
                    pageCount: detachedFeedbackPaging.pageCount,
                    total: detachedFeedbackPaging.total,
                    pageSize: detachedFeedbackPaging.pageSize,
                    onPageChange: detachedFeedbackPaging.setPageIndex,
                  }
                : null
            }
          />
        </PrefsTablePanel>
      ) : null}

      <DetailDialog
        open={pendingProductRow !== null}
        title={p.receiptAiPendingDialogTitle}
        onClose={closePendingProductDialog}
        closeLabel={p.receiptIntakeClose}
        wide={pendingProductEditOpen}
      >
        {pendingProductRow ? (
          <>
            {(() => {
              const unmatchedIdx = findUnmatchedDraftIndex(
                pendingProductRow,
                draftOrder?.lines,
                pendingProductName,
              );
              const canCreate =
                unmatchedIdx !== null &&
                pendingProductConfirmed &&
                Boolean(pendingProductName.trim()) &&
                Boolean(pendingBaseUom) &&
                pendingUnitsStatus === "ready" &&
                !provisioning &&
                !busy;
              return (
          <>
            <p className="text-sm text-ink-muted text-pretty">
              {pendingProductEditOpen ? p.receiptAiPendingDialogHelp : p.receiptAiPendingDialogConfirmHelp}
            </p>
            <p className="font-mono text-xs text-ink break-words">{pendingProductRow.raw_text}</p>
            <p className="text-xs text-ink-muted">
              {p.receiptAiPendingDialogSupplier}:{" "}
              <span className="text-ink">
                {supplierById[supplierId || result?.supplier_id || ""]?.name ??
                  supplierById[result?.supplier_id ?? ""]?.name ??
                  "—"}
              </span>
            </p>
            {unmatchedIdx === null ? (
              <p className="text-sm text-ink-muted">{p.receiptAiPendingAlreadyRegistered}</p>
            ) : pendingProductEditOpen ? (
              <div className="grid gap-3 sm:grid-cols-2">
                <FormField label={c.name} description={cat.productNameHelp}>
                  <input
                    value={pendingProductName}
                    maxLength={128}
                    className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
                    onChange={(event) => setPendingProductName(event.target.value)}
                  />
                </FormField>
                <FormField label={cat.classColumn} description={cat.itemClassHelp}>
                  <Select
                    value={pendingItemClass}
                    className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
                    onChange={(event) => setPendingItemClass(event.target.value)}
                  >
                    <option value="supply">{cat.itemClassSupply}</option>
                    <option value="feed_ingredient">{cat.itemClassFeedIngredient}</option>
                    <option value="supervised_supply">{cat.itemClassSupervisedSupply}</option>
                    <option value="medical_product">{cat.itemClassMedicalProduct}</option>
                  </Select>
                </FormField>
                <FormField label={cat.baseUomPlaceholder} description={cat.baseUomHelp}>
                  <Select
                    value={pendingBaseUom}
                    disabled={pendingUnits.length === 0}
                    className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm disabled:opacity-60"
                    onChange={(event) => setPendingBaseUom(event.target.value)}
                  >
                    <option value="">
                      {pendingUnits.length === 0 ? cat.baseUomEmptyOption : c.select}
                    </option>
                    {pendingUnits.map((unit) => (
                      <option key={unit.code} value={unit.code}>
                        {unit.code} ({unit.type_code}) — {unit.name}
                      </option>
                    ))}
                  </Select>
                </FormField>
                {pendingItemClass === "feed_ingredient" ? (
                  <>
                    <FormField label={cat.sackWeight} description={cat.sackWeightHelp}>
                      <input
                        type="number"
                        step="any"
                        min="0.000001"
                        value={pendingSackWeight}
                        placeholder="40"
                        className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
                        onChange={(event) => setPendingSackWeight(event.target.value)}
                      />
                    </FormField>
                    <FormField label={cat.bulkDensity} description={cat.bulkDensityHelp}>
                      <input
                        type="number"
                        step="any"
                        min="0.000001"
                        value={pendingBulkDensity}
                        placeholder="0.62"
                        className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
                        onChange={(event) => setPendingBulkDensity(event.target.value)}
                      />
                    </FormField>
                  </>
                ) : null}
                {pendingItemClass === "supervised_supply" || pendingItemClass === "medical_product" ? (
                  <>
                    <FormField
                      label={cat.activeIngredient}
                      description={
                        pendingItemClass === "medical_product"
                          ? cat.activeIngredientHelp
                          : cat.activeIngredientEncouragedHelp
                      }
                    >
                      <input
                        value={pendingActiveIngredient}
                        className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
                        onChange={(event) => setPendingActiveIngredient(event.target.value)}
                      />
                    </FormField>
                    <FormField label={cat.requiresVfd} description={cat.requiresVfdHelp}>
                      <label className="flex min-h-11 items-center gap-2 rounded-sm border border-line/80 bg-surface-raised/40 px-2.5 py-2 text-sm text-ink">
                        <input
                          type="checkbox"
                          checked={pendingRequiresVfd}
                          className="h-4 w-4 accent-[var(--teal)]"
                          onChange={(event) => setPendingRequiresVfd(event.target.checked)}
                        />{" "}
                        {cat.requiresVfd}
                      </label>
                    </FormField>
                  </>
                ) : null}
                {pendingItemClass === "medical_product" ? (
                  <>
                    <FormField label={cat.withdrawalDays} description={cat.withdrawalDaysHelp}>
                      <input
                        type="number"
                        min={0}
                        value={pendingWithdrawalDays}
                        className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
                        onChange={(event) => setPendingWithdrawalDays(event.target.value)}
                      />
                    </FormField>
                    <FormField label={cat.storageCondition} description={cat.storageConditionHelp}>
                      <Select
                        value={pendingStorageCondition}
                        className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
                        onChange={(event) => setPendingStorageCondition(event.target.value)}
                      >
                        <option value="ambient">{cat.storageAmbient}</option>
                        <option value="refrigerated">{cat.storageRefrigerated}</option>
                        <option value="frozen">{cat.storageFrozen}</option>
                      </Select>
                    </FormField>
                  </>
                ) : null}
              </div>
            ) : (
              <div className="space-y-3 rounded-sm border border-line/80 bg-surface/40 px-3 py-3">
                <FormField label={c.name}>
                  <input
                    value={pendingProductName}
                    maxLength={128}
                    className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
                    onChange={(event) => setPendingProductName(event.target.value)}
                  />
                </FormField>
                <dl className="grid gap-2 text-sm sm:grid-cols-2">
                  <div>
                    <dt className="text-ink-muted">{p.receiptAiPendingDialogClass}</dt>
                    <dd className="text-ink">{pendingItemClassLabel(pendingItemClass)}</dd>
                  </div>
                  <div>
                    <dt className="text-ink-muted">{p.receiptAiPendingDialogUom}</dt>
                    <dd className="text-ink font-mono" aria-live="polite">
                      {pendingUnitsStatus === "loading"
                        ? p.receiptAiPendingDialogUnitsLoading
                        : pendingUnitsStatus === "error"
                          ? "—"
                          : pendingBaseUom || "—"}
                    </dd>
                  </div>
                </dl>
              </div>
            )}
            {pendingUnitsStatus === "error" && unmatchedIdx !== null ? (
              <div
                role="alert"
                className="flex flex-wrap items-center gap-2 rounded-sm border border-line/80 bg-surface/40 px-3 py-2 text-sm text-ink-muted"
              >
                <span>{p.receiptAiPendingDialogUnitsError}</span>
                <button
                  type="button"
                  className="min-h-8 border border-line px-2.5 py-1 text-ink hover:border-teal/50 hover:text-teal-deep"
                  onClick={() => setPendingUnitsRetry((n) => n + 1)}
                >
                  {p.receiptAiPendingDialogUnitsRetry}
                </button>
              </div>
            ) : null}
            {(pendingProductRow.near_matches?.length ?? 0) > 0 ? (
              <div
                className="vp-ai-near-group"
                role="group"
                aria-label={p.receiptAiNearMatchGroup}
                data-has-selection={
                  aiCatalogChoiceByLine[pendingProductRow.line_index] ? "true" : undefined
                }
              >
                {pendingProductRow.near_matches!.map((near) => {
                  const pct = Math.round(Number(near.score) * 100);
                  const scoreLabel = Number.isFinite(pct)
                    ? p.receiptAiNearMatchScore.replace("{pct}", String(pct))
                    : near.score;
                  const choice = aiCatalogChoiceByLine[pendingProductRow.line_index];
                  const selected =
                    (near.item_id != null && choice?.itemId === near.item_id) ||
                    (choice?.referenceProductId != null &&
                      choice.referenceProductId === near.reference_product_id) ||
                    choice?.name === near.name;
                  const chipLabel = (
                    selected ? p.receiptAiNearMatchSelected : p.receiptAiNearMatch
                  ).replace("{name}", near.name);
                  const nearKey = near.item_id ?? near.reference_product_id ?? near.name;
                  return (
                    <button
                      key={nearKey}
                      type="button"
                      disabled={provisioning || busy}
                      aria-pressed={selected}
                      className="vp-ai-near"
                      title={selected ? p.receiptAiNearMatchSelectedHint : scoreLabel}
                      onClick={() =>
                        void applyAiCatalogMatch(
                          pendingProductRow,
                          near.name,
                          near.reference_product_id ?? null,
                          near.item_id ?? null,
                        ).then((linked) => {
                          if (linked) {
                            closePendingProductDialog();
                          }
                        })
                      }
                    >
                      {selected ? <ApproveIcon className="vp-ai-near-mark" /> : null}
                      <span>{chipLabel}</span>
                      <span className="vp-ai-near-score">({scoreLabel})</span>
                    </button>
                  );
                })}
              </div>
            ) : null}
            {unmatchedIdx !== null ? (
              <div
                role="alert"
                className="vp-callout-warn space-y-2 px-3 py-2.5 text-sm leading-snug text-pretty"
              >
                <p className="font-medium text-[color:var(--warn)]">
                  {p.receiptAiPendingDialogConfirmWarningTitle}
                </p>
                <p className="text-xs text-ink-muted">
                  {p.receiptAiPendingDialogConfirmWarningBody.replace(
                    "{name}",
                    pendingProductName.trim() || pendingProductRow.raw_text,
                  )}
                </p>
                <label className="flex cursor-pointer items-start gap-2 pt-0.5 text-xs text-ink">
                  <input
                    type="checkbox"
                    className="mt-0.5"
                    checked={pendingProductConfirmed}
                    onChange={(event) => setPendingProductConfirmed(event.target.checked)}
                  />
                  <span>{p.receiptAiPendingDialogConfirmCheck}</span>
                </label>
              </div>
            ) : null}
            {pendingProductError ? (
              <ErrorPanel title={pendingProductError.title} guidance={pendingProductError.guidance} />
            ) : null}
            <div className="flex flex-wrap items-center gap-2 pt-1">
              {unmatchedIdx !== null ? (
                <button
                  ref={pendingCreateButtonRef}
                  type="button"
                  disabled={!canCreate}
                  aria-busy={
                    provisioning || pendingUnitsStatus === "loading" ? true : undefined
                  }
                  className="vp-btn-primary min-h-10 px-4 py-1.5 text-sm font-medium disabled:opacity-40"
                  onClick={() => void createProductFromAiLine(pendingProductRow)}
                >
                  {provisioning
                    ? p.receiptIntakeWorking
                    : pendingUnitsStatus === "loading"
                      ? p.receiptAiPendingDialogUnitsLoading
                      : p.receiptAiPendingDialogCreate}
                </button>
              ) : null}
              {unmatchedIdx !== null ? (
                <button
                  type="button"
                  className="vp-btn-ghost min-h-10 border border-line px-3 py-1.5 text-sm text-ink"
                  aria-expanded={pendingProductEditOpen}
                  onClick={() => setPendingProductEditOpen((open) => !open)}
                >
                  {pendingProductEditOpen ? p.receiptAiPendingDialogHideEdit : p.receiptAiPendingDialogEdit}
                </button>
              ) : null}
              <button
                type="button"
                className="vp-btn-ghost min-h-10 border border-line px-3 py-1.5 text-sm text-ink-muted"
                onClick={closePendingProductDialog}
              >
                {p.receiptIntakeClose}
              </button>
            </div>
          </>
              );
            })()}
          </>
        ) : null}
      </DetailDialog>
    </div>
  );
}
