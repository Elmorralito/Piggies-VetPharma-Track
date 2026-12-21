"use client";


import { withIdempotency } from "@papita/web-core";

import { Select } from "@/components/Select";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import {
  FormEvent,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";

import { ErrorPanel } from "@/components/ErrorPanel";
import { ModuleTitle } from "@/components/ModuleTitle";
import { useSelectedBin } from "@/components/AppProviders";
import { CsvExportIcon } from "@/components/icons/ExportIcons";
import { FilterFunnelIcon } from "@/components/icons/FilterIcons";
import {
  DeepAnalysisIcon,
  InsightsBalanceIcon,
  InsightsExpiryIcon,
  InsightsMonthlyIcon,
  InsightsOverviewIcon,
  InsightsStockIcon,
  InsightsWasteIcon,
  ProcurementIcon,
} from "@/components/icons/NavIcons";
import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import { hasPermission } from "@/lib/acl";
import { apiFetch, formatApiError } from "@/lib/api";
import { dashboardTabEnabled } from "@/lib/dashboardTabs";
import { getInventoryItems, getSuppliers } from "@/lib/referenceData";
import {
  INSIGHTS_BUCKETS,
  INSIGHTS_FILTER_KEYS,
  INSIGHTS_SCENARIO_KEYS,
  searchParamsFromFilters,
  type InsightsFilterKey,
} from "@/lib/insightsFilters";
import {
  deleteSavedView,
  downloadInsightsCsv,
  listInsightsSettings,
  listSavedViews,
  saveInsightsOverride,
  saveSavedView,
  updateSavedView,
  type SavedInsightView,
} from "@/lib/insightsAdmin";
import { formatDateTime } from "@/lib/formatDate";
import { MODULE_ACCESS, moduleAccessDecision, type HelpAnchor } from "@/lib/modules";
import { cutOfRange, monthCuts, monthsInRange } from "@/lib/monthCuts";
import { stageLabel, type ProductionStage } from "@/lib/productionStage";
import type { InventoryItem } from "@/lib/types";

import { GROUP_BY_BY_KIND, type InsightsKind } from "./InsightsView";
import { setPrintingDashboard } from "./dashboardConfig";

type InsightsTabCluster = "summary" | "spend" | "inventory" | "signals";

type InsightsTabIcon = (props: { className?: string }) => ReactNode;

type InsightsTabDef = {
  href: string;
  label: string;
  cluster: InsightsTabCluster;
  Icon: InsightsTabIcon;
};

const ANALYSIS_PATHS = [
  "/insights/purchasing",
  "/insights/monthly",
  "/insights/stock",
  "/insights/waste",
  "/insights/expiry",
];

/** Every Insights filter lives in the URL and is editable on the shared bar (§7.1). */
const FILTER_BAR_KEYS = INSIGHTS_FILTER_KEYS;

type SupplierOption = { id: string; code: string; name: string };

const SAVED_PARAM_KEYS = new Set<string>([
  ...INSIGHTS_FILTER_KEYS,
  ...INSIGHTS_SCENARIO_KEYS,
  "reference_product_id",
]);

const EXPORT_PATHS: Record<string, string> = {
  "/insights": "insights/overview/export",
  "/insights/stock": "insights/stock/export",
  "/insights/waste": "insights/waste/export",
  "/insights/purchasing": "insights/purchasing/export",
  "/insights/monthly": "insights/purchasing/monthly/export",
  "/insights/expiry": "insights/expiry/export",
};

/** Manual section for the Panel "?" control: home triage vs each Insights tab. */
function panelHelpTarget(
  pathname: string,
):
  | { slug: "dashboard"; anchor: HelpAnchor<"dashboard"> }
  | { slug: "insights"; anchor: HelpAnchor<"insights"> } {
  if (pathname === "/") return { slug: "dashboard", anchor: "overview" };
  if (pathname.startsWith("/insights/purchasing")) return { slug: "insights", anchor: "purchasing" };
  if (pathname.startsWith("/insights/monthly")) return { slug: "insights", anchor: "monthly" };
  if (pathname.startsWith("/insights/stock")) return { slug: "insights", anchor: "stock" };
  if (pathname.startsWith("/insights/waste")) return { slug: "insights", anchor: "waste" };
  if (pathname.startsWith("/insights/expiry")) return { slug: "insights", anchor: "expiry" };
  if (pathname.startsWith("/insights/balance")) return { slug: "insights", anchor: "balance" };
  if (pathname.startsWith("/insights/deep-analysis")) {
    return { slug: "insights", anchor: "deep-analysis" };
  }
  return { slug: "insights", anchor: "overview-page" };
}

function viewHref(view: SavedInsightView): string {
  const params = new URLSearchParams(view.params);
  const query = params.toString();
  return query ? `${view.route}?${query}` : view.route;
}

const CLASSES = [
  ["supply", "itemClassSupply"],
  ["feed_ingredient", "itemClassFeedIngredient"],
  ["supervised_supply", "itemClassSupervisedSupply"],
  ["medical_product", "itemClassMedicalProduct"],
] as const;

const fieldClass = "vp-input w-full min-h-10 px-2.5 py-2 text-base sm:text-sm";
const ghostButton =
  "border border-line min-h-10 px-3.5 py-2 text-sm font-medium text-ink disabled:opacity-50 disabled:cursor-not-allowed";

function PrinterIcon({ className = "size-5" }: { className?: string }) {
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
      <path d="M6 9V3.75h12V9" />
      <path d="M6 18H4.5A1.5 1.5 0 0 1 3 16.5v-5A1.5 1.5 0 0 1 4.5 10h15A1.5 1.5 0 0 1 21 11.5v5a1.5 1.5 0 0 1-1.5 1.5H18" />
      <path d="M6 14.25h12V20.25H6z" />
    </svg>
  );
}

type CutCopy = {
  cutLabel: string;
  cutCustom: string;
  cutOpen: string;
  cutClosed: string;
  cutPartial: string;
  cutRangeLabel: string;
  cutLegend: string;
  from: string;
  to: string;
};

function monthLabel(key: string, tag: string): string {
  const [year, month] = key.split("-").map(Number);
  return new Date(Date.UTC(year, month - 1, 1)).toLocaleDateString(tag, {
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  });
}

/** Month cut, From, To, and the closed or open status of every month the dates touch. */
function CutFields({
  initialFrom,
  initialTo,
  copy,
  tag,
  onPick,
}: {
  initialFrom: string;
  initialTo: string;
  copy: CutCopy;
  tag: string;
  onPick: (from: string, to: string) => void;
}) {
  const [from, setFrom] = useState(initialFrom);
  const [to, setTo] = useState(initialTo);
  const [today, setToday] = useState<Date | null>(null);
  useEffect(() => {
    setToday(new Date());
  }, []);
  const cuts = today ? monthCuts(today) : [];
  const months = today && from && to ? monthsInRange(from, to, today) : [];
  return (
    <>
      <label className="vp-insights-filters__field">
        <span>{copy.cutLabel}</span>
        <Select
          value={today ? cutOfRange(from, to, today) : ""}
          disabled={!today}
          onChange={(event) => {
            const cut = cuts.find((row) => row.key === event.target.value);
            if (!cut) return;
            setFrom(cut.from);
            setTo(cut.to);
            onPick(cut.from, cut.to);
          }}
          className={fieldClass}
        >
          <option value="">{copy.cutCustom}</option>
          {cuts.map((cut) => (
            <option key={cut.key} value={cut.key}>
              {monthLabel(cut.key, tag)} ·{" "}
              {cut.open ? copy.cutOpen : copy.cutClosed}
            </option>
          ))}
        </Select>
      </label>
      <label className="vp-insights-filters__field">
        <span>{copy.from}</span>
        <input
          type="date"
          name="from"
          value={from}
          onChange={(event) => setFrom(event.target.value)}
          className={fieldClass}
        />
      </label>
      <label className="vp-insights-filters__field">
        <span>{copy.to}</span>
        <input
          type="date"
          name="to"
          value={to}
          onChange={(event) => setTo(event.target.value)}
          className={fieldClass}
        />
      </label>
      {months.length > 0 ? (
        <div
          className="vp-insights-filters__span vp-insights-filters__chips"
          aria-label={copy.cutRangeLabel}
        >
          <ul>
            {months.map((month) => (
              <li
                key={month.key}
                className="vp-insights-filters__chip"
                data-open={month.closed ? undefined : "true"}
              >
                {monthLabel(month.key, tag)} ·{" "}
                {month.closed ? copy.cutClosed : copy.cutOpen}
                {month.partial ? ` · ${copy.cutPartial}` : ""}
              </li>
            ))}
          </ul>
          <p className="text-xs text-ink-muted m-0">{copy.cutLegend}</p>
        </div>
      ) : null}
    </>
  );
}

function tabClass(active: boolean): string {
  return `vp-insights-tab inline-flex shrink-0 items-center gap-1.5 min-h-11 px-3 py-2 text-sm whitespace-nowrap border-b-2 transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal ${
    active
      ? "border-teal text-teal-deep font-semibold"
      : "border-transparent text-ink-muted hover:text-ink hover:bg-teal-soft/50"
  }`;
}

export function InsightsFrame({ children }: { children: ReactNode }) {
  const t = useMessages();
  const copy = t.insights;
  const cat = t.catalog;
  const pathname = usePathname();
  const router = useRouter();
  const searchParams = useSearchParams();
  const { sites, auth, settings } = useSelectedBin();
  const canAnalyse =
    moduleAccessDecision(MODULE_ACCESS.insights, auth, settings) === "allowed";
  const canSeeCost = hasPermission(auth, "insights.cost.view");
  const canConfigure = hasPermission(auth, "insights.configure");
  const canExport = hasPermission(auth, "insights.export");
  const analysis = ANALYSIS_PATHS.includes(pathname);
  const overview = pathname === "/insights";
  const panelHelp = panelHelpTarget(pathname);
  const onStock =
    pathname === "/insights/stock" || pathname.startsWith("/insights/stock/");
  // Filter chrome only for callers who can open Insights (matches former home cut-bar gate).
  const cutBar = canAnalyse && (analysis || overview);
  const formRef = useRef<HTMLFormElement>(null);
  const query = searchParams.toString();
  const currentHref = query ? `${pathname}?${query}` : pathname;
  const [views, setViews] = useState<SavedInsightView[]>([]);
  const [name, setName] = useState("");
  const [shareView, setShareView] = useState(false);
  const [viewsRevision, setViewsRevision] = useState(0);
  const [viewNotice, setViewNotice] = useState(false);
  const [scenarioMessage, setScenarioMessage] = useState<string | null>(null);
  const [scenarioError, setScenarioError] = useState<string | null>(null);
  const scenarioActive = INSIGHTS_SCENARIO_KEYS.some((key) =>
    Boolean(searchParams.get(key)),
  );
  const [pdfBusy, setPdfBusy] = useState(false);
  const [printedAt, setPrintedAt] = useState("");
  /** Collapsed by default so the report owns the first viewport (Operate density). */
  const [filtersOpen, setFiltersOpen] = useState(false);
  const pdfCleanupRef = useRef<(() => void) | null>(null);
  useEffect(() => {
    return () => {
      pdfCleanupRef.current?.();
    };
  }, []);
  useEffect(() => {
    pdfCleanupRef.current?.();
  }, [pathname, query]);
  const { locale } = useLocale();
  const navRef = useRef<HTMLElement>(null);
  const [items, setItems] = useState<InventoryItem[]>([]);
  const [suppliers, setSuppliers] = useState<SupplierOption[]>([]);
  const [stages, setStages] = useState<ProductionStage[]>([]);
  const siteFilter = searchParams.get("site_id") ?? "";
  const barns = useMemo(() => {
    const list = sites.flatMap((site) =>
      site.barns.map((barn) => ({
        id: barn.id,
        siteId: site.id,
        label: `${site.code} / ${barn.code} · ${barn.name}`,
      })),
    );
    return siteFilter
      ? list.filter((barn) => barn.siteId === siteFilter)
      : list;
  }, [sites, siteFilter]);

  useEffect(() => {
    if (!canAnalyse) return;
    let live = true;
    listSavedViews()
      .then((body) => {
        if (live) setViews(body.views);
      })
      .catch(() => {
        if (live) setViews([]);
      });
    return () => {
      live = false;
    };
  }, [canAnalyse, viewsRevision]);

  useEffect(() => {
    if (!canAnalyse) return;
    let live = true;
    const needFilterCatalog = cutBar;
    const needStages = cutBar;
    Promise.all([
      needFilterCatalog
        ? getInventoryItems().catch(() => null)
        : Promise.resolve(null),
      needFilterCatalog
        ? getSuppliers().catch(() => null)
        : Promise.resolve(null),
      needStages
        ? apiFetch<{ items: ProductionStage[] }>("production-stages").catch(
            () => null,
          )
        : Promise.resolve(null),
    ]).then(([foundItems, foundSuppliers, foundStages]) => {
      if (!live) return;
      if (foundItems) setItems(foundItems);
      if (foundSuppliers) setSuppliers(foundSuppliers);
      if (foundStages) setStages(foundStages.items ?? []);
    });
    return () => {
      live = false;
    };
  }, [cutBar, canAnalyse]);

  useEffect(() => {
    const nav = navRef.current;
    const active = nav?.querySelector<HTMLElement>("[aria-current=page]");
    if (nav && active)
      nav.scrollLeft =
        active.offsetLeft - (nav.clientWidth - active.offsetWidth) / 2;
  }, [pathname]);

  // Reports behind a switched-off module are left out of the navigation.
  // Clusters: summary → spend → inventory → signals (Deep Analysis last).
  const links = (
    [
      {
        href: "/insights",
        label: copy.overview,
        cluster: "summary",
        Icon: InsightsOverviewIcon,
      },
      {
        href: "/insights/purchasing",
        label: copy.purchasing,
        cluster: "spend",
        Icon: ProcurementIcon,
      },
      {
        href: "/insights/monthly",
        label: copy.monthly,
        cluster: "spend",
        Icon: InsightsMonthlyIcon,
      },
      {
        href: "/insights/stock",
        label: copy.stock,
        cluster: "inventory",
        Icon: InsightsStockIcon,
      },
      {
        href: "/insights/waste",
        label: copy.waste,
        cluster: "inventory",
        Icon: InsightsWasteIcon,
      },
      {
        href: "/insights/expiry",
        label: copy.expiry,
        cluster: "inventory",
        Icon: InsightsExpiryIcon,
      },
      {
        href: "/insights/balance",
        label: copy.balance,
        cluster: "signals",
        Icon: InsightsBalanceIcon,
      },
      {
        href: "/insights/deep-analysis",
        label: copy.deepAnalysis,
        cluster: "signals",
        Icon: DeepAnalysisIcon,
      },
    ] as const satisfies readonly InsightsTabDef[]
  ).filter(
    (tab) =>
      dashboardTabEnabled(tab.href, settings) &&
      (tab.href !== "/insights/expiry" || settings.compliance_module_enabled) &&
      (tab.href !== "/insights/deep-analysis" || canSeeCost),
  );

  const tabHidden =
    !dashboardTabEnabled(pathname, settings) ||
    (pathname.startsWith("/insights/expiry") &&
      !settings.compliance_module_enabled) ||
    (pathname.startsWith("/insights/deep-analysis") && !canSeeCost);
  useEffect(() => {
    if (tabHidden) router.replace("/");
  }, [tabHidden, router]);

  const kindOf = (path: string): InsightsKind | "monthly" | null => {
    for (const kind of [
      "purchasing",
      "monthly",
      "stock",
      "waste",
      "expiry",
    ] as const) {
      if (path.startsWith(`/insights/${kind}`)) return kind;
    }
    return path === "/insights" ? "overview" : null;
  };
  const groupLabel: Record<string, string> = {
    site: copy.groupSite,
    barn: copy.groupBarn,
    stage: copy.groupStage,
    item: copy.groupItem,
    supplier: copy.groupSupplier,
  };
  const activeKind = kindOf(pathname);
  const groupChoices = activeKind ? GROUP_BY_BY_KIND[activeKind] : [];
  const groupValue = searchParams.get("group_by") ?? "";
  const filtered =
    INSIGHTS_FILTER_KEYS.some((key) => searchParams.get(key)) ||
    (onStock && INSIGHTS_SCENARIO_KEYS.some((key) => searchParams.get(key)));

  const filterSummary = useMemo(() => {
    const parts: string[] = [];
    const siteId = searchParams.get("site_id");
    if (siteId) {
      const site = sites.find((row) => row.id === siteId);
      parts.push(site ? `${site.code} · ${site.name}` : copy.site);
    }
    const barnId = searchParams.get("barn_id");
    if (barnId) {
      const barn = barns.find((row) => row.id === barnId);
      parts.push(barn ? barn.label : copy.barn);
    }
    const stageId = searchParams.get("stage_id");
    if (stageId) {
      const stage = stages.find((row) => row.id === stageId);
      parts.push(stage ? `${stage.code} · ${stageLabel(stage, locale)}` : copy.stage);
    }
    const itemClass = searchParams.get("item_class");
    if (itemClass) {
      const match = CLASSES.find(([value]) => value === itemClass);
      parts.push(match ? cat[match[1]] : copy.itemClass);
    }
    const itemId = searchParams.get("item_id");
    if (itemId) {
      const item = items.find((row) => row.id === itemId);
      parts.push(item ? `${item.code} · ${item.name}` : copy.product);
    }
    const supplierId = searchParams.get("supplier_id");
    if (supplierId) {
      const supplier = suppliers.find((row) => row.id === supplierId);
      parts.push(supplier ? `${supplier.code} · ${supplier.name}` : copy.supplier);
    }
    const from = searchParams.get("from");
    const to = searchParams.get("to");
    if (from || to) parts.push([from, to].filter(Boolean).join(" → "));
    const bucket = searchParams.get("bucket");
    if (bucket && bucket in copy.buckets) {
      parts.push(copy.buckets[bucket as keyof typeof copy.buckets]);
    }
    const currency = searchParams.get("currency");
    if (currency) parts.push(currency.toUpperCase());
    if (onStock && scenarioActive) parts.push(copy.scenarioBadge);
    return parts.length > 0 ? parts.join(" · ") : copy.filtersSummaryDefault;
  }, [
    barns,
    cat,
    copy.barn,
    copy.buckets,
    copy.filtersSummaryDefault,
    copy.itemClass,
    copy.product,
    copy.scenarioBadge,
    copy.site,
    copy.stage,
    copy.supplier,
    items,
    locale,
    onStock,
    scenarioActive,
    searchParams,
    sites,
    stages,
    suppliers,
  ]);

  function applyFilters(
    form: HTMLFormElement,
    overrides: Partial<Record<InsightsFilterKey, string>> = {},
  ) {
    const data = new FormData(form);
    const nextFilters: Partial<Record<InsightsFilterKey, string>> = {};
    for (const key of FILTER_BAR_KEYS) {
      const value = overrides[key] ?? String(data.get(key) ?? "");
      if (value) nextFilters[key] = value;
    }
    const siteId = nextFilters.site_id;
    if (siteId && nextFilters.barn_id) {
      const barnOk = sites.some(
        (site) =>
          site.id === siteId &&
          site.barns.some((barn) => barn.id === nextFilters.barn_id),
      );
      if (!barnOk) delete nextFilters.barn_id;
    }
    const next = searchParamsFromFilters(nextFilters);
    if (onStock) {
      for (const key of INSIGHTS_SCENARIO_KEYS) {
        const value = String(data.get(key) ?? "").trim();
        if (value) next.set(key, value);
      }
    }
    const qs = next.toString();
    router.replace(qs ? `${pathname}?${qs}` : pathname);
    setFiltersOpen(false);
  }

  async function saveScenarioAsDefault() {
    setScenarioError(null);
    setScenarioMessage(null);
    const min = searchParams.get("cover_min_days");
    const max = searchParams.get("cover_max_days");
    const basis = searchParams.get("cover_basis");
    if (!min && !max && !basis) return;
    try {
      const settings = await listInsightsSettings();
      const versionOf = (key: string) =>
        settings.find((row) => row.key === key)?.tenant?.version ?? null;
      if (min) {
        await withIdempotency((idempotencyKey) =>
          saveInsightsOverride(
            {
              key: "cover_min_days",
              level: "tenant",
              value: Number.parseInt(min, 10),
              expected_version: versionOf("cover_min_days"),
            },
            idempotencyKey,
          ),
        );
      }
      if (max) {
        await withIdempotency((idempotencyKey) =>
          saveInsightsOverride(
            {
              key: "cover_max_days",
              level: "tenant",
              value: Number.parseInt(max, 10),
              expected_version: versionOf("cover_max_days"),
            },
            idempotencyKey,
          ),
        );
      }
      if (basis) {
        await withIdempotency((idempotencyKey) =>
          saveInsightsOverride(
            {
              key: "cover_demand_basis",
              level: "tenant",
              value: basis,
              expected_version: versionOf("cover_demand_basis"),
            },
            idempotencyKey,
          ),
        );
      }
      setScenarioMessage(copy.scenarioSaved);
    } catch (err) {
      setScenarioError(formatApiError(err).guidance);
    }
  }

  function apply(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    applyFilters(event.currentTarget);
  }

  function onViewName(value: string) {
    setName(value);
    setViewNotice(false);
    const owned = views.find((view) => view.mine && view.name === value.trim());
    if (owned && canConfigure) setShareView(owned.shared_with_tenant);
  }

  async function removeView(view: SavedInsightView) {
    try {
      await withIdempotency((idempotencyKey) => deleteSavedView(view.id, view.version, idempotencyKey));
      setViewNotice(false);
      setViewsRevision((value) => value + 1);
    } catch (err) {
      setScenarioError(formatApiError(err).guidance);
    }
  }

  async function saveView() {
    const trimmed = name.trim();
    if (!trimmed) return;
    const params: Record<string, string> = {};
    searchParams.forEach((value, key) => {
      if (value && SAVED_PARAM_KEYS.has(key)) params[key] = value;
    });
    const owned = views.find((view) => view.mine && view.name === trimmed);
    const shared = canConfigure
      ? shareView
      : Boolean(owned?.shared_with_tenant);
    try {
      if (owned) {
        await withIdempotency((idempotencyKey) =>
          updateSavedView(
            owned.id,
            {
              name: trimmed,
              route: pathname,
              params,
              shared_with_tenant: shared,
              expected_version: owned.version,
            },
            idempotencyKey,
          ),
        );
      } else {
        await withIdempotency((idempotencyKey) =>
          saveSavedView(
            {
              name: trimmed,
              route: pathname,
              params,
              shared_with_tenant: shared,
            },
            idempotencyKey,
          ),
        );
      }
      setName("");
      setShareView(false);
      setViewNotice(true);
      setViewsRevision((value) => value + 1);
    } catch (err) {
      setScenarioError(formatApiError(err).guidance);
    }
  }

  const activeView = views.find((view) => viewHref(view) === currentHref);
  const activeViewId = activeView?.id ?? "";

  function savePdf() {
    if (pdfBusy || typeof window === "undefined") return;
    pdfCleanupRef.current?.();

    const stamp = formatDateTime(new Date().toISOString(), locale);
    setPrintedAt(stamp);
    setPdfBusy(true);

    const previousTitle = document.title;
    const started = Date.now();
    let printed = false;
    let fallback = 0;
    let waitTimer = 0;

    const pageSlug =
      pathname === "/insights" || pathname === "/"
        ? locale === "es_LATAM"
          ? "panel"
          : "insights"
        : pathname.replace(/^\/insights\//, "").replace(/\W+/g, "-") ||
          "insights";

    setPrintingDashboard(true);
    document.documentElement.style.setProperty(
      "--vp-print-footer",
      JSON.stringify(
        `${t.brandEyebrow} ${t.brand} · ${t.home.title} · ${stamp}`,
      ),
    );

    function cleanup() {
      window.clearInterval(waitTimer);
      window.clearTimeout(fallback);
      window.removeEventListener("afterprint", finish);
      setPrintingDashboard(false);
      document.documentElement.style.removeProperty("--vp-print-footer");
      document.body.classList.remove("vp-printing");
      document.title = previousTitle;
      pdfCleanupRef.current = null;
      setPdfBusy(false);
    }

    function finish() {
      if (!printed) return;
      cleanup();
    }

    pdfCleanupRef.current = cleanup;

    waitTimer = window.setInterval(() => {
      if (
        document.querySelector("[data-report-pending]") &&
        Date.now() - started < 8000
      )
        return;
      window.clearInterval(waitTimer);
      printed = true;
      const day = new Date();
      const iso = `${day.getFullYear()}-${String(day.getMonth() + 1).padStart(2, "0")}-${String(day.getDate()).padStart(2, "0")}`;
      document.title = `${pageSlug}-${iso}`;
      document.body.classList.add("vp-printing");
      window.addEventListener("afterprint", finish);
      fallback = window.setTimeout(finish, 10 * 60 * 1000);
      const fonts = document.fonts?.ready ?? Promise.resolve();
      void fonts.then(() => {
        window.requestAnimationFrame(() =>
          window.requestAnimationFrame(() => window.print()),
        );
      });
    }, 120);
  }

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-start justify-between gap-x-4 gap-y-3">
        <div className="vp-page-header max-w-3xl space-y-1.5">
          {panelHelp.slug === "dashboard" ? (
            <ModuleTitle
              title={t.home.title}
              helpSlug="dashboard"
              helpAnchor={panelHelp.anchor}
              headingClassName="text-3xl font-semibold text-ink tracking-tight"
            />
          ) : (
            <ModuleTitle
              title={t.home.title}
              helpSlug="insights"
              helpAnchor={panelHelp.anchor}
              headingClassName="text-3xl font-semibold text-ink tracking-tight"
            />
          )}
          <p className="text-ink-muted leading-relaxed text-pretty text-sm sm:text-base">
            {t.home.subtitle}
          </p>
        </div>
        <div className="vp-print-only vp-print-brand">
          {/* eslint-disable-next-line @next/next/no-img-element -- locale brand lockup, printed as-is */}
          <img
            src={
              locale === "es_LATAM"
                ? "/brand/lockup-horizontal-es.png"
                : "/brand/lockup-horizontal-en.png"
            }
            alt={`${t.brandEyebrow} ${t.brand}`}
            width={220}
            height={51}
          />
          <p>{printedAt}</p>
        </div>
        <div
          role="toolbar"
          aria-label={copy.insightsActionsLabel}
          className="vp-print-hide vp-insights-actions ml-auto flex flex-wrap items-center justify-end gap-2"
        >
          <button
            type="button"
            className="vp-insights-action group relative inline-flex size-10 shrink-0 items-center justify-center border border-line text-ink focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal disabled:cursor-not-allowed disabled:opacity-50"
            disabled={pdfBusy}
            aria-busy={pdfBusy}
            aria-label={pdfBusy ? copy.savingPdf : copy.savePdf}
            title={pdfBusy ? copy.savingPdf : copy.savePdf}
            onClick={savePdf}
          >
            <PrinterIcon
              className={pdfBusy ? "size-5 vp-insights-action__busy" : "size-5"}
            />
            <span role="tooltip" className="vp-insights-tip">
              {pdfBusy ? copy.savingPdf : copy.savePdf}
            </span>
          </button>
          {canExport && EXPORT_PATHS[pathname] ? (
            <button
              type="button"
              className="vp-insights-action group relative inline-flex size-10 shrink-0 items-center justify-center border border-line text-ink focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal"
              aria-label={copy.exportCsv}
              title={copy.exportCsv}
              onClick={() =>
                void withIdempotency((idempotencyKey) =>
                  downloadInsightsCsv(EXPORT_PATHS[pathname], searchParams.toString(), idempotencyKey),
                ).catch((err) => setScenarioError(formatApiError(err).guidance))
              }
            >
              <CsvExportIcon className="size-5" />
              <span role="tooltip" className="vp-insights-tip">
                {copy.exportCsv}
              </span>
            </button>
          ) : null}
        </div>
      </header>
      {canAnalyse ? (
        <nav
          ref={navRef}
          aria-label={t.home.title}
          className="vp-insights-tabs vp-print-hide relative flex overflow-x-auto pr-8 sm:pr-0 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden shadow-[inset_0_-1px_0_var(--color-line)] [mask-image:linear-gradient(to_right,black_calc(100%-2rem),transparent)] sm:[mask-image:none]"
        >
          {links.map((tab, index) => {
            const { href, label, cluster, Icon } = tab;
            const current =
              href === "/insights"
                ? pathname === "/insights"
                : pathname === href || pathname.startsWith(`${href}/`);
            const carryParams = new URLSearchParams(searchParams.toString());
            const target = kindOf(href);
            if (
              !target ||
              !GROUP_BY_BY_KIND[target].includes(
                carryParams.get("group_by") ?? "",
              )
            ) {
              carryParams.delete("group_by");
            }
            const carryQuery = carryParams.toString();
            const carry = carryQuery ? `?${carryQuery}` : "";
            const prevCluster = index > 0 ? links[index - 1]?.cluster : null;
            const showClusterBreak = prevCluster != null && prevCluster !== cluster;
            return (
              <span key={href} className="contents">
                {showClusterBreak ? (
                  <span className="vp-insights-tabs__break" aria-hidden />
                ) : null}
                <Link
                  href={`${href}${carry}`}
                  className={tabClass(current)}
                  aria-current={current ? "page" : undefined}
                >
                  <Icon className="size-4 shrink-0 opacity-90" />
                  <span>{label}</span>
                </Link>
              </span>
            );
          })}
        </nav>
      ) : null}

      {!cutBar ? null : (
        <div className="vp-insights-scope vp-print-hide">
          <div className="vp-insights-scope__bar">
            <button
              type="button"
              className="vp-insights-scope__toggle"
              aria-expanded={filtersOpen}
              aria-controls="insights-filters-panel"
              onClick={() => setFiltersOpen((open) => !open)}
            >
              <FilterFunnelIcon className="vp-insights-scope__toggle-icon" />
              <span>{filtersOpen ? copy.filtersHide : copy.filtersShow}</span>
            </button>
            {!filtersOpen ? (
              <p className="vp-insights-scope__summary m-0 text-sm text-ink-muted text-pretty">
                {filterSummary}
              </p>
            ) : null}
            {filtered && !filtersOpen ? (
              <button
                type="button"
                className={ghostButton}
                onClick={() => router.replace(pathname)}
              >
                {copy.clear}
              </button>
            ) : null}
            <label className="vp-insights-scope__views">
              <span className="sr-only">{copy.savedViews}</span>
              <Select
                className={fieldClass}
                value={activeViewId}
                disabled={views.length === 0}
                aria-label={copy.savedViews}
                onChange={(event) => {
                  const view = views.find((row) => row.id === event.target.value);
                  if (view) router.push(viewHref(view));
                }}
              >
                <option value="">
                  {views.length === 0 ? copy.noSavedViews : copy.savedViews}
                </option>
                {views.map((view) => (
                  <option key={view.id} value={view.id}>
                    {view.shared_with_tenant && !view.mine
                      ? `${view.name} · ${copy.sharedView}`
                      : view.name}
                  </option>
                ))}
              </Select>
            </label>
          </div>
        {filtersOpen ? (
        <form
          key={`${query}-${sites.length}`}
          id="insights-filters-panel"
          ref={formRef}
          onSubmit={apply}
          aria-label={copy.filters}
          className="vp-insights-filters"
        >
          <fieldset className="vp-insights-filters__group">
            <legend className="vp-insights-filters__legend">
              {copy.filterGroupPlace}
            </legend>
            <div className="vp-insights-filters__row vp-insights-filters__row--place">
              <label className="vp-insights-filters__field">
                <span>{copy.site}</span>
                <Select
                  name="site_id"
                  defaultValue={searchParams.get("site_id") ?? ""}
                  className={fieldClass}
                >
                  <option value="">{copy.allSites}</option>
                  {sites.map((site) => (
                    <option key={site.id} value={site.id}>
                      {site.code} · {site.name}
                    </option>
                  ))}
                </Select>
              </label>
              <label className="vp-insights-filters__field">
                <span>{copy.barn}</span>
                <Select
                  name="barn_id"
                  defaultValue={searchParams.get("barn_id") ?? ""}
                  className={fieldClass}
                >
                  <option value="">{copy.allBarns}</option>
                  {barns.map((barn) => (
                    <option key={barn.id} value={barn.id}>
                      {barn.label}
                    </option>
                  ))}
                </Select>
              </label>
              <label className="vp-insights-filters__field">
                <span>{copy.stage}</span>
                <Select
                  name="stage_id"
                  defaultValue={searchParams.get("stage_id") ?? ""}
                  className={fieldClass}
                >
                  <option value="">{copy.allStages}</option>
                  {stages.map((stage) => (
                    <option key={stage.id} value={stage.id}>
                      {stage.code} · {stageLabel(stage, locale)}
                    </option>
                  ))}
                </Select>
              </label>
            </div>
          </fieldset>

          <fieldset className="vp-insights-filters__group">
            <legend className="vp-insights-filters__legend">
              {copy.filterGroupCatalog}
            </legend>
            <div className="vp-insights-filters__row vp-insights-filters__row--catalog">
              <label className="vp-insights-filters__field">
                <span>{copy.itemClass}</span>
                <Select
                  name="item_class"
                  defaultValue={searchParams.get("item_class") ?? ""}
                  className={fieldClass}
                >
                  <option value="">{copy.allClasses}</option>
                  {CLASSES.map(([value, key]) => (
                    <option key={value} value={value}>
                      {cat[key]}
                    </option>
                  ))}
                </Select>
              </label>
              <label className="vp-insights-filters__field">
                <span>{copy.product}</span>
                <Select
                  name="item_id"
                  defaultValue={searchParams.get("item_id") ?? ""}
                  className={fieldClass}
                >
                  <option value="">{copy.allProducts}</option>
                  {items.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.code} · {item.name}
                    </option>
                  ))}
                </Select>
              </label>
              <label className="vp-insights-filters__field">
                <span>{copy.supplier}</span>
                <Select
                  name="supplier_id"
                  defaultValue={searchParams.get("supplier_id") ?? ""}
                  className={fieldClass}
                >
                  <option value="">{copy.allSuppliers}</option>
                  {suppliers.map((supplier) => (
                    <option key={supplier.id} value={supplier.id}>
                      {supplier.code} · {supplier.name}
                    </option>
                  ))}
                </Select>
              </label>
              {groupChoices.length > 0 ? (
                <label className="vp-insights-filters__field">
                  <span>{copy.groupBy}</span>
                  <Select
                    name="group_by"
                    defaultValue={
                      groupChoices.includes(groupValue) ? groupValue : ""
                    }
                    className={fieldClass}
                  >
                    <option value="">{copy.groupNone}</option>
                    {groupChoices.map((choice) => (
                      <option key={choice} value={choice}>
                        {groupLabel[choice]}
                      </option>
                    ))}
                  </Select>
                </label>
              ) : null}
            </div>
          </fieldset>

          <fieldset className="vp-insights-filters__group">
            <legend className="vp-insights-filters__legend">
              {copy.filterGroupHorizon}
            </legend>
            <div className="vp-insights-filters__row vp-insights-filters__row--horizon">
              <CutFields
                initialFrom={searchParams.get("from") ?? ""}
                initialTo={searchParams.get("to") ?? ""}
                copy={copy}
                tag={locale === "es_LATAM" ? "es-CO" : "en-US"}
                onPick={(from, to) => {
                  if (formRef.current)
                    applyFilters(formRef.current, { from, to });
                }}
              />
              <label className="vp-insights-filters__field">
                <span>{copy.bucket}</span>
                <Select
                  name="bucket"
                  defaultValue={searchParams.get("bucket") ?? ""}
                  className={fieldClass}
                >
                  <option value="">{copy.bucketDefault}</option>
                  {INSIGHTS_BUCKETS.map((bucket) => (
                    <option key={bucket} value={bucket}>
                      {copy.buckets[bucket]}
                    </option>
                  ))}
                </Select>
              </label>
              <label className="vp-insights-filters__field">
                <span>{copy.currency}</span>
                <input
                  name="currency"
                  defaultValue={searchParams.get("currency") ?? ""}
                  placeholder={copy.currencyPlaceholder}
                  className={fieldClass}
                  autoComplete="off"
                  spellCheck={false}
                />
              </label>
            </div>
          </fieldset>

          {onStock ? (
            <div className="vp-insights-filters__scenario space-y-2">
              <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                <span className="font-medium">{copy.scenarioTitle}</span>
                {scenarioActive ? (
                  <span
                    className="text-xs uppercase tracking-wide text-teal-deep"
                    data-testid="scenario-badge"
                  >
                    {copy.scenarioBadge}
                  </span>
                ) : null}
              </div>
              <p className="text-xs text-ink-muted text-pretty m-0">
                {copy.scenarioHelp}
              </p>
              <div className="vp-insights-filters__row">
                <label className="vp-insights-filters__field">
                  <span>{copy.scenarioMin}</span>
                  <input
                    name="cover_min_days"
                    type="number"
                    min={0}
                    max={365}
                    defaultValue={searchParams.get("cover_min_days") ?? ""}
                    className={fieldClass}
                  />
                </label>
                <label className="vp-insights-filters__field">
                  <span>{copy.scenarioMax}</span>
                  <input
                    name="cover_max_days"
                    type="number"
                    min={1}
                    max={730}
                    defaultValue={searchParams.get("cover_max_days") ?? ""}
                    className={fieldClass}
                  />
                </label>
                <label className="vp-insights-filters__field">
                  <span>{copy.scenarioBasis}</span>
                  <Select
                    name="cover_basis"
                    defaultValue={searchParams.get("cover_basis") ?? ""}
                    className={fieldClass}
                  >
                    <option value="">{copy.scenarioBasisDefault}</option>
                    <option value="trailing_days">
                      {copy.scenarioBasisTrailing}
                    </option>
                    <option value="tracking_window">
                      {copy.scenarioBasisWindow}
                    </option>
                    <option value="stock_policy">
                      {copy.scenarioBasisPolicy}
                    </option>
                  </Select>
                </label>
              </div>
              {canConfigure && scenarioActive ? (
                <button
                  type="button"
                  className={ghostButton}
                  data-testid="scenario-save-default"
                  onClick={() => void saveScenarioAsDefault()}
                >
                  {copy.scenarioSaveDefault}
                </button>
              ) : null}
              {scenarioMessage ? (
                <p className="vp-success text-sm m-0">{scenarioMessage}</p>
              ) : null}
              {scenarioError ? (
                <ErrorPanel
                  title={t.errors.actionFailedTitle}
                  guidance={scenarioError}
                />
              ) : null}
            </div>
          ) : null}

          <div className="vp-insights-filters__actions">
            <button type="submit" className="min-h-10 px-4 py-2 text-sm">
              {copy.apply}
            </button>
            <button
              type="button"
              className={ghostButton}
              disabled={!filtered}
              onClick={() => router.replace(pathname)}
            >
              {copy.clear}
            </button>
            {canConfigure ? (
              <Link
                href="/admin/insights"
                className={`${ghostButton} inline-flex items-center`}
              >
                {copy.openConfigure}
              </Link>
            ) : null}
          </div>
        </form>
        ) : null}

        {filtersOpen ? (
        <form
          onSubmit={(event) => {
            event.preventDefault();
            saveView();
          }}
          className="vp-insights-views"
          aria-label={copy.savedViews}
        >
          {activeView?.mine ? (
            <button
              type="button"
              className={ghostButton}
              onClick={() => void removeView(activeView)}
            >
              {copy.deleteView}
            </button>
          ) : null}
          <label className="vp-insights-views__field vp-insights-views__field--name">
            <span className="font-medium">{copy.viewName}</span>
            <input
              value={name}
              onChange={(event) => onViewName(event.target.value)}
              maxLength={120}
              className={fieldClass}
            />
          </label>
          {canConfigure ? (
            <label className="flex min-h-10 items-center gap-2">
              <input
                type="checkbox"
                checked={shareView}
                onChange={(event) => setShareView(event.target.checked)}
              />
              <span>{copy.shareView}</span>
            </label>
          ) : null}
          <button
            type="button"
            className={ghostButton}
            disabled={!name.trim()}
            onClick={() => void saveView()}
          >
            {copy.saveView}
          </button>
          {viewNotice ? (
            <p
              className="vp-success text-sm font-medium min-h-10 flex items-center m-0"
              role="status"
            >
              {copy.viewSaved}
            </p>
          ) : null}
        </form>
        ) : null}
        </div>
      )}

      <div
        className={
          canAnalyse
            ? "vp-insights-analysis-stack vp-print-live"
            : "vp-insights-analysis-stack"
        }
      >
        {children}
      </div>
    </div>
  );
}
