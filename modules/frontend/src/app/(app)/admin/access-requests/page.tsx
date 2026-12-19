"use client";

import { createQueryKeys } from "@papita/web-core";
import { idempotentMutation } from "@papita/web-data";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Select } from "@/components/Select";
import { FormEvent, useEffect, useMemo, useState } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { FormField } from "@/components/FormField";
import { ModuleTitle } from "@/components/ModuleTitle";
import { useMessages } from "@/i18n/LocaleProvider";
import { apiFetch, formatApiError } from "@/lib/api";
import { hasTenantAdmin } from "@/lib/acl";
import { ACCESS_REQUEST_ROLE_CODES, siteRoleLabel } from "@/lib/site-roles";

type AccessRequest = {
  id: string;
  requester_email: string;
  requester_sub: string;
  requester_provider: string;
  message: string | null;
  status: string;
  created_at: string;
  expires_at: string;
};

type DecideVariables = {
  requestId: string;
  decision: "approve" | "reject";
  note?: string;
  adminLabel?: string;
  grants: Array<{ role_code: string; site_id: string }>;
};

export default function AdminAccessRequestsPage() {
  const { auth, sites } = useSelectedBin();
  const t = useMessages();
  const queryClient = useQueryClient();
  const isAdmin = hasTenantAdmin(auth);
  const listQueryKey = useMemo(
    () =>
      createQueryKeys({
        tenantId: auth.tenant_id,
        principalId: auth.user_id,
      })
        .resource("admin-access-requests")
        .lists(),
    [auth.tenant_id, auth.user_id],
  );

  const [validationError, setValidationError] = useState<{ title: string; guidance: string } | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [roleCode, setRoleCode] = useState<string>(ACCESS_REQUEST_ROLE_CODES[0]);
  const [siteId, setSiteId] = useState("");

  const accessRequestsQuery = useQuery({
    queryKey: listQueryKey,
    enabled: isAdmin,
    queryFn: async () => {
      const body = await apiFetch<{ items: AccessRequest[] }>("admin/access-requests");
      return body.items ?? [];
    },
  });

  const decideMutation = useMutation<void, unknown, DecideVariables>({
    mutationFn: idempotentMutation(async (vars: DecideVariables, idempotencyKey: string) => {
      await apiFetch(`admin/access-requests/${vars.requestId}/decide`, {
        method: "POST",
        idempotencyKey,
        body: {
          decision: vars.decision,
          note: vars.note,
          admin_label: vars.adminLabel,
          grants: vars.grants,
        },
      });
    }),
    onSuccess: async (_data, vars) => {
      setMessage(
        vars.decision === "approve" ? t.admin.accessRequestApproved : t.admin.accessRequestRejected,
      );
      setSelectedId(null);
      setValidationError(null);
      await queryClient.invalidateQueries({ queryKey: listQueryKey });
    },
    onError: () => {
      setMessage(null);
    },
  });

  useEffect(() => {
    if (!selectedId) return;
    setRoleCode(ACCESS_REQUEST_ROLE_CODES[0]);
    setSiteId(sites[0]?.id ?? "");
  }, [selectedId, sites]);

  if (!isAdmin) {
    return (
      <div className="max-w-xl">
        <ErrorPanel title={t.admin.accessDeniedTitle} guidance={t.admin.accessDeniedGuidance} />
      </div>
    );
  }

  const items = accessRequestsQuery.data ?? [];
  const error =
    validationError ??
    (decideMutation.error ? formatApiError(decideMutation.error) : null) ??
    (accessRequestsQuery.error ? formatApiError(accessRequestsQuery.error) : null);

  async function decide(event: FormEvent<HTMLFormElement>, decision: "approve" | "reject") {
    event.preventDefault();
    if (!selectedId) return;
    const form = new FormData(event.currentTarget);
    const adminLabel = String(form.get("admin_label") ?? "").trim();
    const note = String(form.get("note") ?? "").trim();
    if (decision === "approve" && (!roleCode || !siteId)) {
      setValidationError({ title: t.admin.accessRequestDecide, guidance: t.admin.accessRequestRoleHelp });
      return;
    }
    setValidationError(null);
    await decideMutation.mutateAsync({
      requestId: selectedId,
      decision,
      note: note || undefined,
      adminLabel: adminLabel || undefined,
      grants: decision === "approve" ? [{ role_code: roleCode, site_id: siteId }] : [],
    }).catch(() => undefined);
  }

  const selected = items.find((item) => item.id === selectedId) ?? null;

  return (
    <div className="space-y-6 w-full min-w-0">
      <header>
        <ModuleTitle title={t.admin.accessRequestsTitle} helpSlug="admin" helpAnchor="access-requests" />
        <p className="text-ink-muted mt-1.5 leading-relaxed max-w-2xl">{t.admin.accessRequestsSubtitle}</p>
      </header>

      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}
      {message ? <p className="vp-success text-sm font-medium">{message}</p> : null}

      <section className="vp-panel space-y-3">
        {items.length === 0 ? (
          <p className="text-sm text-ink-muted">{t.admin.accessRequestsEmpty}</p>
        ) : (
          <ul className="divide-y divide-line">
            {items.map((item) => (
              <li key={item.id}>
                <button
                  type="button"
                  onClick={() => setSelectedId(item.id)}
                  className={`w-full text-left px-2 py-3 rounded-sm transition-colors hover:bg-teal-soft/70 active:bg-teal-soft ${
                    selectedId === item.id ? "bg-teal-soft" : ""
                  }`}
                >
                  <p className="font-medium text-ink">{item.requester_email}</p>
                  <p className="text-xs text-ink-muted mt-1">
                    {item.requester_provider} · {item.requester_sub.slice(0, 12)}…
                  </p>
                  {item.message ? <p className="text-sm text-ink-muted mt-1">{item.message}</p> : null}
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      {selected ? (
        <section className="vp-panel space-y-3">
          <p className="font-medium">{t.admin.accessRequestDecide}</p>
          <p className="text-sm text-ink-muted">{selected.requester_email}</p>
          <form
            className="grid gap-4 sm:grid-cols-2"
            onSubmit={(event) => void decide(event, "approve")}
          >
            <FormField label={t.admin.adminLabel} description={t.admin.adminLabelHelp}>
              <input name="admin_label" className="w-full border border-line px-2.5 py-2" />
            </FormField>
            <FormField label={t.admin.accessRequestRole} description={t.admin.accessRequestRoleHelp}>
              <Select
                name="role_code"
                required
                value={roleCode}
                onChange={(event) => setRoleCode(event.target.value)}
                className="w-full border border-line px-2.5 py-2"
              >
                {ACCESS_REQUEST_ROLE_CODES.map((code) => (
                  <option key={code} value={code}>
                    {siteRoleLabel(t.admin, code)}
                  </option>
                ))}
              </Select>
            </FormField>
            <FormField
              label={t.admin.accessRequestSite}
              description={t.admin.grantSiteHelp}
              className="sm:col-span-2"
            >
              <Select
                name="site_id"
                required
                value={siteId}
                onChange={(event) => setSiteId(event.target.value)}
                className="w-full border border-line px-2.5 py-2"
              >
                <option value="">{t.admin.site}</option>
                {sites.map((site) => (
                  <option key={site.id} value={site.id}>
                    {site.code} — {site.name}
                  </option>
                ))}
              </Select>
            </FormField>
            <FormField
              label={t.admin.accessRequestNote}
              description={t.admin.accessRequestNoteHelp}
              className="sm:col-span-2"
            >
              <textarea name="note" maxLength={500} rows={2} className="w-full border border-line px-2.5 py-2" />
            </FormField>
            <div className="sm:col-span-2 flex gap-3">
              <button
                type="submit"
                disabled={decideMutation.isPending}
                className="vp-btn-primary px-4 py-2 disabled:opacity-60"
              >
                {t.admin.accessRequestApprove}
              </button>
              <button
                type="button"
                disabled={decideMutation.isPending}
                className="border border-line px-4 py-2 disabled:opacity-60"
                onClick={(event) => {
                  const form = event.currentTarget.form;
                  if (!form) return;
                  void decide(
                    {
                      preventDefault() {},
                      currentTarget: form,
                    } as FormEvent<HTMLFormElement>,
                    "reject",
                  );
                }}
              >
                {t.admin.accessRequestReject}
              </button>
            </div>
          </form>
        </section>
      ) : null}
    </div>
  );
}
