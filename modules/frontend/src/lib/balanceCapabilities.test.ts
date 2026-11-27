import assert from "node:assert/strict";
import { describe, it } from "node:test";

import {
  balanceAlertMetricAvailable,
  balanceCapabilities,
  balanceMetricAvailable,
} from "./balanceCapabilities.ts";
import type { TenantSettings } from "./types.ts";

function settings(partial: Partial<TenantSettings>): TenantSettings {
  return {
    procurement_orders_enabled: true,
    procurement_receive_enabled: true,
    consume_module_enabled: true,
    ...partial,
  } as TenantSettings;
}

describe("balanceMetricAvailable", () => {
  it("gates ordered / received / consumed / ratio on module flags", () => {
    const off = settings({
      procurement_orders_enabled: false,
      procurement_receive_enabled: false,
      consume_module_enabled: false,
    });
    assert.equal(balanceMetricAvailable("ordered", off), false);
    assert.equal(balanceMetricAvailable("received", off), false);
    assert.equal(balanceMetricAvailable("consumed", off), false);
    assert.equal(balanceMetricAvailable("consumption_purchase_ratio", off), false);

    const consumeOnly = settings({
      procurement_orders_enabled: false,
      procurement_receive_enabled: false,
      consume_module_enabled: true,
    });
    assert.equal(balanceMetricAvailable("consumed", consumeOnly), true);
    assert.equal(balanceMetricAvailable("consumption_purchase_ratio", consumeOnly), false);

    const receiveOnly = settings({
      procurement_orders_enabled: false,
      procurement_receive_enabled: true,
      consume_module_enabled: false,
    });
    assert.equal(balanceMetricAvailable("received", receiveOnly), true);
    assert.equal(balanceMetricAvailable("consumed", receiveOnly), true);
    assert.equal(balanceMetricAvailable("consumption_purchase_ratio", receiveOnly), false);

    // Receive UI off: PO confirm auto-receives, so received (and proxy consumed) stay plottable.
    const ordersWithoutReceiveUi = settings({
      procurement_orders_enabled: true,
      procurement_receive_enabled: false,
      consume_module_enabled: false,
    });
    assert.equal(balanceMetricAvailable("ordered", ordersWithoutReceiveUi), true);
    assert.equal(balanceMetricAvailable("received", ordersWithoutReceiveUi), true);
    assert.equal(balanceMetricAvailable("consumed", ordersWithoutReceiveUi), true);
  });
});

describe("balanceAlertMetricAvailable", () => {
  it("does not alert on receipt-proxy consumed", () => {
    const receiveOnly = settings({
      procurement_orders_enabled: true,
      procurement_receive_enabled: true,
      consume_module_enabled: false,
    });
    assert.equal(balanceAlertMetricAvailable("ordered", receiveOnly), true);
    assert.equal(balanceAlertMetricAvailable("received", receiveOnly), true);
    assert.equal(balanceAlertMetricAvailable("consumed", receiveOnly), false);
    assert.equal(balanceAlertMetricAvailable("consumption_purchase_ratio", receiveOnly), false);
  });
});

describe("balanceCapabilities", () => {
  it("keeps full divergent policy when all modules are on", () => {
    const caps = balanceCapabilities(settings({}));
    assert.deepEqual([...caps.plotMetrics], ["ordered", "received", "consumed"]);
    assert.equal(caps.defaultScale, "baseline_pct");
    assert.ok(caps.allowedScales.includes("baseline_pct"));
    assert.equal(caps.showSupplyHemi, true);
    assert.equal(caps.showBurnHemi, true);
    assert.equal(caps.consumedIsProxy, false);
  });

  it("plots receipt-proxy consumed when consume is off but receive is on", () => {
    const caps = balanceCapabilities(
      settings({
        consume_module_enabled: false,
        procurement_orders_enabled: true,
        procurement_receive_enabled: true,
      }),
    );
    assert.deepEqual([...caps.plotMetrics], ["ordered", "received", "consumed"]);
    assert.equal(caps.defaultScale, "baseline_pct");
    assert.equal(caps.showBurnHemi, true);
    assert.equal(caps.consumedIsProxy, true);
    assert.equal(caps.tableMetrics.includes("consumption_purchase_ratio"), false);
  });

  it("keeps received (and proxy consumed) when Receive-at-site is off but Orders is on", () => {
    const caps = balanceCapabilities(
      settings({
        consume_module_enabled: false,
        procurement_orders_enabled: true,
        procurement_receive_enabled: false,
      }),
    );
    assert.deepEqual([...caps.plotMetrics], ["ordered", "received", "consumed"]);
    assert.equal(caps.consumedIsProxy, true);
  });

  it("keeps consume-only plot with baseline_pct", () => {
    const caps = balanceCapabilities(
      settings({
        consume_module_enabled: true,
        procurement_orders_enabled: false,
        procurement_receive_enabled: false,
      }),
    );
    assert.deepEqual([...caps.plotMetrics], ["consumed"]);
    assert.equal(caps.defaultScale, "baseline_pct");
    assert.equal(caps.showSupplyHemi, false);
    assert.equal(caps.showBurnHemi, true);
    assert.equal(caps.consumedIsProxy, false);
  });

  it("returns empty plot metrics when orders, receive, and consume are off", () => {
    const caps = balanceCapabilities(
      settings({
        consume_module_enabled: false,
        procurement_orders_enabled: false,
        procurement_receive_enabled: false,
      }),
    );
    assert.deepEqual([...caps.plotMetrics], []);
    assert.deepEqual([...caps.tableMetrics], []);
    assert.equal(caps.showSupplyHemi, false);
    assert.equal(caps.showBurnHemi, false);
    assert.equal(caps.consumedIsProxy, false);
  });
});
