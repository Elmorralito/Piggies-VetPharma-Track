"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useMemo } from "react";

import type { AuthContext, SiteNode } from "@/lib/types";

const NAV = [
  { href: "/", label: "Site home", roles: null },
  { href: "/locations", label: "Locations", roles: ["inventory_manager"] },
  { href: "/catalog", label: "Catalog", roles: ["inventory_manager"] },
  { href: "/stock/consume", label: "Consume by FEFO", roles: ["inventory_manager"] },
  { href: "/procurement", label: "Procurement", roles: ["inventory_manager"] },
  { href: "/transfers", label: "Transfers", roles: ["inventory_manager"] },
  { href: "/counts", label: "Counts", roles: ["inventory_manager", "approver"] },
  { href: "/ledger", label: "Ledger corrections", roles: ["inventory_manager"] },
  { href: "/replenishment", label: "Replenishment", roles: ["inventory_manager", "approver"] },
  { href: "/compliance", label: "Compliance", roles: ["veterinarian", "inventory_manager"] },
  { href: "/feed-mill", label: "Feed mill", roles: ["inventory_manager"] },
  { href: "/admin/grants", label: "Role grants", roles: ["inventory_manager"] },
] as const;

function grantCodes(auth: AuthContext): Set<string> {
  return new Set(auth.site_role_grants.map((g) => g.role_code));
}

type Props = {
  auth: AuthContext;
  sites: SiteNode[];
  selectedBinId: string | null;
  onSelectBin: (binId: string) => void;
  children: React.ReactNode;
};

export function WorkbenchShell({
  auth,
  sites,
  selectedBinId,
  onSelectBin,
  children,
}: Props) {
  const pathname = usePathname();
  const codes = useMemo(() => grantCodes(auth), [auth]);

  const visibleNav = NAV.filter((item) => {
    if (item.roles === null) return true;
    return item.roles.some((role) => codes.has(role));
  });

  return (
    <div className="min-h-screen grid grid-cols-1 lg:grid-cols-[280px_1fr]">
      <aside className="border-r border-line bg-surface/80 backdrop-blur-sm px-4 py-5 flex flex-col gap-6">
        <div>
          <p className="text-xs uppercase tracking-[0.18em] text-ink-muted">VetPharma Track</p>
          <h1 className="text-2xl font-semibold text-ink mt-1 leading-tight">Barn workbench</h1>
          <p className="text-sm text-ink-muted mt-1 code">{auth.email}</p>
        </div>

        <nav className="flex flex-col gap-1" aria-label="Primary">
          {visibleNav.map((item) => {
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`px-3 py-2 rounded-sm text-sm transition-colors ${
                  active
                    ? "bg-teal text-surface-raised"
                    : "text-ink hover:bg-teal-soft"
                }`}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>

        <div className="flex-1 overflow-auto">
          <p className="text-xs uppercase tracking-[0.14em] text-ink-muted mb-2">
            Site → barn → pen → bin
          </p>
          {sites.length === 0 ? (
            <p className="text-sm text-ink-muted">
              No locations yet.{" "}
              <Link href="/locations" className="text-teal underline">
                Create a site
              </Link>
              .
            </p>
          ) : (
            <ul className="space-y-3 text-sm">
              {sites.map((site) => (
                <li key={site.id}>
                  <p className="font-medium text-ink">
                    {site.name}{" "}
                    <span className="code text-ink-muted text-xs">{site.code}</span>
                  </p>
                  <ul className="mt-1 ml-2 space-y-2 border-l border-line pl-2">
                    {site.barns.map((barn) => (
                      <li key={barn.id}>
                        <p className="text-ink-muted">{barn.name}</p>
                        <ul className="ml-2 space-y-1">
                          {barn.pens.map((pen) => (
                            <li key={pen.id}>
                              <p className="text-xs text-ink-muted">{pen.name}</p>
                              <ul className="ml-1">
                                {pen.bins.map((bin) => {
                                  const selected = selectedBinId === bin.id;
                                  return (
                                    <li key={bin.id}>
                                      <button
                                        type="button"
                                        onClick={() => onSelectBin(bin.id)}
                                        className={`w-full text-left px-2 py-1 rounded-sm text-xs code ${
                                          selected
                                            ? "bg-teal-soft text-teal-deep"
                                            : "hover:bg-ground-deep/40"
                                        }`}
                                      >
                                        {bin.code} · {bin.name}
                                      </button>
                                    </li>
                                  );
                                })}
                              </ul>
                            </li>
                          ))}
                        </ul>
                      </li>
                    ))}
                  </ul>
                </li>
              ))}
            </ul>
          )}
        </div>

        <form action="/api/auth/logout" method="post">
          <button
            type="submit"
            className="w-full border border-line px-3 py-2 text-sm hover:bg-block-soft"
          >
            Sign out
          </button>
        </form>
      </aside>

      <main className="px-4 py-6 sm:px-8 lg:px-10">{children}</main>
    </div>
  );
}
