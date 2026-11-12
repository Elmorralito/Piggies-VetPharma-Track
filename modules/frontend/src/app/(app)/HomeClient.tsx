"use client";

import { useMemo } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { useMessages } from "@/i18n/LocaleProvider";
import { grantRoleCodes, hasPermission, hasTenantAdmin, ROLE_TENANT_ADMIN } from "@/lib/acl";
import { MODULE_ACCESS, moduleAccessDecision } from "@/lib/modules";

import { PanelSituation } from "./PanelSituation";
import { PanelTriage } from "./PanelTriage";
import { WorkingStockPanel } from "./WorkingStockPanel";

const BALANCE_ROLES = ["inventory_manager", "approver", "director", ROLE_TENANT_ADMIN] as const;

/** Operational Panel: triage + working stock. Overview lives at `/insights`. */
export default function HomeClient() {
  const h = useMessages().home;
  const { auth, settings, selectedBinId } = useSelectedBin();
  const roles = useMemo(() => grantRoleCodes(auth), [auth]);
  const canSeeBalance =
    hasTenantAdmin(auth) ||
    hasPermission(auth, "insights.view") ||
    BALANCE_ROLES.some((role) => roles.has(role));
  const canAnalyse = moduleAccessDecision(MODULE_ACCESS.insights, auth, settings) === "allowed";
  // Working stock is location-scoped; hide the rail until a working location is set.
  const showWorkingStock = Boolean(selectedBinId);

  return (
    <div
      className={
        showWorkingStock ? "grid gap-6 xl:grid-cols-[minmax(0,1fr)_19.5rem] xl:items-start" : "space-y-6"
      }
    >
      <div className={showWorkingStock ? "min-w-0 space-y-8 order-2 xl:order-1" : "min-w-0 space-y-8"}>
        {canSeeBalance ? (
          <PanelTriage />
        ) : (
          <p className="vp-panel text-sm text-ink-muted text-pretty">{h.balanceRestricted}</p>
        )}
        {canAnalyse ? <PanelSituation /> : null}
        {showWorkingStock ? null : <p className="text-sm text-ink-muted text-pretty">{h.stockAppearsWhenLocated}</p>}
      </div>

      {showWorkingStock ? (
        <aside
          className="order-1 xl:order-2 xl:sticky xl:top-4 vp-tile space-y-3 min-w-0"
          aria-labelledby="home-stock-heading"
        >
          <WorkingStockPanel />
        </aside>
      ) : null}
    </div>
  );
}
