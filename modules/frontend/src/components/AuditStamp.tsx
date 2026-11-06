"use client";

import { useMessages } from "@/i18n/LocaleProvider";

/** Author and created time for a row that already stores them. */
export function AuditStamp({
  author,
  createdAt,
}: {
  author?: string | null;
  createdAt?: string | null;
}) {
  const { common } = useMessages();
  const who = author?.trim() || null;
  const when = createdAt ? new Date(createdAt).toLocaleString() : null;
  if (!who && !when) return null;
  const text =
    who && when
      ? common.auditBy.replace("{author}", who).replace("{when}", when)
      : (who ?? when);
  // Span (not <p>): often nested inside metadata <p> flex rows (e.g. location tree).
  return <span className="text-xs text-ink-muted">{text}</span>;
}
