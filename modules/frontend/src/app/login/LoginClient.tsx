"use client";

import { FormEvent, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";

import { ErrorPanel } from "@/components/ErrorPanel";
import { ApiClientError } from "@/lib/errors";
import { formatApiError } from "@/lib/api";

export default function LoginClient() {
  const router = useRouter();
  const search = useSearchParams();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(
    null,
  );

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
      router.replace(search.get("next") || "/");
      router.refresh();
    } catch (err) {
      setError(formatApiError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="min-h-screen grid lg:grid-cols-[1.1fr_0.9fr]">
      <section className="relative overflow-hidden px-8 py-12 lg:px-14 lg:py-16 flex flex-col justify-end">
        <div
          aria-hidden
          className="absolute inset-0 opacity-40"
          style={{
            backgroundImage:
              "repeating-linear-gradient(90deg, transparent, transparent 18px, rgba(20,32,28,0.04) 18px, rgba(20,32,28,0.04) 19px), repeating-linear-gradient(0deg, transparent, transparent 18px, rgba(20,32,28,0.04) 18px, rgba(20,32,28,0.04) 19px)",
          }}
        />
        <div className="relative max-w-xl">
          <p className="text-sm uppercase tracking-[0.22em] text-teal-deep">AgroRB</p>
          <h1 className="mt-3 text-5xl sm:text-6xl font-bold text-ink leading-[0.95]">
            VetPharma Track
          </h1>
          <p className="mt-4 text-lg text-ink-muted max-w-md">
            Traceable feed, medication, and supply control across gilt intake to load-out.
            Stock comes from the ledger — never a mutable balance.
          </p>
        </div>
      </section>

      <section className="bg-surface-raised/90 border-l border-line px-8 py-12 lg:px-12 flex items-center">
        <form onSubmit={onSubmit} className="w-full max-w-md space-y-5" autoComplete="on">
          <div>
            <h2 className="text-2xl font-semibold text-ink">Sign in</h2>
            <p className="text-sm text-ink-muted mt-1">
              Tenant slug scopes your email. Session stays in an httpOnly cookie.
            </p>
          </div>

          {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}

          <label className="block space-y-1">
            <span className="text-sm text-ink-muted">Tenant slug</span>
            <input
              name="tenant_slug"
              required
              autoComplete="organization"
              className="w-full border border-line bg-surface px-3 py-2"
            />
          </label>
          <label className="block space-y-1">
            <span className="text-sm text-ink-muted">Email</span>
            <input
              name="email"
              type="email"
              required
              autoComplete="username"
              className="w-full border border-line bg-surface px-3 py-2"
            />
          </label>
          <label className="block space-y-1">
            <span className="text-sm text-ink-muted">Password</span>
            <input
              name="password"
              type="password"
              required
              autoComplete="current-password"
              className="w-full border border-line bg-surface px-3 py-2"
            />
          </label>

          <button
            type="submit"
            disabled={busy}
            className="w-full bg-teal text-surface-raised px-4 py-3 font-medium hover:bg-teal-deep disabled:opacity-60"
          >
            {busy ? "Signing in…" : "Sign in"}
          </button>
        </form>
      </section>
    </div>
  );
}
