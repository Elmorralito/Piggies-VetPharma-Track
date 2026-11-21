"use client";

import { FormEvent, KeyboardEvent, useEffect, useId, useRef, useState } from "react";
import { useRouter } from "next/navigation";

import { ErrorPanel } from "@/components/ErrorPanel";
import { FormField } from "@/components/FormField";
import { LanguageSwitcher } from "@/components/LanguageSwitcher";
import { useMessages } from "@/i18n/LocaleProvider";
import { setApiGetCacheScope } from "@/lib/api";

type TenantChoice = { slug: string; name: string };

const ACCESS_REQUEST_TIMEOUT_MS = 20_000;

export default function SelectTenantClient() {
  const router = useRouter();
  const t = useMessages();
  const toggleId = useId();
  const panelId = useId();
  const toggleRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const requestAbort = useRef<AbortController | null>(null);
  const requestLock = useRef(false);
  const [tenants, setTenants] = useState<TenantChoice[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState(false);
  const [busy, setBusy] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  const [selectedSlug, setSelectedSlug] = useState<string | null>(null);
  const [requestOpen, setRequestOpen] = useState(false);
  const [requestMessage, setRequestMessage] = useState<string | null>(null);
  const [requestError, setRequestError] = useState(false);

  const noMemberships = loaded && !error && tenants.length === 0;
  const accessPanelOpen = requestOpen || noMemberships;

  useEffect(() => {
    let cancelled = false;
    void fetch("/api/auth/oauth/tenants", { credentials: "same-origin" })
      .then((response) => (response.ok ? response.json() : null))
      .then((body: { tenants?: TenantChoice[] } | null) => {
        if (cancelled) return;
        if (body && Array.isArray(body.tenants)) {
          setTenants(body.tenants);
          setLoaded(true);
          // First-time / no-org identities: open the request form immediately.
          if (body.tenants.length === 0) {
            setRequestOpen(true);
          }
          return;
        }
        setError(true);
        setLoaded(true);
      })
      .catch(() => {
        if (!cancelled) {
          setError(true);
          setLoaded(true);
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    return () => {
      requestAbort.current?.abort();
    };
  }, []);

  async function choose(slug: string) {
    setBusy(true);
    setSelectedSlug(slug);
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
      setApiGetCacheScope("");
      router.replace(body.next);
      router.refresh();
    } catch {
      setError(true);
      setBusy(false);
      setSelectedSlug(null);
    }
  }

  async function signOut() {
    if (signingOut) return;
    setSigningOut(true);
    setError(false);
    setApiGetCacheScope("");
    try {
      await fetch("/api/auth/logout", {
        method: "POST",
        credentials: "same-origin",
        headers: { Accept: "application/json" },
        redirect: "manual",
      });
    } catch {
      // Still leave the gated page; cookie clear may have partially succeeded.
    }
    window.location.assign("/login");
  }

  function toggleRequest() {
    if (signingOut || (busy && selectedSlug !== null)) return;
    if (requestOpen) {
      const panel = panelRef.current;
      const active = document.activeElement;
      if (panel && active instanceof Node && panel.contains(active)) {
        toggleRef.current?.focus();
      }
    }
    setRequestOpen((open) => !open);
  }

  function onDiscloseKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    // First-time identities keep the request panel open (no memberships to choose).
    if (event.key !== "Escape" || !requestOpen || noMemberships || signingOut) return;
    event.preventDefault();
    setRequestOpen(false);
    toggleRef.current?.focus();
  }

  async function requestAccess(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (requestLock.current || busy || signingOut) return;
    const form = event.currentTarget;
    const data = new FormData(form);
    const slug = String(data.get("tenant_slug") ?? "").trim();
    const message = String(data.get("message") ?? "").trim();
    if (!slug) return;

    requestLock.current = true;
    requestAbort.current?.abort();
    const controller = new AbortController();
    requestAbort.current = controller;
    const timeoutId = window.setTimeout(() => controller.abort(), ACCESS_REQUEST_TIMEOUT_MS);

    setBusy(true);
    setRequestMessage(null);
    setRequestError(false);
    try {
      const response = await fetch("/api/auth/access-request", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "same-origin",
        body: JSON.stringify({
          tenant_slug: slug,
          ...(message ? { message } : {}),
        }),
        signal: controller.signal,
      });
      if (!response.ok && response.status !== 202) {
        throw new Error("request failed");
      }
      setRequestMessage(t.login.accessRequestAccepted);
      form.reset();
    } catch {
      if (requestAbort.current !== controller) return;
      setRequestError(true);
    } finally {
      window.clearTimeout(timeoutId);
      if (requestAbort.current === controller) {
        requestLock.current = false;
        setBusy(false);
      }
    }
  }

  return (
    <div className="tenant-shell">
      <section className="tenant-desk" aria-labelledby="tenant-choose-title">
        <div className="tenant-desk__brand flex items-center justify-between gap-3">
          {/* eslint-disable-next-line @next/next/no-img-element -- static brand mark */}
          <img
            src="/brand/wink-mark.png"
            alt=""
            width={40}
            height={40}
            className="vp-brand-mark"
            decoding="async"
          />
          <LanguageSwitcher compact className="border-line bg-surface-raised" />
        </div>
        <header className="tenant-desk__header">
          <h1 id="tenant-choose-title">
            {noMemberships ? t.login.noMembershipsTitle : t.login.chooseTenantTitle}
          </h1>
          <p>{noMemberships ? t.login.noMembershipsGuidance : t.login.chooseTenantGuidance}</p>
        </header>

        {error ? (
          <ErrorPanel title={t.login.oauthFailedTitle} guidance={t.login.oauthFailedGuidance} />
        ) : null}
        {requestMessage ? (
          <p className="vp-success text-sm font-medium" role="status">
            {requestMessage}
          </p>
        ) : null}
        {requestError ? (
          <ErrorPanel
            title={t.login.accessRequestFailedTitle}
            guidance={t.login.accessRequestFailedGuidance}
          />
        ) : null}

        {tenants.length > 0 ? (
          <ul className="tenant-list">
            {tenants.map((tenant, index) => {
              const selecting = busy && selectedSlug === tenant.slug;
              return (
                <li
                  key={tenant.slug}
                  className="tenant-list__item"
                  style={{ ["--tenant-i" as string]: String(Math.min(index, 5)) }}
                >
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void choose(tenant.slug)}
                    className={`tenant-choice${selecting ? " tenant-choice--busy" : ""}`}
                    aria-busy={selecting || undefined}
                  >
                    <span className="tenant-choice__name">{tenant.name}</span>
                    <span className="tenant-choice__slug code">{tenant.slug}</span>
                  </button>
                </li>
              );
            })}
          </ul>
        ) : null}

        <div className="tenant-secondary">
          <div className="tenant-disclose" onKeyDown={onDiscloseKeyDown}>
            {!noMemberships ? (
              <button
                ref={toggleRef}
                id={toggleId}
                type="button"
                className="tenant-link"
                aria-expanded={requestOpen}
                aria-controls={panelId}
                aria-label={requestOpen ? t.login.accessRequestHide : t.login.accessRequestShow}
                disabled={signingOut || (busy && selectedSlug !== null)}
                onClick={toggleRequest}
              >
                <span className="tenant-link__labels" aria-hidden="true">
                  <span className={requestOpen ? "tenant-link__label--off" : undefined}>
                    {t.login.accessRequestShow}
                  </span>
                  <span className={requestOpen ? undefined : "tenant-link__label--off"}>
                    {t.login.accessRequestHide}
                  </span>
                </span>
              </button>
            ) : (
              <span id={toggleId} className="sr-only">
                {t.login.accessRequestShow}
              </span>
            )}

            <div
              ref={panelRef}
              id={panelId}
              role="region"
              aria-labelledby={toggleId}
              className={`tenant-request${accessPanelOpen ? " tenant-request--open" : ""}`}
              inert={!accessPanelOpen}
              aria-hidden={!accessPanelOpen || undefined}
            >
              <div className="tenant-request__clip">
                <div className="tenant-request__pad">
                  <form
                    onSubmit={(event) => void requestAccess(event)}
                    className="tenant-request__form"
                    aria-busy={(busy && selectedSlug === null) || undefined}
                  >
                    <p className="tenant-request__guidance">{t.login.accessRequestGuidance}</p>
                    <FormField
                      label={t.login.accessRequestSlug}
                      description={t.login.accessRequestSlugHelp}
                    >
                      <input
                        name="tenant_slug"
                        required
                        maxLength={100}
                        pattern=".*\S.*"
                        autoComplete="off"
                        spellCheck={false}
                        disabled={busy || signingOut}
                        className="login-field"
                      />
                    </FormField>
                    <FormField
                      label={t.login.accessRequestMessage}
                      description={t.login.accessRequestMessageHelp}
                    >
                      <textarea
                        name="message"
                        maxLength={500}
                        rows={3}
                        disabled={busy || signingOut}
                        className="login-field"
                      />
                    </FormField>
                    <button type="submit" disabled={busy || signingOut} className="login-primary">
                      {busy && selectedSlug === null
                        ? t.login.accessRequestSubmitting
                        : t.login.accessRequestSubmit}
                    </button>
                  </form>
                </div>
              </div>
            </div>
          </div>

          <form
            action="/api/auth/logout"
            method="post"
            onSubmit={(event) => {
              event.preventDefault();
              void signOut();
            }}
          >
            <button
              type="submit"
              className="tenant-logout"
              disabled={signingOut || busy}
              aria-busy={signingOut || undefined}
            >
              {signingOut ? t.login.submitting : t.login.logout}
            </button>
          </form>
        </div>
      </section>
    </div>
  );
}
