"use client";

import { FormEvent, useEffect, useState } from "react";

import { ErrorPanel } from "@/components/ErrorPanel";
import { FormField } from "@/components/FormField";
import { useSelectedBin } from "@/components/AppProviders";
import { ModuleTitle } from "@/components/ModuleTitle";
import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import { hasTenantAdmin } from "@/lib/acl";
import { apiFetch, formatApiError, newIdempotencyKey } from "@/lib/api";
import { ApiClientError } from "@/lib/errors";
import { identifierTypeDisplayName } from "@/lib/identifierTypeLabel";
import type { IdentifierDataType } from "@/lib/supplierIdentification";

type IdentifierType = {
  id: string;
  code: string;
  name: string;
  name_es: string | null;
  data_type: IdentifierDataType;
  is_active: boolean;
};
type FormFeedback = { tone: "ok" | "exists"; text: string };

function dataTypeLabel(
  dataType: IdentifierDataType,
  admin: {
    identifierDataTypeAlphanumeric: string;
    identifierDataTypeNumeric: string;
    identifierDataTypeCheckDigit: string;
  },
): string {
  if (dataType === "numeric") return admin.identifierDataTypeNumeric;
  if (dataType === "numeric_check_digit") return admin.identifierDataTypeCheckDigit;
  return admin.identifierDataTypeAlphanumeric;
}

export default function AdminIdentifierTypesPage() {
  const { auth } = useSelectedBin();
  const t = useMessages();
  const { locale } = useLocale();
  const [types, setTypes] = useState<IdentifierType[]>([]);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [feedback, setFeedback] = useState<FormFeedback | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editName, setEditName] = useState("");
  const [editNameEs, setEditNameEs] = useState("");

  async function reload() {
    const data = await apiFetch<{ items: IdentifierType[] }>("admin/supplier-identifier-types");
    setTypes(
      (data.items ?? []).map((item) => ({
        ...item,
        name_es: item.name_es ?? null,
      })),
    );
  }

  useEffect(() => {
    if (!hasTenantAdmin(auth)) return;
    void reload().catch((err) => setError(formatApiError(err)));
  }, [auth]);

  if (!hasTenantAdmin(auth)) {
    return (
      <div className="max-w-xl">
        <ErrorPanel title={t.admin.accessDeniedTitle} guidance={t.admin.accessDeniedGuidance} />
      </div>
    );
  }

  async function onCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setFeedback(null);
    const form = event.currentTarget;
    const data = new FormData(form);
    const nameEs = String(data.get("name_es") || "").trim();
    try {
      await apiFetch("admin/supplier-identifier-types", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {
          code: String(data.get("code")),
          name: String(data.get("name")),
          name_es: nameEs || null,
          data_type: String(data.get("data_type") || "alphanumeric"),
        },
      });
      form.reset();
      setFeedback({ tone: "ok", text: t.admin.identifierTypeCreated });
      await reload();
    } catch (err) {
      if (err instanceof ApiClientError && err.errorCode === "DUPLICATE_SUPPLIER_IDENTIFIER_TYPE") {
        setFeedback({ tone: "exists", text: t.admin.identifierTypeExists });
        return;
      }
      setError(formatApiError(err));
    }
  }

  async function toggle(type: IdentifierType) {
    setError(null);
    setFeedback(null);
    try {
      await apiFetch(`admin/supplier-identifier-types/${type.id}`, {
        method: "PATCH",
        idempotencyKey: newIdempotencyKey(),
        body: { is_active: !type.is_active },
      });
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  function startEdit(type: IdentifierType) {
    setEditingId(type.id);
    setEditName(type.name);
    setEditNameEs(type.name_es ?? "");
    setFeedback(null);
    setError(null);
  }

  async function saveLabels(type: IdentifierType) {
    setError(null);
    setFeedback(null);
    try {
      await apiFetch(`admin/supplier-identifier-types/${type.id}`, {
        method: "PATCH",
        idempotencyKey: newIdempotencyKey(),
        body: {
          name: editName.trim(),
          name_es: editNameEs.trim() || null,
        },
      });
      setEditingId(null);
      setFeedback({ tone: "ok", text: t.admin.identifierTypeUpdated });
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  return (
    <div className="space-y-6 w-full min-w-0">
      <header className="space-y-1.5">
        <ModuleTitle title={t.admin.identifierTypesTitle} helpSlug="admin" helpAnchor="overview" />
        <p className="text-ink-muted text-pretty leading-relaxed max-w-prose">
          {t.admin.identifierTypesSubtitle}
        </p>
      </header>

      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}

      <form onSubmit={(event) => void onCreate(event)} className="space-y-4 vp-panel">
        <p className="font-semibold tracking-tight">{t.admin.identifierTypeCreate}</p>
        <div className="grid sm:grid-cols-2 gap-3">
          <FormField label={t.admin.identifierTypeCode} description={t.admin.identifierTypeCodeHelp}>
            <input
              name="code"
              required
              placeholder={t.admin.identifierTypeCode}
              className="w-full border border-line px-2.5 py-2"
            />
          </FormField>
          <FormField label={t.admin.identifierTypeName} description={t.admin.identifierTypeNameHelp}>
            <input
              name="name"
              required
              placeholder={t.admin.identifierTypeName}
              className="w-full border border-line px-2.5 py-2"
            />
          </FormField>
          <FormField label={t.admin.identifierTypeNameEs} description={t.admin.identifierTypeNameEsHelp}>
            <input
              name="name_es"
              placeholder={t.admin.identifierTypeNameEs}
              className="w-full border border-line px-2.5 py-2"
            />
          </FormField>
        </div>
        <label className="block text-sm">
          <span className="text-ink-muted">{t.admin.identifierDataType}</span>
          <select name="data_type" defaultValue="alphanumeric" className="mt-1 w-full border border-line px-2.5 py-2">
            <option value="alphanumeric">{t.admin.identifierDataTypeAlphanumeric}</option>
            <option value="numeric">{t.admin.identifierDataTypeNumeric}</option>
            <option value="numeric_check_digit">{t.admin.identifierDataTypeCheckDigit}</option>
          </select>
          <span className="mt-1 block text-ink-muted">{t.admin.identifierDataTypeHelp}</span>
        </label>
        <button type="submit" className="vp-btn-primary px-4 py-2 text-sm">
          {t.admin.identifierTypeCreate}
        </button>
        {feedback ? (
          <p
            role="status"
            className={`text-sm font-semibold tracking-tight ${feedback.tone === "ok" ? "vp-success" : "vp-warn"}`}
          >
            {feedback.text}
          </p>
        ) : null}
      </form>

      <section className="vp-panel space-y-3">
        <p className="font-semibold tracking-tight">{t.admin.identifierTypesHeading}</p>
        {types.length === 0 ? (
          <p className="text-sm text-ink-muted">{t.admin.identifierTypesEmpty}</p>
        ) : null}
        <ul className="space-y-3 text-sm">
          {types.map((type) => {
            const editing = editingId === type.id;
            return (
              <li key={type.id} className="space-y-2 border-b border-line pb-3 last:border-0 last:pb-0">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <span className="min-w-0">
                    <span className="code text-xs">{type.code}</span>
                    <span className="text-ink-muted"> — </span>
                    <span>{identifierTypeDisplayName(type, locale)}</span>
                    <span className="text-ink-muted">
                      {" "}
                      · {dataTypeLabel(type.data_type, t.admin)}
                      {!type.is_active ? ` (${t.common.inactive})` : ""}
                    </span>
                    {type.name_es ? (
                      <span className="block text-xs text-ink-muted mt-0.5">
                        en: {type.name} · es: {type.name_es}
                      </span>
                    ) : null}
                  </span>
                  <div className="flex flex-wrap gap-2 shrink-0">
                    <button
                      type="button"
                      className="text-xs text-teal underline underline-offset-2"
                      onClick={() => (editing ? setEditingId(null) : startEdit(type))}
                    >
                      {editing ? t.common.cancel : t.admin.identifierTypeEditLabels}
                    </button>
                    <button
                      type="button"
                      className="text-xs underline underline-offset-2"
                      onClick={() => void toggle(type)}
                    >
                      {type.is_active ? t.common.deactivate : t.admin.uomActivate}
                    </button>
                  </div>
                </div>
                {editing ? (
                  <div className="grid sm:grid-cols-2 gap-3 rounded-sm border border-line bg-surface-raised/50 p-3">
                    <FormField label={t.admin.identifierTypeName} description={t.admin.identifierTypeNameHelp}>
                      <input
                        value={editName}
                        onChange={(event) => setEditName(event.target.value)}
                        className="w-full border border-line px-2.5 py-2"
                      />
                    </FormField>
                    <FormField label={t.admin.identifierTypeNameEs} description={t.admin.identifierTypeNameEsHelp}>
                      <input
                        value={editNameEs}
                        onChange={(event) => setEditNameEs(event.target.value)}
                        className="w-full border border-line px-2.5 py-2"
                      />
                    </FormField>
                    <div className="sm:col-span-2">
                      <button
                        type="button"
                        className="vp-btn-primary px-4 py-2 text-sm"
                        onClick={() => void saveLabels(type)}
                      >
                        {t.admin.identifierTypeSaveLabels}
                      </button>
                    </div>
                  </div>
                ) : null}
              </li>
            );
          })}
        </ul>
      </section>
    </div>
  );
}
