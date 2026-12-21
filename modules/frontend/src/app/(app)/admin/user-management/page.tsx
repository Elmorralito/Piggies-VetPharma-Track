"use client";

import { createQueryKeys } from "@papita/web-core";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useMemo } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { ModuleTitle } from "@/components/ModuleTitle";
import { useMessages } from "@/i18n/LocaleProvider";
import { apiFetch } from "@/lib/api";
import { hasTenantAdmin } from "@/lib/acl";

export default function UserManagementPage() {
  const { auth } = useSelectedBin();
  const t = useMessages();
  const isAdmin = hasTenantAdmin(auth);
  const accessRequestsQueryKey = useMemo(
    () =>
      createQueryKeys({
        tenantId: auth.tenant_id,
        principalId: auth.user_id,
      })
        .resource("admin-access-requests")
        .lists(),
    [auth.tenant_id, auth.user_id],
  );

  const accessRequestsQuery = useQuery({
    queryKey: accessRequestsQueryKey,
    enabled: isAdmin,
    queryFn: async () => {
      const body = await apiFetch<{ items: unknown[] }>("admin/access-requests");
      return body.items ?? [];
    },
  });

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

  const pendingAccessRequests = accessRequestsQuery.data?.length ?? 0;

  const links = [
    {
      href: "/admin/users",
      label: t.admin.openUsers,
      help: t.admin.openUsersHelp,
      primary: true,
    },
    {
      href: "/admin/access-requests",
      label: t.admin.openAccessRequests,
      help: t.admin.openAccessRequestsHelp,
      primary: false,
    },
    {
      href: "/admin/grants",
      label: t.admin.openGrants,
      help: t.admin.openGrantsHelp,
      primary: false,
    },
    {
      href: "/admin/api-tokens",
      label: t.admin.openApiTokens,
      help: t.admin.openApiTokensHelp,
      primary: false,
    },
  ] as const;

  return (
    <div className="space-y-8 w-full min-w-0">
      <header>
        <ModuleTitle
          title={t.admin.userManagementTitle}
          helpSlug="admin"
          helpAnchor="user-management"
        />
        <p className="text-ink-muted mt-1.5 leading-relaxed max-w-2xl">
          {t.admin.userManagementSubtitle}
        </p>
      </header>

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {links.map((item) => {
          const showBadge =
            item.href === "/admin/access-requests" && pendingAccessRequests > 0;
          const badgeCount =
            pendingAccessRequests > 99 ? "99+" : String(pendingAccessRequests);
          return (
            <Link
              key={item.href}
              href={item.href}
              className={`vp-panel vp-tile-link text-sm h-full block ${
                item.primary ? "border-teal/40" : ""
              } ${showBadge ? "border-teal/50" : ""}`}
            >
              <span className="flex items-start justify-between gap-3">
                <span className="font-medium">{item.label}</span>
                {showBadge ? (
                  <span
                    className="shrink-0 inline-flex min-w-[1.35rem] items-center justify-center rounded-sm bg-teal text-surface-raised px-1.5 py-0.5 text-xs font-semibold"
                    aria-label={t.admin.accessRequestsPendingBadge.replace(
                      "{count}",
                      badgeCount,
                    )}
                  >
                    {badgeCount}
                  </span>
                ) : null}
              </span>
              <span className="text-ink-muted mt-1 block">{item.help}</span>
            </Link>
          );
        })}
      </div>
    </div>
  );
}
