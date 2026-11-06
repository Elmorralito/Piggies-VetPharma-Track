"use client";

import Link from "next/link";

import { helpHref, type HelpAnchor, type HelpSlug } from "@/lib/modules";

type Props<S extends HelpSlug> = {
  slug: S;
  anchor?: HelpAnchor<S>;
  /** Accessible name and tooltip, e.g. "Open the user manual for Catalog". */
  label: string;
};

/** Round "?" control that opens the matching page of the user manual. */
export function HelpLink<S extends HelpSlug>({ slug, anchor, label }: Props<S>) {
  return (
    <Link
      href={helpHref(slug, anchor)}
      aria-label={label}
      title={label}
      className="vp-help-link group relative inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-teal/45 bg-surface-raised text-xs font-bold leading-none tracking-tight text-teal-deep shadow-[var(--shadow-soft)] transition-colors hover:bg-teal hover:text-surface-raised focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal"
    >
      <span aria-hidden>?</span>
    </Link>
  );
}
