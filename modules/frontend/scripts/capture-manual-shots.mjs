/**
 * One-off capture of each workbench module for the user manual.
 * Uses the real screens with example rows so the pictures show purpose, not empty states.
 * Run: PLAYWRIGHT_BROWSERS_PATH=$HOME/Library/Caches/ms-playwright node scripts/capture-manual-shots.mjs
 */
import { mkdir } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { chromium } from "@playwright/test";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const outDir = path.join(root, "public", "manual");
const base = process.env.PLAYWRIGHT_BASE_URL ?? "http://127.0.0.1:3000";

const SITE = "11111111-1111-4111-8111-111111111111";
const BARN = "22222222-2222-4222-8222-222222222222";
const PEN = "33333333-3333-4333-8333-333333333333";
const BIN = "44444444-4444-4444-8444-444444444444";
const ITEM_FEED = "55555555-5555-4555-8555-555555555555";
const ITEM_MED = "66666666-6666-4666-8666-666666666666";
const PRODUCT = "77777777-7777-4777-8777-777777777777";
const SUPPLIER = "88888888-8888-4888-8888-888888888888";
const PO = "99999999-9999-4999-8999-999999999999";
const USER = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";
const RATION = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb";

const tree = {
  sites: [
    {
      id: SITE,
      code: "NORTH",
      name: "North farm",
      timezone: "America/Bogota",
      country_code: "CO",
      is_active: true,
      barns: [
        {
          id: BARN,
          code: "B2",
          name: "Barn 2",
          is_active: true,
          pens: [
            {
              id: PEN,
              code: "P1",
              name: "Pen 1",
              is_active: true,
              bins: [
                {
                  id: BIN,
                  code: "BIN-A",
                  name: "Bin A",
                  is_active: true,
                },
              ],
            },
          ],
        },
      ],
    },
  ],
};

const settings = {
  pen_bin_hierarchy_enabled: false,
  compliance_module_enabled: true,
  replenishment_module_enabled: true,
  transfers_module_enabled: true,
  ledger_module_enabled: true,
  feed_mill_module_enabled: true,
  consume_module_enabled: true,
  procurement_requests_enabled: true,
  procurement_orders_enabled: true,
  procurement_receive_enabled: true,
  fefo_consume_enabled: true,
  allow_access_requests: true,
  count_variance_tolerance: "0",
  count_approver_threshold: null,
  count_stale_days: 7,
  tracking_granularity: "month",
  tracking_lookback_periods: 3,
  tracking_tolerance_mode: "percent",
  tracking_tolerance_value: "25",
  default_locale: "en_US",
};

const items = [
  {
    id: ITEM_FEED,
    code: "CORN",
    name: "Ground corn",
    item_class: "feed_ingredient",
    base_uom: "kg",
    is_active: true,
    reference_product_id: PRODUCT,
    supplier_id: SUPPLIER,
  },
  {
    id: ITEM_MED,
    code: "AMOX",
    name: "Amoxicillin 100 mL",
    item_class: "medical_product",
    base_uom: "doses",
    is_active: true,
    requires_vfd: true,
    withdrawal_days: 14,
    reference_product_id: PRODUCT,
    supplier_id: SUPPLIER,
  },
];

const products = [
  {
    id: PRODUCT,
    code: "CORN-REF",
    name: "Ground corn",
    item_class: "feed_ingredient",
    base_uom: "kg",
    is_active: true,
  },
];

const suppliers = [{ id: SUPPLIER, code: "FERI", name: "Feriagro", is_active: true }];

function metric(current, status = "within") {
  return {
    current,
    baseline: "100",
    lower: "75",
    upper: "125",
    status,
    history: [
      { period_start: "2026-07-01", quantity: "90" },
      { period_start: "2026-08-01", quantity: "110" },
      { period_start: "2026-09-01", quantity: "100" },
    ],
  };
}

const tracking = {
  granularity: "month",
  lookback_periods: 3,
  tolerance_mode: "percent",
  tolerance_value: "25",
  chart_unit: "month",
  chart_from: "2026-07-01",
  chart_to: "2026-10-01",
  limit: 50,
  items: [
    {
      item_id: ITEM_FEED,
      item_code: "CORN",
      item_name: "Ground corn",
      quantity_uom: "kg",
      site_id: SITE,
      site_code: "NORTH",
      site_name: "North farm",
      period_start: "2026-10-01",
      period_end: "2026-10-31",
      period_complete: false,
      has_alert: false,
      consumed: metric("80"),
      ordered: metric("120"),
      received: metric("100"),
      received_from_suppliers: "100",
      received_from_transfers: "0",
      chart: [
        {
          period_start: "2026-08-01",
          ordered: "90",
          received: "90",
          consumed: "80",
          ordered_band: { baseline: "100", lower: "75", upper: "125" },
          received_band: { baseline: "100", lower: "75", upper: "125" },
          consumed_band: { baseline: "100", lower: "75", upper: "125" },
        },
        {
          period_start: "2026-09-01",
          ordered: "110",
          received: "100",
          consumed: "95",
          ordered_band: { baseline: "100", lower: "75", upper: "125" },
          received_band: { baseline: "100", lower: "75", upper: "125" },
          consumed_band: { baseline: "100", lower: "75", upper: "125" },
        },
        {
          period_start: "2026-10-01",
          ordered: "120",
          received: "100",
          consumed: "80",
          ordered_band: { baseline: "100", lower: "75", upper: "125" },
          received_band: { baseline: "100", lower: "75", upper: "125" },
          consumed_band: { baseline: "100", lower: "75", upper: "125" },
        },
      ],
    },
  ],
};

const purchaseOrder = {
  id: PO,
  po_number: "PO-1042",
  status: "CONFIRMED",
  supplier_id: SUPPLIER,
  destination_site_id: SITE,
  supplier_invoice_ref: "FERI1889419",
  cancelled_at: null,
  confirmed_at: "2026-10-20T12:00:00Z",
  lines: [
    {
      line_id: "cccccccc-cccc-4ccc-8ccc-cccccccccccc",
      line_number: 1,
      item_id: ITEM_FEED,
      qty_ordered: "500",
      qty_uom: "kg",
      unit_cost: "1.20",
      currency: "USD",
      qty_received: "200",
      line_status: "PARTIAL",
      cancelled_at: null,
    },
  ],
};

function jsonFor(pathname) {
  const p = pathname.replace(/^\/api\/proxy\//, "");
  if (p === "tenant/settings") return settings;
  if (p.startsWith("locations/tree")) return tree;
  if (p.startsWith("items")) return { items };
  if (p.startsWith("products")) return { items: products };
  if (p.startsWith("procurement/suppliers")) return { items: suppliers };
  if (p === `procurement/purchase-orders/${PO}`) return purchaseOrder;
  if (p.startsWith("procurement/purchase-orders")) return { items: [purchaseOrder] };
  if (p.startsWith("purchase-requests")) {
    return {
      items: [
        {
          id: "dddddddd-dddd-4ddd-8ddd-dddddddddddd",
          destination_site_id: SITE,
          status: "approved",
          version: 2,
          note: "Restock barn 2",
          purchase_order_id: null,
          lines: [
            {
              line_id: "eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee",
              line_number: 1,
              item_id: ITEM_FEED,
              qty_requested: "500",
              qty_uom: "kg",
            },
          ],
        },
      ],
    };
  }
  if (p.startsWith("consumption-tracking")) return tracking;
  if (p.startsWith("stock/bins/") && p.endsWith("/contents")) {
    return {
      bin_id: BIN,
      lines: [{ item_id: ITEM_FEED, quantity: "240", quantity_uom: "kg" }],
    };
  }
  if (p.startsWith("uom/units") || p.startsWith("admin/uom")) {
    return {
      types: [{ id: "uom-mass", code: "mass", name: "Mass", is_active: true }],
      units: [
        { id: "uom-kg", code: "kg", name: "Kilogram", type_id: "uom-mass", type_code: "mass", is_active: true },
        { id: "uom-dose", code: "doses", name: "Doses", type_id: "uom-dose", type_code: "dose", is_active: true },
      ],
      items: [
        { code: "kg", name: "Kilogram", type_id: "uom-mass", type_code: "mass" },
        { code: "doses", name: "Doses", type_id: "uom-dose", type_code: "dose" },
      ],
    };
  }
  if (p.startsWith("transfers")) {
    return {
      items: [
        {
          transfer_id: "ffffffff-ffff-4fff-8fff-ffffffffffff",
          status: "initiated",
          item_id: ITEM_FEED,
          source_bin_id: BIN,
          destination_bin_id: BIN,
          outbound_transaction_id: null,
          inbound_transaction_id: null,
        },
      ],
    };
  }
  if (p.startsWith("replenishment/policies")) {
    return {
      items: [
        {
          policy_id: "12121212-1212-4121-8121-121212121212",
          item_id: ITEM_FEED,
          bin_id: BIN,
          average_daily_demand: "5",
          lead_time_days: "7",
          safety_stock: "10",
          quantity_uom: "kg",
          is_active: true,
          reorder_point: "45",
        },
      ],
    };
  }
  if (p.startsWith("replenishment/requests")) {
    return {
      items: [
        {
          request_id: "13131313-1313-4131-8131-131313131313",
          status: "draft",
          version: 1,
          item_id: ITEM_FEED,
          bin_id: BIN,
          suggested_qty: "45",
        },
      ],
    };
  }
  if (p.startsWith("compliance/animal-groups")) {
    return { items: [{ id: "14141414-1414-4141-8141-141414141414", code: "GILTS", name: "Gilts barn 2", site_id: SITE }] };
  }
  if (p.startsWith("compliance/vfds")) {
    return {
      items: [
        {
          id: "15151515-1515-4151-8151-151515151515",
          authorization_code: "VFD-2026-014",
          version: 1,
          item_id: ITEM_MED,
          animal_group_id: "14141414-1414-4141-8141-141414141414",
          revoked_at: null,
        },
      ],
    };
  }
  if (p === `feed-mill/rations/${RATION}` || p.startsWith("feed-mill/rations")) {
    const ration = {
      id: RATION,
      name: "Ceba starter",
      version: 1,
      target_stage: "ceba",
      lines: [{ item_id: ITEM_FEED, pct_inclusion: "100" }],
    };
    if (p === `feed-mill/rations/${RATION}`) return ration;
    return { items: [ration] };
  }
  if (p.startsWith("feed-mill/batches")) {
    return {
      items: [
        {
          id: "16161616-1616-4161-8161-161616161616",
          ration_id: RATION,
          lot_code: "MILL-8F3A",
          quantity: "1000",
          quantity_uom: "kg",
        },
      ],
    };
  }
  if (p.startsWith("ledger/transactions")) {
    return {
      items: [
        {
          transaction_id: "17171717-1717-4171-8171-171717171717",
          movement_type: "receipt",
          item_code: "CORN",
          item_name: "Ground corn",
          quantity: "200",
          quantity_uom: "kg",
          bin_code: "BIN-A",
          lot_code: "LOT-19",
          actor_display_name: "Jordan Lee",
          occurred_at: "2026-10-20T15:00:00Z",
          already_corrected: false,
        },
      ],
    };
  }
  if (p.startsWith("admin/users")) {
    return {
      items: [
        {
          id: USER,
          email: "jordan@north.example.com",
          display_name: "Jordan Lee",
          site_role_grants: [{ role_code: "inventory_manager", site_id: SITE }],
        },
      ],
    };
  }
  if (p === "authorization/roles") {
    return [
      { code: "inventory_manager", name: "Inventory manager", is_system: true, permissions: ["stock.consume"] },
    ];
  }
  if (p === "authorization/permissions") {
    return [{ code: "stock.consume", label: "Consume stock" }];
  }
  if (p.startsWith("admin/access-requests")) {
    return {
      items: [
        {
          id: "a1",
          requester_email: "maria.lopez@north.example.com",
          requester_sub: "sub-1",
          requester_provider: "google",
          message: "New barn supervisor at North farm.",
          status: "pending",
          created_at: "2026-10-25T14:10:00Z",
          expires_at: "2026-11-24T14:10:00Z",
        },
        {
          id: "a2",
          requester_email: "j.ortiz@north.example.com",
          requester_sub: "sub-2",
          requester_provider: "cognito",
          message: null,
          status: "pending",
          created_at: "2026-10-26T09:42:00Z",
          expires_at: "2026-11-25T09:42:00Z",
        },
      ],
    };
  }
  return { items: [] };
}

const shots = [
  ["login", "/login", false],
  ["dashboard", "/", true],
  ["locations", "/locations", true],
  ["catalog", "/catalog", true],
  ["consume", "/stock/consume", true],
  ["procurement", "/procurement", true],
  ["receipt-intake", "/procurement/receipt-intake", true],
  ["transfers", "/transfers", true],
  ["ledger", "/ledger", true],
  ["replenishment", "/replenishment", true],
  ["compliance", "/compliance", true],
  ["feed-mill", "/feed-mill", true],
  ["admin", "/admin", true],
  ["access-requests", "/admin/access-requests", true],
];

// Matches the app's own breakpoint for switching the sidebar into the floating
// mobile nav sheet (WorkbenchShell `lg:`), so the manual shows the same layout
// the reader actually has at their window width.
const VIEWPORTS = [
  { suffix: "", width: 1440, height: 900 },
  { suffix: "-mobile", width: 390, height: 844 },
];

const browser = await chromium.launch();
await mkdir(outDir, { recursive: true });

try {
  for (const [name, route, signedIn] of shots) {
    for (const viewport of VIEWPORTS) {
      const context = await browser.newContext({
        viewport: { width: viewport.width, height: viewport.height },
        deviceScaleFactor: 1,
      });
      if (signedIn) {
        await context.addCookies([
          {
            name: "vp_session",
            value: "manual-shot",
            url: base,
            httpOnly: true,
            sameSite: "Strict",
          },
        ]);
        await context.addInitScript((binId) => {
          window.sessionStorage.setItem("vp_selected_bin", binId);
        }, BIN);
      }
      const page = await context.newPage();
      await page.route("**/api/auth/oauth/providers", (hit) =>
        hit.fulfill({ json: { google: true, github: true, cognito: true, direct_portal: true } }),
      );
      await page.route("**/api/auth/me", (hit) =>
        hit.fulfill({
          json: {
            tenant_id: "t-1",
            user_id: USER,
            email: "admin@north.example.com",
            role_codes: ["tenant_admin"],
            site_role_grants: [{ role_code: "tenant_admin", site_id: SITE }],
            site_permissions: [],
          },
        }),
      );
      await page.route("**/api/proxy/**", (hit) => {
        const pathname = new URL(hit.request().url()).pathname;
        return hit.fulfill({ json: jsonFor(pathname) });
      });
      await page.goto(`${base}${route}`, { waitUntil: "networkidle" });
      await page.addStyleTag({
        content: "nextjs-portal, [data-nextjs-toast], [data-nextjs-dialog-overlay] { display: none !important; }",
      });
      await page.waitForTimeout(250);
      const file = path.join(outDir, `${name}${viewport.suffix}.jpg`);
      await page.screenshot({ path: file, type: "jpeg", quality: 72, fullPage: false });
      console.log("wrote", file);
      await context.close();
    }
  }
} finally {
  await browser.close();
}
