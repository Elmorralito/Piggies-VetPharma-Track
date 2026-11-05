import { expect, type BrowserContext, type Page, test } from "@playwright/test";

const SITE_ID = "11111111-1111-4111-8111-111111111111";

type Persona = {
  role_codes: string[];
  site_role_grants: { role_code: string; site_id: string }[];
  site_permissions: { site_id: string; permissions: string[] }[];
};

const VETERINARIAN: Persona = {
  role_codes: ["veterinarian"],
  site_role_grants: [{ role_code: "veterinarian", site_id: SITE_ID }],
  site_permissions: [{ site_id: SITE_ID, permissions: ["compliance.manage"] }],
};

const TENANT_ADMIN: Persona = {
  role_codes: ["tenant_admin"],
  site_role_grants: [{ role_code: "tenant_admin", site_id: SITE_ID }],
  site_permissions: [],
};

const SETTINGS = {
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
};

/** Signed-in workbench without a backend: session cookie plus mocked BFF responses. */
async function signInAs(context: BrowserContext, page: Page, persona: Persona) {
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
      json: { tenant_id: "t-1", user_id: "u-1", email: "e2e@example.com", ...persona },
    }),
  );
  await page.route("**/api/proxy/**", (route) => {
    const path = new URL(route.request().url()).pathname.replace(/^\/api\/proxy\//, "");
    if (path === "tenant/settings") return route.fulfill({ json: SETTINGS });
    if (path === "locations/tree") {
      return route.fulfill({
        json: {
          sites: [
            { id: SITE_ID, code: "S1", name: "Site One", timezone: "UTC", is_active: true, barns: [] },
          ],
        },
      });
    }
    return route.fulfill({ json: { items: [] } });
  });
}

test.describe("user manual", () => {
  test("module ? button opens that module's guide", async ({ page, context }) => {
    await signInAs(context, page, VETERINARIAN);
    await page.goto("/compliance");
    const help = page.getByRole("link", { name: "Open the user manual for Compliance" });
    await expect(help).toBeVisible();
    await help.click();
    await expect(page).toHaveURL(/\/help\/compliance$/);
    await expect(page.getByRole("heading", { level: 2, name: "Compliance" })).toBeVisible();
    await expect(page.getByRole("navigation", { name: "On this page" })).toBeVisible();
  });

  test("restricted user only sees guides for modules they can open", async ({ page, context }) => {
    await signInAs(context, page, VETERINARIAN);
    await page.goto("/help");
    await expect(page.getByRole("heading", { level: 2, name: "User manual" })).toBeVisible();
    const main = page.getByRole("main");
    await expect(main.getByRole("link", { name: "Compliance", exact: true })).toBeVisible();
    await expect(main.getByRole("link", { name: "Catalog", exact: true })).toHaveCount(0);
    await expect(page.getByRole("link", { name: "Catalog", exact: true })).toHaveCount(0);

    await page.goto("/help/catalog");
    await expect(page.getByText("No access to this module")).toBeVisible();
  });

  test("unknown guide and disabled module show distinct panels", async ({ page, context }) => {
    await signInAs(context, page, TENANT_ADMIN);
    await page.goto("/help/not-a-module");
    await expect(page.getByText("Guide not found")).toBeVisible();

    await page.goto("/help/feed-mill");
    await expect(page.getByText("Module disabled for your tenant")).toBeVisible();
  });

  test("admin subpage ? deep-links to its manual section", async ({ page, context }) => {
    await signInAs(context, page, TENANT_ADMIN);
    await page.goto("/admin/uom");
    await page.getByRole("link", { name: /^Open the user manual for/ }).click();
    await expect(page).toHaveURL(/\/help\/admin#uom$/);
    await expect(page.locator("section#uom")).toBeInViewport();
  });

  test("glossary filter is accent-insensitive and reports no matches", async ({ page, context }) => {
    await signInAs(context, page, TENANT_ADMIN);
    await page.goto("/help/glossary");
    const filter = page.getByLabel("Filter glossary");
    await filter.fill("vfd revocation");
    await expect(page.locator("dt", { hasText: "VFD revocation" })).toBeVisible();
    await filter.fill("zzzz-nothing");
    await expect(page.getByText("No term matches that filter.")).toBeVisible();
  });
});
