import type { TenantSettings } from "@/lib/types";

/** Dashboard tabs an organization can hide. Panel (`/`) and Overview (`/insights`) stay on. */
export const DASHBOARD_TAB_FLAGS = [
  { href: "/insights/purchasing", flag: "dashboard_purchasing_enabled" },
  { href: "/insights/monthly", flag: "dashboard_monthly_enabled" },
  { href: "/insights/stock", flag: "dashboard_stock_enabled" },
  { href: "/insights/waste", flag: "dashboard_waste_enabled" },
  { href: "/insights/balance", flag: "dashboard_balance_enabled" },
  { href: "/insights/deep-analysis", flag: "dashboard_deep_analysis_enabled" },
] as const;

export type DashboardTabFlag = (typeof DASHBOARD_TAB_FLAGS)[number]["flag"];

export function dashboardTabEnabled(href: string, settings: TenantSettings): boolean {
  if (href === "/" || href === "" || href === "/insights") return true;
  const tab = DASHBOARD_TAB_FLAGS.find((item) => href === item.href || href.startsWith(`${item.href}/`));
  if (!tab) return true;
  return settings[tab.flag] !== false;
}
