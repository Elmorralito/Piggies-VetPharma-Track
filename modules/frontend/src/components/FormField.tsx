"use client";

import { useId, type ReactNode } from "react";

import { useMessages } from "@/i18n/LocaleProvider";

type Props = {
  label: string;
  description: string;
  children: ReactNode;
  className?: string;
};

/** Label with a "?" hover tooltip beside it; control as children. */
export function FormField({ label, description, children, className = "" }: Props) {
  const t = useMessages();
  const tipId = useId();

  return (
    <div className={`vp-field flex flex-col gap-1.5 min-w-0 ${className}`}>
      <div className="flex items-center gap-1.5">
        <span className="text-sm font-medium text-ink tracking-tight">{label}</span>
        <span className="relative inline-flex group">
          <button
            type="button"
            className="inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-full border border-line bg-surface-raised text-[10px] font-semibold text-ink-muted transition-colors hover:border-teal hover:text-teal-deep hover:bg-teal-soft focus:outline-none focus-visible:ring-2 focus-visible:ring-teal"
            aria-label={t.common.fieldHelp}
            aria-describedby={tipId}
          >
            ?
          </button>
          <span
            id={tipId}
            role="tooltip"
            className="pointer-events-none absolute left-0 top-full z-20 mt-1.5 w-60 rounded border border-line bg-surface-raised px-2.5 py-2 text-left text-xs leading-snug text-ink shadow-[var(--shadow-lift)] opacity-0 transition-opacity group-hover:opacity-100 group-focus-within:opacity-100"
          >
            {description}
          </span>
        </span>
      </div>
      {children}
    </div>
  );
}
