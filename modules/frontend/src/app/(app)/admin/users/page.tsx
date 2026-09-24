"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import Link from "next/link";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { FormField } from "@/components/FormField";
import { useMessages } from "@/i18n/LocaleProvider";
import { apiFetch, formatApiError, newIdempotencyKey } from "@/lib/api";
import { hasTenantAdmin } from "@/lib/acl";
import type { SiteRoleGrant } from "@/lib/types";

type TenantUser = {
  id: string;
  email: string;
  display_name: string;
  site_role_grants: SiteRoleGrant[];
};

export default function AdminUsersPage() {
  const { auth } = useSelectedBin();
  const t = useMessages();
  const [users, setUsers] = useState<TenantUser[]>([]);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const body = await apiFetch<{ items: TenantUser[] }>("admin/users");
      setUsers(body.items ?? []);
      setError(null);
    } catch (err) {
      setError(formatApiError(err));
    }
  }, []);

  useEffect(() => {
    if (hasTenantAdmin(auth)) {
      void load();
    }
  }, [auth, load]);

  if (!hasTenantAdmin(auth)) {
    return (
      <div className="max-w-xl">
        <ErrorPanel
          title={t.admin.accessDeniedTitle}
          guidance={t.admin.accessDeniedGuidance}
        />
      </div>
    );
  }

  async function createUser(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formEl = event.currentTarget;
    const form = new FormData(formEl);
    try {
      await apiFetch("admin/users", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {
          email: String(form.get("email") ?? "").trim(),
          display_name: String(form.get("display_name") ?? "").trim(),
          password: String(form.get("password") ?? ""),
        },
      });
      setMessage(t.admin.userCreated);
      setError(null);
      formEl.reset();
      await load();
    } catch (err) {
      setError(formatApiError(err));
      setMessage(null);
    }
  }

  async function updateUser(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedId) return;
    const form = new FormData(event.currentTarget);
    const displayName = String(form.get("display_name") ?? "").trim();
    const password = String(form.get("password") ?? "");
    const body: { display_name?: string; password?: string } = {};
    if (displayName) body.display_name = displayName;
    if (password) body.password = password;
    try {
      await apiFetch(`admin/users/${selectedId}`, {
        method: "PATCH",
        idempotencyKey: newIdempotencyKey(),
        body,
      });
      setMessage(t.admin.userUpdated);
      setError(null);
      await load();
    } catch (err) {
      setError(formatApiError(err));
      setMessage(null);
    }
  }

  const selected = users.find((u) => u.id === selectedId) ?? null;

  return (
    <div className="space-y-6 max-w-3xl">
      <header>
        <h2 className="text-3xl font-bold tracking-tight">{t.admin.usersTitle}</h2>
        <p className="text-ink-muted mt-1.5 leading-relaxed max-w-2xl">{t.admin.usersSubtitle}</p>
        <Link href="/admin" className="inline-block mt-3 text-sm text-teal underline underline-offset-2">
          {t.admin.backToConsole}
        </Link>
      </header>

      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}
      {message ? <p className="vp-success text-sm font-medium">{message}</p> : null}

      <section className="vp-panel">
        <p className="font-medium mb-3">{t.admin.createUser}</p>
        <form onSubmit={createUser} className="grid gap-4 sm:grid-cols-2">
          <FormField label={t.admin.email} description={t.admin.emailHelp} className="sm:col-span-2">
            <input
              name="email"
              type="email"
              required
              className="w-full border border-line px-2.5 py-2"
            />
          </FormField>
          <FormField label={t.admin.displayName} description={t.admin.displayNameHelp}>
            <input
              name="display_name"
              required
              className="w-full border border-line px-2.5 py-2"
            />
          </FormField>
          <FormField label={t.admin.password} description={t.admin.passwordHelp}>
            <input
              name="password"
              type="password"
              required
              minLength={8}
              className="w-full border border-line px-2.5 py-2"
            />
          </FormField>
          <button
            type="submit"
            className="sm:col-span-2 bg-teal text-surface-raised px-4 py-2 w-fit"
          >
            {t.admin.createUser}
          </button>
        </form>
      </section>

      <section className="vp-panel space-y-3">
        <p className="font-medium">{t.admin.usersTitle}</p>
        {users.length === 0 ? (
          <p className="text-sm text-ink-muted">{t.admin.noUsers}</p>
        ) : (
          <ul className="divide-y divide-line">
            {users.map((user) => (
              <li key={user.id}>
                <button
                  type="button"
                  onClick={() => setSelectedId(user.id)}
                  className={`w-full text-left px-2 py-3 hover:bg-teal-soft/40 ${
                    selectedId === user.id ? "bg-teal-soft" : ""
                  }`}
                >
                  <p className="font-medium text-ink">{user.display_name}</p>
                  <p className="text-sm text-ink-muted">{user.email}</p>
                  <p className="code text-xs text-ink-muted mt-1">{user.id}</p>
                  {user.site_role_grants.length > 0 ? (
                    <p className="text-xs text-ink-muted mt-1">
                      {user.site_role_grants
                        .map((g) => `${g.role_code}@${g.site_id.slice(0, 8)}`)
                        .join(" · ")}
                    </p>
                  ) : null}
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      {selected ? (
        <section className="vp-panel space-y-3">
          <p className="font-medium">{t.admin.updateUser}</p>
          <p className="text-sm text-ink-muted">
            {selected.email} · <span className="code text-xs">{selected.id}</span>
          </p>
          <form onSubmit={updateUser} className="grid gap-4 sm:grid-cols-2">
            <FormField label={t.admin.displayName} description={t.admin.displayNameHelp}>
              <input
                name="display_name"
                defaultValue={selected.display_name}
                key={`name-${selected.id}`}
                className="w-full border border-line px-2.5 py-2"
              />
            </FormField>
            <FormField label={t.admin.newPassword} description={t.admin.newPasswordHelp}>
              <input
                name="password"
                type="password"
                minLength={8}
                key={`pw-${selected.id}`}
                className="w-full border border-line px-2.5 py-2"
              />
            </FormField>
            <button
              type="submit"
              className="sm:col-span-2 bg-teal text-surface-raised px-4 py-2 w-fit"
            >
              {t.admin.updateUser}
            </button>
          </form>
        </section>
      ) : null}
    </div>
  );
}
