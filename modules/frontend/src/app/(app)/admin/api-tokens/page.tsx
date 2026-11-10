"use client";

import Link from "next/link";

import { ApiAccessTokens } from "@/components/ApiAccessTokens";
import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { ModuleTitle } from "@/components/ModuleTitle";
import { useMessages } from "@/i18n/LocaleProvider";
import { hasTenantAdmin } from "@/lib/acl";

export default function AdminApiTokensPage() {
  const { auth } = useSelectedBin();
  const t = useMessages();

  if (!hasTenantAdmin(auth)) {
    return (
      <div className="max-w-xl">
        <ErrorPanel title={t.admin.accessDeniedTitle} guidance={t.admin.accessDeniedGuidance} />
      </div>
    );
  }

  return (
    <div className="space-y-6 w-full min-w-0">
      <header className="space-y-2">
        <p className="text-sm">
          <Link href="/admin/user-management" className="underline text-ink-muted hover:text-ink">
            {t.admin.backToUserManagement}
          </Link>
        </p>
        <ModuleTitle title={t.admin.apiTokensAdminTitle} helpSlug="admin" helpAnchor="api-tokens" />
        <p className="text-ink-muted mt-1.5 leading-relaxed max-w-2xl">{t.admin.apiTokensAdminHelp}</p>
      </header>
      <ApiAccessTokens scope="tenant" heading={false} />
    </div>
  );
}
