"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useState } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { FormField } from "@/components/FormField";
import { ModuleTitle } from "@/components/ModuleTitle";
import { useMessages } from "@/i18n/LocaleProvider";
import { apiFetch, formatApiError, newIdempotencyKey } from "@/lib/api";
import { grantRoleCodes, hasTenantAdmin, ROLE_TENANT_ADMIN } from "@/lib/acl";

type DirectoryUser = {
  id: string;
  email: string;
  admin_label: string;
  display_name: string;
};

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

export default function GrantsPage() {
  const { sites, auth } = useSelectedBin();
  const t = useMessages();
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [users, setUsers] = useState<DirectoryUser[]>([]);
  const [roles, setRoles] = useState<RoleDefinition[]>([]);
  const [catalog, setCatalog] = useState<PermissionItem[]>([]);

  const codes = grantRoleCodes(auth);
  const isAdmin = hasTenantAdmin(auth);
  const canManage = isAdmin || codes.has("inventory_manager");

  const loadUsers = useCallback(async () => {
    if (!isAdmin) return;
    try {
      const body = await apiFetch<{ items: DirectoryUser[] }>("admin/users");
      setUsers(body.items ?? []);
    } catch {
      setUsers([]);
    }
  }, [isAdmin]);

  const loadRoles = useCallback(async () => {
    try {
      const [roleRows, permissionRows] = await Promise.all([
        apiFetch<RoleDefinition[]>("authorization/roles"),
        apiFetch<PermissionItem[]>("authorization/permissions"),
      ]);
      setRoles(roleRows);
      setCatalog(permissionRows);
    } catch (err) {
      setError(formatApiError(err));
    }
  }, []);

  useEffect(() => {
    void loadUsers();
    void loadRoles();
  }, [loadUsers, loadRoles]);

  async function createRole(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const permissions = catalog.map((item) => item.code).filter((code) => data.get(`perm-${code}`) === "on");
    try {
      await apiFetch("authorization/roles", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {
          code: String(data.get("code")),
          name: String(data.get("name")),
          permissions,
        },
      });
      setMessage(t.admin.customRoleCreated);
      setError(null);
      form.reset();
      await loadRoles();
    } catch (err) {
      setError(formatApiError(err));
      setMessage(null);
    }
  }

  async function assign(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    try {
      await apiFetch("authorization/site-role-grants", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {
          user_id: String(form.get("user_id")),
          role_code: String(form.get("role_code")),
          site_id: String(form.get("site_id")),
        },
      });
      setMessage(t.admin.assignSuccess);
      setError(null);
      await loadUsers();
    } catch (err) {
      setError(formatApiError(err));
      setMessage(null);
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
      <header className="space-y-2">
        <p className="text-sm">
          <Link
            href={hasTenantAdmin(auth) ? "/admin/user-management" : "/account"}
            className="underline text-ink-muted hover:text-ink"
          >
            {hasTenantAdmin(auth) ? t.admin.backToUserManagement : t.admin.backToConsole}
          </Link>
        </p>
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
          <fieldset className="grid gap-2 sm:grid-cols-2">
            {catalog.map((item) => (
              <label key={item.code} className="flex items-center gap-2 text-sm">
                <input type="checkbox" name={`perm-${item.code}`} />
                <span>
                  {item.code === "api_tokens.manage" ? t.admin.permissionApiTokens : item.label}
                </span>
              </label>
            ))}
          </fieldset>
          <button type="submit" className="bg-teal text-surface-raised px-4 py-2">
            {t.admin.customRoleCreate}
          </button>
        </form>
      ) : null}

      <form onSubmit={assign} className="space-y-4 vp-panel">
        <FormField label={t.admin.userId} description={t.admin.grantUserHelp}>
          {isAdmin && users.length > 0 ? (
            <select name="user_id" required className="w-full border border-line px-2.5 py-2">
              <option value="">{t.admin.userId}</option>
              {users.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.admin_label} — {u.email}
                </option>
              ))}
            </select>
          ) : (
            <input
              name="user_id"
              required
              placeholder="uuid"
              className="w-full border border-line px-2.5 py-2 code text-xs"
            />
          )}
        </FormField>
        <FormField label={t.admin.roleCode} description={t.admin.grantRoleHelp}>
          <select name="role_code" required className="w-full border border-line px-2.5 py-2">
            {(roles.length > 0
              ? roles
              : [
                  { code: "inventory_manager", name: "Inventory manager", is_system: true, permissions: [] },
                  { code: "approver", name: "Approver", is_system: true, permissions: [] },
                  { code: "veterinarian", name: "Veterinarian", is_system: true, permissions: [] },
                  { code: "procurement_requests", name: "Purchase requests", is_system: true, permissions: [] },
                  { code: "procurement_orders", name: "Purchase orders", is_system: true, permissions: [] },
                  { code: "procurement_receive", name: "Receive at site", is_system: true, permissions: [] },
                  { code: "director", name: "Director", is_system: true, permissions: [] },
                ]
            )
              .filter((role) => role.code !== ROLE_TENANT_ADMIN || isAdmin || codes.has("inventory_manager"))
              .map((role) => (
                <option key={role.code} value={role.code}>
                  {role.name} ({role.code})
                </option>
              ))}
          </select>
        </FormField>
        <FormField label={t.admin.site} description={t.admin.grantSiteHelp}>
          <select name="site_id" required className="w-full border border-line px-2.5 py-2">
            <option value="">{t.admin.site}</option>
            {sites.map((s) => (
              <option key={s.id} value={s.id}>
                {s.code} — {s.name}
              </option>
            ))}
          </select>
        </FormField>
        <button type="submit" className="bg-teal text-surface-raised px-4 py-2">
          {t.admin.assign}
        </button>
      </form>
    </div>
  );
}
