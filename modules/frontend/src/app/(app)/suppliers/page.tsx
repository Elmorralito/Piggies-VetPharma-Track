"use client";

import { FormEvent, useEffect, useState } from "react";

import { ErrorPanel } from "@/components/ErrorPanel";
import { FormField } from "@/components/FormField";
import { ModuleTitle } from "@/components/ModuleTitle";
import { useSelectedBin } from "@/components/AppProviders";
import { useMessages } from "@/i18n/LocaleProvider";
import { apiFetch, formatApiError, newIdempotencyKey } from "@/lib/api";
import { ApiClientError } from "@/lib/errors";
import { MODULE_ACCESS, moduleAccessDecision } from "@/lib/modules";

type Supplier = { id: string; code: string; name: string; is_active: boolean };
type FormFeedback = { tone: "ok" | "exists"; text: string };
type RegistrationConfirm = { code: string; name: string };

export default function SuppliersPage() {
  const { auth, settings } = useSelectedBin();
  const t = useMessages();
  const s = t.suppliers;
  const c = t.common;
  const access = moduleAccessDecision(MODULE_ACCESS.suppliers, auth, settings);
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [feedback, setFeedback] = useState<FormFeedback | null>(null);
  const [registration, setRegistration] = useState<RegistrationConfirm | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  async function reload() {
    const data = await apiFetch<{ items: Supplier[] }>("procurement/suppliers", {
      searchParams: { limit: "200" },
    });
    setSuppliers(data.items ?? []);
  }

  useEffect(() => {
    if (access !== "allowed") return;
    void reload().catch((err) => setError(formatApiError(err)));
  }, [access]);

  if (access !== "allowed") {
    return (
      <div className="max-w-xl">
        <ErrorPanel title={s.accessDeniedTitle} guidance={s.accessDeniedGuidance} />
      </div>
    );
  }

  async function onCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setFeedback(null);
    setRegistration(null);
    const formEl = event.currentTarget;
    const form = new FormData(formEl);
    try {
      const created = await apiFetch<Supplier>("procurement/suppliers", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: { code: String(form.get("code")), name: String(form.get("name")) },
      });
      formEl.reset();
      setRegistration({ code: created.code, name: created.name });
      await reload();
    } catch (err) {
      if (err instanceof ApiClientError && err.errorCode === "DUPLICATE_SUPPLIER_CODE") {
        setFeedback({ tone: "exists", text: s.exists });
        return;
      }
      setError(formatApiError(err));
    }
  }

  async function setActive(supplier: Supplier, isActive: boolean) {
    setBusyId(supplier.id);
    setError(null);
    setRegistration(null);
    try {
      await apiFetch(`procurement/suppliers/${supplier.id}`, {
        method: "PATCH",
        idempotencyKey: newIdempotencyKey(),
        body: { is_active: isActive },
      });
      setFeedback({ tone: "ok", text: s.updated });
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div className="space-y-6 w-full min-w-0">
      <header>
        <ModuleTitle title={s.title} helpSlug="suppliers" />
        <p className="text-ink-muted mt-1.5 leading-relaxed max-w-2xl">{s.subtitle}</p>
      </header>

      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}
      {registration ? (
        <div role="status" className="vp-panel space-y-2">
          <p className="font-medium vp-success">{s.created}</p>
          <ul className="space-y-1 text-sm text-ink">
            <li>
              <span className="text-ink-muted">{c.code}: </span>
              <span className="code">{registration.code}</span>
            </li>
            <li>
              <span className="text-ink-muted">{c.name}: </span>
              {registration.name}
            </li>
          </ul>
        </div>
      ) : null}
      {feedback ? (
        <p
          role="status"
          className={`text-sm font-medium ${feedback.tone === "ok" ? "vp-success" : "text-[var(--warn)]"}`}
        >
          {feedback.text}
        </p>
      ) : null}

      <form onSubmit={(event) => void onCreate(event)} className="space-y-4 vp-panel">
        <p className="font-medium">{s.register}</p>
        <p className="text-sm text-ink-muted">{s.registerHelp}</p>
        <div className="grid sm:grid-cols-2 gap-4">
          <FormField label={c.code} description={c.codeHelp}>
            <input
              name="code"
              placeholder={s.codePlaceholder}
              className="w-full border border-line px-2.5 py-2"
            />
          </FormField>
          <FormField label={c.name} description={c.nameHelp}>
            <input
              name="name"
              required
              placeholder={s.namePlaceholder}
              className="w-full border border-line px-2.5 py-2"
            />
          </FormField>
        </div>
        <button type="submit" className="bg-teal text-surface-raised px-4 py-2 text-sm">
          {s.register}
        </button>
      </form>

      <section className="vp-panel space-y-3">
        <p className="font-medium">{s.listHeading}</p>
        {suppliers.length === 0 ? (
          <p className="text-sm text-ink-muted">{s.empty}</p>
        ) : (
          <ul className="divide-y divide-line">
            {suppliers.map((supplier) => {
              const rowBusy = busyId === supplier.id;
              return (
                <li key={supplier.id} className="py-3">
                  <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                    <div className="min-w-0 space-y-1">
                      <p className="font-medium text-ink flex flex-wrap items-center gap-2">
                        <span>{supplier.name}</span>
                        {!supplier.is_active ? (
                          <span className="text-xs font-semibold uppercase tracking-wide text-block">
                            {c.inactive}
                          </span>
                        ) : null}
                      </p>
                      <p className="code text-xs text-ink-muted">{supplier.code}</p>
                    </div>
                    <div className="flex flex-wrap items-center gap-2 shrink-0">
                      {supplier.is_active ? (
                        <button
                          type="button"
                          role="switch"
                          aria-checked
                          disabled={rowBusy}
                          onClick={() => void setActive(supplier, false)}
                          className="inline-flex items-center gap-2 rounded-sm border border-line/80 bg-surface-raised/70 px-2 py-1.5 disabled:opacity-50"
                        >
                          <span
                            className="relative inline-flex h-5 w-9 shrink-0 items-center rounded-full bg-teal"
                            aria-hidden
                          >
                            <span className="inline-block h-4 w-4 translate-x-4 rounded-full bg-surface-raised shadow-sm" />
                          </span>
                          <span className="text-xs text-ink-muted">{c.deactivate}</span>
                        </button>
                      ) : (
                        <button
                          type="button"
                          disabled={rowBusy}
                          onClick={() => void setActive(supplier, true)}
                          className="text-xs underline text-teal disabled:opacity-40"
                        >
                          {s.activate}
                        </button>
                      )}
                    </div>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </div>
  );
}
