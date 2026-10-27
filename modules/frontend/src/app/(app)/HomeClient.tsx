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
    <div className="space-y-5">
      <header className="vp-page-header max-w-3xl">
        <ModuleTitle
          title={h.title}
          helpSlug="dashboard"
          headingClassName="text-3xl font-semibold text-ink tracking-tight"
        />
        <p className="text-ink-muted mt-1.5 leading-relaxed text-sm sm:text-base">{h.subtitle}</p>
        {!showWorkingStock ? (
          <p className="mt-2 text-sm text-ink-muted">{h.stockAppearsWhenLocated}</p>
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
              <Suspense fallback={<p className="text-ink-muted py-6">{h.balanceLoading}</p>}>
                <TrackingClient embedded />
              </Suspense>
            </section>
          ) : (
            <p className="vp-panel text-sm text-ink-muted">{h.balanceRestricted}</p>
          )}
        </div>

        {showWorkingStock ? (
          <aside
            className="order-1 xl:order-2 xl:sticky xl:top-4"
            aria-labelledby="home-stock-heading"
          >
            <div className="vp-panel py-4">
              <WorkingStockPanel />
            </div>
          </aside>
        ) : null}
      </div>
    </div>
  );
}
