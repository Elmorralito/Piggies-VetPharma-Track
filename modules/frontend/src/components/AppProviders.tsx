"use client";

import { createContext, useContext, useEffect, useState } from "react";

import { ErrorPanel } from "@/components/ErrorPanel";
import { WorkbenchShell } from "@/components/WorkbenchShell";
import { apiFetch, formatApiError } from "@/lib/api";
import type { AuthContext, LocationTree, SiteNode } from "@/lib/types";

const BIN_KEY = "vp_selected_bin";

type BinContextValue = {
  selectedBinId: string | null;
  sites: SiteNode[];
  auth: AuthContext;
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
  },
});

export function useSelectedBin() {
  return useContext(SelectedBinContext);
}

export function AppProviders({ children }: { children: React.ReactNode }) {
  const [auth, setAuth] = useState<AuthContext | null>(null);
  const [sites, setSites] = useState<SiteNode[]>([]);
  const [selectedBinId, setSelectedBinId] = useState<string | null>(null);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(
    null,
  );

  useEffect(() => {
    const saved = window.sessionStorage.getItem(BIN_KEY);
    if (saved) setSelectedBinId(saved);

    void (async () => {
      try {
        const me = await fetch("/api/auth/me", { credentials: "same-origin" });
        if (!me.ok) {
          window.location.href = "/login";
          return;
        }
        const authBody = (await me.json()) as AuthContext;
        setAuth(authBody);

        try {
          const tree = await apiFetch<LocationTree>("locations/tree");
          setSites(tree.sites ?? []);
        } catch {
          setSites([]);
        }
      } catch (err) {
        setError(formatApiError(err));
      }
    })();
  }, []);

  function onSelectBin(binId: string) {
    setSelectedBinId(binId);
    window.sessionStorage.setItem(BIN_KEY, binId);
  }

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
        Loading workbench…
      </div>
    );
  }

  return (
    <WorkbenchShell
      auth={auth}
      sites={sites}
      selectedBinId={selectedBinId}
      onSelectBin={onSelectBin}
    >
      <SelectedBinContext.Provider value={{ selectedBinId, sites, auth }}>
        {children}
      </SelectedBinContext.Provider>
    </WorkbenchShell>
  );
}
