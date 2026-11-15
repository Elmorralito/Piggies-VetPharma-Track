"use client";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { useMessages } from "@/i18n/LocaleProvider";
import { hasTenantAdmin } from "@/lib/acl";

/** Admin-only notice when a workbench module flag is off. Operators see nothing. */
export function ModuleDisabledNotice({ guidance }: { guidance: string }) {
  const t = useMessages();
  const { auth } = useSelectedBin();
  if (!hasTenantAdmin(auth)) return null;
  return <ErrorPanel title={t.admin.moduleDisabledTitle} guidance={guidance} />;
}
