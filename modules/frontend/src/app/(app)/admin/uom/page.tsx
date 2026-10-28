"use client";

import { FormEvent, useEffect, useState } from "react";

import { ErrorPanel } from "@/components/ErrorPanel";
import { useSelectedBin } from "@/components/AppProviders";
import { ModuleTitle } from "@/components/ModuleTitle";
import { useMessages } from "@/i18n/LocaleProvider";
import { hasTenantAdmin } from "@/lib/acl";
import { apiFetch, formatApiError, newIdempotencyKey } from "@/lib/api";
import { ApiClientError } from "@/lib/errors";

type UomType = { id: string; code: string; name: string; is_active: boolean };
type UomUnit = {
  id: string;
  type_id: string;
  type_code: string;
  code: string;
  name: string;
  is_active: boolean;
};
type FormFeedback = { tone: "ok" | "exists"; text: string };

export default function AdminUomPage() {
  const { auth } = useSelectedBin();
  const t = useMessages();
  const [types, setTypes] = useState<UomType[]>([]);
  const [units, setUnits] = useState<UomUnit[]>([]);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [typeFeedback, setTypeFeedback] = useState<FormFeedback | null>(null);
  const [unitFeedback, setUnitFeedback] = useState<FormFeedback | null>(null);

  async function reload() {
    const data = await apiFetch<{ types: UomType[]; units: UomUnit[] }>("admin/uom", {
      searchParams: { include_inactive: "true" },
    });
    setTypes(data.types ?? []);
    setUnits(data.units ?? []);
  }

  useEffect(() => {
    if (!hasTenantAdmin(auth)) return;
    void reload().catch((err) => setError(formatApiError(err)));
  }, [auth]);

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

  async function createType(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setMessage(null);
    setTypeFeedback(null);
    setUnitFeedback(null);
    const form = new FormData(event.currentTarget);
    try {
      await apiFetch("admin/uom/types", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {
          code: String(form.get("code")),
          name: String(form.get("name")),
        },
      });
      event.currentTarget.reset();
      setTypeFeedback({ tone: "ok", text: t.admin.uomTypeCreated });
      await reload();
    } catch (err) {
      if (err instanceof ApiClientError && err.errorCode === "DUPLICATE_UOM_CODE") {
        setTypeFeedback({ tone: "exists", text: t.admin.uomTypeExists });
        return;
      }
      setError(formatApiError(err));
    }
  }

  async function createUnit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setMessage(null);
    setTypeFeedback(null);
    setUnitFeedback(null);
    const form = new FormData(event.currentTarget);
    try {
      await apiFetch("admin/uom/units", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {
          type_id: String(form.get("type_id")),
          code: String(form.get("code")),
          name: String(form.get("name")),
        },
      });
      event.currentTarget.reset();
      setUnitFeedback({ tone: "ok", text: t.admin.uomUnitCreated });
      await reload();
    } catch (err) {
      if (err instanceof ApiClientError && err.errorCode === "DUPLICATE_UOM_CODE") {
        setUnitFeedback({ tone: "exists", text: t.admin.uomUnitExists });
        return;
      }
      setError(formatApiError(err));
    }
  }

  async function seedDefaults() {
    setError(null);
    setMessage(null);
    setTypeFeedback(null);
    setUnitFeedback(null);
    try {
      await apiFetch("admin/uom/seed-defaults", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {},
      });
      setMessage(t.admin.uomSeeded);
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  async function toggleType(type: UomType) {
    try {
      await apiFetch(`admin/uom/types/${type.id}`, {
        method: "PATCH",
        idempotencyKey: newIdempotencyKey(),
        body: { is_active: !type.is_active },
      });
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  async function toggleUnit(unit: UomUnit) {
    try {
      await apiFetch(`admin/uom/units/${unit.id}`, {
        method: "PATCH",
        idempotencyKey: newIdempotencyKey(),
        body: { is_active: !unit.is_active },
      });
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  return (
    <div className="space-y-6 w-full min-w-0">
      <header>
        <ModuleTitle title={t.admin.uomTitle} helpSlug="admin" helpAnchor="uom" />
        <p className="text-ink-muted mt-1.5 leading-relaxed max-w-2xl">{t.admin.uomSubtitle}</p>
        <p className="text-sm text-ink-muted mt-2">{t.admin.uomSameTypeRule}</p>
      </header>

      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}
      {message ? <p className="vp-success text-sm font-medium">{message}</p> : null}

      <div className="flex flex-wrap gap-3">
        <button
          type="button"
          className="border border-line px-3 py-2 text-sm"
          onClick={() => void seedDefaults()}
        >
          {t.admin.uomSeedDefaults}
        </button>
      </div>

      <form onSubmit={createType} className="space-y-3 vp-panel">
        <p className="font-medium">{t.admin.uomCreateType}</p>
        <div className="grid sm:grid-cols-2 gap-3">
          <input name="code" required placeholder={t.admin.uomTypeCode} className="border border-line px-2.5 py-2" />
          <input name="name" required placeholder={t.admin.uomTypeName} className="border border-line px-2.5 py-2" />
        </div>
        <button type="submit" className="bg-teal text-surface-raised px-4 py-2 text-sm">
          {t.admin.uomCreateType}
        </button>
        {typeFeedback ? (
          <p
            role="status"
            className={`text-sm font-medium ${typeFeedback.tone === "ok" ? "vp-success" : "text-[var(--warn)]"}`}
          >
            {typeFeedback.text}
          </p>
        ) : null}
      </form>

      <form onSubmit={createUnit} className="space-y-3 vp-panel">
        <p className="font-medium">{t.admin.uomCreateUnit}</p>
        <select name="type_id" required className="w-full border border-line px-2.5 py-2">
          <option value="">{t.admin.uomSelectType}</option>
          {types.map((type) => (
            <option key={type.id} value={type.id}>
              {type.code} — {type.name}
            </option>
          ))}
        </select>
        <div className="grid sm:grid-cols-2 gap-3">
          <input name="code" required placeholder={t.admin.uomUnitCode} className="border border-line px-2.5 py-2" />
          <input name="name" required placeholder={t.admin.uomUnitName} className="border border-line px-2.5 py-2" />
        </div>
        <button type="submit" className="bg-teal text-surface-raised px-4 py-2 text-sm">
          {t.admin.uomCreateUnit}
        </button>
        {unitFeedback ? (
          <p
            role="status"
            className={`text-sm font-medium ${unitFeedback.tone === "ok" ? "vp-success" : "text-[var(--warn)]"}`}
          >
            {unitFeedback.text}
          </p>
        ) : null}
      </form>

      <section className="vp-panel space-y-2">
        <p className="font-medium">{t.admin.uomTypesHeading}</p>
        <ul className="space-y-1 text-sm">
          {types.map((type) => (
            <li key={type.id} className="flex justify-between gap-3">
              <span className="code text-xs">
                {type.code} — {type.name}
                {!type.is_active ? ` (${t.common.inactive})` : ""}
              </span>
              <button type="button" className="underline text-xs" onClick={() => void toggleType(type)}>
                {type.is_active ? t.common.deactivate : t.admin.uomActivate}
              </button>
            </li>
          ))}
        </ul>
      </section>

      <section className="vp-panel space-y-2">
        <p className="font-medium">{t.admin.uomUnitsHeading}</p>
        <ul className="space-y-1 text-sm">
          {units.map((unit) => (
            <li key={unit.id} className="flex justify-between gap-3">
              <span className="code text-xs">
                {unit.code} ({unit.type_code}) — {unit.name}
                {!unit.is_active ? ` (${t.common.inactive})` : ""}
              </span>
              <button type="button" className="underline text-xs" onClick={() => void toggleUnit(unit)}>
                {unit.is_active ? t.common.deactivate : t.admin.uomActivate}
              </button>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
