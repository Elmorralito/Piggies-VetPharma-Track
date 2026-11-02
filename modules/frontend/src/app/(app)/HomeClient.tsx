"use client";

import { Suspense, useMemo } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { ModuleTitle } from "@/components/ModuleTitle";
import { useMessages } from "@/i18n/LocaleProvider";
import { grantRoleCodes, hasTenantAdmin, ROLE_TENANT_ADMIN } from "@/lib/acl";

import TrackingClient from "./counts/TrackingClient";
import { WorkingStockPanel } from "./WorkingStockPanel";

const BALANCE_ROLES = ["inventory_manager", "approver", ROLE_TENANT_ADMIN] as const;

export default function HomeClient() {
  const t = useMessages();
  const h = t.home;
  const { auth, selectedBinId } = useSelectedBin();
  const roles = useMemo(() => grantRoleCodes(auth), [auth]);
  const canSeeBalance =
    hasTenantAdmin(auth) || BALANCE_ROLES.some((role) => roles.has(role));
  // Working stock is location-scoped; hide the rail until a working location is set.
  const showWorkingStock = Boolean(selectedBinId);

  return (
    <div className="space-y-5 sm:space-y-6">
      <header className="vp-page-header max-w-3xl space-y-1.5">
        <ModuleTitle
          title={h.title}
          helpSlug="dashboard"
          headingClassName="text-3xl font-semibold text-ink tracking-tight"
        />
        <p className="text-ink-muted leading-relaxed text-pretty text-sm sm:text-base">
          {h.subtitle}
        </p>
        {!showWorkingStock ? (
          <p className="text-sm text-ink-muted text-pretty">{h.stockAppearsWhenLocated}</p>
        ) : null}
      </header>

      <div
        className={
          showWorkingStock
            ? "grid gap-6 xl:grid-cols-[minmax(0,1fr)_19.5rem] xl:items-start"
            : undefined
        }
      >
        <div
          className={
            showWorkingStock ? "min-w-0 space-y-4 order-2 xl:order-1" : "min-w-0 space-y-4"
          }
        >
          {canSeeBalance ? (
            <section aria-labelledby="home-balance-heading">
              <Suspense
                fallback={
                  <p className="text-ink-muted py-6 text-sm" role="status">
                    {h.balanceLoading}
                  </p>
                }
              >
                <TrackingClient embedded />
              </Suspense>
            </section>
          ) : (
            <p className="vp-panel text-sm text-ink-muted text-pretty">{h.balanceRestricted}</p>
          )}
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
    </div>
  );
}
