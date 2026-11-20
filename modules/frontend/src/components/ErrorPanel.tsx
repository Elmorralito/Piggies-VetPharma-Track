"use client";

import Link from "next/link";

import { useMessages } from "@/i18n/LocaleProvider";
import { useFocusAlert } from "@/lib/useFocusAlert";

type Props = {
  title: string;
  guidance: string;
  complianceHref?: boolean;
};

export function ErrorPanel({ title, guidance, complianceHref }: Props) {
  const t = useMessages();
  const active = Boolean(title.trim() || guidance.trim());
  const rootRef = useFocusAlert(active, `${title}\n${guidance}`);

  if (!active) return null;
  return (
    <div
      ref={rootRef}
      tabIndex={-1}
      role="alert"
      className="rounded border border-block/40 bg-block-soft px-4 py-3.5 text-ink shadow-[var(--shadow-soft)] outline-none focus-visible:ring-2 focus-visible:ring-block/40 focus-visible:ring-offset-2"
    >
      <p className="font-semibold text-block tracking-tight">{title}</p>
      {guidance.trim() ? (
        <p className="text-sm mt-1.5 text-ink/90 leading-relaxed">{guidance}</p>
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
