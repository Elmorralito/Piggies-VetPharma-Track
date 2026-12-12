import { expect, type BrowserContext, type Page, test } from "@playwright/test";

const SITE_ID = "11111111-1111-4111-8111-111111111111";
const BARN_ID = "22222222-2222-4222-8222-222222222222";
const SUPPLIER_ID = "33333333-3333-4333-8333-333333333333";
const IMPORT_ID = "44444444-4444-4444-8444-444444444444";

const USER_AUTH = {
  tenant_id: "t-1",
  user_id: "u-1",
  email: "buyer@example.com",
  role_codes: ["inventory_manager"],
  site_role_grants: [{ role_code: "inventory_manager", site_id: SITE_ID }],
  site_permissions: [
    {
      site_id: SITE_ID,
      permissions: [
        "procurement.orders",
        "procurement.orders.read",
        "procurement.receive",
        "catalog.write",
        "catalog.read",
      ],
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

const RECEIPT_IMPORT = {
  id: IMPORT_ID,
  supplier_id: SUPPLIER_ID,
  destination_site_id: SITE_ID,
  destination_barn_id: BARN_ID,
  state: "needs_review",
  created_by_user_id: "u-1",
  uploaded_at: "2026-01-16T17:09:31Z",
  receipt_date: "2026-01-16",
  intake_context: "general",
  destination_bin_id: null,
  document: {
    bundle_id: "55555555-5555-4555-8555-555555555555",
    sha256: "4500db31169d0000000000000000000000000000000000000000000000000000",
    mime_type: "application/pdf",
    byte_size: 4096,
    page_count: 2,
    original_filename: "Medicamentos 2 - Ivanagro.pdf",
  },
  extraction: {
    status: "completed",
    input_method: "pdf_text",
    blocking_codes: [],
    submission_blocked: false,
    invoice_numbers: ["FERI-- 1849798"],
    page_artifact_count: 2,
    pages: [],
    invoices: [],
    tables: [],
    lines: [],
    totals: [],
    ai_assist: null,
  },
};

const INITIAL_DRAFT_ORDER = {
  purchase_order_id: null,
  po_number: null,
  created: false,
  invoice_date: "2026-01-16",
  blocking_codes: ["TOTALS_NOT_RECONCILED"],
  review_codes: [],
  total_weight_kg: null,
  estimated_iva: null,
  sack_suggestion: null,
  reconciliation: {
    lines_sum: "444000",
    printed_base: "444000",
    printed_iva: "20154",
    printed_payable: "446000",
    printed_additive: "0",
    printed_subtractive: "0",
    money_delta: "-18154",
    used_manual_totals: false,
  },
  lines: [
    {
      description: "PIGGYFAST ORAL BTO X 10 KG",
      quantity: "2",
      unit_cost: "167500",
      matched_item_id: "66666666-6666-4666-8666-666666666661",
      included: true,
      reason: "included",
      discount_percent: "0",
      iva_percent: "5",
    },
    {
      description: "GUANTE LATEX TALLA L CJA X 100 UND",
      quantity: "2",
      unit_cost: "22650",
      matched_item_id: "66666666-6666-4666-8666-666666666662",
      included: true,
      reason: "included",
      discount_percent: "0",
      iva_percent: "19",
    },
    {
      description: "BUTAZINOL NF INY FCO X 50 ML",
      quantity: "1",
      unit_cost: "63700",
      matched_item_id: "66666666-6666-4666-8666-666666666663",
      included: true,
      reason: "included",
      discount_percent: null,
      iva_percent: null,
    },
  ],
  pending_products: [],
};

type CapturedPreviewPayload = {
  line_corrections?: Array<{
    line_index: number;
    quantity: number | null;
    unit_cost: number | null;
    discount_percent: number | null;
    iva_percent: number | null;
  }>;
  manual_lines?: Array<{
    item_id: string | null;
    description: string;
    quantity: number;
    unit_cost: number;
    discount_percent: number;
    iva_percent: number;
  }>;
};

const BASE_URL = process.env.PLAYWRIGHT_BASE_URL ?? "http://127.0.0.1:3000";

async function setupReceiptIntakeMocks(context: BrowserContext, page: Page) {
  const previewPayloads: CapturedPreviewPayload[] = [];

  await context.addCookies([
    {
      name: "vp_session",
      value: "e2e-dummy",
      url: BASE_URL,
      httpOnly: true,
      sameSite: "Strict",
    },
  ]);

  await page.route("**/api/auth/me", (route) => route.fulfill({ json: USER_AUTH }));
  await page.route("**/api/proxy/tenant/settings**", (route) => route.fulfill({ json: SETTINGS }));
  await page.route("**/api/proxy/locations/**", (route) =>
    route.fulfill({
      json: {
        sites: [
          {
            id: SITE_ID,
            code: "S1",
            name: "Main Farm",
            barns: [{ id: BARN_ID, code: "B1", name: "Central Pharmacy" }],
          },
        ],
      },
    }),
  );
  await page.route("**/api/proxy/procurement/suppliers**", (route) =>
    route.fulfill({
      json: { items: [{ id: SUPPLIER_ID, name: "Inversiones El Rebaño S.A.S." }] },
    }),
  );
  await page.route("**/api/proxy/items**", (route) =>
    route.fulfill({
      json: {
        items: [
          {
            id: "66666666-6666-4666-8666-666666666669",
            reference_product_id: "77777777-7777-4777-8777-777777777779",
            supplier_id: SUPPLIER_ID,
            code: "CAT-01",
            name: "DOBESAN CNE X 20 LT",
            base_uom: "ea",
            item_class: "supply",
            is_active: true,
            iva_percent: "19",
          },
        ],
      },
    }),
  );
  await page.route("**/api/proxy/products/tags**", (route) => route.fulfill({ json: { tags: [] } }));
  await page.route("**/api/proxy/products**", (route) => route.fulfill({ json: { items: [] } }));
  await page.route("**/api/proxy/uom/units**", (route) => route.fulfill({ json: { items: [] } }));
  await page.route("**/api/proxy/procurement/purchase-orders**", (route) =>
    route.fulfill({ json: { items: [] } }),
  );
  await page.route("**/api/proxy/procurement/receipt-ai-assist/**", (route) =>
    route.fulfill({ json: { items: [], next_cursor: null } }),
  );
  await page.route(`**/api/proxy/procurement/receipt-imports/${IMPORT_ID}/ai-assist/feedback**`, (route) =>
    route.fulfill({ json: { items: [] } }),
  );
  await page.route(`**/api/proxy/procurement/receipt-imports/${IMPORT_ID}/document/content**`, (route) =>
    route.fulfill({ status: 404, json: { detail: "no preview in e2e" } }),
  );
  await page.route(`**/api/proxy/procurement/receipt-imports/${IMPORT_ID}/purchase-order**`, (route) =>
    route.fulfill({ json: INITIAL_DRAFT_ORDER }),
  );
  await page.route(`**/api/proxy/procurement/receipt-imports/${IMPORT_ID}/purchase-order/preview**`, async (route) => {
    const body = route.request().postDataJSON() as CapturedPreviewPayload;
    previewPayloads.push(body);
    await route.fulfill({
      json: {
        ...INITIAL_DRAFT_ORDER,
        blocking_codes: [],
        review_codes: [],
        reconciliation: {
          ...INITIAL_DRAFT_ORDER.reconciliation,
          money_delta: "0",
        },
        lines: [
          {
            ...INITIAL_DRAFT_ORDER.lines[0],
            unit_cost: "159125",
            discount_percent: "5",
            iva_percent: "5",
          },
          INITIAL_DRAFT_ORDER.lines[1],
          {
            ...INITIAL_DRAFT_ORDER.lines[2],
            discount_percent: "0",
            iva_percent: "19",
          },
          ...(body.manual_lines ?? []).map((manual) => ({
            description: manual.description,
            quantity: String(manual.quantity),
            unit_cost: String(manual.unit_cost),
            matched_item_id: manual.item_id,
            included: Boolean(manual.item_id),
            reason: manual.item_id ? "included" : "unmatched",
            discount_percent: String(manual.discount_percent),
            iva_percent: String(manual.iva_percent),
          })),
        ],
      },
    });
  });
  await page.route(`**/api/proxy/procurement/receipt-imports/${IMPORT_ID}`, (route) =>
    route.fulfill({ json: RECEIPT_IMPORT }),
  );
  await page.route("**/api/proxy/procurement/receipt-imports?*", (route) =>
    route.fulfill({ json: { items: [RECEIPT_IMPORT] } }),
  );
  await page.route("**/api/proxy/procurement/receipt-imports", (route) =>
    route.fulfill({ json: { items: [RECEIPT_IMPORT] } }),
  );

  return { previewPayloads };
}

test.describe("Receipt Intake EditablePrefsTable", () => {
  test("edits Discount % and IVA %, recalculates totals live, submits corrections, and reorders Total column cleanly", async ({
    context,
    page,
  }) => {
    const { previewPayloads } = await setupReceiptIntakeMocks(context, page);

    await page.goto(`/procurement/receipt-intake?import_id=${IMPORT_ID}`);

    const tableRegion = page.locator('[aria-label="Products read from the receipt"]');
    await expect(tableRegion).toBeVisible();

    const table = tableRegion.locator("table.vp-prefs-table--editable");
    await expect(table).toBeVisible();

    // Verify all 6 columns render in order.
    const headers = table.locator("thead th");
    await expect(headers).toHaveCount(6);
    await expect(headers.nth(0)).toContainText("Product");
    await expect(headers.nth(1)).toContainText("Qty");
    await expect(headers.nth(2)).toContainText("Unit price (COP)");
    await expect(headers.nth(3)).toContainText("Discount (%)");
    await expect(headers.nth(4)).toContainText("IVA (%)");
    await expect(headers.nth(5)).toContainText("Total");

    // Row 3 had null discount_percent and iva_percent -> both default to "0".
    const row3Discount = table.getByRole("textbox", { name: "3. Discount (%)" });
    const row3Iva = table.getByRole("textbox", { name: "3. IVA (%)" });
    await expect(row3Discount).toHaveValue("0");
    await expect(row3Iva).toHaveValue("0");

    // Initial calculated totals:
    // Row 1: 2 * 167,500 * 1.00 * 1.05 = 351,750
    // Row 2: 2 * 22,650 * 1.00 * 1.19 = 53,907
    // Row 3: 1 * 63,700 * 1.00 * 1.00 = 63,700
    const rows = table.locator("tbody tr");
    await expect(rows.nth(0).locator(".vp-editable-total__value")).toContainText("351,750");
    await expect(rows.nth(1).locator(".vp-editable-total__value")).toContainText("53,907");
    await expect(rows.nth(2).locator(".vp-editable-total__value")).toContainText("63,700");
    await expect(table.locator("tfoot")).toContainText("469,357");

    // Invalid discount (> 100) marks cell invalid and clears line total to em-dash.
    const row1Discount = table.getByRole("textbox", { name: "1. Discount (%)" });
    await row1Discount.fill("150");
    await expect(row1Discount).toHaveAttribute("aria-invalid", "true");
    await expect(rows.nth(0).locator(".vp-editable-total__value")).toHaveText("—");

    // Valid edit: Row 1 Discount -> 5% (2 * 167,500 * 0.95 * 1.05 = 334,162.50 -> 334,163 or 334,162.5)
    await row1Discount.fill("5");
    await expect(row1Discount).not.toHaveAttribute("aria-invalid", "true");
    await expect(row1Discount.locator("..")).toHaveClass(/vp-editable-cell--dirty/);
    await expect(rows.nth(0).locator(".vp-editable-total__value")).toContainText("334,16");

    // Edit Row 3 IVA -> 19% (1 * 63,700 * 1.19 = 75,803)
    await row3Iva.fill("19");
    await expect(rows.nth(2).locator(".vp-editable-total__value")).toContainText("75,803");

    // Apply corrections and verify POST /purchase-order/preview payload includes discount_percent & iva_percent.
    await expect(page.getByText("The order was not opened. The receipt totals do not add up:")).toBeVisible();
    await page.getByRole("button", { name: "Apply & re-check totals" }).click();

    await expect.poll(() => previewPayloads.length).toBe(1);
    expect(previewPayloads[0].line_corrections).toEqual([
      { line_index: 0, quantity: null, unit_cost: null, discount_percent: 5, iva_percent: null },
      { line_index: 2, quantity: null, unit_cost: null, discount_percent: null, iva_percent: 19 },
    ]);
    await expect(page.getByText("The order was not opened. The receipt totals do not add up:")).toBeHidden();

    // Open TablePrefsControl gear and move "Total" up to column 0 to verify tfoot colspan stays aligned.
    await tableRegion.getByRole("button", { name: /Organize/i }).click();
    const totalMoveUp = page.getByRole("button", { name: /Move up: Total/i });
    for (let step = 0; step < 5; step += 1) {
      await totalMoveUp.click();
    }
    await page.getByRole("button", { name: "Close", exact: true }).click();

    await expect(headers.nth(0)).toContainText("Total");
    const tfootColspanSum = await table.locator("tfoot tr td").evaluateAll((cells) =>
      cells.reduce((acc, td) => acc + Number(td.getAttribute("colspan") ?? "1"), 0),
    );
    expect(tfootColspanSum).toBe(6);

    // Add a missing product row manually, pick supplier catalog item (auto-fills IVA 19%), and verify live total.
    await tableRegion.getByRole("button", { name: "Add missing product" }).click();
    await expect(rows).toHaveCount(4);

    const row4Select = table.getByRole("combobox", { name: "4. Supplier catalog item (optional)" });
    await row4Select.fill("DOBESAN");
    await page.getByRole("option", { name: "DOBESAN CNE X 20 LT" }).click();
    await expect(table.getByRole("textbox", { name: "4. IVA (%)" })).toHaveValue("19");

    await table.getByRole("textbox", { name: "4. Qty" }).fill("2");
    await table.getByRole("textbox", { name: "4. Unit price (COP)" }).fill("10000");
    await expect(rows.nth(3).locator(".vp-editable-total__value")).toContainText("23,800");

    // Submit preview and verify manual_lines payload includes the added item.
    await page.getByRole("button", { name: "Apply & re-check totals" }).click();
    await expect.poll(() => previewPayloads.length).toBe(2);
    expect(previewPayloads[1].manual_lines).toEqual([
      {
        item_id: "66666666-6666-4666-8666-666666666669",
        description: "DOBESAN CNE X 20 LT",
        quantity: 2,
        unit_cost: 10000,
        discount_percent: 0,
        iva_percent: 19,
      },
    ]);

    // Remove the manual row and verify row count returns to 3.
    await table.getByRole("button", { name: "4. Remove added product" }).click();
    await expect(rows).toHaveCount(3);
  });
});
