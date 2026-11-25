"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { FormEvent, useEffect, useMemo, useRef, useState, type ReactNode } from "react";

import { FocusAlert } from "@/components/FocusAlert";
import { ModuleTitle } from "@/components/ModuleTitle";
import { useSelectedBin } from "@/components/AppProviders";
import { DeepAnalysisIcon } from "@/components/icons/NavIcons";
import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import { hasPermission } from "@/lib/acl";
import { apiFetch, formatApiError, newIdempotencyKey } from "@/lib/api";
import { dashboardTabEnabled } from "@/lib/dashboardTabs";
import { getInventoryItems, getSuppliers } from "@/lib/referenceData";
import {
  INSIGHTS_BUCKETS,
  INSIGHTS_FILTER_KEYS,
  INSIGHTS_SCENARIO_KEYS,
  mergeDeepAnalysisHorizonIntoSearchParams,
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
import { MODULE_ACCESS, moduleAccessDecision } from "@/lib/modules";
import { cutOfRange, monthCuts, monthsInRange } from "@/lib/monthCuts";
import { stageLabel, type ProductionStage } from "@/lib/productionStage";
import { resolveSupersetDashboardKind } from "@/lib/supersetEmbed";
import type { InventoryItem } from "@/lib/types";

import {
  DeepAnalysisDialog,
  type DeepAnalysisConfig,
} from "./DeepAnalysisDialog";
import {
  DeepFinancialAnalysisPanel,
  type DeepFinancialAnalysisPayload,
} from "./DeepFinancialAnalysisPanel";
import { GROUP_BY_BY_KIND, type InsightsKind } from "./InsightsView";
import { SupersetEmbeddedCanvas } from "./SupersetEmbeddedCanvas";
import { setPrintingDashboard } from "./dashboardConfig";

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

const SAVED_PARAM_KEYS = new Set<string>([...INSIGHTS_FILTER_KEYS, ...INSIGHTS_SCENARIO_KEYS, "reference_product_id"]);

const EXPORT_PATHS: Record<string, string> = {
  "/insights": "insights/overview/export",
  "/insights/stock": "insights/stock/export",
  "/insights/waste": "insights/waste/export",
  "/insights/purchasing": "insights/purchasing/export",
  "/insights/monthly": "insights/purchasing/monthly/export",
  "/insights/expiry": "insights/expiry/export",
};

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
      <label className="col-span-2 min-w-0 space-y-1 sm:w-52">
        <span className="block font-medium">{copy.cutLabel}</span>
        <select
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
              {monthLabel(cut.key, tag)} · {cut.open ? copy.cutOpen : copy.cutClosed}
            </option>
          ))}
        </select>
      </label>
      <label className="min-w-0 space-y-1 sm:w-36">
        <span className="block font-medium">{copy.from}</span>
        <input
          type="date"
          name="from"
          value={from}
          onChange={(event) => setFrom(event.target.value)}
          className={fieldClass}
        />
      </label>
      <label className="min-w-0 space-y-1 sm:w-36">
        <span className="block font-medium">{copy.to}</span>
        <input
          type="date"
          name="to"
          value={to}
          onChange={(event) => setTo(event.target.value)}
          className={fieldClass}
        />
      </label>
      {months.length > 0 ? (
        <div className="col-span-2 basis-full space-y-1.5" aria-label={copy.cutRangeLabel}>
          <ul className="flex flex-wrap gap-1.5">
            {months.map((month) => (
              <li
                key={month.key}
                className={`inline-flex items-center gap-1 border px-2 py-0.5 text-xs ${
                  month.closed ? "border-line text-ink-muted" : "border-teal bg-teal-soft/60 text-teal-deep font-medium"
                }`}
              >
                {monthLabel(month.key, tag)} · {month.closed ? copy.cutClosed : copy.cutOpen}
                {month.partial ? ` · ${copy.cutPartial}` : ""}
              </li>
            ))}
          </ul>
          <p className="text-xs text-ink-muted">{copy.cutLegend}</p>
        </div>
      ) : null}
    </>
  );
}

function tabClass(active: boolean): string {
  return `inline-flex shrink-0 items-center min-h-11 px-3 py-2 text-sm whitespace-nowrap border-b-2 transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal ${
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
  const canAnalyse = moduleAccessDecision(MODULE_ACCESS.insights, auth, settings) === "allowed";
  const canSeeCost = hasPermission(auth, "insights.cost.view");
  const canConfigure = hasPermission(auth, "insights.configure");
  const canExport = hasPermission(auth, "insights.export");
  const [aiAnalysis, setAiAnalysis] = useState<DeepFinancialAnalysisPayload | null>(null);
  const [aiAnalysisLoading, setAiAnalysisLoading] = useState(false);
  const [aiDialogOpen, setAiDialogOpen] = useState(false);
  const [aiError, setAiError] = useState<string | null>(null);
  const [biRefreshSeq, setBiRefreshSeq] = useState(0);
  const [aiBiCoupled, setAiBiCoupled] = useState(false);
  const aiReqSeq = useRef(0);
  /** Skip one AI reset when we push the analysis horizon into the URL after a successful run. */
  const suppressAiResetRef = useRef(false);
  const analysis = ANALYSIS_PATHS.includes(pathname);
  const overview = pathname === "/insights";
  const onStock = pathname === "/insights/stock" || pathname.startsWith("/insights/stock/");
  // Filter chrome only for callers who can open Insights (matches former home cut-bar gate).
  const cutBar = canAnalyse && (analysis || overview);
  const formRef = useRef<HTMLFormElement>(null);
  const query = searchParams.toString();
  const currentHref = query ? `${pathname}?${query}` : pathname;
  useEffect(() => {
    if (suppressAiResetRef.current) {
      suppressAiResetRef.current = false;
      return;
    }
    aiReqSeq.current += 1;
    setAiAnalysis(null);
    setAiBiCoupled(false);
    setAiError(null);
    setAiDialogOpen(false);
  }, [pathname, query]);
  const [views, setViews] = useState<SavedInsightView[]>([]);
  const [name, setName] = useState("");
  const [shareView, setShareView] = useState(false);
  const [viewsRevision, setViewsRevision] = useState(0);
  const [viewNotice, setViewNotice] = useState(false);
  const [scenarioMessage, setScenarioMessage] = useState<string | null>(null);
  const [scenarioError, setScenarioError] = useState<string | null>(null);
  const scenarioActive = INSIGHTS_SCENARIO_KEYS.some((key) => Boolean(searchParams.get(key)));
  const [pdfBusy, setPdfBusy] = useState(false);
  const [printedAt, setPrintedAt] = useState("");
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
      site.barns.map((barn) => ({ id: barn.id, siteId: site.id, label: `${site.code} / ${barn.code} · ${barn.name}` })),
    );
    return siteFilter ? list.filter((barn) => barn.siteId === siteFilter) : list;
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
    const needStages = cutBar || canSeeCost;
    Promise.all([
      needFilterCatalog ? getInventoryItems().catch(() => null) : Promise.resolve(null),
      needFilterCatalog ? getSuppliers().catch(() => null) : Promise.resolve(null),
      needStages
        ? apiFetch<{ items: ProductionStage[] }>("production-stages").catch(() => null)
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
  }, [cutBar, canAnalyse, canSeeCost]);

  useEffect(() => {
    const nav = navRef.current;
    const active = nav?.querySelector<HTMLElement>("[aria-current=page]");
    if (nav && active) nav.scrollLeft = active.offsetLeft - (nav.clientWidth - active.offsetWidth) / 2;
  }, [pathname]);

  // Reports behind a switched-off module are left out of the navigation.
  const links = (
    [
      ["/insights", copy.overview],
      ["/insights/purchasing", copy.purchasing],
      ["/insights/monthly", copy.monthly],
      ["/insights/stock", copy.stock],
      ["/insights/waste", copy.waste],
      ["/insights/expiry", copy.expiry],
      ["/insights/balance", copy.balance],
    ] as const
  ).filter(
    ([href]) =>
      dashboardTabEnabled(href, settings) &&
      (href !== "/insights/expiry" || settings.compliance_module_enabled),
  );

  const tabHidden =
    !dashboardTabEnabled(pathname, settings) ||
    (pathname.startsWith("/insights/expiry") && !settings.compliance_module_enabled);
  useEffect(() => {
    if (tabHidden) router.replace("/");
  }, [tabHidden, router]);

  const kindOf = (path: string): InsightsKind | "monthly" | null => {
    for (const kind of ["purchasing", "monthly", "stock", "waste", "expiry"] as const) {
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

  function applyFilters(form: HTMLFormElement, overrides: Partial<Record<InsightsFilterKey, string>> = {}) {
    const data = new FormData(form);
    const nextFilters: Partial<Record<InsightsFilterKey, string>> = {};
    for (const key of FILTER_BAR_KEYS) {
      const value = overrides[key] ?? String(data.get(key) ?? "");
      if (value) nextFilters[key] = value;
    }
    const siteId = nextFilters.site_id;
    if (siteId && nextFilters.barn_id) {
      const barnOk = sites.some(
        (site) => site.id === siteId && site.barns.some((barn) => barn.id === nextFilters.barn_id),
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
      const versionOf = (key: string) => settings.find((row) => row.key === key)?.tenant?.version ?? null;
      if (min) {
        await saveInsightsOverride({
          key: "cover_min_days",
          level: "tenant",
          value: Number.parseInt(min, 10),
          expected_version: versionOf("cover_min_days"),
        });
      }
      if (max) {
        await saveInsightsOverride({
          key: "cover_max_days",
          level: "tenant",
          value: Number.parseInt(max, 10),
          expected_version: versionOf("cover_max_days"),
        });
      }
      if (basis) {
        await saveInsightsOverride({
          key: "cover_demand_basis",
          level: "tenant",
          value: basis,
          expected_version: versionOf("cover_demand_basis"),
        });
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
      await deleteSavedView(view.id, view.version);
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
    const shared = canConfigure ? shareView : Boolean(owned?.shared_with_tenant);
    try {
      if (owned) {
        await updateSavedView(owned.id, {
          name: trimmed,
          route: pathname,
          params,
          shared_with_tenant: shared,
          expected_version: owned.version,
        });
      } else {
        await saveSavedView({
          name: trimmed,
          route: pathname,
          params,
          shared_with_tenant: shared,
        });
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
        : pathname.replace(/^\/insights\//, "").replace(/\W+/g, "-") || "insights";

    setPrintingDashboard(true);
    document.documentElement.style.setProperty(
      "--vp-print-footer",
      JSON.stringify(`${t.brandEyebrow} ${t.brand} · ${t.home.title} · ${stamp}`),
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
      if (document.querySelector("[data-report-pending]") && Date.now() - started < 8000) return;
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
        window.requestAnimationFrame(() => window.requestAnimationFrame(() => window.print()));
      });
    }, 120);
  }

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-start justify-between gap-x-4 gap-y-3">
        <div className="vp-page-header max-w-3xl space-y-1.5">
          <ModuleTitle
            title={t.home.title}
            helpSlug={pathname === "/" ? "dashboard" : "insights"}
            headingClassName="text-3xl font-semibold text-ink tracking-tight"
          />
          <p className="text-ink-muted leading-relaxed text-pretty text-sm sm:text-base">{t.home.subtitle}</p>
        </div>
        <div className="vp-print-only vp-print-brand">
          {/* eslint-disable-next-line @next/next/no-img-element -- locale brand lockup, printed as-is */}
          <img
            src={locale === "es_LATAM" ? "/brand/lockup-horizontal-es.png" : "/brand/lockup-horizontal-en.png"}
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
            <PrinterIcon className={pdfBusy ? "size-5 vp-insights-action__busy" : "size-5"} />
            <span role="tooltip" className="vp-insights-tip">
              {pdfBusy ? copy.savingPdf : copy.savePdf}
            </span>
          </button>
          {canExport && EXPORT_PATHS[pathname] ? (
            <button
              type="button"
              className="vp-insights-action min-h-10 border border-line px-3 text-sm font-medium text-ink focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal"
              onClick={() =>
                void downloadInsightsCsv(EXPORT_PATHS[pathname], searchParams.toString()).catch((err) =>
                  setScenarioError(formatApiError(err).guidance),
                )
              }
            >
              {copy.exportCsv}
            </button>
          ) : null}
          {canAnalyse && canSeeCost ? (
            <button
              type="button"
              className={`vp-insights-action vp-insights-action--deep group relative inline-flex min-h-10 items-center gap-2 border border-teal/60 bg-teal-soft/40 px-3 text-sm font-medium text-teal-deep focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal disabled:cursor-not-allowed disabled:opacity-50${
                aiAnalysisLoading ? " vp-insights-action--analyzing" : ""
              }`}
              disabled={aiAnalysisLoading}
              aria-busy={aiAnalysisLoading}
              aria-haspopup="dialog"
              aria-label={aiAnalysisLoading ? copy.runningDeepFinancialAnalysis : copy.runDeepFinancialAnalysis}
              title={copy.deepAnalysisTooltip}
              onClick={() => {
                setAiError(null);
                setAiDialogOpen(true);
              }}
            >
              <DeepAnalysisIcon className="size-5 shrink-0" analyzing={aiAnalysisLoading} />
              <span className="vp-insights-action__label" data-analyzing={aiAnalysisLoading ? "true" : undefined}>
                {aiAnalysisLoading ? copy.runningDeepFinancialAnalysis : copy.runDeepFinancialAnalysis}
              </span>
              <span role="tooltip" className="vp-insights-tip">
                {copy.deepAnalysisTooltip}
              </span>
            </button>
          ) : null}
        </div>
      </header>
      {canAnalyse ? (
        <nav
          ref={navRef}
          aria-label={t.home.title}
          className="vp-print-hide relative flex overflow-x-auto pr-8 sm:pr-0 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden shadow-[inset_0_-1px_0_var(--color-line)] [mask-image:linear-gradient(to_right,black_calc(100%-2rem),transparent)] sm:[mask-image:none]"
        >
          {links.map(([href, label]) => {
            const current =
              href === "/insights" ? pathname === "/insights" : pathname === href || pathname.startsWith(`${href}/`);
            const carryParams = new URLSearchParams(searchParams.toString());
            const target = kindOf(href);
            if (!target || !GROUP_BY_BY_KIND[target].includes(carryParams.get("group_by") ?? "")) {
              carryParams.delete("group_by");
            }
            const carryQuery = carryParams.toString();
            const carry = carryQuery ? `?${carryQuery}` : "";
            return (
              <Link
                key={href}
                href={`${href}${carry}`}
                className={tabClass(current)}
                aria-current={current ? "page" : undefined}
              >
                {label}
              </Link>
            );
          })}
        </nav>
      ) : null}

      {!cutBar ? null : (
        <form
          key={`${query}-${sites.length}`}
          ref={formRef}
          onSubmit={apply}
          aria-label={copy.filters}
          className="vp-print-hide text-sm grid grid-cols-2 items-end gap-3 sm:flex sm:flex-wrap sm:gap-x-4 border-b border-line/70 pb-4"
        >
          <label className="col-span-2 space-y-1 sm:w-52">
            <span className="block font-medium">{copy.site}</span>
            <select name="site_id" defaultValue={searchParams.get("site_id") ?? ""} className={fieldClass}>
              <option value="">{copy.allSites}</option>
              {sites.map((site) => (
                <option key={site.id} value={site.id}>
                  {site.code} · {site.name}
                </option>
              ))}
            </select>
          </label>
          <label className="col-span-2 space-y-1 sm:w-52">
            <span className="block font-medium">{copy.barn}</span>
            <select name="barn_id" defaultValue={searchParams.get("barn_id") ?? ""} className={fieldClass}>
              <option value="">{copy.allBarns}</option>
              {barns.map((barn) => (
                <option key={barn.id} value={barn.id}>
                  {barn.label}
                </option>
              ))}
            </select>
          </label>
          <label className="col-span-2 space-y-1 sm:w-44">
            <span className="block font-medium">{copy.stage}</span>
            <select name="stage_id" defaultValue={searchParams.get("stage_id") ?? ""} className={fieldClass}>
              <option value="">{copy.allStages}</option>
              {stages.map((stage) => (
                <option key={stage.id} value={stage.id}>
                  {stage.code} · {stageLabel(stage, locale)}
                </option>
              ))}
            </select>
          </label>
          <label className="col-span-2 space-y-1 sm:w-44">
            <span className="block font-medium">{copy.itemClass}</span>
            <select name="item_class" defaultValue={searchParams.get("item_class") ?? ""} className={fieldClass}>
              <option value="">{copy.allClasses}</option>
              {CLASSES.map(([value, key]) => (
                <option key={value} value={value}>
                  {cat[key]}
                </option>
              ))}
            </select>
          </label>
          <label className="col-span-2 space-y-1 sm:w-52">
            <span className="block font-medium">{copy.product}</span>
            <select name="item_id" defaultValue={searchParams.get("item_id") ?? ""} className={fieldClass}>
              <option value="">{copy.allProducts}</option>
              {items.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.code} · {item.name}
                </option>
              ))}
            </select>
          </label>
          <label className="col-span-2 space-y-1 sm:w-52">
            <span className="block font-medium">{copy.supplier}</span>
            <select name="supplier_id" defaultValue={searchParams.get("supplier_id") ?? ""} className={fieldClass}>
              <option value="">{copy.allSuppliers}</option>
              {suppliers.map((supplier) => (
                <option key={supplier.id} value={supplier.id}>
                  {supplier.code} · {supplier.name}
                </option>
              ))}
            </select>
          </label>
          {groupChoices.length > 0 ? (
            <label className="col-span-2 space-y-1 sm:w-40">
              <span className="block font-medium">{copy.groupBy}</span>
              <select
                name="group_by"
                defaultValue={groupChoices.includes(groupValue) ? groupValue : ""}
                className={fieldClass}
              >
                <option value="">{copy.groupNone}</option>
                {groupChoices.map((choice) => (
                  <option key={choice} value={choice}>
                    {groupLabel[choice]}
                  </option>
                ))}
              </select>
            </label>
          ) : null}
          <CutFields
            initialFrom={searchParams.get("from") ?? ""}
            initialTo={searchParams.get("to") ?? ""}
            copy={copy}
            tag={locale === "es_LATAM" ? "es-CO" : "en-US"}
            onPick={(from, to) => {
              if (formRef.current) applyFilters(formRef.current, { from, to });
            }}
          />
          <label className="col-span-2 space-y-1 sm:w-36">
            <span className="block font-medium">{copy.bucket}</span>
            <select name="bucket" defaultValue={searchParams.get("bucket") ?? ""} className={fieldClass}>
              <option value="">{copy.bucketDefault}</option>
              {INSIGHTS_BUCKETS.map((bucket) => (
                <option key={bucket} value={bucket}>
                  {copy.buckets[bucket]}
                </option>
              ))}
            </select>
          </label>
          <label className="col-span-2 space-y-1 sm:w-28">
            <span className="block font-medium">{copy.currency}</span>
            <input
              name="currency"
              defaultValue={searchParams.get("currency") ?? ""}
              placeholder={copy.currencyPlaceholder}
              className={fieldClass}
              autoComplete="off"
              spellCheck={false}
            />
          </label>
          {onStock ? (
            <div className="col-span-2 space-y-2 border border-line/70 rounded-sm p-3 sm:col-span-full">
              <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                <span className="font-medium">{copy.scenarioTitle}</span>
                {scenarioActive ? (
                  <span className="text-xs uppercase tracking-wide text-teal-deep" data-testid="scenario-badge">
                    {copy.scenarioBadge}
                  </span>
                ) : null}
              </div>
              <p className="text-xs text-ink-muted text-pretty">{copy.scenarioHelp}</p>
              <div className="grid gap-3 sm:grid-cols-3">
                <label className="space-y-1">
                  <span className="block font-medium">{copy.scenarioMin}</span>
                  <input
                    name="cover_min_days"
                    type="number"
                    min={0}
                    max={365}
                    defaultValue={searchParams.get("cover_min_days") ?? ""}
                    className={fieldClass}
                  />
                </label>
                <label className="space-y-1">
                  <span className="block font-medium">{copy.scenarioMax}</span>
                  <input
                    name="cover_max_days"
                    type="number"
                    min={1}
                    max={730}
                    defaultValue={searchParams.get("cover_max_days") ?? ""}
                    className={fieldClass}
                  />
                </label>
                <label className="space-y-1">
                  <span className="block font-medium">{copy.scenarioBasis}</span>
                  <select
                    name="cover_basis"
                    defaultValue={searchParams.get("cover_basis") ?? ""}
                    className={fieldClass}
                  >
                    <option value="">{copy.scenarioBasisDefault}</option>
                    <option value="trailing_days">{copy.scenarioBasisTrailing}</option>
                    <option value="tracking_window">{copy.scenarioBasisWindow}</option>
                    <option value="stock_policy">{copy.scenarioBasisPolicy}</option>
                  </select>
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
              {scenarioMessage ? <p className="vp-success text-sm">{scenarioMessage}</p> : null}
              {scenarioError ? (
                <FocusAlert focusKey={scenarioError} className="text-sm text-warn font-medium">
                  {scenarioError}
                </FocusAlert>
              ) : null}
            </div>
          ) : null}
          <div className="col-span-2 flex flex-wrap items-center gap-2">
            <button type="submit" className="min-h-10 px-4 py-2 text-sm">
              {copy.apply}
            </button>
            <button type="button" className={ghostButton} disabled={!filtered} onClick={() => router.replace(pathname)}>
              {copy.clear}
            </button>
            {canConfigure ? (
              <Link href="/admin/insights" className={`${ghostButton} inline-flex items-center`}>
                {copy.openConfigure}
              </Link>
            ) : null}
          </div>
        </form>
      )}

      {!cutBar ? null : (
        <form
          onSubmit={(event) => {
            event.preventDefault();
            saveView();
          }}
          className="vp-print-hide text-sm grid grid-cols-[1fr_auto] items-end gap-3 sm:flex sm:flex-wrap sm:gap-x-4"
        >
          <label className="col-span-2 space-y-1 sm:min-w-64">
            <span className="block font-medium">{copy.savedViews}</span>
            <select
              className={fieldClass}
              value={activeViewId}
              disabled={views.length === 0}
              onChange={(event) => {
                const view = views.find((row) => row.id === event.target.value);
                if (view) router.push(viewHref(view));
              }}
            >
              <option value="">{views.length === 0 ? copy.noSavedViews : copy.savedViews}</option>
              {views.map((view) => (
                <option key={view.id} value={view.id}>
                  {view.shared_with_tenant && !view.mine ? `${view.name} · ${copy.sharedView}` : view.name}
                </option>
              ))}
            </select>
          </label>
          {activeView?.mine ? (
            <button type="button" className={ghostButton} onClick={() => void removeView(activeView)}>
              {copy.deleteView}
            </button>
          ) : null}
          <label className="min-w-0 space-y-1 sm:w-52">
            <span className="block font-medium">{copy.viewName}</span>
            <input
              value={name}
              onChange={(event) => onViewName(event.target.value)}
              maxLength={120}
              className={fieldClass}
            />
          </label>
          {canConfigure ? (
            <label className="flex min-h-10 items-center gap-2">
              <input type="checkbox" checked={shareView} onChange={(event) => setShareView(event.target.checked)} />
              <span>{copy.shareView}</span>
            </label>
          ) : null}
          <button type="button" className={ghostButton} disabled={!name.trim()} onClick={() => void saveView()}>
            {copy.saveView}
          </button>
          {viewNotice ? (
            <p className="col-span-2 vp-success text-sm font-medium min-h-10 flex items-center" role="status">
              {copy.viewSaved}
            </p>
          ) : null}
        </form>
      )}

      {aiError ? (
        <FocusAlert
          focusKey={aiError}
          className="vp-print-hide flex items-center justify-between gap-3 border border-danger/40 bg-danger/10 px-3 py-2 text-sm text-danger"
        >
          <span>{aiError}</span>
          <button type="button" className="text-xs underline" onClick={() => setAiError(null)}>
            {copy.aiDismiss}
          </button>
        </FocusAlert>
      ) : null}
      <div
        className={
          canAnalyse ? "vp-insights-bi-coupled vp-print-live" : "vp-insights-bi-coupled"
        }
        data-ai-open={aiAnalysis ? "true" : undefined}
      >
        {aiAnalysis ? (
          <DeepFinancialAnalysisPanel
            data={aiAnalysis}
            biCoupled={aiBiCoupled}
            onDismiss={() => {
              setAiAnalysis(null);
              setAiBiCoupled(false);
            }}
          />
        ) : null}
        {canAnalyse && canSeeCost && aiDialogOpen ? (
          <DeepAnalysisDialog
            key={query}
            open={aiDialogOpen}
            onClose={() => setAiDialogOpen(false)}
            loading={aiAnalysisLoading}
            sites={sites}
            stages={stages}
            settings={settings}
            initial={{
              siteId: searchParams.get("site_id") ?? "",
              barnId: searchParams.get("barn_id") ?? "",
              stageId: searchParams.get("stage_id") ?? "",
              from: searchParams.get("from") ?? "",
              to: searchParams.get("to") ?? "",
              coverMin: searchParams.get("cover_min_days") ?? "",
              coverMax: searchParams.get("cover_max_days") ?? "",
              coverBasis: searchParams.get("cover_basis") ?? "",
            }}
            onRun={(config) => {
              const seq = ++aiReqSeq.current;
              setAiAnalysisLoading(true);
              setAiError(null);
              setAiDialogOpen(false);
              setAiBiCoupled(false);
              void apiFetch<DeepFinancialAnalysisPayload>("insights/ai-analysis", {
                method: "POST",
                idempotencyKey: newIdempotencyKey(),
                body: deepAnalysisBody(config),
              })
                .then((res) => {
                  if (aiReqSeq.current !== seq) return;
                  setAiAnalysis(res);
                  // Persist → v_bi_ai_assessments already happened server-side; refresh embed charts.
                  setBiRefreshSeq((n) => n + 1);
                  setAiBiCoupled(true);
                  const next = mergeDeepAnalysisHorizonIntoSearchParams(
                    new URLSearchParams(searchParams.toString()),
                    config,
                  );
                  const nextQuery = next.toString();
                  if (nextQuery !== searchParams.toString()) {
                    suppressAiResetRef.current = true;
                    router.replace(nextQuery ? `${pathname}?${nextQuery}` : pathname);
                  }
                })
                .catch((err) => {
                  if (aiReqSeq.current === seq) {
                    const formatted = formatApiError(err);
                    setAiError(formatted.guidance || copy.aiUnavailableError);
                    setAiBiCoupled(false);
                  }
                })
                .finally(() => {
                  if (aiReqSeq.current === seq) setAiAnalysisLoading(false);
                });
            }}
          />
        ) : null}

        {canAnalyse && resolveSupersetDashboardKind(pathname) ? (
          <SupersetEmbeddedCanvas
            dashboardKind={resolveSupersetDashboardKind(pathname)!}
            refreshSeq={viewsRevision + biRefreshSeq}
            fallback={children}
          />
        ) : (
          children
        )}
      </div>
    </div>
  );
}

function deepAnalysisBody(config: DeepAnalysisConfig): Record<string, unknown> {
  const body: Record<string, unknown> = {};
  if (config.site_id?.length) body.site_id = config.site_id;
  if (config.barn_id?.length) body.barn_id = config.barn_id;
  if (config.stage_id?.length) body.stage_id = config.stage_id;
  if (config.from) body.from = config.from;
  if (config.to) body.to = config.to;
  if (config.bucket) body.bucket = config.bucket;
  if (config.cover_min_days !== undefined) body.cover_min_days = config.cover_min_days;
  if (config.cover_max_days !== undefined) body.cover_max_days = config.cover_max_days;
  if (config.cover_basis) body.cover_basis = config.cover_basis;
  if (config.force_refresh) body.force_refresh = true;
  return body;
}
