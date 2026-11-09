"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { ModuleTitle } from "@/components/ModuleTitle";
import { useMessages } from "@/i18n/LocaleProvider";
import { apiFetch } from "@/lib/api";
import { hasTenantAdmin } from "@/lib/acl";

export default function UserManagementPage() {
  const { auth } = useSelectedBin();
  const t = useMessages();
  const [pendingAccessRequests, setPendingAccessRequests] = useState(0);

  useEffect(() => {
    if (!hasTenantAdmin(auth)) {
      setPendingAccessRequests(0);
      return;
    }
    let cancelled = false;
    void (async () => {
      try {
        const body = await apiFetch<{ items: unknown[] }>("admin/access-requests");
        if (!cancelled) setPendingAccessRequests(body.items?.length ?? 0);
      } catch {
        if (!cancelled) setPendingAccessRequests(0);
      }
    })();
    return () => {
      cancelled = true;
    };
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
                    className="shrink-0 inline-flex min-w-[1.35rem] items-center justify-center rounded-sm bg-teal px-1.5 py-0.5 text-xs font-semibold text-surface-raised"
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
