"use client";

import { FormEvent, useId, useState, type KeyboardEvent, type PointerEvent } from "react";
import { useRouter, useSearchParams } from "next/navigation";

import { ErrorPanel } from "@/components/ErrorPanel";
import { FormField } from "@/components/FormField";
import { EyeIcon } from "@/components/icons/NavIcons";
import { LanguageSwitcher } from "@/components/LanguageSwitcher";
import { useMessages } from "@/i18n/LocaleProvider";
import { ApiClientError } from "@/lib/errors";
import { formatApiError } from "@/lib/api";
import { safePostLoginPath } from "@/lib/safe-path";

export default function LoginClient() {
  const router = useRouter();
  const search = useSearchParams();
  const t = useMessages();
  const passwordId = useId();
  const [busy, setBusy] = useState(false);
  const [passwordVisible, setPasswordVisible] = useState(false);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(
    null,
  );

  function showPassword() {
    setPasswordVisible(true);
  }

  function hidePassword() {
    setPasswordVisible(false);
  }

  function onRevealPointerDown(event: PointerEvent<HTMLButtonElement>) {
    event.preventDefault();
    event.currentTarget.setPointerCapture(event.pointerId);
    showPassword();
  }

  function onRevealKeyDown(event: KeyboardEvent<HTMLButtonElement>) {
    if (event.key === " " || event.key === "Enter") {
      event.preventDefault();
      showPassword();
    }
  }

  function onRevealKeyUp(event: KeyboardEvent<HTMLButtonElement>) {
    if (event.key === " " || event.key === "Enter") {
      event.preventDefault();
      hidePassword();
    }
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const form = new FormData(event.currentTarget);
    try {
      const response = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "same-origin",
        body: JSON.stringify({
          tenant_slug: String(form.get("tenant_slug") ?? "").trim(),
          email: String(form.get("email") ?? "").trim(),
          password: String(form.get("password") ?? ""),
        }),
      });
      const body = (await response.json()) as {
        error?: { error_code: string; message: string; details?: Record<string, unknown> };
      };
      if (!response.ok) {
        throw new ApiClientError(response.status, {
          error: {
            error_code: body.error?.error_code ?? "LOGIN_FAILED",
            message: body.error?.message ?? "Login failed",
            details: body.error?.details,
          },
        });
      }
      router.replace(safePostLoginPath(search.get("next")));
      router.refresh();
    } catch (err) {
      setError(formatApiError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="min-h-screen grid lg:grid-cols-[1.15fr_0.85fr]">
      <section className="relative overflow-hidden px-8 py-12 lg:px-16 lg:py-20 flex flex-col justify-end min-h-[42vh] lg:min-h-screen">
        <div
          aria-hidden
          className="absolute inset-0"
          style={{
            background:
              "radial-gradient(ellipse 70% 55% at 15% 20%, rgba(26,95,88,0.18), transparent 60%), radial-gradient(ellipse 50% 40% at 80% 80%, rgba(42,107,69,0.12), transparent 55%)",
          }}
        />
        <div
          aria-hidden
          className="absolute inset-0 opacity-[0.35]"
          style={{
            backgroundImage:
              "repeating-linear-gradient(90deg, transparent, transparent 22px, rgba(18,28,24,0.035) 22px, rgba(18,28,24,0.035) 23px), repeating-linear-gradient(0deg, transparent, transparent 22px, rgba(18,28,24,0.035) 22px, rgba(18,28,24,0.035) 23px)",
          }}
        />
        <div className="relative max-w-xl vp-page">
          <p className="text-sm tracking-[0.2em] text-teal-deep font-medium">{t.brandEyebrow}</p>
          <h1 className="mt-4 text-5xl sm:text-6xl font-bold text-ink leading-[0.92] tracking-tight">
            {t.brand}
          </h1>
          <p className="mt-5 text-lg text-ink-muted max-w-md leading-relaxed">{t.login.tagline}</p>
        </div>
      </section>

      <section className="relative bg-surface-raised/95 border-l border-line px-8 py-12 lg:px-14 flex items-center shadow-[-12px_0_40px_-24px_rgba(18,28,24,0.25)]">
        <form onSubmit={onSubmit} className="w-full max-w-md space-y-5 vp-page" autoComplete="on">
          <div className="flex items-start justify-between gap-4">
            <div>
              <h2 className="text-2xl font-bold text-ink tracking-tight">{t.login.title}</h2>
              <p className="text-sm text-ink-muted mt-1.5 leading-relaxed">{t.login.subtitle}</p>
            </div>
            <LanguageSwitcher className="shrink-0 w-40" />
          </div>

          {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}

          <FormField label={t.login.tenantSlug} description={t.login.tenantSlugHelp}>
            <input
              name="tenant_slug"
              required
              autoComplete="organization"
              className="w-full border border-line bg-surface px-3 py-2.5"
            />
          </FormField>
          <FormField label={t.login.email} description={t.login.emailHelp}>
            <input
              name="email"
              type="email"
              required
              autoComplete="username"
              className="w-full border border-line bg-surface px-3 py-2.5"
            />
          </FormField>
          <FormField
            label={t.login.password}
            description={t.login.passwordHelp}
            controlId={passwordId}
          >
            <div className="relative">
              <input
                id={passwordId}
                name="password"
                type={passwordVisible ? "text" : "password"}
                required
                autoComplete="current-password"
                className="w-full border border-line bg-surface px-3 py-2.5 pr-11"
              />
              <button
                type="button"
                tabIndex={0}
                className="absolute inset-y-0 right-0 flex w-11 items-center justify-center text-ink-muted transition-colors hover:text-teal-deep focus:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-teal"
                aria-label={t.login.showPasswordHold}
                aria-pressed={passwordVisible}
                onPointerDown={onRevealPointerDown}
                onPointerUp={hidePassword}
                onPointerCancel={hidePassword}
                onLostPointerCapture={hidePassword}
                onKeyDown={onRevealKeyDown}
                onKeyUp={onRevealKeyUp}
                onBlur={hidePassword}
              >
                <EyeIcon className="h-5 w-5" />
              </button>
            </div>
          </FormField>

          <button
            type="submit"
            disabled={busy}
            className="w-full bg-teal text-surface-raised px-4 py-3 font-semibold disabled:opacity-60"
          >
            {busy ? t.login.submitting : t.login.submit}
          </button>
        </form>
      </section>
    </div>
  );
}
