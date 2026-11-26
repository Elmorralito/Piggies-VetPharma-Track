import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { dashboardTabEnabled } from "./dashboardTabs.ts";
import type { TenantSettings } from "./types.ts";

const settings = {
  dashboard_purchasing_enabled: false,
  dashboard_monthly_enabled: true,
  dashboard_deep_analysis_enabled: false,
} as TenantSettings;

describe("dashboardTabEnabled", () => {
  it("keeps Panel and Overview on and honors the other tabs", () => {
    assert.equal(dashboardTabEnabled("/", settings), true);
    assert.equal(dashboardTabEnabled("/insights", settings), true);
    assert.equal(dashboardTabEnabled("/insights/purchasing", settings), false);
    assert.equal(dashboardTabEnabled("/insights/monthly", settings), true);
    assert.equal(dashboardTabEnabled("/insights/stock", settings), true);
    assert.equal(dashboardTabEnabled("/insights/deep-analysis", settings), false);
  });
});
