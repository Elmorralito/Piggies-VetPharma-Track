import { expect, type BrowserContext, type Page, test } from "@playwright/test";

const SITE_ID = "11111111-1111-4111-8111-111111111111";
const OVERRIDE_ID = "22222222-2222-4222-8222-222222222222";

const ADMIN = {
  role_codes: ["tenant_admin"],
  site_role_grants: [{ role_code: "tenant_admin", site_id: SITE_ID }],
  site_permissions: [
    {
      site_id: SITE_ID,
      permissions: ["insights.view", "insights.configure", "insights.scope.assign"],
    },
  ],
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

function coverSetting(overrides: unknown[] = []) {
  return {
    key: "cover_min_days",
    group: "cover",
    kind: "int",
    description: "Below this many days of cover, stock is at risk.",
    default: 14,
    minimum: "0",
    maximum: "365",
    override_levels: ["item", "item_class", "site"],
    choices: null,
    tenant_managed: false,
    tenant: null,
    overrides,
  };
}

async function signInAsAdmin(context: BrowserContext, page: Page) {
  let overrides: {
    id: string;
    key: string;
    level: string;
    subject: string;
    value: unknown;
    version: number;
  }[] = [];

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
      json: { tenant_id: "t-1", user_id: "u-1", email: "admin@example.com", ...ADMIN },
    }),
  );
  await page.route("**/api/proxy/tenant/settings", (route) => route.fulfill({ json: SETTINGS }));
  await page.route("**/api/proxy/locations/**", (route) =>
    route.fulfill({ json: { sites: [{ id: SITE_ID, code: "N", name: "North", barns: [] }] } }),
  );
  await page.route("**/api/proxy/admin/users**", (route) => route.fulfill({ json: { items: [] } }));
  await page.route("**/api/proxy/insights/settings/overrides**", async (route) => {
    if (route.request().method() === "PUT") {
      const body = route.request().postDataJSON() as {
        key: string;
        level: string;
        subject: string;
        value: unknown;
      };
      overrides = [
        {
          id: OVERRIDE_ID,
          key: body.key,
          level: body.level,
          subject: body.subject || SITE_ID,
          value: body.value,
          version: 1,
        },
      ];
      await route.fulfill({ json: overrides[0] });
      return;
    }
    if (route.request().method() === "DELETE") {
      overrides = [];
      await route.fulfill({
        json: {
          id: OVERRIDE_ID,
          key: "cover_min_days",
          level: "site",
          subject: SITE_ID,
          value: 21,
          version: 1,
        },
      });
      return;
    }
    await route.continue();
  });
  await page.route("**/api/proxy/insights/settings/audit**", (route) =>
    route.fulfill({ json: { items: [] } }),
  );
  await page.route("**/api/proxy/insights/settings", (route) =>
    route.fulfill({
      json: {
        settings: [
          coverSetting(overrides),
          {
            key: "insights_module_enabled",
            group: "modules",
            kind: "bool",
            description: "Show Insights",
            default: true,
            minimum: null,
            maximum: null,
            override_levels: [],
            choices: null,
            tenant_managed: false,
            tenant: null,
            overrides: [],
          },
          {
            key: "insights_kpi_cards",
            group: "kpi",
            kind: "ordered_choice_list",
            description: "Insights cards",
            default: ["received_spend", "consumed_cost", "excess_value"],
            minimum: null,
            maximum: null,
            override_levels: [],
            choices: ["received_spend", "consumed_cost", "excess_value", "waste", "expiring"],
            tenant_managed: false,
            tenant: null,
            overrides: [],
          },
          {
            key: "landing_route_by_role",
            group: "landing",
            kind: "string_map",
            description: "Landing",
            default: { director: "/insights" },
            minimum: null,
            maximum: null,
            override_levels: [],
            choices: ["/", "/insights"],
            tenant_managed: false,
            tenant: null,
            overrides: [],
          },
        ],
      },
    }),
  );
}

test.describe("Insights Phase 4 admin", () => {
  test("set an override, see provenance, revoke to organization default", async ({ context, page }) => {
    await signInAsAdmin(context, page);
    await page.goto("/admin/insights");
    await expect(page.getByRole("heading", { name: "Insights configuration" })).toBeVisible();

    await page.locator("#overrides [role=combobox]").first().click();
    await page.locator('[role=option]').filter({ hasText: /cover_min_days/ }).first().click();
    await page.locator("#overrides [role=combobox]").nth(1).click();
    await page.locator('[role=option]').filter({ hasText: /site/ }).first().click();
    await page.getByLabel("Subject").fill(SITE_ID);
    await page.getByLabel("Value", { exact: true }).fill("21");
    await page.getByRole("button", { name: "Add override" }).click();

    await expect(page.getByTestId("override-provenance")).toContainText(`set for site ${SITE_ID}`);
    await expect(page.getByText("Override saved.")).toBeVisible();

    await page.getByRole("button", { name: "Revoke" }).click();
    await expect(page.getByText("Override revoked.")).toBeVisible();
    await expect(page.getByTestId("override-provenance")).toHaveCount(0);
  });

  test("Balance alert shows set-for provenance from band.levels, then org default", async ({
    context,
    page,
  }) => {
    await signInAsAdmin(context, page);

    let useOrgDefault = false;
    const siteLevels = {
      tracking_lookback_periods: "tenant",
      tracking_tolerance_mode: "tenant",
      tracking_tolerance_value: "site",
      tracking_metrics_alerting: "tenant",
    };
    const orgLevels = {
      tracking_lookback_periods: "tenant",
      tracking_tolerance_mode: "tenant",
      tracking_tolerance_value: "tenant",
      tracking_metrics_alerting: "tenant",
    };

    const alertRow = {
      item_id: "33333333-3333-4333-8333-333333333333",
      item_code: "MED",
      item_name: "Medicine",
      item_class: "medical_product",
      quantity_uom: "kg",
      site_id: SITE_ID,
      site_code: "N",
      site_name: "North",
      period_start: "2026-06-01",
      period_end: "2026-06-30",
      period_complete: true,
      has_alert: true,
      ordered: {
        current: "10",
        baseline: "5",
        lower: "4",
        upper: "6",
        status: "above",
        history: [],
      },
      received: {
        current: "1",
        baseline: "1",
        lower: "0",
        upper: "2",
        status: "within",
        history: [],
      },
      consumed: {
        current: "1",
        baseline: "1",
        lower: "0",
        upper: "2",
        status: "within",
        history: [],
      },
      received_from_suppliers: "1",
      received_from_transfers: "0",
      band: {
        lookback_periods: 3,
        tolerance_mode: "percent",
        tolerance_value: "50",
        alerting_metrics: ["ordered", "received", "consumed"],
        levels: siteLevels,
      },
      chart: [],
    };

    await page.route("**/api/proxy/consumption-tracking**", (route) => {
      if (route.request().url().includes("/summary")) {
        return route.fulfill({
          json: {
            above: 1,
            below: 0,
            stock_outs: 0,
            rows: 1,
            insufficient_history: 0,
            replenishment_drafts: null,
          },
        });
      }
      const levels = useOrgDefault ? orgLevels : siteLevels;
      return route.fulfill({
        json: {
          granularity: "month",
          lookback_periods: 3,
          tolerance_mode: "percent",
          tolerance_value: "25",
          chart_unit: null,
          chart_from: null,
          chart_to: null,
          items: [{ ...alertRow, band: { ...alertRow.band, levels } }],
          limit: 50,
        },
      });
    });
    await page.route("**/api/proxy/insights/display-config", (route) =>
      route.fulfill({
        json: {
          landing_route_by_role: { director: "/insights" },
          insights_kpi_cards: ["received_spend", "consumed_cost", "excess_value"],
          panel_kpi_cards: ["alerts_above", "alerts_below", "stock_outs", "replenishment_or_baseline"],
        },
      }),
    );
    await page.route("**/api/proxy/items**", (route) => route.fulfill({ json: { items: [] } }));

    await page.goto("/insights/balance?alerts=1");
    await expect(page.getByTestId("band-provenance")).toContainText("set for site N");

    useOrgDefault = true;
    await page.reload();
    await expect(page.getByTestId("band-provenance")).toContainText("organization default");
  });
});
