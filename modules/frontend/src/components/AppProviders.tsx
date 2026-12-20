"use client";

import { createAppQueryClient } from "@papita/web-data";
import { QueryClientProvider } from "@tanstack/react-query";
import { createContext, useContext, useEffect, useRef, useState } from "react";

import { ErrorPanel } from "@/components/ErrorPanel";
import { WorkbenchShell } from "@/components/WorkbenchShell";
import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import { resolveLocale } from "@/i18n/locales";
import { hasTenantAdmin } from "@/lib/acl";
import {
  apiFetch,
  formatApiError,
  onApiGetCacheClear,
  setApiGetCacheScope,
  setViewerIsTenantAdmin,
} from "@/lib/api";
import "@/lib/referenceData";
import type { AuthContext, LocationTree, SiteNode, TenantSettings } from "@/lib/types";

const BIN_KEY = "vp_selected_bin";

function binStorageKey(tenantId?: string | null, userId?: string | null): string {
  return tenantId && userId ? `${BIN_KEY}:${tenantId}:${userId}` : BIN_KEY;
}

function readStoredBin(storageKey: string): string | null {
  try {
    const scoped = window.localStorage.getItem(storageKey);
    if (scoped) return scoped;
    if (storageKey !== BIN_KEY) {
      const legacyLocal = window.localStorage.getItem(BIN_KEY);
      if (legacyLocal) return legacyLocal;
    }
    return window.sessionStorage.getItem(BIN_KEY);
  } catch {
    return null;
  }
}

function writeStoredBin(storageKey: string, binId: string | null): void {
  try {
    if (binId) {
      window.localStorage.setItem(storageKey, binId);
    } else {
      window.localStorage.removeItem(storageKey);
    }
    if (storageKey !== BIN_KEY) {
      window.sessionStorage.removeItem(BIN_KEY);
    }
  } catch {
    // Ignore storage quota / privacy-mode errors; in-memory selection still works.
  }
}

function binStillActive(sites: SiteNode[], binId: string): boolean {
  return sites.some(
    (site) =>
      site.is_active &&
      site.barns.some(
        (barn) =>
          barn.is_active &&
          barn.pens.some(
            (pen) =>
              pen.is_active &&
              pen.bins.some((bin) => bin.is_active && bin.id === binId),
          ),
      ),
  );
}

/** Prefer the first active storage bin so Operate work starts located. */
function firstActiveBinId(sites: SiteNode[]): string | null {
  for (const site of sites) {
    if (!site.is_active) continue;
    for (const barn of site.barns) {
      if (!barn.is_active) continue;
      for (const pen of barn.pens) {
        if (!pen.is_active) continue;
        for (const bin of pen.bins) {
          if (bin.is_active) return bin.id;
        }
      }
    }
  }
  return null;
}

type BinContextValue = {
  selectedBinId: string | null;
  sites: SiteNode[];
  auth: AuthContext;
  settings: TenantSettings;
  selectBin: (binId: string) => void;
  refreshSettings: () => Promise<void>;
  refreshSites: () => Promise<SiteNode[]>;
  refreshAuth: () => Promise<void>;
};

export const SelectedBinContext = createContext<BinContextValue>({
  selectedBinId: null,
  sites: [],
  auth: {
    tenant_id: "",
    user_id: "",
    email: "",
    role_codes: [],
    site_role_grants: [],
    site_permissions: [],
  },
  settings: {
    allow_access_requests: false,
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
    count_variance_tolerance: "0",
    count_approver_threshold: null,
    count_stale_days: 7,
    tracking_granularity: "month",
    tracking_lookback_periods: 3,
    tracking_tolerance_mode: "percent",
    tracking_tolerance_value: "25",
    default_locale: "en_US",
    session_idle_timeout_minutes: 15,
    feed_weight_uom: "kg",
  },
  selectBin: () => undefined,
  refreshSettings: async () => undefined,
  refreshSites: async () => [],
  refreshAuth: async () => undefined,
});

export function useSelectedBin() {
  return useContext(SelectedBinContext);
}

export function AppProviders({ children }: { children: React.ReactNode }) {
  const t = useMessages();
  const { applyTenantDefaultLocale } = useLocale();
  const [auth, setAuth] = useState<AuthContext | null>(null);
  const [sites, setSites] = useState<SiteNode[]>([]);
  const [settings, setSettings] = useState<TenantSettings>({
    allow_access_requests: false,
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
    count_variance_tolerance: "0",
    count_approver_threshold: null,
    count_stale_days: 7,
    tracking_granularity: "month",
    tracking_lookback_periods: 3,
    tracking_tolerance_mode: "percent",
    tracking_tolerance_value: "25",
    default_locale: "en_US",
    session_idle_timeout_minutes: 15,
    feed_weight_uom: "kg",
  });
  const [selectedBinId, setSelectedBinId] = useState<string | null>(null);
  const binKeyRef = useRef<string>(BIN_KEY);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(
    null,
  );

  function normalizeSettings(body: TenantSettings): TenantSettings {
    return {
      ...body,
      fefo_consume_enabled: body.fefo_consume_enabled !== false,
      consume_module_enabled: body.consume_module_enabled !== false,
      procurement_requests_enabled: body.procurement_requests_enabled !== false,
      procurement_orders_enabled: body.procurement_orders_enabled !== false,
      procurement_receive_enabled: body.procurement_receive_enabled !== false,
      dashboard_purchasing_enabled: body.dashboard_purchasing_enabled !== false,
      dashboard_monthly_enabled: body.dashboard_monthly_enabled !== false,
      dashboard_stock_enabled: body.dashboard_stock_enabled !== false,
      dashboard_waste_enabled: body.dashboard_waste_enabled !== false,
      dashboard_balance_enabled: body.dashboard_balance_enabled !== false,
      dashboard_deep_analysis_enabled: body.dashboard_deep_analysis_enabled !== false,
      session_idle_timeout_minutes: body.session_idle_timeout_minutes ?? 15,
      feed_weight_uom: body.feed_weight_uom ?? "kg",
    };
  }

  async function refreshSettings() {
    const body = await apiFetch<TenantSettings>("tenant/settings");
    setSettings(normalizeSettings(body));
    applyTenantDefaultLocale(resolveLocale(body.default_locale));
  }

  function resolveBinSelection(
    sites: SiteNode[],
    preferred: string | null,
    storageKey: string,
  ): string | null {
    if (preferred && binStillActive(sites, preferred)) {
      writeStoredBin(storageKey, preferred);
      return preferred;
    }
    const fallback = firstActiveBinId(sites);
    writeStoredBin(storageKey, fallback);
    return fallback;
  }

  async function refreshSites(): Promise<SiteNode[]> {
    const tree = await apiFetch<LocationTree>("locations/tree");
    const next = tree.sites ?? [];
    setSites(next);
    const storageKey = binKeyRef.current;
    setSelectedBinId((current) =>
      resolveBinSelection(next, current ?? readStoredBin(storageKey), storageKey),
    );
    return next;
  }

  useEffect(() => {
    void (async () => {
      try {
        const me = await fetch("/api/auth/me", { credentials: "same-origin" });
        if (!me.ok) {
          window.location.href = "/login";
          return;
        }
        const authBody = (await me.json()) as AuthContext;
        const storageKey = binStorageKey(authBody.tenant_id, authBody.user_id);
        binKeyRef.current = storageKey;
        const saved = readStoredBin(storageKey);
        setApiGetCacheScope(`${authBody.user_id}:${authBody.tenant_id}`);
        setViewerIsTenantAdmin(hasTenantAdmin(authBody));

        try {
          const [tree, tenantSettings] = await Promise.all([
            apiFetch<LocationTree>("locations/tree"),
            apiFetch<TenantSettings>("tenant/settings"),
          ]);
          const next = tree.sites ?? [];
          setSites(next);
          setSelectedBinId(resolveBinSelection(next, saved, storageKey));
          setSettings(normalizeSettings(tenantSettings));
          applyTenantDefaultLocale(resolveLocale(tenantSettings.default_locale));
        } catch {
          setSites([]);
        }
        // Publish auth after settings so module pages do not mount with optimistic
        // "all enabled" defaults and fire gated APIs (MODULE_DISABLED flash).
        setAuth(authBody);
      } catch (err) {
        const formatted = formatApiError(err);
        if (formatted.title || formatted.guidance) setError(formatted);
      }
    })();
  }, []);

  function onSelectBin(binId: string) {
    setSelectedBinId(binId);
    writeStoredBin(binKeyRef.current, binId);
  }

  async function refreshAuth() {
    const me = await fetch("/api/auth/me", { credentials: "same-origin" });
    if (!me.ok) {
      window.location.href = "/login";
      return;
    }
    const authBody = (await me.json()) as AuthContext;
    binKeyRef.current = binStorageKey(authBody.tenant_id, authBody.user_id);
    setApiGetCacheScope(`${authBody.user_id}:${authBody.tenant_id}`);
    setViewerIsTenantAdmin(hasTenantAdmin(authBody));
    setAuth(authBody);
  }

  const [queryClient] = useState(() => createAppQueryClient());

  useEffect(() => {
    return onApiGetCacheClear(() => {
      queryClient.clear();
    });
  }, [queryClient]);

  if (error) {
    return (
      <div className="p-8">
        <ErrorPanel title={error.title} guidance={error.guidance} />
      </div>
    );
  }

  if (!auth) {
    return (
      <div className="min-h-screen grid place-items-center text-ink-muted">
        {t.loadingWorkbench}
      </div>
    );
  }

  return (
    <QueryClientProvider client={queryClient}>
      <WorkbenchShell
        auth={auth}
        sites={sites}
        settings={settings}
        selectedBinId={selectedBinId}
        onSelectBin={onSelectBin}
        refreshSites={refreshSites}
      >
        <SelectedBinContext.Provider
          value={{
            selectedBinId,
            sites,
            auth,
            settings,
            selectBin: onSelectBin,
            refreshSettings,
            refreshSites,
            refreshAuth,
          }}
        >
          {children}
        </SelectedBinContext.Provider>
      </WorkbenchShell>
    </QueryClientProvider>
  );
}
