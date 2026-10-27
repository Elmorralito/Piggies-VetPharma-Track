"use client";

import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { ErrorPanel } from "@/components/ErrorPanel";
import { FormField } from "@/components/FormField";
import { useMessages } from "@/i18n/LocaleProvider";

type TenantChoice = { slug: string; name: string };

export default function SelectTenantClient() {
  const router = useRouter();
  const t = useMessages();
  const [tenants, setTenants] = useState<TenantChoice[]>([]);
  const [error, setError] = useState(false);
  const [busy, setBusy] = useState(false);
  const [requestOpen, setRequestOpen] = useState(false);
  const [requestMessage, setRequestMessage] = useState<string | null>(null);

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

  async function requestAccess(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const slug = String(form.get("tenant_slug") ?? "").trim();
    const message = String(form.get("message") ?? "").trim();
    if (!slug) return;
    setBusy(true);
    setRequestMessage(null);
    setError(false);
    try {
      const response = await fetch("/api/auth/access-request", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "same-origin",
        body: JSON.stringify({
          tenant_slug: slug,
          ...(message ? { message } : {}),
        }),
      });
      if (!response.ok && response.status !== 202) {
        throw new Error("request failed");
      }
      setRequestMessage(t.login.accessRequestAccepted);
      event.currentTarget.reset();
    } catch {
      // Still show generic accepted copy on network failure? Prefer error for true failures.
      setError(true);
    } finally {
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
        {requestMessage ? <p className="vp-success text-sm font-medium">{requestMessage}</p> : null}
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

        <div className="border-t border-line pt-4 space-y-3">
          <button
            type="button"
            className="text-sm font-semibold text-teal"
            onClick={() => setRequestOpen((open) => !open)}
          >
            {requestOpen ? t.login.accessRequestHide : t.login.accessRequestShow}
          </button>
          {requestOpen ? (
            <form onSubmit={requestAccess} className="space-y-3">
              <p className="text-sm text-ink-muted leading-relaxed">{t.login.accessRequestGuidance}</p>
              <FormField label={t.login.accessRequestSlug} description={t.login.accessRequestSlugHelp}>
                <input
                  name="tenant_slug"
                  required
                  autoComplete="off"
                  spellCheck={false}
                  className="w-full border border-line px-2.5 py-2"
                />
              </FormField>
              <FormField label={t.login.accessRequestMessage} description={t.login.accessRequestMessageHelp}>
                <textarea
                  name="message"
                  maxLength={500}
                  rows={3}
                  className="w-full border border-line px-2.5 py-2"
                />
              </FormField>
              <button
                type="submit"
                disabled={busy}
                className="bg-teal text-surface-raised px-4 py-2 disabled:opacity-60"
              >
                {t.login.accessRequestSubmit}
              </button>
            </form>
          ) : null}
        </div>

        <form action="/api/auth/logout" method="post">
          <button
            type="submit"
            className="text-sm font-semibold text-ink-muted underline-offset-4 hover:text-ink hover:underline active:text-teal-deep focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal transition-colors"
          >
            {t.login.logout}
          </button>
        </form>
      </section>
    </div>
  );
}
