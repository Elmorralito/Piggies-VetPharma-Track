"use client";

import { createQueryKeys } from "@papita/web-core";
import { idempotentMutation } from "@papita/web-data";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Select } from "@/components/Select";
import { FormEvent, Fragment, useMemo, useState } from "react";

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
import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import { apiFetch, formatApiError } from "@/lib/api";
import { hasTenantAdmin } from "@/lib/acl";
import { formatDateTime } from "@/lib/formatDate";
import type { SiteRoleGrant } from "@/lib/types";

type TenantUser = {
  id: string;
  email: string;
  admin_label: string;
  display_name: string;
  display_name_provisional: boolean;
  is_active: boolean;
  site_role_grants: SiteRoleGrant[];
};

type RoleDefinition = {
  code: string;
  name: string;
  is_system: boolean;
  permissions: string[];
};

type UserActivityItem = {
  occurred_at: string;
  kind: string;
  ref_type: string | null;
  ref_id: string | null;
  details: Record<string, string>;
};

type ActivityCategory = "all" | "access" | "ops" | "compliance";

type RowPanel = "edit" | "history" | null;

const ACTIVITY_CATEGORY_KINDS: Record<Exclude<ActivityCategory, "all">, readonly string[]> = {
  access: [
    "membership_created",
    "membership_deactivated",
    "role_granted",
    "identity_linked",
    "access_request_decided",
  ],
  ops: [
    "ledger_movement",
    "transfer_recorded",
    "count_opened",
    "count_closed",
    "replenishment_decided",
    "replenishment_dispatched",
  ],
  compliance: ["vfd_issued"],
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

function PencilIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M4 20h4.5L19.5 9a1.5 1.5 0 0 0 0-2.1L17.1 4.5a1.5 1.5 0 0 0-2.1 0L4 15.5V20Z"
        stroke="currentColor"
        strokeWidth="1.75"
        strokeLinejoin="round"
      />
      <path d="M13.5 6.5 17.5 10.5" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" />
    </svg>
  );
}

function ActivityIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <circle cx="12" cy="12" r="8.25" stroke="currentColor" strokeWidth="1.75" />
      <path d="M12 7.5V12l3 2" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function buildActivityQuery(filters: {
  category: ActivityCategory;
  from: string;
  to: string;
}): string {
  const params = new URLSearchParams({ limit: "50" });
  if (filters.category !== "all") {
    for (const kind of ACTIVITY_CATEGORY_KINDS[filters.category]) {
      params.append("kinds", kind);
    }
  }
  if (filters.from) {
    params.set("from", `${filters.from}T00:00:00.000Z`);
  }
  if (filters.to) {
    params.set("to", `${filters.to}T23:59:59.999Z`);
  }
  return params.toString();
}

function formatActivityLabel(
  kindMessages: Record<string, string>,
  item: UserActivityItem,
): string {
  const template = kindMessages[item.kind] ?? item.kind;
  const d = item.details;
  return template
    .replace("{role}", d.role_code ?? "")
    .replace("{site}", d.site_name || d.site_code || d.site_id || "")
    .replace("{provider}", d.provider ?? "")
    .replace("{movement}", d.movement_type ?? "")
    .replace("{quantity}", d.quantity ?? "")
    .replace("{uom}", d.quantity_uom ?? "")
    .replace("{status}", d.status ?? "")
    .replace("{code}", d.authorization_code ?? "")
    .replace("{version}", d.version ?? "")
    .replace("{email}", d.requester_email ?? d.email ?? "");
}

export default function AdminUsersPage() {
  const { auth, sites } = useSelectedBin();
  const t = useMessages();
  const { locale } = useLocale();
  const queryClient = useQueryClient();
  const isAdmin = hasTenantAdmin(auth);
  const queryKeys = useMemo(
    () =>
      createQueryKeys({
        tenantId: auth.tenant_id,
        principalId: auth.user_id,
      }),
    [auth.tenant_id, auth.user_id],
  );
  const usersQueryKey = useMemo(
    () => queryKeys.resource("admin-users").lists(),
    [queryKeys],
  );
  const rolesQueryKey = useMemo(
    () => queryKeys.resource("authorization-roles").lists(),
    [queryKeys],
  );

  const [mutationError, setMutationError] = useState<{ title: string; guidance: string } | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [openUserId, setOpenUserId] = useState<string | null>(null);
  const [openPanel, setOpenPanel] = useState<RowPanel>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [historyCategory, setHistoryCategory] = useState<ActivityCategory>("all");
  const [historyFrom, setHistoryFrom] = useState("");
  const [historyTo, setHistoryTo] = useState("");
  const [appliedHistory, setAppliedHistory] = useState<{
    category: ActivityCategory;
    from: string;
    to: string;
  }>({ category: "all", from: "", to: "" });

  const usersQuery = useQuery({
    queryKey: usersQueryKey,
    enabled: isAdmin,
    queryFn: async () => {
      const body = await apiFetch<{ items: TenantUser[] }>("admin/users");
      return body.items ?? [];
    },
  });

  const rolesQuery = useQuery({
    queryKey: rolesQueryKey,
    enabled: isAdmin,
    queryFn: () =>
      apiFetch<RoleDefinition[]>("authorization/roles").catch(() => [] as RoleDefinition[]),
  });

  const activityQueryKey = useMemo(
    () =>
      queryKeys.resource("admin-user-activity").list({
        userId: openUserId ?? "",
        category: appliedHistory.category,
        from: appliedHistory.from,
        to: appliedHistory.to,
      }),
    [appliedHistory.category, appliedHistory.from, appliedHistory.to, openUserId, queryKeys],
  );

  const activityQuery = useQuery({
    queryKey: activityQueryKey,
    enabled: isAdmin && openPanel === "history" && Boolean(openUserId),
    queryFn: async () => {
      const body = await apiFetch<{ items: UserActivityItem[] }>(
        `admin/users/${openUserId}/activity?${buildActivityQuery(appliedHistory)}`,
      );
      return body.items ?? [];
    },
  });

  const inviteMutation = useMutation({
    mutationFn: idempotentMutation<
      { email: string; admin_label: string; send_platform_invite: boolean; password?: string },
      void
    >(async (body, idempotencyKey) => {
      await apiFetch("admin/users", {
        method: "POST",
        idempotencyKey,
        body,
      });
    }),
    onSuccess: async () => {
      setMessage(t.admin.userInvited);
      setMutationError(null);
      await queryClient.invalidateQueries({ queryKey: usersQueryKey });
    },
    onError: (err) => {
      setMutationError(formatApiError(err));
      setMessage(null);
    },
  });

  const updateUserMutation = useMutation({
    mutationFn: idempotentMutation<
      { userId: string; body: { admin_label?: string; password?: string } },
      void
    >(async (vars, idempotencyKey) => {
      await apiFetch(`admin/users/${vars.userId}`, {
        method: "PATCH",
        idempotencyKey,
        body: vars.body,
      });
    }),
    onSuccess: async () => {
      setMessage(t.admin.userUpdated);
      setMutationError(null);
      await queryClient.invalidateQueries({ queryKey: usersQueryKey });
    },
    onError: (err) => {
      setMutationError(formatApiError(err));
      setMessage(null);
    },
    onSettled: () => {
      setBusyId(null);
    },
  });

  const deactivateMutation = useMutation({
    mutationFn: idempotentMutation<{ userId: string; adminLabel: string }, void>(
      async (vars, idempotencyKey) => {
        await apiFetch(`admin/users/${vars.userId}/deactivate`, {
          method: "POST",
          idempotencyKey,
          body: {},
        });
      },
    ),
    onSuccess: async (_data, vars) => {
      setMessage(t.admin.userDeactivated.replace("{label}", vars.adminLabel));
      setMutationError(null);
      if (openUserId === vars.userId) {
        setOpenUserId(null);
        setOpenPanel(null);
      }
      await queryClient.invalidateQueries({ queryKey: usersQueryKey });
    },
    onError: (err) => {
      setMutationError(formatApiError(err));
      setMessage(null);
    },
    onSettled: () => {
      setBusyId(null);
    },
  });

  const assignMutation = useMutation({
    mutationFn: idempotentMutation<
      { user_id: string; role_code: string; site_id: string },
      void
    >(async (body, idempotencyKey) => {
      await apiFetch("authorization/site-role-grants", {
        method: "POST",
        idempotencyKey,
        body,
      });
    }),
    onSuccess: async () => {
      setMessage(t.admin.assignSuccess);
      setMutationError(null);
      await queryClient.invalidateQueries({ queryKey: usersQueryKey });
    },
    onError: (err) => {
      setMutationError(formatApiError(err));
      setMessage(null);
    },
  });

  const users = useMemo(() => usersQuery.data ?? [], [usersQuery.data]);
  const roles = rolesQuery.data ?? [];
  const listBusy = usersQuery.isFetching || rolesQuery.isFetching;

  const columns = useMemo<TableColumnDef[]>(
    () => [
      { id: "label", label: t.admin.usersColLabel, defaultOrder: 0 },
      { id: "email", label: t.admin.usersColEmail, defaultOrder: 1 },
      { id: "profile", label: t.admin.usersColProfile, defaultOrder: 2 },
      { id: "roles", label: t.admin.usersColRoles, defaultOrder: 3 },
      { id: "status", label: t.admin.usersColStatus, defaultOrder: 4 },
      { id: "id", label: t.admin.usersColId, defaultOrder: 5, defaultVisible: false },
      { id: "actions", label: "", pinned: "last", sortable: false },
    ],
    [t.admin],
  );

  const prefs = useTablePrefs("admin.users", columns, { userId: auth?.user_id });
  const sortRows = prefs.sortRows;
  const sorted = useMemo(
    () =>
      sortRows(users, (row, columnId) => {
        switch (columnId) {
          case "label":
            return row.admin_label;
          case "email":
            return row.email;
          case "profile":
            return row.display_name_provisional ? "" : row.display_name;
          case "roles":
            return row.site_role_grants
              .map((g) => `${g.role_code}@${g.site_id}`)
              .sort()
              .join("\0");
          case "status":
            return row.is_active ? "1" : "0";
          case "id":
            return row.id;
          default:
            return "";
        }
      }),
    [users, sortRows],
  );
  const userPaging = usePagedList(sorted, prefs.pageSize);

  if (!isAdmin) {
    return (
      <div className="max-w-xl">
        <ErrorPanel
          title={t.admin.accessDeniedTitle}
          guidance={t.admin.accessDeniedGuidance}
        />
      </div>
    );
  }

  const error =
    mutationError ??
    (usersQuery.error
      ? formatApiError(usersQuery.error)
      : activityQuery.error
        ? formatApiError(activityQuery.error)
        : null);

  function load() {
    return Promise.all([usersQuery.refetch(), rolesQuery.refetch()]);
  }

  function togglePanel(userId: string, panel: Exclude<RowPanel, null>) {
    if (openUserId === userId && openPanel === panel) {
      setOpenUserId(null);
      setOpenPanel(null);
      return;
    }
    setOpenUserId(userId);
    setOpenPanel(panel);
    if (panel === "history") {
      setAppliedHistory({
        category: historyCategory,
        from: historyFrom,
        to: historyTo,
      });
    }
  }

  function setHistoryCategoryAndReload(category: ActivityCategory) {
    setHistoryCategory(category);
    setAppliedHistory({ category, from: historyFrom, to: historyTo });
  }

  function applyHistoryDates() {
    setAppliedHistory({
      category: historyCategory,
      from: historyFrom,
      to: historyTo,
    });
  }

  const historyFiltersActive =
    historyCategory !== "all" || historyFrom !== "" || historyTo !== "";

  async function inviteUser(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formEl = event.currentTarget;
    const form = new FormData(formEl);
    const password = String(form.get("password") ?? "");
    try {
      await inviteMutation.mutateAsync({
        email: String(form.get("email") ?? "").trim(),
        admin_label: String(form.get("admin_label") ?? "").trim(),
        send_platform_invite: true,
        ...(password ? { password } : {}),
      });
      formEl.reset();
    } catch {
      // Handled in inviteMutation.onError
    }
  }

  async function updateUser(event: FormEvent<HTMLFormElement>, userId: string) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const adminLabel = String(form.get("admin_label") ?? "").trim();
    const password = String(form.get("password") ?? "");
    const body: { admin_label?: string; password?: string } = {};
    if (adminLabel) body.admin_label = adminLabel;
    if (password) body.password = password;
    setBusyId(userId);
    await updateUserMutation.mutateAsync({ userId, body }).catch(() => undefined);
  }

  async function deactivateUser(user: TenantUser) {
    if (!user.is_active) return;
    if (user.id === auth?.user_id) {
      setMutationError({
        title: t.admin.userDeactivateSelfBlocked,
        guidance: t.admin.userDeactivateSelfBlockedHelp,
      });
      setMessage(null);
      return;
    }
    const proceed = window.confirm(
      t.admin.userDeactivateConfirm.replace("{label}", user.admin_label),
    );
    if (!proceed) return;
    const typed = window.prompt(
      t.admin.userDeactivateTypeEmail.replace("{email}", user.email),
      "",
    );
    if (typed === null) return;
    if (typed.trim().toLowerCase() !== user.email.trim().toLowerCase()) {
      setMutationError({
        title: t.admin.userDeactivateEmailMismatch,
        guidance: t.admin.userDeactivateEmailMismatchHelp,
      });
      setMessage(null);
      return;
    }
    setBusyId(user.id);
    await deactivateMutation
      .mutateAsync({ userId: user.id, adminLabel: user.admin_label })
      .catch(() => undefined);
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

  function renderUserCell(col: TableColumnDef, user: TenantUser) {
    switch (col.id) {
      case "label":
        return (
          <span className="font-medium text-ink flex flex-wrap items-center gap-2">
            <span>{user.admin_label}</span>
            {!user.is_active ? (
              <span className="text-xs font-semibold uppercase tracking-wide text-block">
                {t.admin.userInactiveBadge}
              </span>
            ) : null}
          </span>
        );
      case "email":
        return <span className="text-ink-muted">{user.email}</span>;
      case "profile":
        return (
          <span className="text-xs text-ink-muted">
            {user.display_name_provisional
              ? t.admin.profileNamePending
              : `${t.admin.profileName}: ${user.display_name}`}
          </span>
        );
      case "roles":
        return user.site_role_grants.length > 0 ? (
          <span className="text-xs text-ink-muted">
            {user.site_role_grants
              .map((g) => `${g.role_code}@${g.site_id.slice(0, 8)}`)
              .join(" · ")}
          </span>
        ) : (
          <span className="text-xs text-ink-muted">—</span>
        );
      case "status":
        return (
          <span className="text-xs text-ink-muted">
            {user.is_active ? t.admin.userActiveSwitchOn : t.admin.userActiveSwitchOff}
          </span>
        );
      case "id":
        return <span className="code text-xs text-ink-muted">{user.id}</span>;
      case "actions": {
        const showEdit = openUserId === user.id && openPanel === "edit";
        const showHistory = openUserId === user.id && openPanel === "history";
        const rowBusy = busyId === user.id;
        return (
          <div className="flex flex-wrap items-center justify-end gap-2">
            <button
              type="button"
              className={`inline-flex h-9 w-9 items-center justify-center rounded-sm border text-ink transition-colors disabled:opacity-40 ${
                showEdit
                  ? "border-teal bg-teal/10 text-teal-deep"
                  : "border-line/80 bg-surface-raised/70 hover:bg-teal-soft/70"
              }`}
              aria-expanded={showEdit}
              aria-label={t.admin.userActionEdit}
              title={t.admin.userActionEdit}
              disabled={rowBusy}
              onClick={() => togglePanel(user.id, "edit")}
            >
              <PencilIcon className="h-4 w-4" />
            </button>
            <button
              type="button"
              className={`inline-flex h-9 w-9 items-center justify-center rounded-sm border text-ink transition-colors disabled:opacity-40 ${
                showHistory
                  ? "border-teal bg-teal/10 text-teal-deep"
                  : "border-line/80 bg-surface-raised/70 hover:bg-teal-soft/70"
              }`}
              aria-expanded={showHistory}
              aria-label={t.admin.userActionHistory}
              title={t.admin.userActionHistory}
              disabled={rowBusy}
              onClick={() => togglePanel(user.id, "history")}
            >
              <ActivityIcon className="h-4 w-4" />
            </button>
            <button
              type="button"
              role="switch"
              aria-checked={user.is_active}
              aria-label={
                user.is_active ? t.admin.userActionDeactivate : t.admin.userAlreadyInactive
              }
              title={
                user.is_active ? t.admin.userActionDeactivate : t.admin.userAlreadyInactive
              }
              disabled={rowBusy || !user.is_active}
              onClick={() => {
                if (user.is_active) void deactivateUser(user);
              }}
              className="inline-flex items-center gap-2 rounded-sm border border-line/80 bg-surface-raised/70 px-2 py-1.5 disabled:opacity-50"
            >
              <span
                className={`relative inline-flex h-5 w-9 shrink-0 items-center rounded-full transition-colors ${
                  user.is_active ? "bg-teal" : "bg-line"
                }`}
                aria-hidden="true"
              >
                <span
                  className={`inline-block h-4 w-4 rounded-full bg-surface-raised shadow-sm transition-transform ${
                    user.is_active ? "translate-x-4" : "translate-x-0.5"
                  }`}
                />
              </span>
              <span className="text-xs text-ink-muted whitespace-nowrap">
                {user.is_active ? t.admin.userActiveSwitchOn : t.admin.userActiveSwitchOff}
              </span>
            </button>
          </div>
        );
      }
      default:
        return null;
    }
  }

  function renderUserDetail(user: TenantUser) {
    const showEdit = openUserId === user.id && openPanel === "edit";
    const showHistory = openUserId === user.id && openPanel === "history";
    const rowBusy = busyId === user.id;
    if (!showEdit && !showHistory) return null;
    const colSpan = prefs.visibleColumns.length;

    return (
      <tr key={`${user.id}-detail`} className="border-t border-line bg-surface-raised/40">
        <td colSpan={colSpan} className="px-3 py-3">
          {showEdit ? (
            <div className="rounded border border-line/90 bg-surface-raised/60 p-3.5 space-y-3">
              <p className="font-medium text-sm">{t.admin.updateUser}</p>
              <p className="text-sm text-ink-muted">
                {user.email} · <span className="code text-xs">{user.id}</span>
              </p>
              <form
                onSubmit={(event) => void updateUser(event, user.id)}
                className="grid gap-4 sm:grid-cols-2"
              >
                <FormField label={t.admin.adminLabel} description={t.admin.adminLabelHelp}>
                  <input
                    name="admin_label"
                    defaultValue={user.admin_label}
                    key={`label-${user.id}-${user.admin_label}`}
                    className="w-full border border-line px-2.5 py-2"
                    disabled={rowBusy || !user.is_active}
                  />
                </FormField>
                <FormField label={t.admin.newPassword} description={t.admin.newPasswordHelp}>
                  <input
                    name="password"
                    type="password"
                    minLength={8}
                    key={`pw-${user.id}`}
                    className="w-full border border-line px-2.5 py-2"
                    disabled={rowBusy || !user.is_active}
                  />
                </FormField>
                <button
                  type="submit"
                  disabled={rowBusy || !user.is_active}
                  className="sm:col-span-2 vp-btn-primary px-4 py-2 w-fit disabled:opacity-40"
                >
                  {t.admin.updateUser}
                </button>
              </form>
              {!user.is_active ? (
                <p className="text-sm text-ink-muted">{t.admin.userInactiveEditHint}</p>
              ) : null}
            </div>
          ) : null}

          {showHistory ? (
            <div className="rounded border border-line/90 bg-surface-raised/60 p-3.5 space-y-3">
              <div className="space-y-1">
                <p className="font-medium text-sm">{t.admin.userHistoryTitle}</p>
                <p className="text-xs text-ink-muted">{t.admin.userHistorySourceNote}</p>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {(
                  [
                    ["all", t.admin.userHistoryFilterAll],
                    ["access", t.admin.userHistoryFilterAccess],
                    ["ops", t.admin.userHistoryFilterOps],
                    ["compliance", t.admin.userHistoryFilterCompliance],
                  ] as const
                ).map(([value, label]) => (
                  <button
                    key={value}
                    type="button"
                    onClick={() => setHistoryCategoryAndReload(value)}
                    className={`border px-2.5 py-1 text-xs ${
                      historyCategory === value
                        ? "border-teal bg-teal/10 text-ink"
                        : "border-line text-ink-muted"
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>
              <div className="flex flex-wrap items-end gap-2">
                <label className="space-y-1 text-xs text-ink-muted">
                  <span>{t.admin.userHistoryFrom}</span>
                  <input
                    type="date"
                    value={historyFrom}
                    onChange={(event) => setHistoryFrom(event.target.value)}
                    className="block border border-line bg-surface px-2 py-1.5 text-sm text-ink"
                  />
                </label>
                <label className="space-y-1 text-xs text-ink-muted">
                  <span>{t.admin.userHistoryTo}</span>
                  <input
                    type="date"
                    value={historyTo}
                    onChange={(event) => setHistoryTo(event.target.value)}
                    className="block border border-line bg-surface px-2 py-1.5 text-sm text-ink"
                  />
                </label>
                <button
                  type="button"
                  onClick={() => applyHistoryDates()}
                  className="border border-line px-3 py-1.5 text-sm text-ink"
                >
                  {t.admin.userHistoryApplyFilters}
                </button>
              </div>
              {activityQuery.isFetching ? (
                <p className="text-sm text-ink-muted">{t.admin.userHistoryLoading}</p>
              ) : (activityQuery.data ?? []).length === 0 ? (
                <p className="text-sm text-ink-muted">
                  {historyFiltersActive
                    ? t.admin.userHistoryEmptyFiltered
                    : t.admin.userHistoryEmpty}
                </p>
              ) : (
                <ol className="space-y-2 max-h-80 overflow-y-auto">
                  {(activityQuery.data ?? []).map((item) => (
                    <li
                      key={`${item.kind}-${item.occurred_at}-${item.ref_id ?? ""}`}
                      className="border-l-2 border-teal/40 pl-3 py-1"
                    >
                      <p className="text-sm text-ink">
                        {formatActivityLabel(t.admin.userHistoryKind, item)}
                      </p>
                      <p className="text-xs text-ink-muted tabular-nums">
                        {formatDateTime(item.occurred_at, locale)}
                      </p>
                    </li>
                  ))}
                </ol>
              )}
            </div>
          ) : null}
        </td>
      </tr>
    );
  }

  return (
    <div className="space-y-6 w-full min-w-0">
      <header>
        <ModuleTitle title={t.admin.usersTitle} helpSlug="admin" helpAnchor="users" />
        <p className="text-ink-muted mt-1.5 leading-relaxed max-w-2xl">{t.admin.usersSubtitle}</p>
      </header>

      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}
      {message ? <p className="vp-success text-sm font-medium">{message}</p> : null}

      <section className="vp-panel">
        <p className="font-medium mb-3">{t.admin.inviteUser}</p>
        <form onSubmit={inviteUser} className="grid gap-4 sm:grid-cols-2">
          <FormField label={t.admin.email} description={t.admin.emailHelp} className="sm:col-span-2">
            <input
              name="email"
              type="email"
              required
              className="w-full border border-line px-2.5 py-2"
            />
          </FormField>
          <FormField label={t.admin.adminLabel} description={t.admin.adminLabelHelp} className="sm:col-span-2">
            <input
              name="admin_label"
              required
              className="w-full border border-line px-2.5 py-2"
            />
          </FormField>
          <FormField label={t.admin.password} description={t.admin.passwordHelp} className="sm:col-span-2">
            <input
              name="password"
              type="password"
              minLength={8}
              className="w-full border border-line px-2.5 py-2"
            />
          </FormField>
          <button
            type="submit"
            disabled={inviteMutation.isPending}
            className="sm:col-span-2 vp-btn-primary px-4 py-2 w-fit disabled:opacity-40"
          >
            {t.admin.inviteUser}
          </button>
        </form>
      </section>

      <form onSubmit={(event) => void assign(event)} className="space-y-4 vp-panel">
        <div>
          <p className="font-medium">{t.admin.grantAssignTitle}</p>
          <p className="text-xs text-ink-muted mt-1">{t.admin.grantAssignHelp}</p>
        </div>
        <FormField label={t.admin.userId} description={t.admin.grantUserHelp}>
          {users.length > 0 ? (
            <Select name="user_id" required className="w-full border border-line px-2.5 py-2">
              <option value="">{t.admin.userId}</option>
              {users.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.admin_label} — {u.email}
                </option>
              ))}
            </Select>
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
          <Select name="role_code" required className="w-full border border-line px-2.5 py-2">
            {(roles.length > 0 ? roles : FALLBACK_ROLES).map((role) => (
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
        <button
          type="submit"
          disabled={assignMutation.isPending}
          className="vp-btn-primary px-4 py-2 disabled:opacity-40"
        >
          {t.admin.assign}
        </button>
      </form>

      <PrefsTablePanel
        title={t.admin.usersTitle}
        prefs={prefs}
        prefsLabels={t.tablePrefs}
        showPrefs={users.length > 0}
        aria-busy={listBusy || undefined}
        refresh={{
          label: t.common.refresh,
          busyLabel: t.common.refreshing,
          busy: listBusy,
          onClick: () => void load(),
        }}
      >
        <PrefsTable
          prefs={prefs}
          rows={userPaging.pageRows}
          getRowKey={(row) => row.id}
          renderCell={renderUserCell}
          renderBody={({ columns: cols, rows, renderCell }) =>
            rows.map((user) => (
              <Fragment key={user.id}>
                <tr className="border-t border-line align-top">
                  {cols.map((col) => (
                    <td
                      key={col.id}
                      className={`px-3 py-2 ${col.pinned === "last" ? "text-right" : ""}`.trim()}
                    >
                      {renderCell(col, user)}
                    </td>
                  ))}
                </tr>
                {renderUserDetail(user)}
              </Fragment>
            ))
          }
          empty={<p className="text-sm text-ink-muted">{t.admin.noUsers}</p>}
          pagination={{
            labels: t.tablePagination,
            pageIndex: userPaging.pageIndex,
            pageCount: userPaging.pageCount,
            total: userPaging.total,
            pageSize: userPaging.pageSize,
            onPageChange: userPaging.setPageIndex,
          }}
        />
      </PrefsTablePanel>
    </div>
  );
}
