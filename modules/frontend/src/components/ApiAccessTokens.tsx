"use client";

import { createQueryKeys } from "@papita/web-core";
import { idempotentMutation } from "@papita/web-data";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FormEvent, useMemo, useState } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { FormField } from "@/components/FormField";
import {
  TablePagination,
  TablePrefsControl,
  TableSortHeader,
  usePagedList,
  useTablePrefs,
  type TableColumnDef,
} from "@/components/table-prefs";
import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import { apiFetch, formatApiError } from "@/lib/api";
import { ApiClientError } from "@/lib/errors";
import { formatDateTime } from "@/lib/formatDate";

type TokenStatus = "active" | "expired" | "revoked";

type TokenRow = {
  id: string;
  name: string;
  token_prefix: string;
  created_at: string;
  expires_at: string;
  last_used_at: string | null;
  status: TokenStatus;
  owner_email: string;
  owner_display_name: string;
};

type TokenList = { items: TokenRow[] };
type CreatedToken = TokenRow & { secret: string | null };

export function ApiAccessTokens({
  scope,
  heading = true,
}: {
  scope: "own" | "tenant";
  heading?: boolean;
}) {
  const { auth } = useSelectedBin();
  const t = useMessages();
  const a = t.account;
  const { locale } = useLocale();
  const queryClient = useQueryClient();
  const [mutationError, setMutationError] = useState<{ title: string; guidance: string } | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [secret, setSecret] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [days, setDays] = useState("90");

  const listPath = scope === "own" ? "authorization/api-tokens" : "admin/api-tokens";
  const tokensQueryKey = useMemo(
    () =>
      createQueryKeys({
        tenantId: auth.tenant_id,
        principalId: auth.user_id,
      })
        .resource(scope === "own" ? "own-api-tokens" : "admin-api-tokens")
        .lists(),
    [auth.tenant_id, auth.user_id, scope],
  );

  const tokensQuery = useQuery({
    queryKey: tokensQueryKey,
    queryFn: async () => {
      const body = await apiFetch<TokenList>(listPath);
      return body.items ?? [];
    },
    retry: (failureCount, err) => {
      if (err instanceof ApiClientError && err.status === 403 && scope === "own") {
        return false;
      }
      return failureCount < 1;
    },
  });

  const createMutation = useMutation({
    mutationFn: idempotentMutation<{ name: string; expires_in_days: number }, CreatedToken>(
      async (vars, idempotencyKey) => {
        return apiFetch<CreatedToken>(listPath, {
          method: "POST",
          idempotencyKey,
          body: vars,
        });
      },
    ),
    onSuccess: async (created) => {
      setName("");
      setDays("90");
      if (created.secret) {
        setSecret(created.secret);
        setNotice(a.apiTokensCreated);
      } else {
        setSecret(null);
        setNotice(a.apiTokensAlreadyIssued);
      }
      await queryClient.invalidateQueries({ queryKey: tokensQueryKey });
    },
    onError: (err) => {
      setMutationError(formatApiError(err));
    },
  });

  const revokeMutation = useMutation({
    mutationFn: idempotentMutation(async (tokenId: string, idempotencyKey: string) => {
      await apiFetch(`${listPath}/${tokenId}/revoke`, {
        method: "POST",
        idempotencyKey,
        body: {},
      });
    }),
    onSuccess: async () => {
      setNotice(a.apiTokensRevoked);
      await queryClient.invalidateQueries({ queryKey: tokensQueryKey });
    },
    onError: (err) => {
      setMutationError(formatApiError(err));
    },
  });

  const rows = useMemo(() => tokensQuery.data ?? [], [tokensQuery.data]);

  const columns = useMemo<TableColumnDef[]>(() => {
    const defs: TableColumnDef[] = [
      { id: "name", label: a.apiTokensName, defaultOrder: 0 },
    ];
    if (scope === "tenant") {
      defs.push({ id: "owner", label: t.admin.apiTokensOwner, defaultOrder: 1 });
    }
    defs.push(
      { id: "prefix", label: a.apiTokensPrefix, defaultOrder: 2 },
      { id: "created", label: a.apiTokensCreatedAt, defaultOrder: 3 },
      { id: "expires", label: a.apiTokensExpiresAt, defaultOrder: 4 },
      { id: "used", label: a.apiTokensLastUsed, defaultOrder: 5 },
      { id: "status", label: t.common.status, defaultOrder: 6 },
      { id: "actions", label: "", pinned: "last", sortable: false },
    );
    return defs;
  }, [a.apiTokensCreatedAt, a.apiTokensExpiresAt, a.apiTokensLastUsed, a.apiTokensName, a.apiTokensPrefix, scope, t.admin.apiTokensOwner, t.common.status]);

  const prefs = useTablePrefs(scope === "own" ? "account.apiTokens" : "admin.apiTokens", columns, {
    userId: auth.user_id,
  });
  const sortRows = prefs.sortRows;
  const sorted = useMemo(
    () =>
      sortRows(rows, (row, columnId) => {
        switch (columnId) {
          case "name":
            return row.name;
          case "owner":
            return row.owner_display_name || row.owner_email;
          case "prefix":
            return row.token_prefix;
          case "created":
            return row.created_at;
          case "expires":
            return row.expires_at;
          case "used":
            return row.last_used_at ?? "";
          case "status":
            return row.status;
          default:
            return "";
        }
      }),
    [rows, sortRows],
  );
  const paging = usePagedList(sorted, prefs.pageSize);

  const hiddenForOwn403 =
    scope === "own" &&
    tokensQuery.error instanceof ApiClientError &&
    tokensQuery.error.status === 403;

  if (tokensQuery.isPending || hiddenForOwn403) return null;

  const busy = createMutation.isPending || revokeMutation.isPending;
  const error =
    mutationError ?? (tokensQuery.error ? formatApiError(tokensQuery.error) : null);

  async function onCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const lifetime = Number(days);
    if (!name.trim() || !Number.isInteger(lifetime) || lifetime < 1 || lifetime > 365) return;
    setMutationError(null);
    setNotice(null);
    await createMutation
      .mutateAsync({ name: name.trim(), expires_in_days: lifetime })
      .catch(() => undefined);
  }

  async function revoke(tokenId: string) {
    setMutationError(null);
    await revokeMutation.mutateAsync(tokenId).catch(() => undefined);
  }

  async function copySecret() {
    if (!secret) return;
    try {
      await navigator.clipboard.writeText(secret);
      setNotice(a.apiTokensCopied);
    } catch {
      setNotice(a.apiTokensCopyFailed);
    }
  }

  const statusLabel: Record<TokenStatus, string> = {
    active: a.apiTokensStatusActive,
    expired: a.apiTokensStatusExpired,
    revoked: a.apiTokensStatusRevoked,
  };

  return (
    <section
      className="vp-panel space-y-4 min-w-0"
      aria-labelledby={heading ? "api-tokens-heading" : undefined}
    >
      {heading ? (
        <div className="space-y-1">
          <div className="flex items-baseline justify-between gap-3">
            <h3 id="api-tokens-heading" className="font-semibold tracking-tight text-balance">
              {a.apiTokensTitle}
            </h3>
            {rows.length > 0 ? <TablePrefsControl prefs={prefs} labels={t.tablePrefs} /> : null}
          </div>
          <p className="text-xs text-ink-muted text-pretty leading-relaxed max-w-prose">{a.apiTokensHelp}</p>
        </div>
      ) : rows.length > 0 ? (
        <div className="flex justify-end">
          <TablePrefsControl prefs={prefs} labels={t.tablePrefs} />
        </div>
      ) : null}

      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}
      {notice ? <p className="vp-success text-sm font-medium">{notice}</p> : null}

      {secret ? (
        <div className="rounded border border-line/90 bg-surface-raised/60 p-3.5 space-y-2">
          <p className="text-sm text-ink">{a.apiTokensSecretWarning}</p>
          <p className="code text-sm break-all text-ink">{secret}</p>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              className="vp-btn-primary px-3 py-2 min-h-11"
              onClick={() => void copySecret()}
            >
              {a.apiTokensCopy}
            </button>
            <button
              type="button"
              className="inline-flex items-center justify-center text-sm min-h-11 px-3 rounded-sm border border-line/80 bg-surface-raised/70 text-ink hover:bg-teal-soft/70"
              onClick={() => setSecret(null)}
            >
              {a.apiTokensDismiss}
            </button>
          </div>
        </div>
      ) : null}

      {scope === "own" ? (
        <form onSubmit={(event) => void onCreate(event)} className="grid gap-4 sm:grid-cols-2">
          <FormField label={a.apiTokensName} description={a.apiTokensNameHelp}>
            <input
              value={name}
              onChange={(event) => setName(event.target.value)}
              required
              maxLength={80}
              disabled={busy}
              className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
            />
          </FormField>
          <FormField label={a.apiTokensExpires} description={a.apiTokensExpiresHelp}>
            <input
              type="number"
              min={1}
              max={365}
              value={days}
              onChange={(event) => setDays(event.target.value)}
              required
              disabled={busy}
              className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
            />
          </FormField>
          <button
            type="submit"
            disabled={busy || !name.trim()}
            className="vp-btn-primary px-3 py-2.5 w-full sm:w-fit min-h-11 disabled:opacity-60 sm:col-span-2"
          >
            {busy ? t.common.saving : a.apiTokensCreate}
          </button>
        </form>
      ) : null}

      {rows.length === 0 ? (
        <p className="text-sm text-ink-muted">{scope === "own" ? a.apiTokensEmpty : t.admin.apiTokensAdminEmpty}</p>
      ) : (
        <>
          <div className="overflow-x-auto">
            <table className="w-full text-sm vp-list">
              <thead className="text-left text-ink-muted">
                <tr>
                  {prefs.visibleColumns.map((col) => (
                    <th key={col.id} className={`px-3 py-2 ${col.pinned === "last" ? "text-right" : ""}`}>
                      {col.pinned === "last" ? null : (
                        <TableSortHeader
                          label={col.label}
                          columnId={col.id}
                          sort={prefs.sort}
                          sortable
                          onCycle={prefs.cycleSort}
                        />
                      )}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {paging.pageRows.map((row) => (
                  <tr key={row.id} className="border-t border-line align-top">
                    {prefs.visibleColumns.map((col) => {
                      if (col.id === "name") {
                        return (
                          <td key={col.id} className="px-3 py-2 font-medium text-ink break-words">
                            {row.name}
                          </td>
                        );
                      }
                      if (col.id === "owner") {
                        return (
                          <td key={col.id} className="px-3 py-2">
                            <p className="text-ink break-words">{row.owner_display_name || row.owner_email}</p>
                            {row.owner_display_name ? (
                              <p className="text-xs text-ink-muted break-all">{row.owner_email}</p>
                            ) : null}
                          </td>
                        );
                      }
                      if (col.id === "prefix") {
                        return (
                          <td key={col.id} className="px-3 py-2">
                            <span className="code text-xs text-ink-muted">{row.token_prefix}</span>
                          </td>
                        );
                      }
                      if (col.id === "created") {
                        return (
                          <td key={col.id} className="px-3 py-2 text-ink-muted whitespace-nowrap">
                            {formatDateTime(row.created_at, locale)}
                          </td>
                        );
                      }
                      if (col.id === "expires") {
                        return (
                          <td key={col.id} className="px-3 py-2 text-ink-muted whitespace-nowrap">
                            {formatDateTime(row.expires_at, locale)}
                          </td>
                        );
                      }
                      if (col.id === "used") {
                        return (
                          <td key={col.id} className="px-3 py-2 text-ink-muted whitespace-nowrap">
                            {formatDateTime(row.last_used_at, locale, a.apiTokensNeverUsed)}
                          </td>
                        );
                      }
                      if (col.id === "status") {
                        return (
                          <td key={col.id} className="px-3 py-2 text-xs text-ink-muted whitespace-nowrap">
                            {statusLabel[row.status]}
                          </td>
                        );
                      }
                      if (col.id === "actions") {
                        return (
                          <td key={col.id} className="px-3 py-2 text-right">
                            {row.status === "revoked" ? null : (
                              <button
                                type="button"
                                disabled={busy}
                                className="inline-flex items-center justify-center text-sm min-h-9 px-3 rounded-sm border border-line/80 bg-surface-raised/70 text-ink hover:bg-teal-soft/70 disabled:opacity-50"
                                onClick={() => void revoke(row.id)}
                              >
                                {a.apiTokensRevoke}
                              </button>
                            )}
                          </td>
                        );
                      }
                      return <td key={col.id} className="px-3 py-2" />;
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <TablePagination
            labels={t.tablePagination}
            pageIndex={paging.pageIndex}
            pageCount={paging.pageCount}
            total={paging.total}
            pageSize={paging.pageSize}
            onPageChange={paging.setPageIndex}
          />
        </>
      )}
    </section>
  );
}
