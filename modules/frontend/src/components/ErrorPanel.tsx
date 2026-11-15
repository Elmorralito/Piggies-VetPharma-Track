"use client";

import Link from "next/link";

import { useMessages } from "@/i18n/LocaleProvider";

type Props = {
  title: string;
  guidance: string;
  complianceHref?: boolean;
};

export function ErrorPanel({ title, guidance, complianceHref }: Props) {
  const t = useMessages();
  if (!title.trim() && !guidance.trim()) return null;
  return (
    <div
      role="alert"
      className="rounded border border-block/40 bg-block-soft px-4 py-3.5 text-ink shadow-[var(--shadow-soft)]"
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
