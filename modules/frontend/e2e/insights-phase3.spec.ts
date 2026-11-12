import { expect, type BrowserContext, type Page, test } from "@playwright/test";

const SITE_ID = "11111111-1111-4111-8111-111111111111";

const DIRECTOR = {
  role_codes: ["director"],
  site_role_grants: [{ role_code: "director", site_id: SITE_ID }],
  site_permissions: [{ site_id: SITE_ID, permissions: ["insights.view"] }],
};

const SETTINGS = {
  allow_access_requests: false,
  pen_bin_hierarchy_enabled: false,
  compliance_module_enabled: true,
  replenishment_module_enabled: true,
  transfers_module_enabled: true,
  ledger_module_enabled: true,
  feed_mill_module_enabled: false,
  consume_module_enabled: true,
  procurement_requests_enabled: true,
  procurement_orders_enabled: true,
  procurement_receive_enabled: true,
  fefo_consume_enabled: true,
  count_variance_tolerance: "0",
  count_approver_threshold: null,
  count_stale_days: 7,
  tracking_granularity: "month",
  tracking_lookback_periods: 3,
  tracking_tolerance_mode: "percent",
  tracking_tolerance_value: "25",
  default_locale: "en_US",
  session_idle_timeout_minutes: 60,
  dashboard_purchasing_enabled: true,
  dashboard_monthly_enabled: true,
  dashboard_stock_enabled: true,
  dashboard_waste_enabled: true,
  dashboard_balance_enabled: true,
};

async function signInAsDirector(context: BrowserContext, page: Page) {
  await context.addCookies([
    {
      name: "vp_session",
      value: "e2e-dummy",
      url: "http://127.0.0.1:3000",
      httpOnly: true,
      sameSite: "Strict",
    },
  ]);
  await page.route("**/api/auth/me", (route) =>
    route.fulfill({
      json: { tenant_id: "t-1", user_id: "u-1", email: "director@example.com", ...DIRECTOR },
    }),
  );
  await page.route("**/api/v1/tenant/settings", (route) => route.fulfill({ json: SETTINGS }));
  await page.route("**/api/v1/locations/**", (route) =>
    route.fulfill({ json: { sites: [{ id: SITE_ID, code: "N", name: "North", barns: [] }] } }),
  );
  await page.route("**/api/v1/consumption-tracking/summary", (route) =>
    route.fulfill({
      json: {
        above: 1,
        below: 0,
        stock_outs: 0,
        rows: 1,
        insufficient_history: 0,
        replenishment_drafts: 2,
      },
    }),
  );
  await page.route("**/api/v1/consumption-tracking?**", (route) => route.fulfill({ json: { items: [] } }));
  await page.route("**/api/v1/insights/stock**", (route) => route.fulfill({ json: { places: 0, rows: [] } }));
  await page.route("**/api/v1/insights/**", (route) =>
    route.fulfill({
      json: {
        meta: { cost_visible: true, scope: { mode: "inherit_grants", sites: 1 }, notes: [] },
        received: { movements: 0 },
        consumed: { movements: 0 },
        excess: { places: 0, at_risk_places: 0, stock_out_places: 0 },
        waste: { movements: 0 },
        top_overbought: [],
        top_at_risk: [],
        comparisons: [],
        comparison_total: 0,
      },
    }),
  );
  await page.route("**/api/v1/items**", (route) => route.fulfill({ json: { items: [] } }));
  await page.route("**/api/v1/procurement/suppliers**", (route) => route.fulfill({ json: { items: [] } }));
  await page.route("**/api/v1/production-stages**", (route) => route.fulfill({ json: { items: [] } }));
}

test.describe("Insights Phase 3", () => {
  test("/counts keeps the query on /insights/balance", async ({ context, page }) => {
    await signInAsDirector(context, page);
    await page.goto("/counts?item_id=abc&alerts=1");
    await expect(page).toHaveURL(/\/insights\/balance\?item_id=abc&alerts=1/);
  });

  test("Panel cards expose KpiExplainer copy from the manual", async ({ context, page }) => {
    await signInAsDirector(context, page);
    await page.goto("/");
    await expect(page.getByRole("heading", { name: "Needs attention" })).toBeVisible();
    const tip = page.locator("summary").filter({ hasText: "i" }).first();
    await expect(tip).toBeVisible();
    await tip.click();
    await expect(page.getByText("Measures higher than usual in the current period.")).toBeVisible();
  });
});
