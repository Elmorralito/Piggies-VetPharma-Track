"use client";


import { createQueryKeys } from "@papita/web-core";
import { idempotentMutation } from "@papita/web-data";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Select } from "@/components/Select";
import { FormEvent, useCallback, useMemo, useState } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { FormField } from "@/components/FormField";
import { ModuleTitle } from "@/components/ModuleTitle";
import {
  PrefsTable,
  PrefsTablePanel,
  usePagedList,
  useTablePrefs,
  type TableColumnDef,
} from "@/components/table-prefs";
import { useMessages } from "@/i18n/LocaleProvider";
import { apiFetch, formatApiError } from "@/lib/api";
import { grantRoleCodes, hasTenantAdmin, ROLE_TENANT_ADMIN } from "@/lib/acl";
import {
  groupPermissionsBySection,
  permissionCapabilityLabel,
  type PermissionSectionId,
} from "@/lib/permissionSections";

type RoleDefinition = {
  code: string;
  name: string;
  is_system: boolean;
  permissions: string[];
};

type PermissionItem = {
  code: string;
  label: string;
};

const FALLBACK_ROLES: RoleDefinition[] = [
  { code: "inventory_manager", name: "Inventory manager", is_system: true, permissions: [] },
  { code: "approver", name: "Approver", is_system: true, permissions: [] },
  { code: "veterinarian", name: "Veterinarian", is_system: true, permissions: [] },
  { code: "procurement_requests", name: "Purchase requests", is_system: true, permissions: [] },
  { code: "procurement_orders", name: "Purchase orders", is_system: true, permissions: [] },
  { code: "procurement_receive", name: "Receive at site", is_system: true, permissions: [] },
  { code: "director", name: "Director", is_system: true, permissions: [] },
];

export default function GrantsPage() {
  const { sites, auth } = useSelectedBin();
  const t = useMessages();
  const queryClient = useQueryClient();
  const [mutationError, setMutationError] = useState<{ title: string; guidance: string } | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const codes = grantRoleCodes(auth);
  const isAdmin = hasTenantAdmin(auth);
  const canManage = isAdmin || codes.has("inventory_manager");
  // Tenant admins assign from /admin/users; inventory managers keep assign here.
  const showAssignForm = canManage && !isAdmin;

  const rolesQueryKey = useMemo(
    () =>
      createQueryKeys({
        tenantId: auth.tenant_id,
        principalId: auth.user_id,
      })
        .resource("authorization-roles")
        .lists(),
    [auth.tenant_id, auth.user_id],
  );

  const rolesQuery = useQuery({
    queryKey: rolesQueryKey,
    enabled: canManage,
    queryFn: async () => {
      const [roleRows, permissionRows] = await Promise.all([
        apiFetch<RoleDefinition[]>("authorization/roles"),
        apiFetch<PermissionItem[]>("authorization/permissions"),
      ]);
      return { roles: roleRows, catalog: permissionRows };
    },
  });

  const roles = useMemo(() => rolesQuery.data?.roles ?? [], [rolesQuery.data]);
  const catalog = useMemo(() => rolesQuery.data?.catalog ?? [], [rolesQuery.data]);
  const listBusy = rolesQuery.isFetching;
  const error = mutationError ?? (rolesQuery.error ? formatApiError(rolesQuery.error) : null);

  const createRoleMutation = useMutation({
    mutationFn: idempotentMutation(
      async (body: { code: string; name: string; permissions: string[] }, idempotencyKey: string) => {
        await apiFetch("authorization/roles", {
          method: "POST",
          idempotencyKey,
          body,
        });
      },
    ),
    onSuccess: async () => {
      setMessage(t.admin.customRoleCreated);
      setMutationError(null);
      await queryClient.invalidateQueries({ queryKey: rolesQueryKey });
    },
    onError: (err) => {
      setMutationError(formatApiError(err));
      setMessage(null);
    },
  });

  const assignMutation = useMutation({
    mutationFn: idempotentMutation(
      async (body: { user_id: string; role_code: string; site_id: string }, idempotencyKey: string) => {
        await apiFetch("authorization/site-role-grants", {
          method: "POST",
          idempotencyKey,
          body,
        });
      },
    ),
    onSuccess: () => {
      setMessage(t.admin.assignSuccess);
      setMutationError(null);
    },
    onError: (err) => {
      setMutationError(formatApiError(err));
      setMessage(null);
    },
  });

  const columns = useMemo<TableColumnDef[]>(
    () => [
      { id: "code", label: t.admin.rolesColCode, defaultOrder: 0 },
      { id: "name", label: t.admin.rolesColName, defaultOrder: 1 },
      { id: "kind", label: t.admin.rolesColKind, defaultOrder: 2 },
      { id: "permissions", label: t.admin.rolesColPermissions, defaultOrder: 3 },
    ],
    [t.admin],
  );

  const prefs = useTablePrefs("admin.roles", columns, { userId: auth?.user_id });
  const permissionSections = useMemo(() => groupPermissionsBySection(catalog), [catalog]);
  const sortRows = prefs.sortRows;
  const sorted = useMemo(
    () =>
      sortRows(roles, (row, columnId) => {
        switch (columnId) {
          case "code":
            return row.code;
          case "name":
            return row.name;
          case "kind":
            return row.is_system ? "0" : "1";
          case "permissions":
            return [...row.permissions].sort().join("\0");
          default:
            return "";
        }
      }),
    [roles, sortRows],
  );
  const paging = usePagedList(sorted, prefs.pageSize);

  const loadRoles = useCallback(async () => {
    setMutationError(null);
    await rolesQuery.refetch();
  }, [rolesQuery]);

  async function createRole(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const permissions = catalog.map((item) => item.code).filter((code) => data.get(`perm-${code}`) === "on");
    try {
      await createRoleMutation.mutateAsync({
        code: String(data.get("code")),
        name: String(data.get("name")),
        permissions,
      });
      form.reset();
    } catch {
      // Handled in createRoleMutation.onError
    }
  }

  async function assign(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formEl = event.currentTarget;
    const form = new FormData(formEl);
    try {
      await assignMutation.mutateAsync({
        user_id: String(form.get("user_id")),
        role_code: String(form.get("role_code")),
        site_id: String(form.get("site_id")),
      });
      formEl.reset();
    } catch {
      // Handled in assignMutation.onError
    }
  }

  function roleLabel(code: string): string {
    switch (code) {
      case "tenant_admin":
        return t.admin.roleTenantAdmin;
      case "inventory_manager":
        return t.admin.roleInventoryManager;
      case "approver":
        return t.admin.roleApprover;
      case "veterinarian":
        return t.admin.roleVeterinarian;
      case "procurement_requests":
        return t.admin.rolePurchaseRequests;
      case "procurement_orders":
        return t.admin.rolePurchaseOrders;
      case "procurement_receive":
        return t.admin.roleReceiveAtSite;
      case "director":
        return t.admin.roleDirector;
      default:
        return code;
    }
  }

  function siteLabel(siteId: string): string {
    const site = sites.find((row) => row.id === siteId);
    if (!site) return siteId.slice(0, 8);
    return site.name || site.code;
  }

  function permissionLabel(code: string): string {
    if (code === "api_tokens.manage" || code === "api_tokens.write") {
      return t.admin.permissionApiTokens;
    }
    const item = catalog.find((row) => row.code === code);
    return item?.label ?? code;
  }

  if (!canManage) {
    return (
      <div className="max-w-xl">
        <ErrorPanel
          title={t.admin.accessDeniedTitle}
          guidance={t.admin.accessDeniedGuidance}
        />
      </div>
    );
  }

  return (
    <div className="space-y-6 w-full min-w-0">
      <header>
        <ModuleTitle title={t.admin.grantsTitle} helpSlug="admin" helpAnchor="grants" />
        <p className="text-ink-muted mt-1.5 leading-relaxed max-w-2xl">{t.admin.grantsSubtitle}</p>
      </header>
      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}
      {message ? <p className="vp-success text-sm font-medium">{message}</p> : null}

      <aside className="vp-panel text-sm space-y-1 max-w-3xl">
        <p className="font-medium">{t.admin.aclTitle}</p>
        <p className="text-ink-muted">{t.admin.aclBody}</p>
      </aside>

      <section className="vp-panel text-sm space-y-3">
        <div>
          <p className="font-medium">{t.admin.yourGrants}</p>
          <p className="text-xs text-ink-muted mt-1">{t.admin.yourGrantsHelp}</p>
        </div>
        {auth.site_role_grants.length === 0 ? (
          <p className="text-ink-muted text-xs">{t.admin.yourGrantsEmpty}</p>
        ) : (
          <ul className="flex flex-wrap gap-2">
            {auth.site_role_grants.map((grant) => {
              const role = roleLabel(grant.role_code);
              const label =
                grant.role_code === "tenant_admin"
                  ? t.admin.roleTenantWide.replace("{role}", role)
                  : t.admin.roleAtSite
                      .replace("{role}", role)
                      .replace("{site}", siteLabel(grant.site_id));
              return (
                <li
                  key={`${grant.site_id}-${grant.role_code}`}
                  className="inline-flex items-center border border-line bg-surface-raised px-2.5 py-1 text-xs"
                >
                  {label}
                </li>
              );
            })}
          </ul>
        )}
      </section>

      <PrefsTablePanel
        title={t.admin.rolesTableTitle}
        description={t.admin.rolesTableHelp}
        prefs={prefs}
        prefsLabels={t.tablePrefs}
        showPrefs={roles.length > 0}
        aria-busy={listBusy || undefined}
        refresh={{
          label: t.common.refresh,
          busyLabel: t.common.refreshing,
          busy: listBusy,
          onClick: () => void loadRoles(),
        }}
      >
        <PrefsTable
          prefs={prefs}
          rows={paging.pageRows}
          getRowKey={(row) => row.code}
          renderCell={(col, row) => {
            switch (col.id) {
              case "code":
                return <span className="code text-xs">{row.code}</span>;
              case "name":
                return <span className="font-medium">{row.name}</span>;
              case "kind":
                return (
                  <span className="text-xs text-ink-muted">
                    {row.is_system ? t.admin.roleKindSystem : t.admin.roleKindCustom}
                  </span>
                );
              case "permissions":
                return (
                  <span className="text-xs text-ink-muted">
                    {row.permissions.length > 0
                      ? row.permissions.map(permissionLabel).join(" · ")
                      : "—"}
                  </span>
                );
              default:
                return null;
            }
          }}
          empty={<p className="text-sm text-ink-muted">{t.admin.rolesEmpty}</p>}
          pagination={{
            labels: t.tablePagination,
            pageIndex: paging.pageIndex,
            pageCount: paging.pageCount,
            total: paging.total,
            pageSize: paging.pageSize,
            onPageChange: paging.setPageIndex,
          }}
        />
      </PrefsTablePanel>

      {showAssignForm ? (
        <form onSubmit={(event) => void assign(event)} className="space-y-4 vp-panel">
          <div>
            <p className="font-medium">{t.admin.grantAssignTitle}</p>
            <p className="text-xs text-ink-muted mt-1">{t.admin.grantAssignHelp}</p>
          </div>
          <FormField label={t.admin.userId} description={t.admin.grantUserHelp}>
            <input
              name="user_id"
              required
              placeholder="uuid"
              className="w-full border border-line px-2.5 py-2 code text-xs"
            />
          </FormField>
          <FormField label={t.admin.roleCode} description={t.admin.grantRoleHelp}>
            <Select name="role_code" required className="w-full border border-line px-2.5 py-2">
              {(roles.length > 0 ? roles : FALLBACK_ROLES)
                .filter((role) => role.code !== ROLE_TENANT_ADMIN || codes.has("inventory_manager"))
                .map((role) => (
                  <option key={role.code} value={role.code}>
                    {role.name} ({role.code})
                  </option>
                ))}
            </Select>
          </FormField>
          <FormField label={t.admin.site} description={t.admin.grantSiteHelp}>
            <Select name="site_id" required className="w-full border border-line px-2.5 py-2">
              <option value="">{t.admin.site}</option>
              {sites.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.code} — {s.name}
                </option>
              ))}
            </Select>
          </FormField>
          <button type="submit" className="vp-btn-primary px-4 py-2">
            {t.admin.assign}
          </button>
        </form>
      ) : null}

      {isAdmin ? (
        <form onSubmit={createRole} className="space-y-4 vp-panel">
          <div>
            <p className="font-medium">{t.admin.customRoleTitle}</p>
            <p className="text-xs text-ink-muted mt-1">{t.admin.customRoleHelp}</p>
          </div>
          <FormField label={t.admin.customRoleCode} description={t.admin.customRoleHelp}>
            <input name="code" required pattern="[a-z][a-z0-9_]+" className="w-full border border-line px-2.5 py-2 code text-sm" />
          </FormField>
          <FormField label={t.admin.customRoleName} description={t.admin.customRoleHelp}>
            <input name="name" required className="w-full border border-line px-2.5 py-2" />
          </FormField>
          <fieldset className="space-y-5 min-w-0">
            <legend className="sr-only">{t.admin.customRolePermissionsLegend}</legend>
            <p className="text-xs text-ink-muted leading-relaxed max-w-2xl">
              {t.admin.customRolePermissionsHelp}
            </p>
            {permissionSections.map((section) => {
              const sectionTitle =
                t.admin.permissionSection[section.id as PermissionSectionId | "other"] ??
                section.id;
              return (
                <div
                  key={section.id}
                  className="space-y-2 border-t border-line/80 pt-4 first:border-t-0 first:pt-0"
                >
                  <p className="text-sm font-medium text-ink tracking-tight">{sectionTitle}</p>
                  <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                    {section.items.map((item) => {
                      const capability = permissionCapabilityLabel(item.code, item.label, {
                        read: t.admin.permissionRead,
                        write: t.admin.permissionWrite,
                      });
                      return (
                        <label
                          key={item.code}
                          className="flex items-center gap-2.5 text-sm text-ink min-h-11 px-1 -mx-1 rounded-sm hover:bg-surface-raised/60"
                        >
                          <input
                            type="checkbox"
                            name={`perm-${item.code}`}
                            className="size-4 shrink-0 border-line accent-teal"
                          />
                          <span className="min-w-0 leading-snug">{capability}</span>
                        </label>
                      );
                    })}
                  </div>
                </div>
              );
            })}
          </fieldset>
          <button type="submit" className="vp-btn-primary px-4 py-2">
            {t.admin.customRoleCreate}
          </button>
        </form>
      ) : null}
    </div>
  );
}
