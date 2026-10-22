"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { ErrorPanel } from "@/components/ErrorPanel";
import { useMessages } from "@/i18n/LocaleProvider";

type TenantChoice = { slug: string; name: string };

export default function SelectTenantClient() {
  const router = useRouter();
  const t = useMessages();
  const [tenants, setTenants] = useState<TenantChoice[]>([]);
  const [error, setError] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let cancelled = false;
    void fetch("/api/auth/oauth/tenants", { credentials: "same-origin" })
      .then((response) => (response.ok ? response.json() : null))
      .then((body: { tenants?: TenantChoice[] } | null) => {
        if (cancelled) return;
        if (body?.tenants && body.tenants.length > 0) {
          setTenants(body.tenants);
          return;
        }
        setError(true);
      })
      .catch(() => {
        if (!cancelled) setError(true);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  async function choose(slug: string) {
    setBusy(true);
    setError(false);
    try {
      const response = await fetch("/api/auth/oauth/select", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "same-origin",
        body: JSON.stringify({ tenant_slug: slug }),
      });
      const body = (await response.json()) as { next?: string };
      if (!response.ok || !body.next) {
        throw new Error("sign-in failed");
      }
      router.replace(body.next);
      router.refresh();
    } catch {
      setError(true);
      setBusy(false);
    }
  }

  return (
    <div className="min-h-screen grid place-items-center px-6 py-16">
      <section className="w-full max-w-md space-y-5 bg-surface-raised border border-line px-8 py-10">
        <div>
          <h1 className="text-2xl font-bold text-ink tracking-tight">{t.login.chooseTenantTitle}</h1>
          <p className="text-sm text-ink-muted mt-1.5 leading-relaxed">{t.login.chooseTenantGuidance}</p>
        </div>
        {error ? (
          <ErrorPanel title={t.login.oauthFailedTitle} guidance={t.login.oauthFailedGuidance} />
        ) : null}
        <div className="space-y-3">
          {tenants.map((tenant) => (
            <button
              key={tenant.slug}
              type="button"
              disabled={busy}
              onClick={() => void choose(tenant.slug)}
              className="flex w-full flex-col items-start border border-line bg-surface px-4 py-3 text-left disabled:opacity-60"
            >
              <span className="font-semibold text-ink">{tenant.name}</span>
              <span className="text-sm text-ink-muted">{tenant.slug}</span>
            </button>
          ))}
        </div>
        <form action="/api/auth/logout" method="post">
          <button type="submit" className="text-sm font-semibold text-ink-muted">
            {t.login.logout}
          </button>
        </form>
      </section>
    </div>
  );
}
