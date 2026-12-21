"use client";


import { Select } from "@/components/Select";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { createQueryKeys } from "@papita/web-core";
import { idempotentMutation } from "@papita/web-data";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  FormEvent,
  Fragment,
  type KeyboardEvent as ReactKeyboardEvent,
  type ReactNode,
  useCallback,
  useDeferredValue,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
} from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { DetailDialog } from "@/components/DetailDialog";
import { AuditStamp } from "@/components/AuditStamp";
import { CustomCodeEditor } from "@/components/CustomCodeEditor";
import { CustomCodeField } from "@/components/CustomCodeField";
import { ErrorPanel } from "@/components/ErrorPanel";
import { FormField } from "@/components/FormField";
import { CloseIcon } from "@/components/icons/NavIcons";
import { ModuleTitle } from "@/components/ModuleTitle";
import {
  PrefsTable,
  PrefsTablePanel,
  productTagsFilterColumn,
  TablePagination,
  useTablePrefs,
  type TableColumnDef,
} from "@/components/table-prefs";
import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import { hasTenantAdmin } from "@/lib/acl";
import { saveCustomCode, useCustomCodes } from "@/lib/customCodes";
import { apiFetch, formatApiError } from "@/lib/api";
import { ApiClientError } from "@/lib/errors";
import { formatDateTime } from "@/lib/formatDate";
import { stageLabel, stageLabelForCode, type ProductionStage } from "@/lib/productionStage";
import { getSuppliers } from "@/lib/referenceData";
import type { InventoryItem } from "@/lib/types";

import { ProductTagsField } from "./ProductTagsField";
import { parseTagsInput } from "./tags";

type CatalogTab = "create" | "browse";
type CatalogView = "products" | "items";
type DetailTarget = { kind: "product"; id: string } | { kind: "item"; id: string };

function resolveTab(raw: string | null): CatalogTab {
  return raw === "create" ? "create" : "browse";
}

function resolveView(raw: string | null): CatalogView {
  return raw === "items" ? "items" : "products";
}

function SpecField({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-ink-muted text-xs">{label}</dt>
      <dd className="text-sm text-ink mt-0.5 whitespace-pre-wrap break-words">{children}</dd>
    </div>
  );
}

function itemClassLabel(
  code: string,
  cat: {
    itemClassSupply: string;
    itemClassFeedIngredient: string;
    itemClassSupervisedSupply: string;
    itemClassMedicalProduct: string;
  },
): string {
  switch (code) {
    case "supply":
      return cat.itemClassSupply;
    case "feed_ingredient":
      return cat.itemClassFeedIngredient;
    case "supervised_supply":
      return cat.itemClassSupervisedSupply;
    case "medical_product":
      return cat.itemClassMedicalProduct;
    default:
      return code;
  }
}

type Supplier = { id: string; code: string; name: string; is_active: boolean };

type ProductMedical = {
  requires_vfd: boolean;
  withdrawal_days?: number | null;
  storage_condition?: string | null;
  controlled_schedule?: string | null;
  active_ingredient?: string | null;
};

type ReferenceProduct = {
  id: string;
  code: string;
  name: string;
  item_class: string;
  base_uom: string;
  is_active: boolean;
  presentation?: string | null;
  stage_applicability?: string | null;
  characteristics?: string | null;
  how_to_apply?: string | null;
  warnings?: string | null;
  bulk_density?: string | null;
  medical?: ProductMedical | null;
  tags?: string[];
  created_at?: string | null;
  updated_at?: string | null;
};

function lastUpdatedAt(row: { created_at?: string | null; updated_at?: string | null }): string {
  return row.updated_at ?? row.created_at ?? "";
}

function formatUpdatedAt(
  row: { created_at?: string | null; updated_at?: string | null },
  locale: string,
): string {
  return formatDateTime(lastUpdatedAt(row) || null, locale);
}

type RegistrationConfirm =
  | { kind: "product"; code: string; name: string }
  | {
      kind: "item";
      code: string;
      name: string;
      productLabel?: string;
      presentation?: string;
      supplierLabel?: string;
    };

function PencilIcon({ className }: { className?: string }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      aria-hidden
    >
      <path d="M12 20h9" />
      <path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z" />
    </svg>
  );
}

function MagnifyingGlassIcon({ className }: { className?: string }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      aria-hidden
    >
      <circle cx="11" cy="11" r="6.5" />
      <path d="m16.5 16.5 4 4" />
    </svg>
  );
}

function TrashIcon({ className }: { className?: string }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      aria-hidden
    >
      <path d="M3 6h18" />
      <path d="M8 6V4h8v2" />
      <path d="M19 6l-1 14H6L5 6" />
      <path d="M10 11v6" />
      <path d="M14 11v6" />
    </svg>
  );
}

function isAbortError(err: unknown): boolean {
  return (
    (err instanceof DOMException && err.name === "AbortError") ||
    (err instanceof Error && err.name === "AbortError")
  );
}

function composePresentation(quantity: string, uomCode: string): string | null {
  const qty = quantity.trim().replace(",", ".");
  if (!qty) return null;
  const unit = uomCode.trim();
  return unit ? `${qty} ${unit}` : qty;
}

function PresentationQuantityField({
  label,
  description,
  uomSymbol,
  defaultValue = "",
  placeholder,
}: {
  label: string;
  description: string;
  uomSymbol: string;
  defaultValue?: string;
  placeholder: string;
}) {
  return (
    <FormField label={label} description={description}>
      <div className="flex min-h-11 items-stretch rounded-sm border border-line bg-surface-raised/40 focus-within:border-teal focus-within:shadow-[0_0_0_3px_color-mix(in_srgb,var(--teal)_35%,transparent)]">
        <input
          name="presentation_qty"
          type="text"
          inputMode="decimal"
          pattern="[0-9]+([.,][0-9]+)?"
          maxLength={32}
          defaultValue={defaultValue}
          placeholder={placeholder}
          className="min-w-0 flex-1 border-0 bg-transparent px-2.5 py-2 text-base sm:text-sm outline-none"
          onChange={(event) => {
            const next = event.target.value.replace(/[^\d.,]/g, "");
            if (next !== event.target.value) event.target.value = next;
          }}
        />
        <span
          className="inline-flex shrink-0 items-center border-l border-line px-3 text-sm font-medium text-ink-muted code"
          title={uomSymbol || undefined}
        >
          {uomSymbol || "—"}
        </span>
      </div>
    </FormField>
  );
}

export default function CatalogClient() {
  const t = useMessages();
  const { locale } = useLocale();
  const c = t.common;
  const cat = t.catalog;
  const tablePrefsLabels = t.tablePrefs;
  const tablePaginationLabels = t.tablePagination;
  const { auth } = useSelectedBin();
  const keys = useMemo(
    () => createQueryKeys({ tenantId: auth.tenant_id, principalId: auth.user_id }),
    [auth.tenant_id, auth.user_id],
  );
  const router = useRouter();
  const searchParams = useSearchParams();
  const tab = resolveTab(searchParams.get("tab"));
  const view = resolveView(searchParams.get("view"));
  const query = searchParams.get("q") ?? "";
  const [searchDraft, setSearchDraft] = useState(query);
  const tagFilter = (searchParams.get("tag") ?? "").trim().toLowerCase();
  const deferredQuery = useDeferredValue(query);
  const queryNorm = deferredQuery.trim().toLowerCase();
  const stagesQuery = useQuery({
    queryKey: keys.resource("production-stages").list(),
    queryFn: async () => {
      const data = await apiFetch<{ items: ProductionStage[] }>("production-stages");
      return data.items ?? [];
    },
  });
  const tagsQuery = useQuery({
    queryKey: keys.resource("product-tags").list(),
    queryFn: async () => {
      const data = await apiFetch<{ tags: string[] }>("products/tags");
      return data.tags ?? [];
    },
  });
  const stages = useMemo(() => stagesQuery.data ?? [], [stagesQuery.data]);
  const tenantTags = useMemo(() => tagsQuery.data ?? [], [tagsQuery.data]);

  const productColumns = useMemo<TableColumnDef[]>(
    () => [
      { id: "name", label: c.name, defaultOrder: 0, dataType: "text" },
      { id: "code", label: c.code, defaultOrder: 1, dataType: "text" },
      {
        id: "item_class",
        label: cat.classColumn,
        defaultOrder: 2,
        dataType: "select",
        filterOptions: [
          { value: "supply", label: cat.itemClassSupply },
          { value: "feed_ingredient", label: cat.itemClassFeedIngredient },
          { value: "supervised_supply", label: cat.itemClassSupervisedSupply },
          { value: "medical_product", label: cat.itemClassMedicalProduct },
        ],
      },
      { id: "base_uom", label: c.uom, defaultOrder: 3, dataType: "text" },
      {
        id: "stage",
        label: cat.stageApplicability,
        defaultOrder: 4,
        defaultVisible: false,
        dataType: "text",
      },
      productTagsFilterColumn(cat.tags, tenantTags, {
        defaultOrder: 5,
        defaultVisible: true,
      }),
      { id: "status", label: c.status, defaultOrder: 6, dataType: "boolean" },
      { id: "updated", label: cat.updatedColumn, defaultOrder: 7, dataType: "date" },
      { id: "actions", label: "", pinned: "last", sortable: false, filterable: false },
    ],
    [c.code, c.name, c.status, c.uom, cat, tenantTags],
  );

  const itemColumns = useMemo<TableColumnDef[]>(
    () => [
      { id: "code", label: c.code, defaultOrder: 0, dataType: "text" },
      { id: "reference_product", label: cat.referenceProduct, defaultOrder: 1, dataType: "text" },
      {
        id: "presentation",
        label: cat.presentation,
        defaultOrder: 2,
        defaultVisible: false,
        dataType: "text",
      },
      { id: "supplier", label: cat.supplier, defaultOrder: 3, dataType: "text" },
      productTagsFilterColumn(cat.tags, tenantTags, {
        defaultOrder: 4,
        defaultVisible: true,
      }),
      { id: "updated", label: cat.updatedColumn, defaultOrder: 5, dataType: "date" },
      { id: "actions", label: "", pinned: "last", sortable: false, filterable: false },
    ],
    [c.code, cat.presentation, cat.referenceProduct, cat.supplier, cat.tags, cat.updatedColumn, tenantTags],
  );

  const productCustomCodes = useCustomCodes("reference_product");
  const itemCustomCodes = useCustomCodes("inventory_item");
  const productPrefs = useTablePrefs("catalog.products", productColumns, {
    userId: auth.user_id,
  });
  const itemPrefs = useTablePrefs("catalog.items", itemColumns, {
    userId: auth.user_id,
  });

  const [detailExtras, setDetailExtras] = useState<Record<string, ReferenceProduct>>({});
  const [createFormResetKey, setCreateFormResetKey] = useState(0);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  useEffect(() => {
    if (stagesQuery.error) setError(formatApiError(stagesQuery.error));
  }, [stagesQuery.error]);
  const [message, setMessage] = useState<string | null>(null);
  const [registration, setRegistration] = useState<RegistrationConfirm | null>(null);
  const registrationRef = useRef<HTMLDivElement | null>(null);
  const [repoint, setRepoint] = useState<
    | {
        kind: "product";
        source: ReferenceProduct;
        impact: Record<string, { count: number; entries: { id: string; label: string }[] }>;
      }
    | {
        kind: "item";
        source: InventoryItem;
        impact: Record<string, { count: number; entries: { id: string; label: string }[] }>;
      }
    | null
  >(null);
  const [repointReplacementId, setRepointReplacementId] = useState("");
  const [repointBusy, setRepointBusy] = useState(false);
  const [repointCandidatesLoading, setRepointCandidatesLoading] = useState(false);
  const [repointItemOptions, setRepointItemOptions] = useState<InventoryItem[]>([]);
  const [repointSearchHits, setRepointSearchHits] = useState<ReferenceProduct[]>([]);
  const [repointFilter, setRepointFilter] = useState("");
  const [repointListOpen, setRepointListOpen] = useState(false);
  const [repointActiveIndex, setRepointActiveIndex] = useState(-1);
  const deferredRepointFilter = useDeferredValue(repointFilter);
  const repointListboxId = useId();
  const [repointError, setRepointError] = useState<{ title: string; guidance: string } | null>(
    null,
  );
  const classSeed = searchParams.get("item_class");
  const supplierSeed = searchParams.get("supplier_id");
  const [itemClass, setItemClass] = useState(classSeed || "supply");
  const [createBaseUom, setCreateBaseUom] = useState("");
  const [itemReferenceProductId, setItemReferenceProductId] = useState("");
  const [editProductId, setEditProductId] = useState<string | null>(null);
  const [busyProductId, setBusyProductId] = useState<string | null>(null);
  const [editItem, setEditItem] = useState<InventoryItem | null>(null);
  const [busyItemEdit, setBusyItemEdit] = useState(false);
  const [detailStack, setDetailStack] = useState<DetailTarget[]>([]);
  /** Cursor used to fetch the current products page (`null` = first page). */
  const queryClient = useQueryClient();
  const productsResource = useMemo(() => keys.resource("catalog-products"), [keys]);
  const itemsResource = useMemo(() => keys.resource("catalog-items"), [keys]);
  const productOptionsKey = useMemo(
    () => keys.resource("catalog-product-options").list({ limit: 200, includeInactive: false }),
    [keys],
  );
  const suppliersKey = useMemo(() => keys.resource("catalog-suppliers").list(), [keys]);
  const unitsKey = useMemo(() => keys.resource("catalog-units").list(), [keys]);

  // Cursor paging state. `sig` records which filter set the cursors belong to so a stale
  // cursor is never sent with new filters (the reset effect below catches up after render).
  const productListSig = [productPrefs.pageSize, queryNorm, tagFilter, classSeed ?? "", tab, view].join("|");
  const itemListSig = [itemPrefs.pageSize, queryNorm, tagFilter, supplierSeed ?? "", tab, view].join("|");
  type CursorPaging = { sig: string; cursor: string | null; prev: (string | null)[] };
  const [productPaging, setProductPaging] = useState<CursorPaging>({
    sig: productListSig,
    cursor: null,
    prev: [],
  });
  const [itemPaging, setItemPaging] = useState<CursorPaging>({
    sig: itemListSig,
    cursor: null,
    prev: [],
  });
  /** Cursor used to fetch the current products page (`null` = first page). */
  const productPageCursor = productPaging.sig === productListSig ? productPaging.cursor : null;
  const productPrevCursors = useMemo(
    () => (productPaging.sig === productListSig ? productPaging.prev : []),
    [productPaging, productListSig],
  );
  const itemPageCursor = itemPaging.sig === itemListSig ? itemPaging.cursor : null;
  const itemPrevCursors = useMemo(
    () => (itemPaging.sig === itemListSig ? itemPaging.prev : []),
    [itemPaging, itemListSig],
  );

  useEffect(() => {
    setProductPaging((cur) =>
      cur.sig === productListSig ? cur : { sig: productListSig, cursor: null, prev: [] },
    );
  }, [productListSig]);
  useEffect(() => {
    setItemPaging((cur) =>
      cur.sig === itemListSig ? cur : { sig: itemListSig, cursor: null, prev: [] },
    );
  }, [itemListSig]);

  const browseProducts = tab === "browse" && view === "products";
  const browseItems = tab === "browse" && view === "items";
  const needsLookups = tab === "create" || browseItems;

  const productsQuery = useQuery({
    queryKey: productsResource.list({
      cursor: productPageCursor,
      pageSize: productPrefs.pageSize,
      queryNorm,
      tagFilter,
      classSeed,
    }),
    queryFn: async ({ signal }) => {
      const data = await apiFetch<{ items: ReferenceProduct[]; next_cursor: string | null }>(
        "products",
        {
          signal,
          searchParams: {
            limit: String(productPrefs.pageSize),
            include_inactive: "true",
            ...(productPageCursor ? { cursor: productPageCursor } : {}),
            ...(queryNorm ? { q: deferredQuery.trim() } : {}),
            ...(tagFilter ? { tag: tagFilter } : {}),
          },
        },
      );
      return { rows: data.items ?? [], nextCursor: data.next_cursor ?? null };
    },
    enabled: browseProducts,
    placeholderData: keepPreviousData,
  });
  const itemsQuery = useQuery({
    queryKey: itemsResource.list({
      cursor: itemPageCursor,
      pageSize: itemPrefs.pageSize,
      queryNorm,
      tagFilter,
      supplierSeed,
    }),
    queryFn: async ({ signal }) => {
      const data = await apiFetch<{ items: InventoryItem[]; next_cursor: string | null }>(
        "items",
        {
          signal,
          searchParams: {
            limit: String(itemPrefs.pageSize),
            include_inactive: "true",
            ...(itemPageCursor ? { cursor: itemPageCursor } : {}),
            ...(queryNorm ? { q: deferredQuery.trim() } : {}),
            ...(tagFilter ? { tag: tagFilter } : {}),
          },
        },
      );
      return { rows: data.items ?? [], nextCursor: data.next_cursor ?? null };
    },
    enabled: browseItems,
    placeholderData: keepPreviousData,
  });
  /** Active products for create dropdowns / name checks (loaded on demand). */
  const productOptionsQuery = useQuery({
    queryKey: productOptionsKey,
    queryFn: async () => {
      const data = await apiFetch<{ items: ReferenceProduct[] }>("products", {
        searchParams: { limit: "200", include_inactive: "false" },
      });
      return data.items ?? [];
    },
    enabled: needsLookups,
    placeholderData: keepPreviousData,
  });
  const suppliersQuery = useQuery({
    queryKey: suppliersKey,
    queryFn: async (): Promise<Supplier[]> => {
      const rows = await getSuppliers();
      return rows
        .filter((s) => s.is_active !== false)
        .map((s) => ({ id: s.id, code: s.code, name: s.name, is_active: s.is_active !== false }));
    },
    enabled: needsLookups,
    placeholderData: keepPreviousData,
  });
  const unitsQuery = useQuery({
    queryKey: unitsKey,
    queryFn: async () => {
      const data = await apiFetch<{ items: { code: string; name: string; type_code: string }[] }>(
        "uom/units",
      );
      return data.items ?? [];
    },
    enabled: tab === "create",
    placeholderData: keepPreviousData,
  });

  const products = useMemo<ReferenceProduct[]>(() => {
    const rows = productsQuery.data?.rows ?? [];
    return classSeed ? rows.filter((row) => row.item_class === classSeed) : rows;
  }, [productsQuery.data, classSeed]);
  const items = useMemo<InventoryItem[]>(() => {
    const rows = itemsQuery.data?.rows ?? [];
    return supplierSeed ? rows.filter((row) => row.supplier_id === supplierSeed) : rows;
  }, [itemsQuery.data, supplierSeed]);
  const productNextCursor = productsQuery.data?.nextCursor ?? null;
  const itemNextCursor = itemsQuery.data?.nextCursor ?? null;
  const productOptions = useMemo(() => productOptionsQuery.data ?? [], [productOptionsQuery.data]);
  const suppliers = useMemo(() => suppliersQuery.data ?? [], [suppliersQuery.data]);
  const units = useMemo(() => unitsQuery.data ?? [], [unitsQuery.data]);
  const listBusy = view === "products" ? productsQuery.isFetching : itemsQuery.isFetching;

  useEffect(() => {
    if (productsQuery.error && !isAbortError(productsQuery.error)) {
      setError(formatApiError(productsQuery.error));
    }
  }, [productsQuery.error]);
  useEffect(() => {
    if (itemsQuery.error && !isAbortError(itemsQuery.error)) {
      setError(formatApiError(itemsQuery.error));
    }
  }, [itemsQuery.error]);
  useEffect(() => {
    const lookupError = productOptionsQuery.error ?? suppliersQuery.error ?? unitsQuery.error;
    if (lookupError && !isAbortError(lookupError)) setError(formatApiError(lookupError));
  }, [productOptionsQuery.error, suppliersQuery.error, unitsQuery.error]);

  /** Mark catalog list queries stale after writes (apiFetch already dropped its GET cache). */
  const invalidateProducts = useCallback(
    () => queryClient.invalidateQueries({ queryKey: productsResource.all }),
    [queryClient, productsResource],
  );
  const invalidateItems = useCallback(
    () => queryClient.invalidateQueries({ queryKey: itemsResource.all }),
    [queryClient, itemsResource],
  );

  /** Patch the cached create-dropdown list; no-op until it has loaded. */
  const addProductOption = useCallback(
    (created: ReferenceProduct) =>
      queryClient.setQueryData<ReferenceProduct[]>(productOptionsKey, (prev) =>
        prev === undefined || prev.some((p) => p.id === created.id) ? prev : [created, ...prev],
      ),
    [queryClient, productOptionsKey],
  );
  const removeProductOption = useCallback(
    (id: string) =>
      queryClient.setQueryData<ReferenceProduct[]>(productOptionsKey, (prev) =>
        prev === undefined ? prev : prev.filter((p) => p.id !== id),
      ),
    [queryClient, productOptionsKey],
  );
  const [createBusy, setCreateBusy] = useState<"product" | "item" | null>(null);
  const createProductMutation = useMutation({
    mutationFn: idempotentMutation<Record<string, unknown>, ReferenceProduct>((body, idempotencyKey) =>
      apiFetch<ReferenceProduct>("products", { method: "POST", idempotencyKey, body }),
    ),
  });
  const updateProductMutation = useMutation({
    mutationFn: idempotentMutation<{ id: string; body: Record<string, unknown> }, ReferenceProduct>(
      ({ id, body }, idempotencyKey) =>
        apiFetch<ReferenceProduct>(`products/${id}`, { method: "PATCH", idempotencyKey, body }),
    ),
  });
  const createItemMutation = useMutation({
    mutationFn: idempotentMutation<Record<string, unknown>, InventoryItem>((body, idempotencyKey) =>
      apiFetch<InventoryItem>("items", { method: "POST", idempotencyKey, body }),
    ),
  });
  const updateItemMutation = useMutation({
    mutationFn: idempotentMutation<{ id: string; body: Record<string, unknown> }, InventoryItem>(
      ({ id, body }, idempotencyKey) =>
        apiFetch<InventoryItem>(`items/${id}`, { method: "PATCH", idempotencyKey, body }),
    ),
  });
  // Product and item deletes share one path: a plain DELETE, or a DELETE with replacement_id.
  const deleteCatalogMutation = useMutation({
    mutationFn: idempotentMutation<{ path: string; searchParams?: Record<string, string> }, unknown>(
      ({ path, searchParams }, idempotencyKey) =>
        apiFetch(path, { method: "DELETE", idempotencyKey, ...(searchParams ? { searchParams } : {}) }),
    ),
  });
  const createLock = useRef(false);

  const replaceCatalogParams = useCallback(
    (patch: { tab?: CatalogTab; view?: CatalogView; q?: string | null; tag?: string | null }) => {
      const params = new URLSearchParams(searchParams.toString());
      const nextTab = patch.tab ?? resolveTab(params.get("tab"));
      const nextView = patch.view ?? resolveView(params.get("view"));
      if (nextTab === "browse") params.delete("tab");
      else params.set("tab", nextTab);
      if (nextView === "products") params.delete("view");
      else params.set("view", nextView);
      if (patch.q !== undefined) {
        const trimmed = patch.q?.trim() ?? "";
        if (trimmed) params.set("q", patch.q!);
        else params.delete("q");
      }
      if (patch.tag !== undefined) {
        const trimmed = patch.tag?.trim() ?? "";
        if (trimmed) params.set("tag", trimmed.toLowerCase());
        else params.delete("tag");
      }
      if (nextTab === "create") {
        params.delete("q");
        params.delete("tag");
      }
      const qs = params.toString();
      router.replace(qs ? `/catalog?${qs}` : "/catalog");
    },
    [router, searchParams],
  );

  const setTab = useCallback(
    (next: CatalogTab) => {
      replaceCatalogParams({ tab: next });
      setError(null);
      setMessage(null);
    },
    [replaceCatalogParams],
  );

  const setView = useCallback(
    (next: CatalogView) => {
      replaceCatalogParams({ tab: "browse", view: next });
      setEditProductId(null);
    },
    [replaceCatalogParams],
  );

  const openDetail = useCallback((target: DetailTarget) => {
    setDetailStack((stack) => {
      const top = stack[stack.length - 1];
      if (top && top.kind === target.kind && top.id === target.id) return stack;
      return [...stack, target];
    });
  }, []);

  const closeDetail = useCallback(() => {
    setDetailStack((stack) => stack.slice(0, -1));
  }, []);

  const supplierById = useMemo(() => {
    const map: Record<string, Supplier> = {};
    for (const s of suppliers) map[s.id] = s;
    return map;
  }, [suppliers]);

  const productById = useMemo(() => {
    const map: Record<string, ReferenceProduct> = { ...detailExtras };
    for (const p of productOptions) map[p.id] = p;
    for (const p of products) map[p.id] = p;
    return map;
  }, [detailExtras, productOptions, products]);

  const activeProducts = useMemo(
    () => productOptions.filter((p) => p.is_active),
    [productOptions],
  );
  const activeProductCount = activeProducts.length;
  const activeItemCount = useMemo(
    () => items.filter((item) => item.is_active).length,
    [items],
  );

  // Server already filtered by `q`; sort only the current page (Operate: snappy).
  const sortedProducts = useMemo(
    () =>
      productPrefs.filterAndSortRows(
        products,
        (product, columnId) => {
          switch (columnId) {
            case "name":
              return product.name;
            case "code":
              return product.code;
            case "item_class":
              return itemClassLabel(product.item_class, cat);
            case "base_uom":
              return product.base_uom;
            case "stage":
              return product.stage_applicability ?? "";
            case "tags":
              return (product.tags ?? []).join(", ");
            case "status":
              return product.is_active ? 0 : 1;
            case "updated":
              return lastUpdatedAt(product);
            default:
              return "";
          }
        },
        (product, columnId) => {
          switch (columnId) {
            case "name":
              return product.name;
            case "code":
              return product.code;
            case "item_class":
              return product.item_class;
            case "base_uom":
              return product.base_uom;
            case "stage":
              return product.stage_applicability ?? "";
            case "tags":
              return product.tags ?? [];
            case "status":
              return product.is_active;
            case "updated":
              return lastUpdatedAt(product);
            default:
              return "";
          }
        },
      ),
    [cat, products, productPrefs],
  );

  const sortedItems = useMemo(
    () =>
      itemPrefs.filterAndSortRows(
        items,
        (item, columnId) => {
          const product = item.reference_product_id
            ? productById[item.reference_product_id]
            : undefined;
          const supplier = item.supplier_id ? supplierById[item.supplier_id] : undefined;
          const itemTags = item.tags?.length ? item.tags : (product?.tags ?? []);
          switch (columnId) {
            case "code":
              return item.code;
            case "reference_product":
              return product ? `${product.code} ${product.name}` : "";
            case "presentation":
              return item.presentation ?? "";
            case "supplier":
              return supplier?.code ?? "";
            case "tags":
              return itemTags.join(", ");
            case "updated":
              return lastUpdatedAt(item);
            default:
              return "";
          }
        },
        (item, columnId) => {
          const product = item.reference_product_id
            ? productById[item.reference_product_id]
            : undefined;
          const supplier = item.supplier_id ? supplierById[item.supplier_id] : undefined;
          const itemTags = item.tags?.length ? item.tags : (product?.tags ?? []);
          switch (columnId) {
            case "code":
              return item.code;
            case "reference_product":
              return product ? `${product.code} ${product.name}` : "";
            case "presentation":
              return item.presentation ?? "";
            case "supplier":
              return supplier ? `${supplier.code} ${supplier.name ?? ""}`.trim() : "";
            case "tags":
              return itemTags;
            case "updated":
              return lastUpdatedAt(item);
            default:
              return "";
          }
        },
      ),
    [items, itemPrefs, productById, supplierById],
  );

  const detail = detailStack[detailStack.length - 1] ?? null;
  const detailProduct = detail?.kind === "product" ? (productById[detail.id] ?? null) : null;
  const detailItem = detail?.kind === "item" ? (items.find((item) => item.id === detail.id) ?? null) : null;
  const detailItemProduct =
    detailItem?.reference_product_id != null
      ? (productById[detailItem.reference_product_id] ?? null)
      : null;
  const detailItemSupplier =
    detailItem?.supplier_id != null ? (supplierById[detailItem.supplier_id] ?? null) : null;

  const tabClass = (active: boolean) =>
    `min-h-11 px-3 py-2 text-sm border-b-2 -mb-px transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal ${
      active
        ? "border-teal text-teal-deep font-semibold"
        : "border-transparent text-ink-muted hover:text-ink hover:bg-teal-soft/50"
    }`;

  const viewClass = (active: boolean) =>
    `inline-flex min-h-9 items-center px-3 py-1.5 text-sm border rounded-sm transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal ${
      active
        ? "border-teal bg-teal/10 text-teal-deep font-semibold"
        : "border-line/80 text-ink-muted hover:text-ink hover:bg-teal-soft/40"
    }`;

  async function reloadTenantTags() {
    await tagsQuery.refetch();
  }

  useEffect(() => {
    setSearchDraft(query);
  }, [query]);

  useEffect(() => {
    if (tab !== "browse" || searchDraft === query) return;
    const handle = window.setTimeout(() => {
      replaceCatalogParams({
        tab: "browse",
        view,
        q: searchDraft.trim() ? searchDraft : null,
      });
    }, 180);
    return () => window.clearTimeout(handle);
  }, [tab, view, searchDraft, query, replaceCatalogParams]);

  useEffect(() => {
    if (!registration) return;
    registrationRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [registration]);

  function normalizeProductName(value: string): string {
    return value.trim().toLowerCase();
  }

  function findProductByNormalizedName(name: string, excludeId?: string): ReferenceProduct | undefined {
    const key = normalizeProductName(name);
    if (!key) return undefined;
    const pool = [...productOptions, ...products];
    return pool.find(
      (product) => normalizeProductName(product.name) === key && product.id !== excludeId,
    );
  }

  function goProductNext() {
    if (!productNextCursor || listBusy) return;
    setProductPaging({
      sig: productListSig,
      cursor: productNextCursor,
      prev: [...productPrevCursors, productPageCursor],
    });
  }

  function goProductPrev() {
    if (productPrevCursors.length === 0 || listBusy) return;
    const prev = productPrevCursors[productPrevCursors.length - 1] ?? null;
    setProductPaging({
      sig: productListSig,
      cursor: prev,
      prev: productPrevCursors.slice(0, -1),
    });
  }

  function goItemNext() {
    if (!itemNextCursor || listBusy) return;
    setItemPaging({
      sig: itemListSig,
      cursor: itemNextCursor,
      prev: [...itemPrevCursors, itemPageCursor],
    });
  }

  function goItemPrev() {
    if (itemPrevCursors.length === 0 || listBusy) return;
    const prev = itemPrevCursors[itemPrevCursors.length - 1] ?? null;
    setItemPaging({
      sig: itemListSig,
      cursor: prev,
      prev: itemPrevCursors.slice(0, -1),
    });
  }

  async function onCreateProduct(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (createLock.current || createBusy) return;
    setError(null);
    setMessage(null);
    setRegistration(null);
    const formEl = event.currentTarget;
    const form = new FormData(formEl);
    const productName = String(form.get("name"));
    const existing = findProductByNormalizedName(productName);
    if (existing) {
      setError({
        title: "DUPLICATE_REFERENCE_PRODUCT_NAME",
        guidance: cat.duplicateProductNameLocal
          .replace("{name}", existing.name)
          .replace("{code}", existing.code),
      });
      return;
    }
    createLock.current = true;
    setCreateBusy("product");
    const baseUom = String(form.get("base_uom"));
    const customCode = String(form.get("custom_code") || "").trim();
    const body: Record<string, unknown> = {
      name: productName,
      item_class: itemClass,
      base_uom: baseUom,
    };
    const stage = String(form.get("stage_applicability") || "").trim();
    if (stage) body.stage_applicability = stage;
    const characteristics = String(form.get("characteristics") || "").trim();
    if (characteristics) body.characteristics = characteristics;
    const howToApply = String(form.get("how_to_apply") || "").trim();
    if (howToApply) body.how_to_apply = howToApply;
    const warnings = String(form.get("warnings") || "").trim();
    if (warnings) body.warnings = warnings;
    const tags = parseTagsInput(String(form.get("tags") || ""));
    if (tags.length) body.tags = tags;
    if (itemClass === "feed_ingredient") {
      const bulkDensity = String(form.get("bulk_density") || "").trim();
      if (bulkDensity) body.bulk_density = bulkDensity;
    }
    if (itemClass === "medical_product") {
      const activeIngredient = String(form.get("active_ingredient") || "").trim();
      body.medical = {
        requires_vfd: form.get("requires_vfd") === "on",
        withdrawal_days: Number(form.get("withdrawal_days") || 0),
        storage_condition: String(form.get("storage_condition") || "ambient"),
        controlled_schedule: String(form.get("controlled_schedule") || "") || null,
        ...(activeIngredient ? { active_ingredient: activeIngredient } : {}),
      };
    } else if (itemClass === "supervised_supply") {
      const activeIngredient = String(form.get("active_ingredient") || "").trim();
      body.medical = {
        requires_vfd: form.get("requires_vfd") === "on",
        ...(activeIngredient ? { active_ingredient: activeIngredient } : {}),
      };
    }
    try {
      const created = await createProductMutation.mutateAsync(body);
      if (customCode) await saveCustomCode("reference_product", created.id, customCode);
      void productCustomCodes.reload();
      formEl.reset();
      setCreateFormResetKey((k) => k + 1);
      setItemClass("supply");
      setCreateBaseUom("");
      setRegistration({ kind: "product", code: created.code, name: created.name });
      void reloadTenantTags().catch(() => undefined);
      setDetailExtras((prev) => ({ ...prev, [created.id]: created }));
      addProductOption(created);
      setProductPaging({ sig: productListSig, cursor: null, prev: [] });
      void invalidateProducts();
    } catch (err) {
      if (!isAbortError(err)) setError(formatApiError(err));
    } finally {
      createLock.current = false;
      setCreateBusy(null);
    }
  }

  async function onUpdateProduct(event: FormEvent<HTMLFormElement>, product: ReferenceProduct) {
    event.preventDefault();
    setError(null);
    setMessage(null);
    setRegistration(null);
    setBusyProductId(product.id);
    const form = new FormData(event.currentTarget);
    const productName = String(form.get("name"));
    const existing = findProductByNormalizedName(productName, product.id);
    if (existing) {
      setError({
        title: "DUPLICATE_REFERENCE_PRODUCT_NAME",
        guidance: cat.duplicateProductNameLocal
          .replace("{name}", existing.name)
          .replace("{code}", existing.code),
      });
      setBusyProductId(null);
      return;
    }
    const stage = String(form.get("stage_applicability") || "").trim();
    const characteristics = String(form.get("characteristics") || "").trim();
    const howToApply = String(form.get("how_to_apply") || "").trim();
    const warnings = String(form.get("warnings") || "").trim();
    const tags = parseTagsInput(String(form.get("tags") || ""));
    const body: Record<string, unknown> = {
      name: productName,
      clear_stage_applicability: !stage,
      clear_characteristics: !characteristics,
      clear_how_to_apply: !howToApply,
      clear_warnings: !warnings,
      tags,
    };
    if (stage) body.stage_applicability = stage;
    if (characteristics) body.characteristics = characteristics;
    if (howToApply) body.how_to_apply = howToApply;
    if (warnings) body.warnings = warnings;
    if (product.item_class === "feed_ingredient") {
      const bulkDensity = String(form.get("bulk_density") || "").trim();
      if (bulkDensity) body.bulk_density = bulkDensity;
      else body.clear_bulk_density = true;
    }
    if (product.item_class === "medical_product") {
      const activeIngredient = String(form.get("active_ingredient") || "").trim();
      body.medical = {
        requires_vfd: form.get("requires_vfd") === "on",
        withdrawal_days: Number(form.get("withdrawal_days") || 0),
        storage_condition: String(form.get("storage_condition") || "ambient"),
        controlled_schedule: String(form.get("controlled_schedule") || "") || null,
        ...(activeIngredient ? { active_ingredient: activeIngredient } : {}),
      };
    } else if (product.item_class === "supervised_supply") {
      const activeIngredient = String(form.get("active_ingredient") || "").trim();
      body.medical = {
        requires_vfd: form.get("requires_vfd") === "on",
        ...(activeIngredient ? { active_ingredient: activeIngredient } : {}),
      };
    }
    try {
      const updated = await updateProductMutation.mutateAsync({ id: product.id, body });
      setDetailExtras((prev) => ({ ...prev, [updated.id]: updated }));
      setMessage(cat.productUpdated);
      setEditProductId(null);
      await Promise.all([
        invalidateProducts(),
        reloadTenantTags().catch(() => undefined),
      ]);
    } catch (err) {
      setError(formatApiError(err));
    } finally {
      setBusyProductId(null);
    }
  }

  async function onCreateItem(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (createLock.current || createBusy) return;
    setError(null);
    setMessage(null);
    setRegistration(null);
    const formEl = event.currentTarget;
    const form = new FormData(formEl);
    const referenceProductId = String(form.get("reference_product_id"));
    const selectedProduct =
      productById[referenceProductId] ??
      activeProducts.find((p) => p.id === referenceProductId);
    createLock.current = true;
    setCreateBusy("item");
    const body: Record<string, unknown> = {
      reference_product_id: referenceProductId,
    };
    const customCode = String(form.get("custom_code") || "").trim();
    const name = String(form.get("name") || "").trim();
    if (name) body.name = name;
    const presentation = composePresentation(
      String(form.get("presentation_qty") || ""),
      selectedProduct?.base_uom ?? "",
    );
    if (presentation) body.presentation = presentation;
    const supplierSku = String(form.get("supplier_sku") || "").trim();
    if (supplierSku) body.supplier_sku = supplierSku;
    const supplierId = String(form.get("supplier_id") || "").trim();
    if (supplierId) body.supplier_id = supplierId;
    if (selectedProduct?.item_class === "feed_ingredient") {
      const sackWeight = String(form.get("sack_weight") || "").trim();
      if (sackWeight) body.sack_weight = sackWeight;
    }
    try {
      const created = await createItemMutation.mutateAsync(body);
      if (customCode) await saveCustomCode("inventory_item", created.id, customCode);
      void itemCustomCodes.reload();
      formEl.reset();
      setItemReferenceProductId("");
      const product =
        (created.reference_product_id ? productById[created.reference_product_id] : undefined) ??
        selectedProduct;
      const supplier = created.supplier_id ? supplierById[created.supplier_id] : undefined;
      setRegistration({
        kind: "item",
        code: created.code,
        name: created.name,
        productLabel: product ? `${product.code} — ${product.name}` : undefined,
        presentation: created.presentation?.trim() || undefined,
        supplierLabel: supplier ? `${supplier.code} — ${supplier.name}` : undefined,
      });
      setItemPaging({ sig: itemListSig, cursor: null, prev: [] });
      void invalidateItems();
    } catch (err) {
      if (!isAbortError(err)) setError(formatApiError(err));
    } finally {
      createLock.current = false;
      setCreateBusy(null);
    }
  }

  async function onUpdateItem(event: FormEvent<HTMLFormElement>, item: InventoryItem) {
    event.preventDefault();
    setError(null);
    setMessage(null);
    setBusyItemEdit(true);
    const form = new FormData(event.currentTarget);
    const name = String(form.get("name") || "").trim();
    const supplierSku = String(form.get("supplier_sku") || "").trim();
    const body: Record<string, unknown> = {
      clear_supplier_sku: !supplierSku,
    };
    if (name) body.name = name;
    if (supplierSku) body.supplier_sku = supplierSku;
    if (item.item_class === "feed_ingredient") {
      const sackWeight = String(form.get("sack_weight") || "").trim();
      if (sackWeight) body.sack_weight = sackWeight;
      else body.clear_sack_weight = true;
    }
    try {
      await updateItemMutation.mutateAsync({ id: item.id, body });
      setMessage(cat.itemUpdated);
      setEditItem(null);
      await invalidateItems();
    } catch (err) {
      setError(formatApiError(err));
    } finally {
      setBusyItemEdit(false);
    }
  }

  function parseImpact(
    err: unknown,
  ): Record<string, { count: number; entries: { id: string; label: string }[] }> {
    if (!(err instanceof ApiClientError)) return {};
    const raw = err.details.impact;
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) return {};
    const out: Record<string, { count: number; entries: { id: string; label: string }[] }> = {};
    for (const [key, value] of Object.entries(raw as Record<string, unknown>)) {
      if (typeof value === "number" && Number.isFinite(value) && value > 0) {
        out[key] = { count: value, entries: [] };
        continue;
      }
      if (!value || typeof value !== "object" || Array.isArray(value)) continue;
      const bucket = value as { count?: unknown; entries?: unknown };
      const count = typeof bucket.count === "number" ? bucket.count : 0;
      if (count <= 0) continue;
      const entries: { id: string; label: string }[] = [];
      if (Array.isArray(bucket.entries)) {
        for (const entry of bucket.entries) {
          if (!entry || typeof entry !== "object") continue;
          const row = entry as { id?: unknown; label?: unknown };
          if (typeof row.id === "string" && typeof row.label === "string") {
            entries.push({ id: row.id, label: row.label });
          }
        }
      }
      out[key] = { count, entries };
    }
    return out;
  }

  function openCatalogInUse(
    kind: "product" | "item",
    source: ReferenceProduct | InventoryItem,
    err: unknown,
  ) {
    const impact = parseImpact(err);
    // Recover via the repoint dialog — do not show a hard error banner for CATALOG_IN_USE.
    setError(null);
    setRepointError(null);
    setMessage(null);
    setRegistration(null);
    setRepointReplacementId("");
    setRepointFilter("");
    setRepointSearchHits([]);
    setRepointItemOptions([]);
    setRepointListOpen(true);
    setRepointActiveIndex(-1);
    if (kind === "product") {
      setRepoint({ kind: "product", source: source as ReferenceProduct, impact });
      setRepointCandidatesLoading(true);
      void productOptionsQuery
        .refetch()
        .catch(() => undefined)
        .finally(() => setRepointCandidatesLoading(false));
    } else {
      const item = source as InventoryItem;
      setRepoint({ kind: "item", source: item, impact });
      setRepointCandidatesLoading(true);
      void apiFetch<{ items: InventoryItem[] }>("items", {
        searchParams: {
          limit: "200",
          include_inactive: "false",
        },
      })
        .then((data) => setRepointItemOptions(data.items ?? []))
        .catch(() => setRepointItemOptions([]))
        .finally(() => setRepointCandidatesLoading(false));
    }
  }

  useEffect(() => {
    if (!repoint || repoint.kind !== "product") return;
    const needle = deferredRepointFilter.trim();
    if (needle.length < 2) {
      setRepointSearchHits([]);
      return;
    }
    let cancelled = false;
    void apiFetch<{ items: ReferenceProduct[] }>("products", {
      searchParams: {
        limit: "50",
        include_inactive: "false",
        q: needle,
      },
    })
      .then((data) => {
        if (!cancelled) setRepointSearchHits(data.items ?? []);
      })
      .catch(() => {
        if (!cancelled) setRepointSearchHits([]);
      });
    return () => {
      cancelled = true;
    };
  }, [repoint, deferredRepointFilter]);

  async function deleteItem(item: InventoryItem) {
    const label = item.name?.trim() ? `${item.code} — ${item.name}` : item.code;
    if (!window.confirm(cat.confirmDeleteItem.replace("{label}", label))) return;
    setError(null);
    try {
      await deleteCatalogMutation.mutateAsync({ path: `items/${item.id}` });
      setMessage(cat.itemDeleted);
      if (detailItem?.id === item.id) closeDetail();
      await invalidateItems();
    } catch (err) {
      if (err instanceof ApiClientError && err.errorCode === "CATALOG_IN_USE") {
        openCatalogInUse("item", item, err);
        return;
      }
      setError(formatApiError(err));
    }
  }

  async function deleteProduct(product: ReferenceProduct) {
    const label = `${product.code} — ${product.name}`;
    if (!window.confirm(cat.confirmDeleteProduct.replace("{label}", label))) return;
    setBusyProductId(product.id);
    setError(null);
    setRegistration(null);
    try {
      await deleteCatalogMutation.mutateAsync({ path: `products/${product.id}` });
      setMessage(cat.productDeleted);
      setEditProductId(null);
      if (detailProduct?.id === product.id) closeDetail();
      removeProductOption(product.id);
      await invalidateProducts();
    } catch (err) {
      if (err instanceof ApiClientError && err.errorCode === "CATALOG_IN_USE") {
        openCatalogInUse("product", product, err);
        return;
      }
      setError(formatApiError(err));
    } finally {
      setBusyProductId(null);
    }
  }

  const repointCandidates = useMemo(() => {
    if (!repoint) return [] as { id: string; label: string }[];
    // Only filter once the user has typed a real query; a single letter must not empty the select.
    const raw = deferredRepointFilter.trim().toLowerCase();
    const needle = raw.length >= 2 ? raw : "";
    if (repoint.kind === "product") {
      const seen = new Set<string>();
      const out: { id: string; label: string }[] = [];
      for (const product of [...repointSearchHits, ...productOptions, ...products]) {
        if (product.id === repoint.source.id) continue;
        if (seen.has(product.id)) continue;
        seen.add(product.id);
        const haystack = `${product.code} ${product.name}`.toLowerCase();
        if (needle && !haystack.includes(needle)) continue;
        out.push({
          id: product.id,
          label: `${product.code} — ${product.name} (${itemClassLabel(product.item_class, cat)})`,
        });
      }
      return out.sort((a, b) => a.label.localeCompare(b.label));
    }
    const seen = new Set<string>();
    const out: { id: string; label: string }[] = [];
    for (const item of [...repointItemOptions, ...items]) {
      if (item.id === repoint.source.id) continue;
      if (item.item_class !== repoint.source.item_class) continue;
      if (item.base_uom !== repoint.source.base_uom) continue;
      if (seen.has(item.id)) continue;
      seen.add(item.id);
      const label = item.name?.trim() ? `${item.code} — ${item.name}` : item.code;
      if (needle && !label.toLowerCase().includes(needle)) continue;
      out.push({ id: item.id, label });
    }
    return out.sort((a, b) => a.label.localeCompare(b.label));
  }, [
    repoint,
    productOptions,
    products,
    items,
    repointItemOptions,
    repointSearchHits,
    deferredRepointFilter,
    cat,
  ]);

  function pickRepointCandidate(candidate: { id: string; label: string }) {
    setRepointReplacementId(candidate.id);
    setRepointFilter(candidate.label);
    setRepointListOpen(false);
    setRepointActiveIndex(-1);
  }

  function clearRepointPick() {
    setRepointReplacementId("");
    setRepointFilter("");
    setRepointListOpen(true);
    setRepointActiveIndex(-1);
  }

  function onRepointComboboxKeyDown(event: ReactKeyboardEvent<HTMLInputElement>) {
    if (event.key === "Escape") {
      if (repointFilter || repointListOpen) {
        event.preventDefault();
        event.stopPropagation();
        if (repointReplacementId) {
          clearRepointPick();
        } else {
          setRepointFilter("");
          setRepointListOpen(false);
          setRepointActiveIndex(-1);
        }
      }
      return;
    }
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setRepointListOpen(true);
      setRepointActiveIndex((prev) => {
        if (repointCandidates.length === 0) return -1;
        return Math.min(prev + 1, repointCandidates.length - 1);
      });
      return;
    }
    if (event.key === "ArrowUp") {
      event.preventDefault();
      setRepointListOpen(true);
      setRepointActiveIndex((prev) => Math.max(prev - 1, 0));
      return;
    }
    if (event.key === "Enter") {
      if (!repointListOpen || repointActiveIndex < 0) return;
      const candidate = repointCandidates[repointActiveIndex];
      if (!candidate) return;
      event.preventDefault();
      pickRepointCandidate(candidate);
    }
  }

  async function confirmRepointAndDelete() {
    if (!repoint || !repointReplacementId) return;
    setRepointBusy(true);
    setRepointError(null);
    setError(null);
    const sourceSnapshot = repoint;
    const replacementId = repointReplacementId;
    try {
      if (sourceSnapshot.kind === "product") {
        await deleteCatalogMutation.mutateAsync({
          path: `products/${sourceSnapshot.source.id}`,
          searchParams: { replacement_id: replacementId },
        });
        setMessage(cat.productRepointedDeleted);
        setEditProductId(null);
        if (detailProduct?.id === sourceSnapshot.source.id) closeDetail();
        removeProductOption(sourceSnapshot.source.id);
        await Promise.all([
          invalidateProducts(),
          invalidateItems(),
          reloadTenantTags().catch(() => undefined),
        ]);
      } else {
        await deleteCatalogMutation.mutateAsync({
          path: `items/${sourceSnapshot.source.id}`,
          searchParams: { replacement_id: replacementId },
        });
        setMessage(cat.itemRepointedDeleted);
        if (detailItem?.id === sourceSnapshot.source.id) closeDetail();
        await invalidateItems();
      }
      setRepoint(null);
      setRepointReplacementId("");
      setRepointFilter("");
      setRepointSearchHits([]);
      setRepointListOpen(false);
      setRepointActiveIndex(-1);
      setRepointError(null);

      // Book rows keep living under the replacement item — open corrections so
      // operators can review (and reverse) movements that followed the redirect.
      if (sourceSnapshot.kind === "item") {
        const ledgerCount = sourceSnapshot.impact.ledger?.count ?? 0;
        if (ledgerCount > 0) {
          const replacement =
            [...repointItemOptions, ...items].find((row) => row.id === replacementId) ?? null;
          if (replacement?.code) {
            const params = new URLSearchParams({
              item_code: replacement.code,
              repoint_from: sourceSnapshot.source.code,
              repoint_to: replacement.code,
              repoint_count: String(ledgerCount),
            });
            router.push(`/ledger?${params.toString()}`);
          }
        }
      }
    } catch (err) {
      setRepointError(formatApiError(err));
    } finally {
      setRepointBusy(false);
    }
  }

  return (
    <div className="space-y-6 w-full min-w-0">
      <header className="space-y-1.5">
        <ModuleTitle title={cat.title} helpSlug="catalog" />
        <p className="text-ink-muted text-pretty leading-relaxed max-w-prose">{cat.subtitle}</p>
      </header>

      <div className="flex gap-1 border-b border-line" role="tablist" aria-label={cat.title}>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "create"}
          className={tabClass(tab === "create")}
          onClick={() => setTab("create")}
        >
          {cat.tabCreate}
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "browse"}
          className={tabClass(tab === "browse")}
          onClick={() => setTab("browse")}
        >
          {cat.tabBrowse}
        </button>
      </div>

      {error && !repoint ? (
        <div className="flex flex-col gap-2 min-w-0 sm:flex-row sm:items-start sm:justify-between">
          <div className="min-w-0 flex-1">
            <ErrorPanel title={error.title} guidance={error.guidance} />
          </div>
          <button
            type="button"
            aria-label={c.close}
            title={c.close}
            className="inline-flex h-9 w-9 shrink-0 items-center justify-center self-end rounded-sm border border-line/80 bg-surface-raised/70 text-ink-muted transition-colors hover:bg-teal-soft/70 hover:text-ink focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal sm:self-start"
            onClick={() => setError(null)}
          >
            <CloseIcon className="h-4 w-4" />
          </button>
        </div>
      ) : null}

      <DetailDialog
        open={Boolean(repoint)}
        wide
        title={
          repoint?.kind === "product"
            ? cat.repointProductTitle
            : repoint?.kind === "item"
              ? cat.repointItemTitle
              : ""
        }
        onClose={() => {
          if (repointBusy) return;
          setRepoint(null);
          setRepointReplacementId("");
          setRepointFilter("");
          setRepointSearchHits([]);
          setRepointListOpen(false);
          setRepointActiveIndex(-1);
          setRepointError(null);
          setRepointItemOptions([]);
          setRepointCandidatesLoading(false);
        }}
        closeLabel={c.close}
      >
        {repoint ? (
          <div className="space-y-4">
            <p className="text-sm text-ink-muted text-pretty leading-relaxed">
              {repoint.kind === "product" ? cat.repointProductHelp : cat.repointItemHelp}
            </p>
            {repointError ? (
              <ErrorPanel title={repointError.title} guidance={repointError.guidance} />
            ) : null}
            {Object.keys(repoint.impact).length > 0 ? (
              <div className="space-y-3">
                <p className="text-sm font-medium text-ink">{cat.repointImpactHeading}</p>
                {Object.entries(repoint.impact).map(([key, bucket]) => {
                  const template =
                    cat.repointImpact[key as keyof typeof cat.repointImpact] ?? `${key} ({count})`;
                  const remaining = Math.max(0, bucket.count - bucket.entries.length);
                  return (
                    <div key={key} className="space-y-1">
                      <p className="text-sm text-ink">
                        {template.replace("{count}", String(bucket.count))}
                      </p>
                      {bucket.entries.length > 0 ? (
                        <ul className="list-disc pl-5 space-y-0.5 text-sm text-ink-muted">
                          {bucket.entries.map((entry) => (
                            <li key={entry.id}>
                              <span className="code text-ink">{entry.label}</span>
                            </li>
                          ))}
                          {remaining > 0 ? (
                            <li>{cat.repointImpactMore.replace("{count}", String(remaining))}</li>
                          ) : null}
                        </ul>
                      ) : null}
                    </div>
                  );
                })}
              </div>
            ) : null}
            <FormField
              label={repoint.kind === "product" ? cat.repointProductLabel : cat.repointItemLabel}
            >
              <div className="space-y-1.5">
                <input
                  type="search"
                  className="vp-input w-full"
                  value={repointFilter}
                  disabled={repointBusy}
                  autoComplete="off"
                  spellCheck={false}
                  role="combobox"
                  aria-expanded={repointListOpen}
                  aria-controls={repointListboxId}
                  aria-autocomplete="list"
                  aria-activedescendant={
                    repointActiveIndex >= 0 && repointCandidates[repointActiveIndex]
                      ? `${repointListboxId}-${repointActiveIndex}`
                      : undefined
                  }
                  placeholder={
                    repointCandidatesLoading && repointCandidates.length === 0
                      ? cat.repointCandidatesLoading
                      : cat.repointSearchPlaceholder
                  }
                  onChange={(event) => {
                    setRepointFilter(event.target.value);
                    setRepointReplacementId("");
                    setRepointListOpen(true);
                    setRepointActiveIndex(-1);
                  }}
                  onFocus={() => setRepointListOpen(true)}
                  onKeyDown={onRepointComboboxKeyDown}
                />
                {repointReplacementId ? (
                  <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-teal/30 bg-teal-soft/30 px-3 py-2 text-sm">
                    <p className="min-w-0 text-ink text-pretty leading-snug">
                      {repointFilter}
                    </p>
                    <button
                      type="button"
                      className="shrink-0 text-xs underline text-ink-muted hover:text-ink"
                      disabled={repointBusy}
                      onClick={clearRepointPick}
                    >
                      {cat.repointClearSelection}
                    </button>
                  </div>
                ) : null}
                {repointListOpen && !repointReplacementId ? (
                  <div className="border border-line/80 bg-surface-raised shadow-[var(--shadow-soft)]">
                    {repointCandidatesLoading && repointCandidates.length === 0 ? (
                      <p className="px-3 py-2.5 text-sm text-ink-muted">
                        {cat.repointCandidatesLoading}
                      </p>
                    ) : repointCandidates.length === 0 ? (
                      <p className="px-3 py-2.5 text-sm text-ink-muted">
                        {cat.repointNoCandidates}
                      </p>
                    ) : (
                      <ul
                        id={repointListboxId}
                        role="listbox"
                        className="max-h-56 overflow-auto"
                      >
                        {repointCandidates.map((candidate, index) => {
                          const isActive = index === repointActiveIndex;
                          return (
                            <li
                              key={candidate.id}
                              id={`${repointListboxId}-${index}`}
                              role="option"
                              aria-selected={isActive}
                            >
                              <button
                                type="button"
                                disabled={repointBusy}
                                onMouseEnter={() => setRepointActiveIndex(index)}
                                onMouseDown={(event) => event.preventDefault()}
                                onClick={() => pickRepointCandidate(candidate)}
                                className={`w-full text-left px-3 py-2 text-sm border-b border-line/70 last:border-0 ${
                                  isActive ? "bg-teal-soft/70" : "hover:bg-teal-soft/60"
                                }`}
                              >
                                <span className="code text-ink">{candidate.label}</span>
                              </button>
                            </li>
                          );
                        })}
                      </ul>
                    )}
                  </div>
                ) : null}
              </div>
            </FormField>
            <div className="flex flex-wrap items-center justify-end gap-2">
              <button
                type="button"
                className="vp-btn-secondary"
                disabled={repointBusy}
                onClick={() => {
                  setRepoint(null);
                  setRepointReplacementId("");
                  setRepointFilter("");
                  setRepointSearchHits([]);
                  setRepointListOpen(false);
                  setRepointActiveIndex(-1);
                  setRepointError(null);
                  setRepointItemOptions([]);
                  setRepointCandidatesLoading(false);
                }}
              >
                {cat.repointCancel}
              </button>
              <button
                type="button"
                className="vp-btn-primary"
                disabled={
                  repointBusy ||
                  repointCandidatesLoading ||
                  !repointReplacementId
                }
                onClick={() => void confirmRepointAndDelete()}
              >
                {cat.repointConfirm}
              </button>
            </div>
          </div>
        ) : null}
      </DetailDialog>
      {registration ? (
        <div ref={registrationRef} role="status" className="vp-panel space-y-2">
          <p className="font-semibold tracking-tight vp-success">
            {registration.kind === "product" ? cat.productCreated : cat.itemCreated}
          </p>
          <ul className="space-y-1 text-sm text-ink">
            <li>
              <span className="text-ink-muted">{c.code}: </span>
              <span className="code">{registration.code}</span>
            </li>
            <li>
              <span className="text-ink-muted">{c.name}: </span>
              {registration.name}
            </li>
            {registration.kind === "item" && registration.productLabel ? (
              <li>
                <span className="text-ink-muted">{cat.referenceProduct}: </span>
                {registration.productLabel}
              </li>
            ) : null}
            {registration.kind === "item" && registration.presentation ? (
              <li>
                <span className="text-ink-muted">{cat.presentation}: </span>
                <span className="code">{registration.presentation}</span>
              </li>
            ) : null}
            {registration.kind === "item" && registration.supplierLabel ? (
              <li>
                <span className="text-ink-muted">{cat.supplier}: </span>
                {registration.supplierLabel}
              </li>
            ) : null}
          </ul>
        </div>
      ) : null}
      {message ? <p className="vp-success text-sm font-semibold tracking-tight">{message}</p> : null}

      {tab === "create" ? (
      <div className="space-y-8" role="tabpanel">
      <p
        className="inline-flex flex-wrap items-center gap-x-2 gap-y-1 rounded-sm border border-teal/40 bg-teal-soft/70 px-3 py-2 text-sm text-ink tabular-nums"
        aria-live="polite"
      >
        {cat.activeCatalogSummary
          .replace("{products}", String(activeProductCount))
          .replace("{items}", String(activeItemCount))}
      </p>

      <form onSubmit={(event) => void onCreateProduct(event)} className="space-y-5 vp-panel">
        <div className="space-y-1.5">
          <p className="font-semibold tracking-tight text-balance">{cat.createProduct}</p>
          <p className="text-sm text-ink-muted text-pretty leading-relaxed max-w-prose">
            {cat.createProductHelp}
          </p>
        </div>
        <div className="grid sm:grid-cols-2 gap-4">
          <CustomCodeField />
          <FormField label={c.name} description={cat.productNameHelp}>
            <input
              name="name"
              required
              maxLength={128}
              pattern=".*\S.*"
              placeholder={c.name}
              className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
            />
          </FormField>
          <FormField label={cat.classColumn} description={cat.itemClassHelp}>
            <Select
              value={itemClass}
              onChange={(e) => setItemClass(e.target.value)}
              className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
            >
              <option value="supply">{cat.itemClassSupply}</option>
              <option value="feed_ingredient">{cat.itemClassFeedIngredient}</option>
              <option value="supervised_supply">{cat.itemClassSupervisedSupply}</option>
              <option value="medical_product">{cat.itemClassMedicalProduct}</option>
            </Select>
          </FormField>
          <FormField label={cat.baseUomPlaceholder} description={cat.baseUomHelp}>
            <Select
              name="base_uom"
              required
              value={createBaseUom}
              onChange={(event) => setCreateBaseUom(event.target.value)}
              disabled={units.length === 0}
              className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm disabled:opacity-60"
            >
              <option value="">{units.length === 0 ? cat.baseUomEmptyOption : c.select}</option>
              {units.map((unit) => (
                <option key={unit.code} value={unit.code}>
                  {unit.code} ({unit.type_code}) — {unit.name}
                </option>
              ))}
            </Select>
            {units.length === 0 ? (
              <p className="text-sm text-ink-muted">
                {cat.baseUomEmptyHint}{" "}
                <Link href="/admin/uom" className="text-teal underline underline-offset-2">
                  {cat.baseUomManageLink}
                </Link>
              </p>
            ) : null}
          </FormField>
          <FormField label={cat.stageApplicability} description={cat.stageApplicabilityHelp}>
            <Select name="stage_applicability" className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm" defaultValue="">
              <option value="">{c.optional}</option>
              {stages.map((stage) => (
                <option key={stage.id} value={stage.code}>
                  {stageLabel(stage, locale)}
                </option>
              ))}
            </Select>
            {hasTenantAdmin(auth) ? (
              <p className="text-sm text-ink-muted">
                <Link href="/admin/production-stages" className="text-teal underline underline-offset-2">
                  {cat.stageManageLink}
                </Link>
              </p>
            ) : null}
          </FormField>
          <div className="sm:col-span-2">
            <ProductTagsField
              key={`create-tags-${createFormResetKey}`}
              label={cat.tags}
              description={cat.tagsHelp}
              placeholder={cat.tagsPlaceholder}
              existingTagsLabel={cat.existingTagsLabel}
              tenantTags={tenantTags}
            />
          </div>
          <div className="sm:col-span-2">
            <FormField label={cat.characteristics} description={cat.characteristicsHelp}>
              <textarea
                name="characteristics"
                rows={3}
                maxLength={2000}
                placeholder={cat.characteristics}
                className="vp-input w-full min-h-20 px-2.5 py-2 text-base sm:text-sm resize-y"
              />
            </FormField>
          </div>
          <div className="sm:col-span-2">
            <FormField label={cat.howToApply} description={cat.howToApplyHelp}>
              <textarea
                name="how_to_apply"
                rows={3}
                maxLength={2000}
                placeholder={cat.howToApply}
                className="vp-input w-full min-h-20 px-2.5 py-2 text-base sm:text-sm resize-y"
              />
            </FormField>
          </div>
          <div className="sm:col-span-2">
            <FormField label={cat.warnings} description={cat.warningsHelp}>
              <textarea
                name="warnings"
                rows={3}
                maxLength={2000}
                placeholder={cat.warnings}
                className="vp-input w-full min-h-20 px-2.5 py-2 text-base sm:text-sm resize-y"
              />
            </FormField>
          </div>
        </div>
        {itemClass === "feed_ingredient" ? (
          <div className="grid sm:grid-cols-2 gap-4 border-t border-line pt-4">
            <FormField label={cat.bulkDensity} description={cat.bulkDensityHelp}>
              <input
                name="bulk_density"
                type="number"
                step="any"
                min="0"
                placeholder="0.62"
                className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
              />
            </FormField>
          </div>
        ) : null}
        {itemClass === "supervised_supply" ? (
          <div className="grid sm:grid-cols-2 gap-4 border-t border-line pt-4">
            <p className="sm:col-span-2 text-sm text-ink-muted">{cat.supervisedSupplyHelp}</p>
            <FormField label={cat.activeIngredient} description={cat.activeIngredientEncouragedHelp}>
              <input
                name="active_ingredient"
                placeholder={cat.activeIngredient}
                className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
              />
            </FormField>
            <FormField label={cat.requiresVfd} description={cat.requiresVfdHelp}>
              <label className="flex min-h-11 items-center gap-2 rounded-sm border border-line/80 bg-surface-raised/40 px-2.5 py-2 text-sm text-ink">
                <input name="requires_vfd" type="checkbox" className="h-4 w-4 accent-[var(--teal)]" />{" "}
                {cat.requiresVfd}
              </label>
            </FormField>
          </div>
        ) : null}
        {itemClass === "medical_product" ? (
          <div className="grid sm:grid-cols-2 gap-4 border-t border-line pt-4">
            <FormField label={cat.activeIngredient} description={cat.activeIngredientHelp}>
              <input
                name="active_ingredient"
                placeholder={cat.activeIngredient}
                className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
              />
            </FormField>
            <FormField label={cat.requiresVfd} description={cat.requiresVfdHelp}>
              <label className="flex min-h-11 items-center gap-2 rounded-sm border border-line/80 bg-surface-raised/40 px-2.5 py-2 text-sm text-ink">
                <input name="requires_vfd" type="checkbox" className="h-4 w-4 accent-[var(--teal)]" />{" "}
                {cat.requiresVfd}
              </label>
            </FormField>
            <FormField label={cat.withdrawalDays} description={cat.withdrawalDaysHelp}>
              <input
                name="withdrawal_days"
                type="number"
                min={0}
                defaultValue={0}
                className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
              />
            </FormField>
            <FormField label={cat.storageCondition} description={cat.storageConditionHelp}>
              <Select keepOrder name="storage_condition" className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm" defaultValue="ambient">
                <option value="ambient">{cat.storageAmbient}</option>
                <option value="refrigerated">{cat.storageRefrigerated}</option>
                <option value="frozen">{cat.storageFrozen}</option>
              </Select>
            </FormField>
            <FormField label={cat.controlledScheduleOptional} description={cat.controlledScheduleHelp}>
              <input
                name="controlled_schedule"
                placeholder={cat.controlledScheduleOptional}
                className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
              />
            </FormField>
          </div>
        ) : null}
        <button
          type="submit"
          disabled={units.length === 0 || createBusy !== null}
          aria-busy={createBusy === "product" || undefined}
          className="vp-btn-primary px-4 py-2.5 min-h-11 disabled:opacity-60"
        >
          {createBusy === "product" ? c.saving : cat.createProductButton}
        </button>
      </form>

      {activeProductCount === 0 ? (
        <div className="space-y-1.5 rounded border border-dashed border-line bg-surface-raised/40 px-[1.15rem] py-[1.1rem]">
          <p className="font-semibold tracking-tight text-balance text-ink-muted">{cat.createItem}</p>
          <p className="text-sm text-ink-muted text-pretty leading-relaxed max-w-prose">
            {cat.createItemNeedsProduct}
          </p>
        </div>
      ) : (
      <form onSubmit={(event) => void onCreateItem(event)} className="space-y-5 vp-panel">
        <div className="space-y-1.5">
          <p className="font-semibold tracking-tight text-balance">{cat.createItem}</p>
          <p className="text-sm text-ink-muted text-pretty leading-relaxed max-w-prose">
            {cat.createItemHelp}
          </p>
        </div>
        <div className="grid sm:grid-cols-2 gap-4">
          <FormField label={cat.referenceProduct} description={cat.referenceProductHelp}>
            <Select
              name="reference_product_id"
              required
              value={itemReferenceProductId}
              onChange={(event) => setItemReferenceProductId(event.target.value)}
              className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
            >
              <option value="">{c.select}</option>
              {activeProducts.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.code} — {p.name}
                </option>
              ))}
            </Select>
          </FormField>
          <PresentationQuantityField
            key={itemReferenceProductId || "none"}
            label={cat.presentation}
            description={cat.presentationHelp}
            uomSymbol={productById[itemReferenceProductId]?.base_uom ?? ""}
            placeholder={cat.presentationPlaceholder}
          />
          <FormField label={cat.supplier} description={cat.supplierHelp}>
            <Select name="supplier_id" className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm" defaultValue="">
              <option value="">{cat.supplierOptional}</option>
              {suppliers.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.code} — {s.name}
                </option>
              ))}
            </Select>
            {suppliers.length === 0 ? (
              <p className="text-sm text-ink-muted">
                {cat.noSuppliersHint}{" "}
                <Link href="/suppliers" className="text-teal underline underline-offset-2">
                  {cat.registerSuppliersLink}
                </Link>
              </p>
            ) : null}
          </FormField>
          <FormField label={cat.supplierSku} description={cat.supplierSkuHelp}>
            <input
              name="supplier_sku"
              maxLength={64}
              placeholder={cat.supplierSku}
              className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
            />
          </FormField>
          {productById[itemReferenceProductId]?.item_class === "feed_ingredient" ? (
            <FormField
              label={`${cat.sackWeight}${productById[itemReferenceProductId]?.base_uom ? ` (${productById[itemReferenceProductId].base_uom})` : ""}`}
              description={cat.sackWeightHelp}
            >
              <input
                name="sack_weight"
                type="number"
                step="any"
                min="0"
                placeholder="40"
                className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
              />
            </FormField>
          ) : null}
          <CustomCodeField />
        </div>
        <button
          type="submit"
          disabled={createBusy !== null}
          aria-busy={createBusy === "item" || undefined}
          className="vp-btn-primary px-4 py-2.5 min-h-11 disabled:opacity-60"
        >
          {createBusy === "item" ? c.saving : cat.createItemButton}
        </button>
      </form>
      )}
      </div>
      ) : (
      <div className="space-y-5" role="tabpanel">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div
          role="group"
          aria-label={cat.viewLabel}
          className="inline-flex flex-wrap gap-1.5"
        >
          <button
            type="button"
            aria-pressed={view === "products"}
            className={viewClass(view === "products")}
            onClick={() => setView("products")}
          >
            {cat.viewProducts}
          </button>
          <button
            type="button"
            aria-pressed={view === "items"}
            className={viewClass(view === "items")}
            onClick={() => setView("items")}
          >
            {cat.viewItems}
          </button>
        </div>
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
          <input
            type="search"
            value={searchDraft}
            aria-label={cat.catalogSearchLabel}
            placeholder={cat.catalogSearchPlaceholder}
            onChange={(event) => setSearchDraft(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Escape" && searchDraft) {
                setSearchDraft("");
                replaceCatalogParams({ tab: "browse", view, q: null });
              }
            }}
            className="vp-input min-h-10 w-full sm:w-56 px-2.5 py-1.5 text-sm"
          />
          <div className="flex items-center gap-1.5">
            <Select
              aria-label={cat.tagFilterLabel}
              value={tagFilter}
              onChange={(event) =>
                replaceCatalogParams({
                  tab: "browse",
                  view,
                  tag: event.target.value || null,
                })
              }
              className="vp-input min-h-10 px-2.5 py-1.5 text-sm"
            >
              <option value="">{cat.allTags}</option>
              {(tagFilter && !tenantTags.includes(tagFilter)
                ? [tagFilter, ...tenantTags]
                : tenantTags
              ).map((tag) => (
                <option key={tag} value={tag}>
                  {tag}
                </option>
              ))}
            </Select>
            {tagFilter ? (
              <button
                type="button"
                className="vp-btn-secondary min-h-10 px-2.5 py-1.5 text-xs shrink-0"
                aria-label={cat.clearTagFilter}
                onClick={() => replaceCatalogParams({ tab: "browse", view, tag: null })}
              >
                {cat.clearTagFilter}
              </button>
            ) : null}
          </div>
        </div>
      </div>
      {queryNorm || tagFilter ? (
        <p className="text-sm text-ink-muted text-pretty max-w-prose">
          {[
            queryNorm ? cat.browseFilterHint.replace("{q}", query.trim()) : null,
            tagFilter ? cat.browseTagFilterHint.replace("{tag}", tagFilter) : null,
          ]
            .filter(Boolean)
            .join(" ")}
        </p>
      ) : null}

      {view === "products" ? (
      <PrefsTablePanel
        title={cat.productsHeading}
        prefs={productPrefs}
        prefsLabels={tablePrefsLabels}
        aria-busy={listBusy || undefined}
        refresh={{
          label: t.common.refresh,
          busyLabel: t.common.refreshing,
          busy: listBusy,
          onClick: () =>
            void productsQuery.refetch(),
        }}
      >
        {products.length === 0 && (queryNorm || tagFilter) && !listBusy ? (
          <p className="text-sm text-ink-muted text-pretty">{cat.noProductMatches}</p>
        ) : null}
        {products.length === 0 && !queryNorm && !tagFilter && !listBusy ? (
          <div className="space-y-3 py-1">
            <p className="text-sm text-ink-muted text-pretty leading-relaxed max-w-prose">
              {cat.emptyProducts}
            </p>
            <button
              type="button"
              className="vp-btn-primary px-4 py-2.5 min-h-11"
              onClick={() => setTab("create")}
            >
              {cat.emptyProductsCta}
            </button>
          </div>
        ) : products.length > 0 || listBusy ? (
        <PrefsTable
          prefs={productPrefs}
          rows={sortedProducts}
          getRowKey={(product) => product.id}
          loading={listBusy && products.length === 0}
          loadingLabel={<p className="text-sm text-ink-muted">{t.common.refreshing}</p>}
          renderCell={() => null}
          renderBody={({ columns, rows }) =>
            rows.map((product) => {
                const showEdit = editProductId === product.id;
                const rowBusy = busyProductId === product.id;
                const colSpan = columns.length;
                return (
                  <Fragment key={product.id}>
                    <tr className="vp-prefs-row align-top">
                      {columns.map((col) => {
                        if (col.id === "name") {
                          return (
                            <td key={col.id} className="vp-prefs-td min-w-0 max-w-[18rem] sm:max-w-[24rem]">
                              <button
                                type="button"
                                className="text-left font-medium text-teal hover:underline underline-offset-2 break-words"
                                aria-label={cat.openProductDetail.replace("{name}", product.name)}
                                onClick={() => openDetail({ kind: "product", id: product.id })}
                              >
                                {product.name}
                              </button>
                              {!product.is_active ? (
                                <span className="ml-2 text-xs font-semibold uppercase tracking-wide text-block">
                                  {cat.productInactiveBadge}
                                </span>
                              ) : null}
                              {product.tags && product.tags.length > 0 ? (
                                <div className="flex flex-wrap gap-1 mt-1">
                                  {product.tags.map((tag) => (
                                    <button
                                      key={tag}
                                      type="button"
                                      className="rounded-sm border border-line bg-surface-raised/70 px-1.5 py-0.5 text-[11px] text-ink-muted hover:border-teal/50 hover:text-teal"
                                      aria-label={cat.filterByTag.replace("{tag}", tag)}
                                      onClick={(event) => {
                                        event.stopPropagation();
                                        replaceCatalogParams({
                                          tab: "browse",
                                          view: "products",
                                          q: null,
                                          tag,
                                        });
                                      }}
                                    >
                                      {tag}
                                    </button>
                                  ))}
                                </div>
                              ) : null}
                              {product.characteristics || product.how_to_apply || product.warnings ? (
                                <p className="text-xs text-ink-muted mt-0.5">
                                  {[
                                    product.characteristics ? cat.characteristics : null,
                                    product.how_to_apply ? cat.howToApply : null,
                                    product.warnings ? cat.warnings : null,
                                  ]
                                    .filter(Boolean)
                                    .join(" · ")}
                                </p>
                              ) : null}
                            </td>
                          );
                        }
                        if (col.id === "code") {
                          return (
                            <td key={col.id} className="vp-prefs-td">
                              <button
                                type="button"
                                className="code text-xs text-teal hover:underline underline-offset-2"
                                aria-label={cat.openProductDetail.replace("{name}", product.code)}
                                onClick={() => openDetail({ kind: "product", id: product.id })}
                              >
                                {product.code}
                              </button>
                              {productCustomCodes.codes[product.id] ? (
                                <span className="mt-0.5 block text-xs text-ink-muted break-words">
                                  {productCustomCodes.codes[product.id]}
                                </span>
                              ) : null}
                            </td>
                          );
                        }
                        if (col.id === "item_class") {
                          return (
                            <td key={col.id} className="vp-prefs-td text-ink-muted">
                              {itemClassLabel(product.item_class, cat)}
                            </td>
                          );
                        }
                        if (col.id === "base_uom") {
                          return (
                            <td key={col.id} className="vp-prefs-td code text-xs">
                              {product.base_uom}
                            </td>
                          );
                        }
                        if (col.id === "stage") {
                          return (
                            <td key={col.id} className="vp-prefs-td text-ink-muted">
                              {stageLabelForCode(product.stage_applicability, stages, locale) || "—"}
                            </td>
                          );
                        }
                        if (col.id === "tags") {
                          const tags = product.tags ?? [];
                          return (
                            <td key={col.id} className="vp-prefs-td">
                              {tags.length > 0 ? (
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
                              ) : (
                                <span className="text-ink-muted">—</span>
                              )}
                            </td>
                          );
                        }
                        if (col.id === "status") {
                          return (
                            <td key={col.id} className="vp-prefs-td text-xs text-ink-muted">
                              {product.is_active ? cat.productActiveOn : cat.productActiveOff}
                            </td>
                          );
                        }
                        if (col.id === "updated") {
                          return (
                            <td key={col.id} className="vp-prefs-td text-xs text-ink-muted whitespace-nowrap tabular-nums">
                              {formatUpdatedAt(product, locale)}
                            </td>
                          );
                        }
                        if (col.id === "actions") {
                          return (
                            <td key={col.id} className="vp-prefs-td">
                              <div className="flex flex-wrap items-center justify-end gap-2">
                                <button
                                  type="button"
                                  className={`inline-flex h-9 w-9 items-center justify-center rounded-sm border text-ink transition-colors disabled:opacity-40 ${
                                    showEdit
                                      ? "border-teal bg-teal/10 text-teal-deep"
                                      : "border-line/80 bg-surface-raised/70 hover:bg-teal-soft/70"
                                  }`}
                                  aria-expanded={showEdit}
                                  aria-label={cat.productActionEdit}
                                  title={cat.productActionEdit}
                                  disabled={rowBusy}
                                  onClick={() => setEditProductId(showEdit ? null : product.id)}
                                >
                                  <PencilIcon className="h-4 w-4" />
                                </button>
                                <button
                                  type="button"
                                  className="inline-flex h-9 w-9 items-center justify-center rounded-sm border border-line/80 bg-surface-raised/70 text-ink transition-colors hover:bg-warn-soft/80 disabled:opacity-50"
                                  aria-label={cat.productActionDelete}
                                  title={cat.productActionDelete}
                                  disabled={rowBusy}
                                  onClick={() => void deleteProduct(product)}
                                >
                                  <TrashIcon className="h-4 w-4" />
                                </button>
                              </div>
                            </td>
                          );
                        }
                        return <td key={col.id} className="vp-prefs-td" />;
                      })}
                    </tr>
                    {showEdit ? (
                      <tr className="align-top bg-surface-sunken/55">
                        <td colSpan={colSpan} className="px-3 py-3">
                          <div className="rounded border border-line/90 bg-surface-raised/60 p-3.5 space-y-3">
                            <p className="font-semibold tracking-tight text-sm">{cat.productEdit}</p>
                            {!product.is_active ? (
                              <p className="text-sm text-ink-muted">{cat.productInactiveEditHint}</p>
                            ) : null}
                            <form
                              onSubmit={(event) => void onUpdateProduct(event, product)}
                              className="grid sm:grid-cols-2 gap-3"
                            >
                              <FormField label={c.name} description={cat.productNameHelp}>
                                <input
                                  name="name"
                                  required
                                  defaultValue={product.name}
                                  className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
                                />
                              </FormField>
                              <FormField
                                label={cat.classColumn}
                                description={cat.itemClassImmutableHelp}
                              >
                                <input
                                  value={itemClassLabel(product.item_class, cat)}
                                  readOnly
                                  disabled
                                  className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm disabled:opacity-60"
                                  aria-readonly="true"
                                />
                              </FormField>
                              <FormField
                                label={cat.stageApplicability}
                                description={cat.stageApplicabilityHelp}
                              >
                                <Select
                                  name="stage_applicability"
                                  className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
                                  defaultValue={product.stage_applicability ?? ""}
                                >
                                  <option value="">{c.optional}</option>
                                  {stages.map((stage) => (
                                    <option key={stage.id} value={stage.code}>
                                      {stageLabel(stage, locale)}
                                    </option>
                                  ))}
                                  {product.stage_applicability &&
                                  !stages.some((stage) => stage.code === product.stage_applicability) ? (
                                    <option value={product.stage_applicability}>
                                      {product.stage_applicability}
                                    </option>
                                  ) : null}
                                </Select>
                              </FormField>
                              <div className="sm:col-span-2">
                                <ProductTagsField
                                  key={`edit-tags-${product.id}:${(product.tags ?? []).join(",")}`}
                                  label={cat.tags}
                                  description={cat.tagsHelp}
                                  placeholder={cat.tagsPlaceholder}
                                  existingTagsLabel={cat.existingTagsLabel}
                                  defaultValue={(product.tags ?? []).join(", ")}
                                  tenantTags={tenantTags}
                                />
                              </div>
                              <div className="sm:col-span-2">
                                <FormField
                                  label={cat.characteristics}
                                  description={cat.characteristicsHelp}
                                >
                                  <textarea
                                    name="characteristics"
                                    rows={3}
                                    maxLength={2000}
                                    defaultValue={product.characteristics ?? ""}
                                    className="vp-input w-full min-h-20 px-2.5 py-2 text-base sm:text-sm resize-y"
                                  />
                                </FormField>
                              </div>
                              <div className="sm:col-span-2">
                                <FormField label={cat.howToApply} description={cat.howToApplyHelp}>
                                  <textarea
                                    name="how_to_apply"
                                    rows={3}
                                    maxLength={2000}
                                    defaultValue={product.how_to_apply ?? ""}
                                    className="vp-input w-full min-h-20 px-2.5 py-2 text-base sm:text-sm resize-y"
                                  />
                                </FormField>
                              </div>
                              <div className="sm:col-span-2">
                                <FormField label={cat.warnings} description={cat.warningsHelp}>
                                  <textarea
                                    name="warnings"
                                    rows={3}
                                    maxLength={2000}
                                    defaultValue={product.warnings ?? ""}
                                    className="vp-input w-full min-h-20 px-2.5 py-2 text-base sm:text-sm resize-y"
                                  />
                                </FormField>
                              </div>
                              {product.item_class === "feed_ingredient" ? (
                                <FormField label={cat.bulkDensity} description={cat.bulkDensityHelp}>
                                  <input
                                    name="bulk_density"
                                    type="number"
                                    step="any"
                                    min="0"
                                    defaultValue={product.bulk_density ?? ""}
                                    placeholder={cat.clearBlankHint}
                                    className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
                                  />
                                </FormField>
                              ) : null}
                              {product.item_class === "supervised_supply" ? (
                                <>
                                  <p className="sm:col-span-2 text-sm text-ink-muted">
                                    {cat.supervisedSupplyHelp}
                                  </p>
                                  <FormField
                                    label={cat.activeIngredient}
                                    description={cat.activeIngredientEncouragedHelp}
                                  >
                                    <input
                                      name="active_ingredient"
                                      defaultValue={product.medical?.active_ingredient ?? ""}
                                      className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
                                    />
                                  </FormField>
                                  <FormField label={cat.requiresVfd} description={cat.requiresVfdHelp}>
                                    <label className="flex min-h-11 items-center gap-2 rounded-sm border border-line/80 bg-surface-raised/40 px-2.5 py-2 text-sm text-ink">
                                      <input
                                        name="requires_vfd"
                                        type="checkbox"
                                        className="h-4 w-4 accent-[var(--teal)]"
                                        defaultChecked={Boolean(product.medical?.requires_vfd)}
                                      />{" "}
                                      {cat.requiresVfd}
                                    </label>
                                  </FormField>
                                </>
                              ) : null}
                              {product.item_class === "medical_product" ? (
                                <>
                                  <FormField
                                    label={cat.activeIngredient}
                                    description={cat.activeIngredientHelp}
                                  >
                                    <input
                                      name="active_ingredient"
                                      defaultValue={product.medical?.active_ingredient ?? ""}
                                      className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
                                    />
                                  </FormField>
                                  <FormField label={cat.requiresVfd} description={cat.requiresVfdHelp}>
                                    <label className="flex min-h-11 items-center gap-2 rounded-sm border border-line/80 bg-surface-raised/40 px-2.5 py-2 text-sm text-ink">
                                      <input
                                        name="requires_vfd"
                                        type="checkbox"
                                        className="h-4 w-4 accent-[var(--teal)]"
                                        defaultChecked={Boolean(product.medical?.requires_vfd)}
                                      />{" "}
                                      {cat.requiresVfd}
                                    </label>
                                  </FormField>
                                  <FormField
                                    label={cat.withdrawalDays}
                                    description={cat.withdrawalDaysHelp}
                                  >
                                    <input
                                      name="withdrawal_days"
                                      type="number"
                                      min={0}
                                      defaultValue={product.medical?.withdrawal_days ?? 0}
                                      className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
                                    />
                                  </FormField>
                                  <FormField
                                    label={cat.storageCondition}
                                    description={cat.storageConditionHelp}
                                  >
                                    <Select keepOrder
                                      name="storage_condition"
                                      className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
                                      defaultValue={product.medical?.storage_condition ?? "ambient"}
                                    >
                                      <option value="ambient">{cat.storageAmbient}</option>
                                      <option value="refrigerated">{cat.storageRefrigerated}</option>
                                      <option value="frozen">{cat.storageFrozen}</option>
                                    </Select>
                                  </FormField>
                                  <FormField
                                    label={cat.controlledScheduleOptional}
                                    description={cat.controlledScheduleHelp}
                                  >
                                    <input
                                      name="controlled_schedule"
                                      defaultValue={product.medical?.controlled_schedule ?? ""}
                                      className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
                                    />
                                  </FormField>
                                </>
                              ) : null}
                              <div className="sm:col-span-2">
                                <button
                                  type="submit"
                                  disabled={rowBusy}
                                  aria-busy={rowBusy || undefined}
                                  className="vp-btn-primary px-4 py-2.5 min-h-11 text-sm disabled:opacity-40"
                                >
                                  {rowBusy ? c.saving : cat.productEdit}
                                </button>
                              </div>
                            </form>
                          </div>
                        </td>
                      </tr>
                    ) : null}
                  </Fragment>
                );
            })
          }
        />
        ) : null}
        {products.length > 0 || productPrevCursors.length > 0 || productNextCursor ? (
          <TablePagination
            mode="cursor"
            labels={tablePaginationLabels}
            count={products.length}
            hasPrevious={productPrevCursors.length > 0}
            hasNext={Boolean(productNextCursor)}
            onPrevious={goProductPrev}
            onNext={goProductNext}
            busy={listBusy}
          />
        ) : null}
      </PrefsTablePanel>
      ) : (
      <PrefsTablePanel
        title={cat.itemsHeading}
        prefs={itemPrefs}
        prefsLabels={tablePrefsLabels}
        aria-busy={listBusy || undefined}
        refresh={{
          label: t.common.refresh,
          busyLabel: t.common.refreshing,
          busy: listBusy,
          onClick: () =>
            void itemsQuery.refetch(),
        }}
      >
        {items.length === 0 && (queryNorm || tagFilter) && !listBusy ? (
          <p className="text-sm text-ink-muted text-pretty">{cat.noItemMatches}</p>
        ) : null}
        {items.length === 0 && !queryNorm && !tagFilter && !listBusy ? (
          <div className="space-y-3 py-1">
            <p className="text-sm text-ink-muted text-pretty leading-relaxed max-w-prose">
              {activeProductCount === 0 ? cat.emptyItemsNeedsProduct : cat.emptyItems}
            </p>
            <button
              type="button"
              className="vp-btn-primary px-4 py-2.5 min-h-11"
              onClick={() => setTab("create")}
            >
              {activeProductCount === 0 ? cat.emptyProductsCta : cat.emptyItemsCta}
            </button>
          </div>
        ) : items.length > 0 || listBusy ? (
        <PrefsTable
          prefs={itemPrefs}
          rows={sortedItems}
          getRowKey={(item) => item.id}
          loading={listBusy && items.length === 0}
          loadingLabel={<p className="text-sm text-ink-muted">{t.common.refreshing}</p>}
          renderCell={() => null}
          renderBody={({ columns, rows }) =>
            rows.map((item) => {
                const product = item.reference_product_id
                  ? productById[item.reference_product_id]
                  : null;
                const supplier = item.supplier_id ? supplierById[item.supplier_id] : null;
                const presentation = item.presentation?.trim() || null;
                return (
                  <tr key={item.id} className="vp-prefs-row align-top">
                    {columns.map((col) => {
                      if (col.id === "code") {
                        return (
                          <td key={col.id} className="vp-prefs-td min-w-0 max-w-[16rem] sm:max-w-[22rem]">
                            <button
                              type="button"
                              className="code text-xs text-teal hover:underline underline-offset-2 text-left break-all"
                              aria-label={cat.openItemDetail.replace("{code}", item.code)}
                              onClick={() => openDetail({ kind: "item", id: item.id })}
                            >
                              {item.code}
                            </button>
                            {item.name ? (
                              <button
                                type="button"
                                className="block text-xs text-teal hover:underline underline-offset-2 text-left mt-0.5 break-words"
                                aria-label={cat.openItemDetail.replace("{code}", item.name)}
                                onClick={() => openDetail({ kind: "item", id: item.id })}
                              >
                                {item.name}
                              </button>
                            ) : null}
                            {itemCustomCodes.codes[item.id] ? (
                              <span className="mt-0.5 block text-xs text-ink-muted break-words">
                                {itemCustomCodes.codes[item.id]}
                              </span>
                            ) : null}
                            {(() => {
                              const itemTags = item.tags?.length ? item.tags : (product?.tags ?? []);
                              if (itemTags.length === 0) return null;
                              return (
                                <div className="flex flex-wrap gap-1 mt-1">
                                  {itemTags.map((tag) => (
                                    <button
                                      key={tag}
                                      type="button"
                                      className="rounded-sm border border-line bg-surface-raised/70 px-1.5 py-0.5 text-[11px] text-ink-muted hover:border-teal/50 hover:text-teal"
                                      aria-label={cat.filterByTag.replace("{tag}", tag)}
                                      onClick={(event) => {
                                        event.stopPropagation();
                                        replaceCatalogParams({
                                          tab: "browse",
                                          view: "items",
                                          q: null,
                                          tag,
                                        });
                                      }}
                                    >
                                      {tag}
                                    </button>
                                  ))}
                                </div>
                              );
                            })()}
                            <AuditStamp
                              author={item.author_display_name || item.author_email}
                              createdAt={item.created_at}
                            />
                          </td>
                        );
                      }
                      if (col.id === "tags") {
                        const itemTags = item.tags?.length ? item.tags : (product?.tags ?? []);
                        return (
                          <td key={col.id} className="vp-prefs-td">
                            {itemTags.length > 0 ? (
                              <div className="flex flex-wrap gap-1">
                                {itemTags.map((tag) => (
                                  <span
                                    key={tag}
                                    className="rounded-sm border border-line bg-surface-raised/70 px-1.5 py-0.5 text-[11px] text-ink-muted"
                                  >
                                    {tag}
                                  </span>
                                ))}
                              </div>
                            ) : (
                              <span className="text-ink-muted">—</span>
                            )}
                          </td>
                        );
                      }
                      if (col.id === "reference_product") {
                        return (
                          <td key={col.id} className="vp-prefs-td min-w-0 max-w-[18rem] sm:max-w-[24rem]">
                            {product ? (
                              <div className="min-w-0">
                                <button
                                  type="button"
                                  className="text-left text-teal hover:underline underline-offset-2 break-words"
                                  aria-label={cat.openProductDetail.replace("{name}", product.name)}
                                  onClick={() =>
                                    openDetail({ kind: "product", id: product.id })
                                  }
                                >
                                  <span className="code text-xs">{product.code}</span>
                                  {" — "}
                                  {product.name}
                                </button>
                                {presentation &&
                                !itemPrefs.isColumnVisible("presentation") ? (
                                  <div className="text-xs text-ink-muted mt-0.5">
                                    × {presentation}
                                  </div>
                                ) : null}
                              </div>
                            ) : (
                              "—"
                            )}
                          </td>
                        );
                      }
                      if (col.id === "presentation") {
                        return (
                          <td key={col.id} className="vp-prefs-td text-ink-muted">
                            {presentation ? `× ${presentation}` : "—"}
                          </td>
                        );
                      }
                      if (col.id === "supplier") {
                        return (
                          <td key={col.id} className="vp-prefs-td">
                            {supplier ? (
                              <Link href="/suppliers" className="text-teal hover:underline underline-offset-2">
                                <span className="code text-xs">{supplier.code}</span>
                                {supplier.name ? ` — ${supplier.name}` : ""}
                              </Link>
                            ) : (
                              "—"
                            )}
                          </td>
                        );
                      }
                      if (col.id === "updated") {
                        return (
                          <td key={col.id} className="vp-prefs-td text-xs text-ink-muted whitespace-nowrap tabular-nums">
                            {formatUpdatedAt(item, locale)}
                          </td>
                        );
                      }
                      if (col.id === "actions") {
                        return (
                          <td key={col.id} className="vp-prefs-td">
                            <div className="flex flex-wrap items-center justify-end gap-2">
                              <button
                                type="button"
                                className="inline-flex h-9 w-9 items-center justify-center rounded-sm border border-line/80 bg-surface-raised/70 text-ink transition-colors hover:bg-teal-soft/70"
                                aria-label={cat.itemActionView}
                                title={cat.itemActionView}
                                onClick={() => openDetail({ kind: "item", id: item.id })}
                              >
                                <MagnifyingGlassIcon className="h-4 w-4" />
                              </button>
                              <button
                                type="button"
                                className="inline-flex h-9 w-9 items-center justify-center rounded-sm border border-line/80 bg-surface-raised/70 text-ink transition-colors hover:bg-teal-soft/70"
                                aria-label={cat.itemActionEdit}
                                title={cat.itemActionEdit}
                                onClick={() => setEditItem(item)}
                              >
                                <PencilIcon className="h-4 w-4" />
                              </button>
                              <button
                                type="button"
                                className="inline-flex h-9 w-9 items-center justify-center rounded-sm border border-line/80 bg-surface-raised/70 text-ink transition-colors hover:bg-warn-soft/80"
                                aria-label={cat.itemActionDelete}
                                title={cat.itemActionDelete}
                                onClick={() => void deleteItem(item)}
                              >
                                <TrashIcon className="h-4 w-4" />
                              </button>
                            </div>
                          </td>
                        );
                      }
                      return <td key={col.id} className="vp-prefs-td" />;
                    })}
                  </tr>
                );
            })
          }
        />
        ) : null}
        {items.length > 0 || itemPrevCursors.length > 0 || itemNextCursor ? (
          <TablePagination
            mode="cursor"
            labels={tablePaginationLabels}
            count={items.length}
            hasPrevious={itemPrevCursors.length > 0}
            hasNext={Boolean(itemNextCursor)}
            onPrevious={goItemPrev}
            onNext={goItemNext}
            busy={listBusy}
          />
        ) : null}
      </PrefsTablePanel>
      )}
      </div>
      )}

      <DetailDialog
        open={detail?.kind === "product" && Boolean(detailProduct)}
        title={cat.productDetailTitle}
        onClose={closeDetail}
        closeLabel={c.close}
      >
        {detailProduct ? (
          <dl className="grid sm:grid-cols-2 gap-x-6 gap-y-3">
            <SpecField label={c.code}>
              <span className="code">{detailProduct.code}</span>
            </SpecField>
            <SpecField label={c.customCode}>
              <CustomCodeEditor
                key={`${detailProduct.id}:${productCustomCodes.codes[detailProduct.id] ?? ""}`}
                entity="reference_product"
                entityId={detailProduct.id}
                value={productCustomCodes.codes[detailProduct.id]}
                onSaved={productCustomCodes.reload}
              />
            </SpecField>
            <SpecField label={c.name}>{detailProduct.name}</SpecField>
            {detailProduct.tags && detailProduct.tags.length > 0 ? (
              <div className="sm:col-span-2">
                <SpecField label={cat.tags}>
                  <div className="flex flex-wrap gap-1">
                    {detailProduct.tags.map((tag) => (
                      <button
                        key={tag}
                        type="button"
                        className="rounded-sm border border-line bg-surface-raised/70 px-1.5 py-0.5 text-xs text-ink-muted hover:border-teal/50 hover:text-teal"
                        aria-label={cat.filterByTag.replace("{tag}", tag)}
                        onClick={() => {
                          closeDetail();
                          replaceCatalogParams({
                            tab: "browse",
                            view: "products",
                            q: null,
                            tag,
                          });
                        }}
                      >
                        {tag}
                      </button>
                    ))}
                  </div>
                </SpecField>
              </div>
            ) : null}
            <SpecField label={cat.classColumn}>
              {itemClassLabel(detailProduct.item_class, cat)}
            </SpecField>
            <SpecField label={cat.baseUomPlaceholder}>{detailProduct.base_uom}</SpecField>
            {detailProduct.bulk_density != null && detailProduct.bulk_density !== "" ? (
              <SpecField label={cat.bulkDensity}>{detailProduct.bulk_density} kg/L</SpecField>
            ) : null}
            <SpecField label={c.status}>
              {detailProduct.is_active ? cat.productActiveOn : cat.productActiveOff}
            </SpecField>
            {detailProduct.stage_applicability ? (
              <SpecField label={cat.stageApplicability}>
                {stageLabelForCode(detailProduct.stage_applicability, stages, locale)}
              </SpecField>
            ) : null}
            {detailProduct.characteristics ? (
              <div className="sm:col-span-2">
                <SpecField label={cat.characteristics}>{detailProduct.characteristics}</SpecField>
              </div>
            ) : null}
            {detailProduct.how_to_apply ? (
              <div className="sm:col-span-2">
                <SpecField label={cat.howToApply}>{detailProduct.how_to_apply}</SpecField>
              </div>
            ) : null}
            {detailProduct.warnings ? (
              <div className="sm:col-span-2">
                <SpecField label={cat.warnings}>{detailProduct.warnings}</SpecField>
              </div>
            ) : null}
            {detailProduct.medical?.active_ingredient ? (
              <SpecField label={cat.activeIngredient}>{detailProduct.medical.active_ingredient}</SpecField>
            ) : null}
            {detailProduct.medical ? (
              <SpecField label={cat.requiresVfd}>
                {detailProduct.medical.requires_vfd ? c.yes : c.no}
              </SpecField>
            ) : null}
            {detailProduct.medical?.withdrawal_days != null ? (
              <SpecField label={cat.withdrawalDays}>{detailProduct.medical.withdrawal_days}</SpecField>
            ) : null}
            {detailProduct.medical?.storage_condition ? (
              <SpecField label={cat.storageCondition}>{detailProduct.medical.storage_condition}</SpecField>
            ) : null}
            {detailProduct.medical?.controlled_schedule ? (
              <SpecField label={cat.controlledScheduleOptional}>
                {detailProduct.medical.controlled_schedule}
              </SpecField>
            ) : null}
          </dl>
        ) : null}
      </DetailDialog>

      <DetailDialog
        open={detail?.kind === "item" && Boolean(detailItem)}
        title={cat.itemDetailTitle}
        onClose={closeDetail}
        closeLabel={c.close}
      >
        {detailItem ? (
          <>
            <dl className="grid sm:grid-cols-2 gap-x-6 gap-y-3">
              <SpecField label={c.code}>
                <span className="code">{detailItem.code}</span>
              </SpecField>
              <SpecField label={c.customCode}>
                <CustomCodeEditor
                  key={`${detailItem.id}:${itemCustomCodes.codes[detailItem.id] ?? ""}`}
                  entity="inventory_item"
                  entityId={detailItem.id}
                  value={itemCustomCodes.codes[detailItem.id]}
                  onSaved={itemCustomCodes.reload}
                />
              </SpecField>
              <SpecField label={c.name}>{detailItem.name}</SpecField>
              {detailItem.presentation ? (
                <SpecField label={cat.presentation}>
                  <span className="code">{detailItem.presentation}</span>
                </SpecField>
              ) : null}
              {detailItem.sack_weight != null && detailItem.sack_weight !== "" ? (
                <SpecField label={cat.sackWeight}>
                  {detailItem.sack_weight} {detailItem.base_uom}
                </SpecField>
              ) : null}
              {detailItem.bulk_density != null && detailItem.bulk_density !== "" ? (
                <SpecField label={cat.bulkDensity}>{detailItem.bulk_density} kg/L</SpecField>
              ) : null}
              {detailItem.stage_applicability ? (
                <SpecField label={cat.stageApplicability}>
                  {stageLabelForCode(detailItem.stage_applicability, stages, locale)}
                </SpecField>
              ) : null}
              {detailItem.supplier_sku ? (
                <SpecField label={cat.supplierSku}>
                  <span className="code">{detailItem.supplier_sku}</span>
                </SpecField>
              ) : null}
              {detailItem.unit_price != null && detailItem.unit_price !== "" ? (
                <SpecField label={cat.unitPrice}>
                  {detailItem.unit_price}
                  {detailItem.currency ? ` ${detailItem.currency}` : ""}
                </SpecField>
              ) : null}
              <SpecField label={c.status}>
                {detailItem.is_active ? c.active : c.inactive}
              </SpecField>
              <SpecField label={cat.referenceProduct}>
                {detailItemProduct ? (
                  <button
                    type="button"
                    className="text-left text-teal hover:underline underline-offset-2"
                    aria-label={cat.openProductDetail.replace("{name}", detailItemProduct.name)}
                    onClick={() => openDetail({ kind: "product", id: detailItemProduct.id })}
                  >
                    <span className="code text-xs">{detailItemProduct.code}</span>
                    {" — "}
                    {detailItemProduct.name}
                  </button>
                ) : (
                  "—"
                )}
              </SpecField>
              <SpecField label={cat.supplier}>
                {detailItemSupplier ? (
                  <Link href="/suppliers" className="text-teal hover:underline underline-offset-2">
                    {detailItemSupplier.code}
                    {detailItemSupplier.name ? ` — ${detailItemSupplier.name}` : ""}
                  </Link>
                ) : (
                  "—"
                )}
              </SpecField>
              {(() => {
                const detailTags = detailItem.tags?.length
                  ? detailItem.tags
                  : (detailItemProduct?.tags ?? []);
                if (detailTags.length === 0) return null;
                return (
                  <div className="sm:col-span-2">
                    <SpecField label={cat.tags}>
                      <div className="flex flex-wrap gap-1">
                        {detailTags.map((tag) => (
                          <button
                            key={tag}
                            type="button"
                            className="rounded-sm border border-line bg-surface-raised/70 px-1.5 py-0.5 text-xs text-ink-muted hover:border-teal/50 hover:text-teal"
                            aria-label={cat.filterByTag.replace("{tag}", tag)}
                            onClick={() => {
                              closeDetail();
                              replaceCatalogParams({
                                tab: "browse",
                                view: "items",
                                q: null,
                                tag,
                              });
                            }}
                          >
                            {tag}
                          </button>
                        ))}
                      </div>
                    </SpecField>
                  </div>
                );
              })()}
            </dl>
            <div className="flex flex-wrap gap-x-4 gap-y-2 text-sm border-t border-line pt-3">
              <Link href={`/catalog/items/${detailItem.id}`} className="underline text-teal">
                {cat.viewFullItemPage}
              </Link>
              <Link href="/suppliers" className="underline text-teal">
                {cat.openSupplierPage}
              </Link>
              <button
                type="button"
                className="underline text-teal"
                onClick={() => {
                  const target = detailItem;
                  closeDetail();
                  setEditItem(target);
                }}
              >
                {cat.itemActionEdit}
              </button>
            </div>
          </>
        ) : null}
      </DetailDialog>

      <DetailDialog
        open={editItem !== null}
        title={cat.editItem}
        onClose={() => {
          if (!busyItemEdit) setEditItem(null);
        }}
        closeLabel={c.close}
      >
        {editItem ? (
          <form
            key={editItem.id}
            onSubmit={(event) => void onUpdateItem(event, editItem)}
            className="space-y-4"
          >
            <FormField label={c.name}>
              <input
                name="name"
                required
                maxLength={255}
                defaultValue={editItem.name}
                disabled={busyItemEdit}
                className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
              />
            </FormField>
            <FormField label={cat.supplierSku} description={cat.supplierSkuHelp}>
              <input
                name="supplier_sku"
                maxLength={64}
                defaultValue={editItem.supplier_sku ?? ""}
                placeholder={cat.clearBlankHint}
                disabled={busyItemEdit}
                className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
              />
            </FormField>
            {editItem.item_class === "feed_ingredient" ? (
              <FormField
                label={`${cat.sackWeight} (${editItem.base_uom})`}
                description={`${cat.sackWeightHelp} ${cat.clearBlankHint}`}
              >
                <input
                  name="sack_weight"
                  type="number"
                  step="any"
                  min="0"
                  defaultValue={editItem.sack_weight ?? ""}
                  placeholder={cat.clearBlankHint}
                  disabled={busyItemEdit}
                  className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
                />
              </FormField>
            ) : null}
            <div className="flex flex-wrap gap-3 justify-end pt-1">
              <button
                type="button"
                className="border border-line px-3 py-2 disabled:opacity-40"
                disabled={busyItemEdit}
                onClick={() => setEditItem(null)}
              >
                {c.cancel}
              </button>
              <button
                type="submit"
                className="vp-btn-primary px-4 py-2 disabled:opacity-40"
                disabled={busyItemEdit}
              >
                {busyItemEdit ? c.saving : c.save}
              </button>
            </div>
          </form>
        ) : null}
      </DetailDialog>
    </div>
  );
}
