"use client";

import Link from "next/link";

import { useMessages } from "@/i18n/LocaleProvider";
import { useFocusAlert } from "@/lib/useFocusAlert";

type Props = {
  title: string;
  guidance: string;
  complianceHref?: boolean;
  onDismiss?: () => void;
  dismissLabel?: string;
};

export function ErrorPanel({
  title,
  guidance,
  complianceHref,
  onDismiss,
  dismissLabel,
}: Props) {
  const t = useMessages();
  const heading = title.trim() || t.errors.actionFailedTitle;
  const detail = guidance.trim();
  const active = Boolean(title.trim() || detail);
  const rootRef = useFocusAlert(active, `${heading}\n${detail}`);

  if (!active) return null;
  return (
    <div
      ref={rootRef}
      tabIndex={-1}
      role="alert"
      className="rounded border border-block/40 bg-block-soft px-4 py-3.5 text-ink shadow-[var(--shadow-soft)] outline-none focus-visible:ring-2 focus-visible:ring-block/40 focus-visible:ring-offset-2"
    >
      <div className="flex items-start justify-between gap-3">
        <p className="font-semibold text-block tracking-tight text-pretty">{heading}</p>
        {onDismiss ? (
          <button
            type="button"
            className="shrink-0 min-h-10 px-1 text-sm font-medium text-block underline underline-offset-2 hover:opacity-90"
            onClick={onDismiss}
          >
            {dismissLabel ?? t.common.close}
          </button>
        ) : null}
      </div>
      {detail && detail !== heading ? (
        <p className="text-sm mt-1.5 text-ink/90 leading-relaxed text-pretty break-words">
          {detail}
        </p>
      ) : null}
      {complianceHref ? (
        <p className="text-sm mt-2.5">
          <Link
            href="/compliance"
            className="font-medium text-teal-deep underline underline-offset-2 hover:text-teal"
          >
            {t.common.openComplianceVfd}
          </Link>
        </p>
      ) : null}
    </div>
  );
}
