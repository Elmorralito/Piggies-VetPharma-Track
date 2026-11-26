import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { MODULE_ACCESS, moduleAccessDecision } from "./moduleAccess.ts";
import type { AuthContext, TenantSettings } from "./types.ts";

const settings = {
  compliance_module_enabled: true,
  replenishment_module_enabled: true,
  transfers_module_enabled: true,
  ledger_module_enabled: true,
  feed_mill_module_enabled: true,
  consume_module_enabled: true,
  procurement_requests_enabled: true,
  procurement_orders_enabled: true,
  procurement_receive_enabled: true,
} as TenantSettings;

function auth(opts: { roles?: string[]; permissions?: string[] }): AuthContext {
  const siteId = "00000000-0000-4000-8000-000000000001";
  const roles = opts.roles ?? [];
  return {
    tenant_id: "00000000-0000-4000-8000-000000000099",
    user_id: "00000000-0000-4000-8000-000000000002",
    email: "t@example.com",
    display_name: "Test",
    role_codes: roles,
    site_role_grants: roles.map((role_code) => ({ role_code, site_id: siteId })),
    site_permissions: opts.permissions
      ? [{ site_id: siteId, permissions: opts.permissions }]
      : [],
  };
}

describe("moduleAccessDecision", () => {
  it("gates Insights on insights.view, not inventory_manager alone", () => {
    assert.equal(
      moduleAccessDecision(MODULE_ACCESS.insights, auth({ roles: ["inventory_manager"] }), settings),
      "forbidden",
    );
    assert.equal(
      moduleAccessDecision(
        MODULE_ACCESS.insights,
        auth({ roles: ["director"], permissions: ["insights.view", "insights.cost.view"] }),
        settings,
      ),
      "allowed",
    );
    assert.equal(
      moduleAccessDecision(
        MODULE_ACCESS.insights,
        auth({ roles: ["custom_analyst"], permissions: ["insights.view"] }),
        settings,
      ),
      "allowed",
    );
  });

  it("keeps feed storage with stock readers, not director/approver by role", () => {
    assert.equal(
      moduleAccessDecision(MODULE_ACCESS.feedStorage, auth({ roles: ["director"] }), settings),
      "forbidden",
    );
    assert.equal(
      moduleAccessDecision(
        MODULE_ACCESS.feedStorage,
        auth({
          roles: ["inventory_manager"],
          permissions: ["stock.read", "receipts.read", "locations.read"],
        }),
        settings,
      ),
      "allowed",
    );
  });

  it("limits replenishment approve to replenishment.approve holders", () => {
    assert.equal(
      moduleAccessDecision(
        MODULE_ACCESS.replenishmentApprove,
        auth({
          roles: ["inventory_manager"],
          permissions: ["replenishment.read", "replenishment.write"],
        }),
        settings,
      ),
      "forbidden",
    );
    assert.equal(
      moduleAccessDecision(
        MODULE_ACCESS.replenishmentApprove,
        auth({ roles: ["approver"], permissions: ["replenishment.approve"] }),
        settings,
      ),
      "allowed",
    );
  });

  it("limits compliance to compliance.* holders", () => {
    assert.equal(
      moduleAccessDecision(MODULE_ACCESS.compliance, auth({ roles: ["inventory_manager"] }), settings),
      "forbidden",
    );
    assert.equal(
      moduleAccessDecision(
        MODULE_ACCESS.compliance,
        auth({ roles: ["veterinarian"], permissions: ["compliance.read", "compliance.write"] }),
        settings,
      ),
      "allowed",
    );
  });
});
