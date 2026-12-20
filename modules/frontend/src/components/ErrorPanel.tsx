"use client";

import { ErrorPanel as PapitaErrorPanel } from "@papita/ui";
import Link from "next/link";

import { useMessages } from "@/i18n/LocaleProvider";

type Props = {
  title: string;
  guidance: string;
  complianceHref?: boolean;
  onDismiss?: () => void;
  dismissLabel?: string;
};

/**
 * Localized app ErrorPanel backed by `@papita/ui`'s accessible `ErrorPanel`
 * primitive (`--papita-*` tokens, focus-on-change, `role="alert"`).
 */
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

  if (!active) return null;

  const errorKey = `${heading}\n${detail}`;

  return (
    <PapitaErrorPanel
      error={errorKey}
      title={
        <span className="flex items-start justify-between gap-3 w-full">
          <span className="font-semibold text-block tracking-tight text-pretty">{heading}</span>
          {onDismiss ? (
            <button
              type="button"
              className="shrink-0 min-h-10 px-1 text-sm font-medium text-block underline underline-offset-2 hover:opacity-90"
              onClick={onDismiss}
            >
              {dismissLabel ?? t.common.close}
            </button>
          ) : null}
        </span>
      }
      describe={() => (
        <>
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
        </>
      )}
    />
  );
}
