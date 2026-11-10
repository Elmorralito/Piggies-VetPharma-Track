"use client";

import { useSearchParams } from "next/navigation";
import { useEffect, useRef, type ReactNode } from "react";
import { createPortal } from "react-dom";

import { useSelectedBin } from "@/components/AppProviders";
import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import { grantRoleCodes, hasPermission, hasTenantAdmin, ROLE_TENANT_ADMIN } from "@/lib/acl";
import { dashboardTabEnabled } from "@/lib/dashboardTabs";
import { MODULE_ACCESS, moduleAccessDecision } from "@/lib/modules";

import HomeClient from "../HomeClient";
import TrackingClient from "./balance/TrackingClient";
import { MonthlyReport } from "./MonthlyReport";
import type { ChartArchive } from "./balance/TrackingClient";
import { setPrintingDashboard } from "./dashboardConfig";
import { InsightsView } from "./InsightsView";

const BALANCE_ROLES = ["inventory_manager", "approver", "director", ROLE_TENANT_ADMIN] as const;
const PRINT_BODY_CLASS = "vp-printing";
const ITEM_CLASSES = [
  ["supply", "itemClassSupply"],
  ["feed_ingredient", "itemClassFeedIngredient"],
  ["supervised_supply", "itemClassSupervisedSupply"],
  ["medical_product", "itemClassMedicalProduct"],
] as const;

type Props = {
  archive: ChartArchive;
  onDone: () => void;
};

/**
 * Print job for the dashboard. The tab on screen prints exactly as it looks (the shell around it is hidden
 * by the print stylesheet). The other tabs follow it, each on its own page, drawn with the same components
 * and classes. Then the browser's print dialog opens, where "Save as PDF" keeps a file.
 */
export function DashboardReport({ archive, onDone }: Props) {
  const t = useMessages();
  const copy = t.insights;
  const { locale } = useLocale();
  const { auth, settings, sites } = useSelectedBin();
  const doneRef = useRef(onDone);
  doneRef.current = onDone;
  const roles = grantRoleCodes(auth);
  const canAnalyse = moduleAccessDecision(MODULE_ACCESS.insights, auth, settings) === "allowed";
  const canBalance =
    hasTenantAdmin(auth) ||
    hasPermission(auth, "insights.view") ||
    BALANCE_ROLES.some((role) => roles.has(role));

  useEffect(() => {
    const started = Date.now();
    const previousTitle = document.title;
    let printed = false;
    let fallback = 0;

    // Tables list every row while the job runs; the footer names the report on each page.
    setPrintingDashboard(true);
    const stamp = new Intl.DateTimeFormat(locale === "es_LATAM" ? "es-CO" : "en-US", {
      dateStyle: "medium",
      timeStyle: "short",
    }).format(new Date());
    document.documentElement.style.setProperty(
      "--vp-print-footer",
      JSON.stringify(`${t.brandEyebrow} ${t.brand} · ${t.home.title} · ${stamp}`),
    );

    function cleanup() {
      setPrintingDashboard(false);
      document.documentElement.style.removeProperty("--vp-print-footer");
      document.body.classList.remove(PRINT_BODY_CLASS);
      document.title = previousTitle;
    }

    function finish() {
      window.removeEventListener("afterprint", finish);
      window.clearTimeout(fallback);
      cleanup();
      doneRef.current();
    }

    const timer = window.setInterval(() => {
      if (document.querySelector("[data-report-pending]") && Date.now() - started < 20000) return;
      window.clearInterval(timer);
      printed = true;
      const day = new Date();
      const iso = `${day.getFullYear()}-${String(day.getMonth() + 1).padStart(2, "0")}-${String(day.getDate()).padStart(2, "0")}`;
      // Browsers propose the page title as the file name.
      document.title = `${locale === "es_LATAM" ? "panel" : "dashboard"}-${iso}`;
      document.body.classList.add(PRINT_BODY_CLASS);
      window.addEventListener("afterprint", finish);
      fallback = window.setTimeout(finish, 10 * 60 * 1000);
      const fonts = document.fonts?.ready ?? Promise.resolve();
      void fonts.then(() => {
        window.requestAnimationFrame(() => window.requestAnimationFrame(() => window.print()));
      });
    }, 250);

    return () => {
      window.clearInterval(timer);
      if (!printed) cleanup();
    };
    // The messages are stable per locale; the job starts once per mount.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [locale]);

  const tabs: { href: string; label: string; body: ReactNode; newPage: boolean; filtered: boolean }[] = [];
  if (canAnalyse) {
    const candidates = [
      { href: "/", label: copy.overview, body: <HomeClient />, newPage: false, filtered: true },
      {
        href: "/insights/purchasing",
        label: copy.purchasing,
        body: <InsightsView kind="purchasing" />,
        newPage: true,
        filtered: true,
      },
      { href: "/insights/monthly", label: copy.monthly, body: <MonthlyReport />, newPage: true, filtered: true },
      { href: "/insights/stock", label: copy.stock, body: <InsightsView kind="stock" complete />, newPage: false, filtered: true },
      { href: "/insights/waste", label: copy.waste, body: <InsightsView kind="waste" />, newPage: false, filtered: true },
    ];
    if (settings.compliance_module_enabled) {
      candidates.push({
        href: "/insights/expiry",
        label: copy.expiry,
        body: <InsightsView kind="expiry" complete />,
        newPage: false,
        filtered: true,
      });
    }
    tabs.push(...candidates.filter((tab) => dashboardTabEnabled(tab.href, settings)));
    if (canBalance && dashboardTabEnabled("/insights/balance", settings)) {
      tabs.push({
        href: "/insights/balance",
        label: copy.balance,
        body: <TrackingClient framed archive={archive} unpaged />,
        newPage: true,
        filtered: false,
      });
    }
  }

  const search = useSearchParams();
  const groupLabel: Record<string, string> = {
    site: copy.groupSite,
    barn: copy.groupBarn,
    stage: copy.groupStage,
    item: copy.groupItem,
    supplier: copy.groupSupplier,
  };
  const classKey = ITEM_CLASSES.find(([value]) => value === search.get("item_class"))?.[1];
  const siteChoice = sites.find((site) => site.id === search.get("site_id"));
  const groupChoice = groupLabel[search.get("group_by") ?? ""];
  const filters: [string, string][] = [];
  if (siteChoice) filters.push([copy.site, `${siteChoice.code} · ${siteChoice.name}`]);
  if (classKey) filters.push([copy.itemClass, t.catalog[classKey]]);
  if (groupChoice) filters.push([copy.groupBy, groupChoice]);
  if (search.get("from")) filters.push([copy.from, search.get("from") ?? ""]);
  if (search.get("to")) filters.push([copy.to, search.get("to") ?? ""]);

  if (tabs.length === 0) return null;

  return createPortal(
    <div className="vp-print-root" lang={locale === "es_LATAM" ? "es" : "en"} aria-hidden="true">
      <main className="vp-main">
        <div className="vp-main-channel">
          <div className="vp-page space-y-5">
            <p className="vp-print-contents">
              <strong>{copy.printContents}</strong>{" "}
              {tabs.map((tab, index) => `${index + 1}. ${tab.label}`).join("  ·  ")}
            </p>
            {filters.length > 0 ? (
              <dl className="vp-print-config" aria-label={copy.filters}>
                {filters.map(([label, value]) => (
                  <div key={label}>
                    <dt>{label}</dt>
                    <dd>{value}</dd>
                  </div>
                ))}
              </dl>
            ) : null}
            {tabs.map((tab, index) => (
              <section
                key={tab.href}
                className={`vp-print-section space-y-4${tab.newPage ? " vp-print-break" : ""}`}
              >
                <h3 className="vp-print-heading">
                  <span className="vp-print-number">{index + 1}</span>
                  {tab.label}
                </h3>
                {tab.body}
              </section>
            ))}
          </div>
        </div>
      </main>
    </div>,
    document.body,
  );
}
