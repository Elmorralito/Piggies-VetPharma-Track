"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";

import { ApiAccessTokens } from "@/components/ApiAccessTokens";
import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { FormField } from "@/components/FormField";
import { ModuleTitle } from "@/components/ModuleTitle";
import { useMessages } from "@/i18n/LocaleProvider";
import { apiFetch, formatApiError, newIdempotencyKey } from "@/lib/api";
import { grantRoleCodes, hasTenantAdmin } from "@/lib/acl";

type ProfileResponse = {
  email: string;
  display_name: string;
  display_name_provisional: boolean;
  password_changeable: boolean;
  linked_providers: string[];
};

export default function AccountPage() {
  const { auth, sites, refreshAuth } = useSelectedBin();
  const t = useMessages();
  const [displayName, setDisplayName] = useState(auth.display_name ?? "");
  const [savedDisplayName, setSavedDisplayName] = useState(auth.display_name ?? "");
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [passwordChangeable, setPasswordChangeable] = useState(auth.password_changeable === true);
  const [linkedProviders, setLinkedProviders] = useState<string[]>(auth.linked_providers ?? []);
  const [email, setEmail] = useState(auth.email);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [profileReady, setProfileReady] = useState(auth.password_changeable !== undefined);

  const canManageGrants = hasTenantAdmin(auth) || grantRoleCodes(auth).has("inventory_manager");

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      try {
        const me = await apiFetch<ProfileResponse>("auth/me");
        if (cancelled) return;
        setEmail(me.email);
        setDisplayName(me.display_name ?? "");
        setSavedDisplayName(me.display_name ?? "");
        setPasswordChangeable(me.password_changeable === true);
        setLinkedProviders(me.linked_providers ?? []);
        setProfileReady(true);
      } catch (err) {
        if (!cancelled) setError(formatApiError(err));
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const body: {
      display_name?: string;
      current_password?: string;
      new_password?: string;
    } = {};
    const trimmedName = displayName.trim();
    if (trimmedName && trimmedName !== savedDisplayName.trim()) {
      body.display_name = trimmedName;
    }
    if (passwordChangeable && newPassword) {
      body.current_password = currentPassword;
      body.new_password = newPassword;
    }
    if (body.display_name == null && body.new_password == null) {
      setMessage(null);
      setError(null);
      return;
    }
    try {
      setBusy(true);
      const updated = await apiFetch<ProfileResponse>("auth/me", {
        method: "PATCH",
        body,
        idempotencyKey: newIdempotencyKey(),
      });
      setDisplayName(updated.display_name);
      setSavedDisplayName(updated.display_name);
      setPasswordChangeable(updated.password_changeable);
      setLinkedProviders(updated.linked_providers ?? []);
      setCurrentPassword("");
      setNewPassword("");
      setMessage(t.account.saved);
      setError(null);
      await refreshAuth();
    } catch (err) {
      setError(formatApiError(err));
      setMessage(null);
    } finally {
      setBusy(false);
    }
  }

  function roleLabel(code: string): string {
    switch (code) {
      case "tenant_admin":
        return t.admin.roleTenantAdmin;
      case "inventory_manager":
        return t.admin.roleInventoryManager;
      case "approver":
        return t.admin.roleApprover;
      case "veterinarian":
        return t.admin.roleVeterinarian;
      case "procurement_requests":
        return t.admin.rolePurchaseRequests;
      case "procurement_orders":
        return t.admin.rolePurchaseOrders;
      case "procurement_receive":
        return t.admin.roleReceiveAtSite;
      case "director":
        return t.admin.roleDirector;
      default:
        return code;
    }
  }

  function siteLabel(siteId: string): string {
    const site = sites.find((row) => row.id === siteId);
    if (!site) return siteId.slice(0, 8);
    return site.name || site.code;
  }

  const roleCards = auth.site_role_grants.map((grant) => {
    const isTenantWide = grant.role_code === "tenant_admin";
    return {
      key: `${grant.site_id}-${grant.role_code}`,
      role: roleLabel(grant.role_code),
      scope: isTenantWide ? t.admin.accessScopeTenant : t.admin.accessScopeSite,
      where: isTenantWide ? null : siteLabel(grant.site_id),
      isTenantWide,
    };
  });

  return (
    <div className="space-y-8 w-full min-w-0">
      <header>
        <ModuleTitle title={t.account.title} helpSlug="getting-started" helpAnchor="account" />
        <p className="text-ink-muted mt-1.5 leading-relaxed max-w-2xl">{t.account.subtitle}</p>
      </header>

      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}
      {message ? <p className="vp-success text-sm font-medium">{message}</p> : null}

      <section className="space-y-3">
        <div>
          <h3 className="text-lg font-semibold tracking-tight">{t.admin.accessSectionTitle}</h3>
          <p className="text-sm text-ink-muted mt-1 max-w-3xl">{t.admin.accessSectionHelp}</p>
        </div>
        <div className="grid gap-3 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
          <div className="vp-panel text-sm h-full space-y-4">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <div>
                <p className="text-xs uppercase tracking-wide text-ink-muted">
                  {t.admin.signedInAs}
                </p>
                <p className="font-medium mt-0.5">{auth.email}</p>
              </div>
              {canManageGrants ? (
                <Link
                  href="/admin/grants"
                  className="text-sm text-teal underline underline-offset-2 hover:text-teal-deep"
                >
                  {t.admin.accessManageCta}
                </Link>
              ) : null}
            </div>
            <p className="text-xs text-ink-muted">{t.admin.yourGrantsHelp}</p>
            {roleCards.length === 0 ? (
              <p className="text-sm text-ink-muted">{t.admin.yourGrantsEmpty}</p>
            ) : (
              <ul className="grid gap-2 sm:grid-cols-2">
                {roleCards.map((card) => (
                  <li
                    key={card.key}
                    className={`rounded border px-3 py-2.5 ${
                      card.isTenantWide
                        ? "border-teal/35 bg-teal-soft/40"
                        : "border-line bg-surface-raised"
                    }`}
                  >
                    <p className="font-medium text-sm">{card.role}</p>
                    <p className="text-xs text-ink-muted mt-1">
                      {card.where ? (
                        <>
                          <span className="text-ink">{card.where}</span>
                          <span aria-hidden="true"> · </span>
                          {card.scope}
                        </>
                      ) : (
                        card.scope
                      )}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div className="vp-panel text-sm h-full space-y-3">
            <p className="font-medium">{t.admin.aclTitle}</p>
            <dl className="space-y-3">
              <div className="border-l-2 border-line pl-3">
                <dt className="text-sm font-medium">{t.admin.accessSiteRolesLabel}</dt>
                <dd className="text-xs text-ink-muted mt-1 leading-relaxed">
                  {t.admin.accessSiteRolesBody}
                </dd>
              </div>
              <div className="border-l-2 border-teal pl-3">
                <dt className="text-sm font-medium">{t.admin.accessTenantAdminLabel}</dt>
                <dd className="text-xs text-ink-muted mt-1 leading-relaxed">
                  {t.admin.accessTenantAdminBody}
                </dd>
              </div>
            </dl>
          </div>
        </div>
      </section>

      <ApiAccessTokens scope="own" />

      <section className="vp-panel space-y-4 max-w-xl">
        <form onSubmit={(event) => void onSubmit(event)} className="grid gap-4">
          <FormField label={t.account.email} description={t.account.emailHelp}>
            <input
              type="email"
              value={email}
              disabled
              className="w-full border border-line px-2.5 py-2 bg-surface-raised/40 text-ink-muted"
            />
          </FormField>
          <FormField label={t.account.displayName} description={t.account.displayNameHelp}>
            <input
              value={displayName}
              onChange={(event) => setDisplayName(event.target.value)}
              required
              maxLength={255}
              className="w-full border border-line px-2.5 py-2"
            />
          </FormField>

          {profileReady && passwordChangeable ? (
            <>
              <FormField
                label={t.account.currentPassword}
                description={t.account.currentPasswordHelp}
              >
                <input
                  type="password"
                  value={currentPassword}
                  onChange={(event) => setCurrentPassword(event.target.value)}
                  autoComplete="current-password"
                  className="w-full border border-line px-2.5 py-2"
                />
              </FormField>
              <FormField label={t.account.newPassword} description={t.account.newPasswordHelp}>
                <input
                  type="password"
                  value={newPassword}
                  onChange={(event) => setNewPassword(event.target.value)}
                  minLength={8}
                  autoComplete="new-password"
                  className="w-full border border-line px-2.5 py-2"
                />
              </FormField>
            </>
          ) : null}
          {profileReady && !passwordChangeable ? (
            <div className="rounded border border-line/80 bg-surface-raised/50 px-3 py-3 space-y-1">
              <p className="text-sm font-medium text-ink">{t.account.passwordDisabledTitle}</p>
              <p className="text-sm text-ink-muted">{t.account.passwordDisabledHelp}</p>
              {linkedProviders.length > 0 ? (
                <p className="text-xs text-ink-muted">
                  {t.account.linkedProviders}: {linkedProviders.join(", ")}
                </p>
              ) : null}
            </div>
          ) : null}

          <button
            type="submit"
            disabled={busy}
            className="bg-teal text-surface-raised px-4 py-2 w-fit disabled:opacity-40"
          >
            {t.account.saveProfile}
          </button>
        </form>
      </section>
    </div>
  );
}
