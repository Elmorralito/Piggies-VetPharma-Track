"use client";

import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import { formatDateTime } from "@/lib/formatDate";

/** Author and created time for a row that already stores them. */
export function AuditStamp({
  author,
  createdAt,
}: {
  author?: string | null;
  createdAt?: string | null;
}) {
  const { common } = useMessages();
  const { locale } = useLocale();
  const who = author?.trim() || null;
  const when = createdAt ? formatDateTime(createdAt, locale) : null;
  if (!who && !when) return null;
  const text =
    who && when
      ? common.auditBy.replace("{author}", who).replace("{when}", when)
      : (who ?? when);
  // Span (not <p>): often nested inside metadata <p> flex rows (e.g. location tree).
  return <span className="text-xs text-ink-muted tabular-nums">{text}</span>;
}
