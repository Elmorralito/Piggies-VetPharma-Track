"use client";


import { Select } from "@/components/Select";
import { createQueryKeys } from "@papita/web-core";
import { idempotentMutation } from "@papita/web-data";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FormEvent, useMemo, useState } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { ModuleDisabledNotice } from "@/components/ModuleDisabledNotice";
import { CustomCodeField } from "@/components/CustomCodeField";
import { saveCustomCode } from "@/lib/customCodes";
import { FormField } from "@/components/FormField";
import { ModuleTitle } from "@/components/ModuleTitle";
import { useMessages } from "@/i18n/LocaleProvider";
import { apiFetch, formatApiError } from "@/lib/api";
import { optionalIsoDateTime } from "@/lib/optionalIsoDateTime";
import { getInventoryItems } from "@/lib/referenceData";
import type { InventoryItem } from "@/lib/types";

type AnimalGroup = { id: string; code: string; name: string; site_id: string };
type Vfd = {
  id: string;
  authorization_code: string;
  version: number;
  item_id: string;
  animal_group_id: string;
  revoked_at?: string | null;
};

type ComplianceBundle = {
  items: InventoryItem[];
  groups: AnimalGroup[];
  vfds: Vfd[];
};

const EMPTY_ITEMS: InventoryItem[] = [];
const EMPTY_GROUPS: AnimalGroup[] = [];
const EMPTY_VFDS: Vfd[] = [];

export default function CompliancePage() {
  const t = useMessages();
  const c = t.common;
  const cp = t.compliance;
  const { auth, sites, settings } = useSelectedBin();
  const queryClient = useQueryClient();
  const queryKeys = useMemo(
    () => createQueryKeys({ tenantId: auth.tenant_id, principalId: auth.user_id }),
    [auth.tenant_id, auth.user_id],
  );
  const complianceResource = useMemo(() => queryKeys.resource("compliance"), [queryKeys]);
  const siteId = sites[0]?.id;
  const [actionError, setActionError] = useState<{ title: string; guidance: string } | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [evidence, setEvidence] = useState<string | null>(null);
  const [clearance, setClearance] = useState<string | null>(null);

  const complianceQuery = useQuery({
    queryKey: useMemo(
      () => complianceResource.detail(siteId ?? "none"),
      [complianceResource, siteId],
    ),
    enabled: settings.compliance_module_enabled,
    queryFn: async (): Promise<ComplianceBundle> => {
      const [i, g, v] = await Promise.all([
        getInventoryItems(),
        siteId
          ? apiFetch<{ items: AnimalGroup[] }>("compliance/animal-groups", {
              searchParams: { site_id: siteId, limit: "100" },
            })
          : Promise.resolve({ items: [] as AnimalGroup[] }),
        siteId
          ? apiFetch<{ items: Vfd[] }>("compliance/vfds", {
              searchParams: { site_id: siteId, limit: "100" },
            })
          : Promise.resolve({ items: [] as Vfd[] }),
      ]);
      return { items: i, groups: g.items ?? [], vfds: v.items ?? [] };
    },
  });

  const items = complianceQuery.data?.items ?? EMPTY_ITEMS;
  const groups = complianceQuery.data?.groups ?? EMPTY_GROUPS;
  const vfds = complianceQuery.data?.vfds ?? EMPTY_VFDS;
  const error =
    actionError ?? (complianceQuery.error ? formatApiError(complianceQuery.error) : null);

  const createGroupMutation = useMutation({
    mutationFn: idempotentMutation<
      { site_id: string; name: string; customCode: string },
      { id: string }
    >(async ({ site_id, name, customCode }, idempotencyKey) => {
      const created = await apiFetch<{ id: string }>("compliance/animal-groups", {
        method: "POST",
        idempotencyKey,
        body: { site_id, name },
      });
      if (customCode) await saveCustomCode("animal_group", created.id, customCode);
      return created;
    }),
    onSuccess: () => {
      setActionError(null);
      setMessage(cp.groupCreated);
      void queryClient.invalidateQueries({ queryKey: complianceResource.all });
    },
    onError: (err) => setActionError(formatApiError(err)),
  });

  const issueVfdMutation = useMutation({
    mutationFn: idempotentMutation<Record<string, unknown>, unknown>((body, idempotencyKey) =>
      apiFetch("compliance/vfds", { method: "POST", idempotencyKey, body }),
    ),
    onSuccess: () => {
      setActionError(null);
      setMessage(cp.vfdIssued);
      void queryClient.invalidateQueries({ queryKey: complianceResource.all });
    },
    onError: (err) => setActionError(formatApiError(err)),
  });

  const revokeVfdMutation = useMutation({
    mutationFn: idempotentMutation<string, unknown>((id, idempotencyKey) =>
      apiFetch(`compliance/vfds/${id}/revoke`, { method: "POST", idempotencyKey, body: {} }),
    ),
    onSuccess: () => {
      setActionError(null);
      setMessage(cp.vfdRevoked);
      void queryClient.invalidateQueries({ queryKey: complianceResource.all });
    },
    onError: (err) => setActionError(formatApiError(err)),
  });

  function createGroup(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    createGroupMutation.mutate({
      site_id: String(form.get("site_id")),
      name: String(form.get("name")),
      customCode: String(form.get("custom_code") || "").trim(),
    });
  }

  function issueVfd(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const validFrom = optionalIsoDateTime(form.get("valid_from"));
    issueVfdMutation.mutate({
      authorization_code: String(form.get("authorization_code")),
      item_id: String(form.get("item_id")),
      animal_group_id: String(form.get("animal_group_id")),
      dose_limit: String(form.get("dose_limit")),
      dose_uom: String(form.get("dose_uom")),
      ...(validFrom ? { valid_from: validFrom } : {}),
      valid_to: new Date(String(form.get("valid_to"))).toISOString(),
    });
  }

  function revoke(id: string) {
    revokeVfdMutation.mutate(id);
  }

  async function loadEvidence(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    try {
      const data = await apiFetch<unknown>(`compliance/vfds/${String(form.get("vfd_id"))}/evidence`);
      setEvidence(JSON.stringify(data, null, 2));
    } catch (err) {
      setActionError(formatApiError(err));
    }
  }

  async function loadClearance(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    try {
      const data = await apiFetch<unknown>(
        `compliance/animal-groups/${String(form.get("animal_group_id"))}/withdrawal-clearance`,
        { searchParams: { item_id: String(form.get("item_id")) } },
      );
      setClearance(JSON.stringify(data, null, 2));
    } catch (err) {
      setActionError(formatApiError(err));
    }
  }

  if (!settings.compliance_module_enabled) {
    return (
      <div className="max-w-xl">
        <ModuleDisabledNotice guidance={t.admin.complianceModuleDisabled} />
      </div>
    );
  }

  return (
    <div className="space-y-8 w-full min-w-0">
      <header>
        <ModuleTitle title={cp.title} helpSlug="compliance" />
        <p className="text-ink-muted mt-1.5 leading-relaxed max-w-2xl">{cp.subtitle}</p>
      </header>
      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}
      {message ? <p className="vp-success text-sm font-medium">{message}</p> : null}

      <form onSubmit={createGroup} className="grid sm:grid-cols-4 gap-4 vp-panel">
        <p className="sm:col-span-4 font-medium">{cp.animalGroup}</p>
        <FormField label={c.site} description={cp.animalGroupSiteHelp}>
          <Select name="site_id" required className="w-full border border-line px-2.5 py-2">
            <option value="">{c.site}</option>
            {sites.map((s) => (
              <option key={s.id} value={s.id}>{s.name}</option>
            ))}
          </Select>
        </FormField>
        <CustomCodeField />
        <FormField label={c.name} description={c.nameHelp}>
          <input name="name" required placeholder={c.name} className="w-full border border-line px-2.5 py-2" />
        </FormField>
        <button
          type="submit"
          disabled={createGroupMutation.isPending}
          className="vp-btn-primary disabled:opacity-50"
        >
          {c.create}
        </button>
      </form>

      <form onSubmit={issueVfd} className="grid sm:grid-cols-2 gap-4 vp-panel">
        <p className="sm:col-span-2 font-medium">{cp.issueVfd}</p>
        <FormField label={cp.authorizationCode} description={cp.authorizationCodeHelp}>
          <input name="authorization_code" required placeholder={cp.authorizationCode} className="w-full border border-line px-2 py-2 code" />
        </FormField>
        <FormField label={cp.medicalItem} description={cp.medicalItemHelp}>
          <Select name="item_id" required className="w-full border border-line px-2.5 py-2">
            <option value="">{cp.medicalItem}</option>
            {items
              .filter(
                (i) =>
                  i.item_class === "medical_product" || i.item_class === "supervised_supply",
              )
              .map((i) => (
              <option key={i.id} value={i.id}>{i.name}</option>
            ))}
          </Select>
        </FormField>
        <FormField label={cp.animalGroupOption} description={cp.animalGroupHelp}>
          <Select name="animal_group_id" required className="w-full border border-line px-2.5 py-2">
            <option value="">{cp.animalGroupOption}</option>
            {groups.map((g) => (
              <option key={g.id} value={g.id}>{g.name}</option>
            ))}
          </Select>
        </FormField>
        <FormField label={cp.doseLimit} description={cp.doseLimitHelp}>
          <input name="dose_limit" required placeholder={cp.doseLimit} className="w-full border border-line px-2.5 py-2" />
        </FormField>
        <FormField label={cp.doseUom} description={cp.doseUomHelp}>
          <input name="dose_uom" required placeholder={cp.doseUom} className="w-full border border-line px-2.5 py-2" />
        </FormField>
        <FormField label={`${cp.validFrom} (optional)`} description="Leave blank to use server time (UTC now).">
          <input name="valid_from" type="datetime-local" className="w-full border border-line px-2.5 py-2" />
        </FormField>
        <FormField label={cp.validTo} description={cp.validToHelp}>
          <input name="valid_to" required type="datetime-local" className="w-full border border-line px-2.5 py-2" />
        </FormField>
        <button
          type="submit"
          disabled={issueVfdMutation.isPending}
          className="sm:col-span-2 vp-btn-primary py-2 disabled:opacity-50"
        >
          {cp.issueVfdButton}
        </button>
      </form>

      <ul className="vp-list divide-y divide-line">
        {vfds.map((v) => (
          <li key={v.id} className="px-4 py-3 flex justify-between text-sm gap-3">
            <span className="code text-xs">
              {v.authorization_code} v{v.version}
              {v.revoked_at ? ` · ${cp.revokedSuffix}` : ""}
            </span>
            {!v.revoked_at ? (
              <button
                type="button"
                disabled={revokeVfdMutation.isPending}
                className="underline text-block disabled:opacity-50"
                onClick={() => revoke(v.id)}
              >
                {cp.revoke}
              </button>
            ) : null}
          </li>
        ))}
      </ul>

      <div className="grid lg:grid-cols-2 gap-4">
        <form onSubmit={loadEvidence} className="vp-panel space-y-4">
          <p className="font-medium">{cp.vfdEvidence}</p>
          <FormField label={cp.vfdIdPlaceholder} description={cp.vfdIdHelp}>
            <input name="vfd_id" required placeholder={cp.vfdIdPlaceholder} className="w-full border border-line px-2.5 py-2 code text-xs" />
          </FormField>
          <button type="submit" className="vp-btn-primary px-3 py-2">{cp.load}</button>
          {evidence ? <pre className="text-xs overflow-auto max-h-48">{evidence}</pre> : null}
        </form>
        <form onSubmit={loadClearance} className="vp-panel space-y-4">
          <p className="font-medium">{cp.withdrawalClearance}</p>
          <FormField label={cp.animalGroupOption} description={cp.clearanceGroupHelp}>
            <Select name="animal_group_id" required className="w-full border border-line px-2.5 py-2">
              <option value="">{cp.animalGroupOption}</option>
              {groups.map((g) => (
                <option key={g.id} value={g.id}>{g.name}</option>
              ))}
            </Select>
          </FormField>
          <FormField label={c.item} description={cp.clearanceItemHelp}>
            <Select name="item_id" required className="w-full border border-line px-2.5 py-2">
              <option value="">{c.item}</option>
              {items.map((i) => (
                <option key={i.id} value={i.id}>{i.name}</option>
              ))}
            </Select>
          </FormField>
          <button type="submit" className="vp-btn-primary px-3 py-2">{cp.compute}</button>
          {clearance ? <pre className="text-xs overflow-auto max-h-48">{clearance}</pre> : null}
        </form>
      </div>
    </div>
  );
}
