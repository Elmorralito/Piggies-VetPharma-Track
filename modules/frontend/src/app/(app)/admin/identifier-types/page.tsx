"use client";


import { createQueryKeys } from "@papita/web-core";
import { idempotentMutation } from "@papita/web-data";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Select } from "@/components/Select";
import { FormEvent, useId, useMemo, useState } from "react";

import { ErrorPanel } from "@/components/ErrorPanel";
import { FeedbackFlash } from "@/components/FeedbackFlash";
import { FormField } from "@/components/FormField";
import { LocaleNameAddOns } from "@/components/LocaleNameAddOns";
import { ModuleTitle } from "@/components/ModuleTitle";
import { NodeActions } from "@/components/NodeActions";
import { useSelectedBin } from "@/components/AppProviders";
import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import { LOCALE_LABELS, type Locale } from "@/i18n/locales";
import { hasTenantAdmin } from "@/lib/acl";
import { apiFetch, formatApiError } from "@/lib/api";
import { ApiClientError } from "@/lib/errors";
import { identifierTypeDisplayName } from "@/lib/identifierTypeLabel";
import {
  formatLocaleNameSummary,
  joinLocaleNames,
  splitLocaleNames,
  type LocaleNameRow,
} from "@/lib/localeNameOverrides";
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
  const { auth, settings } = useSelectedBin();
  const t = useMessages();
  const a = t.admin;
  const { locale } = useLocale();
  const queryClient = useQueryClient();
  const isAdmin = hasTenantAdmin(auth);
  const listQueryKey = useMemo(
    () =>
      createQueryKeys({
        tenantId: auth.tenant_id,
        principalId: auth.user_id,
      })
        .resource("admin-supplier-identifier-types")
        .lists(),
    [auth.tenant_id, auth.user_id],
  );
  const createLocaleBlockId = useId();
  const editLocaleBlockId = useId();
  const [mutationError, setMutationError] = useState<{ title: string; guidance: string } | null>(null);
  const [feedback, setFeedback] = useState<FormFeedback | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editName, setEditName] = useState("");
  const [createLocaleRows, setCreateLocaleRows] = useState<LocaleNameRow[]>([]);
  const [editLocaleRows, setEditLocaleRows] = useState<LocaleNameRow[]>([]);

  const tenantDefaultLocale = settings.default_locale as Locale;
  const defaultNameHelp = a.localeDefaultNameHelp.replace("{language}", LOCALE_LABELS[tenantDefaultLocale]);

  const typesQuery = useQuery({
    queryKey: listQueryKey,
    enabled: isAdmin,
    queryFn: async () => {
      const data = await apiFetch<{ items: IdentifierType[] }>("admin/supplier-identifier-types");
      return (data.items ?? []).map((item) => ({
        ...item,
        name_es: item.name_es ?? null,
      }));
    },
  });

  const createMutation = useMutation({
    mutationFn: idempotentMutation(
      async (
        body: { code: string; name: string; name_es?: string | null; data_type: string },
        idempotencyKey: string,
      ) => {
        await apiFetch("admin/supplier-identifier-types", {
          method: "POST",
          idempotencyKey,
          body,
        });
      },
    ),
    onSuccess: async () => {
      setCreateLocaleRows([]);
      setFeedback({ tone: "ok", text: a.identifierTypeCreated });
      await queryClient.invalidateQueries({ queryKey: listQueryKey });
    },
    onError: (err) => {
      if (err instanceof ApiClientError && err.errorCode === "DUPLICATE_SUPPLIER_IDENTIFIER_TYPE") {
        setFeedback({ tone: "exists", text: a.identifierTypeExists });
        return;
      }
      setMutationError(formatApiError(err));
    },
  });

  const patchMutation = useMutation({
    mutationFn: idempotentMutation(
      async (vars: { id: string; body: Record<string, unknown> }, idempotencyKey: string) => {
        await apiFetch(`admin/supplier-identifier-types/${vars.id}`, {
          method: "PATCH",
          idempotencyKey,
          body: vars.body,
        });
      },
    ),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: listQueryKey });
    },
    onError: (err) => {
      setMutationError(formatApiError(err));
    },
  });

  if (!isAdmin) {
    return (
      <div className="max-w-xl">
        <ErrorPanel title={a.accessDeniedTitle} guidance={a.accessDeniedGuidance} />
      </div>
    );
  }

  const types = typesQuery.data ?? [];
  const error = mutationError ?? (typesQuery.error ? formatApiError(typesQuery.error) : null);

  async function onCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setMutationError(null);
    setFeedback(null);
    const form = event.currentTarget;
    const data = new FormData(form);
    const stored = joinLocaleNames(String(data.get("name")), createLocaleRows, tenantDefaultLocale);
    try {
      await createMutation.mutateAsync({
        code: String(data.get("code")),
        name: stored.name,
        name_es: stored.name_es,
        data_type: String(data.get("data_type") || "alphanumeric"),
      });
      form.reset();
    } catch {
      // Handled in createMutation.onError
    }
  }

  async function setActive(type: IdentifierType, isActive: boolean) {
    setMutationError(null);
    setFeedback(null);
    await patchMutation
      .mutateAsync({ id: type.id, body: { is_active: isActive } })
      .catch(() => undefined);
  }

  function startEdit(type: IdentifierType) {
    setEditingId(type.id);
    const split = splitLocaleNames(type, tenantDefaultLocale);
    setEditName(split.primary);
    setEditLocaleRows(split.rows);
    setFeedback(null);
    setMutationError(null);
  }

  function cancelEdit() {
    setEditingId(null);
    setEditName("");
    setEditLocaleRows([]);
  }

  async function saveLabels(type: IdentifierType) {
    const name = editName.trim();
    if (!name) return;
    setMutationError(null);
    setFeedback(null);
    try {
      await patchMutation.mutateAsync({
        id: type.id,
        body: joinLocaleNames(name, editLocaleRows, tenantDefaultLocale),
      });
      setEditingId(null);
      setEditLocaleRows([]);
      setFeedback({ tone: "ok", text: a.identifierTypeUpdated });
    } catch {
      // Handled in patchMutation.onError
    }
  }

  return (
    <div className="space-y-6 w-full min-w-0">
      <header className="space-y-1.5">
        <ModuleTitle title={a.identifierTypesTitle} helpSlug="admin" helpAnchor="overview" />
        <p className="text-ink-muted text-pretty leading-relaxed max-w-prose">
          {a.identifierTypesSubtitle}
        </p>
      </header>

      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}

      <form onSubmit={(event) => void onCreate(event)} className="space-y-4 vp-panel">
        <p className="font-semibold tracking-tight">{a.identifierTypeCreate}</p>
        <div className="grid sm:grid-cols-2 gap-3">
          <FormField label={a.identifierTypeCode} description={a.identifierTypeCodeHelp}>
            <input
              name="code"
              required
              placeholder={a.identifierTypeCode}
              className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
            />
          </FormField>
          <FormField label={a.identifierTypeName} description={defaultNameHelp}>
            <input
              name="name"
              required
              placeholder={a.identifierTypeName}
              className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
            />
          </FormField>
          <LocaleNameAddOns
            rows={createLocaleRows}
            onChange={setCreateLocaleRows}
            blockId={createLocaleBlockId}
            tenantDefaultLocale={tenantDefaultLocale}
          />
        </div>
        <label className="block text-sm">
          <span className="text-ink-muted">{a.identifierDataType}</span>
          <Select
            name="data_type"
            defaultValue="alphanumeric"
            className="vp-input mt-1 w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
          >
            <option value="alphanumeric">{a.identifierDataTypeAlphanumeric}</option>
            <option value="numeric">{a.identifierDataTypeNumeric}</option>
            <option value="numeric_check_digit">{a.identifierDataTypeCheckDigit}</option>
          </Select>
          <span className="mt-1 block text-ink-muted">{a.identifierDataTypeHelp}</span>
        </label>
        <button type="submit" className="vp-btn-primary px-4 py-2 text-sm min-h-11">
          {a.identifierTypeCreate}
        </button>
        {feedback ? <FeedbackFlash tone={feedback.tone} text={feedback.text} /> : null}
      </form>

      <section className="vp-panel space-y-3">
        <p className="font-semibold tracking-tight">{a.identifierTypesHeading}</p>
        {types.length === 0 ? (
          <p className="text-sm text-ink-muted">{a.identifierTypesEmpty}</p>
        ) : null}
        <ul className="space-y-3 text-sm">
          {types.map((type) => {
            const editing = editingId === type.id;
            return (
              <li key={type.id} className="space-y-2 border-b border-line pb-3 last:border-0 last:pb-0">
                <div className="flex gap-3 justify-between items-start">
                  <div className="min-w-0 flex-1 space-y-1">
                    <p className="font-medium break-words text-ink">
                      {identifierTypeDisplayName(type, locale)}
                    </p>
                    <p className="text-xs text-ink-muted break-words">
                      <span className="code">{type.code}</span>
                      {` · ${dataTypeLabel(type.data_type, a)}`}
                    </p>
                    {formatLocaleNameSummary(type, tenantDefaultLocale) ? (
                      <p className="text-xs text-ink-muted break-words">
                        {formatLocaleNameSummary(type, tenantDefaultLocale)}
                      </p>
                    ) : null}
                  </div>
                  <NodeActions
                    busy={false}
                    isActive={type.is_active}
                    editing={editing}
                    editLabel={a.identifierTypeEditLabels}
                    deactivateLabel={a.deactivate}
                    activateLabel={a.activate}
                    activeLabel={t.common.active}
                    inactiveLabel={t.common.inactive}
                    onEdit={() => (editing ? cancelEdit() : startEdit(type))}
                    onDeactivate={() => void setActive(type, false)}
                    onActivate={() => void setActive(type, true)}
                  />
                </div>
                {editing ? (
                  <div className="grid sm:grid-cols-2 gap-3 border-t border-line/70 pt-3 min-w-0">
                    <FormField label={a.identifierTypeName} description={defaultNameHelp}>
                      <input
                        value={editName}
                        onChange={(event) => setEditName(event.target.value)}
                        className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
                      />
                    </FormField>
                    <LocaleNameAddOns
                      rows={editLocaleRows}
                      onChange={setEditLocaleRows}
                      blockId={editLocaleBlockId}
                      tenantDefaultLocale={tenantDefaultLocale}
                    />
                    <div className="flex flex-wrap gap-2 sm:col-span-2">
                      <button
                        type="button"
                        disabled={!editName.trim()}
                        className="vp-btn-primary px-3 py-2.5 w-full sm:w-fit min-h-11 disabled:opacity-60"
                        onClick={() => void saveLabels(type)}
                      >
                        {a.identifierTypeSaveLabels}
                      </button>
                      <button
                        type="button"
                        className="inline-flex items-center justify-center text-sm min-h-11 px-3 rounded-sm border border-line/80 bg-surface-raised/70 text-ink transition-colors hover:bg-teal-soft/70 active:bg-teal-soft focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal w-full sm:w-auto"
                        onClick={cancelEdit}
                      >
                        {t.common.cancel}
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
