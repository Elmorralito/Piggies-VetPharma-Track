"use client";

import { FormEvent, useEffect, useState } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { FormField } from "@/components/FormField";
import { ModuleTitle } from "@/components/ModuleTitle";
import { useMessages } from "@/i18n/LocaleProvider";
import { apiFetch, formatApiError } from "@/lib/api";

type ProfileResponse = {
  email: string;
  display_name: string;
  display_name_provisional: boolean;
  password_changeable: boolean;
  linked_providers: string[];
};

export default function AccountPage() {
  const { auth, refreshAuth } = useSelectedBin();
  const t = useMessages();
  const [displayName, setDisplayName] = useState(auth.display_name ?? "");
  const [savedDisplayName, setSavedDisplayName] = useState(auth.display_name ?? "");
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [passwordChangeable, setPasswordChangeable] = useState(
    auth.password_changeable !== false,
  );
  const [linkedProviders, setLinkedProviders] = useState<string[]>(auth.linked_providers ?? []);
  const [email, setEmail] = useState(auth.email);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      try {
        const me = await apiFetch<ProfileResponse>("auth/me");
        if (cancelled) return;
        setEmail(me.email);
        setDisplayName(me.display_name ?? "");
        setSavedDisplayName(me.display_name ?? "");
        setPasswordChangeable(me.password_changeable !== false);
        setLinkedProviders(me.linked_providers ?? []);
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

  return (
    <div className="space-y-6 w-full min-w-0 max-w-xl">
      <header>
        <ModuleTitle title={t.account.title} helpSlug="getting-started" helpAnchor="account" />
        <p className="text-ink-muted mt-1.5 leading-relaxed">{t.account.subtitle}</p>
      </header>

      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}
      {message ? <p className="vp-success text-sm font-medium">{message}</p> : null}

      <section className="vp-panel space-y-4">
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

          {passwordChangeable ? (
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
          ) : (
            <div className="rounded border border-line/80 bg-surface-raised/50 px-3 py-3 space-y-1">
              <p className="text-sm font-medium text-ink">{t.account.passwordDisabledTitle}</p>
              <p className="text-sm text-ink-muted">{t.account.passwordDisabledHelp}</p>
              {linkedProviders.length > 0 ? (
                <p className="text-xs text-ink-muted">
                  {t.account.linkedProviders}: {linkedProviders.join(", ")}
                </p>
              ) : null}
            </div>
          )}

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
