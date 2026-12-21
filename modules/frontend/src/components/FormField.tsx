"use client";

import { FormField as PapitaFormField } from "@papita/ui";
import { useId, type ReactNode } from "react";

import { useMessages } from "@/i18n/LocaleProvider";

type Props = {
  label: string;
  description?: string;
  children: ReactNode;
  className?: string;
  /** When children wrap the control (e.g. password + reveal), pass the input id here. */
  controlId?: string;
};

/** Label with a "?" hover tooltip beside it; control as children. Bridges `@papita/ui` FormField. */
export function FormField({
  label,
  description,
  children,
  className = "",
  controlId,
}: Props) {
  const t = useMessages();
  const tipId = useId();

  const labelNode = (
    <span className="flex items-center gap-1.5">
      <span className="text-sm font-medium text-ink tracking-tight">{label}</span>
      {description ? (
        <span className="relative inline-flex group">
          <button
            type="button"
            className="vp-field-help inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full border border-teal/40 bg-surface-raised text-[11px] font-bold leading-none tracking-tight text-teal-deep transition-colors hover:border-teal hover:bg-teal hover:text-surface-raised focus:outline-none focus-visible:ring-2 focus-visible:ring-teal"
            aria-label={t.common.fieldHelp}
            aria-describedby={tipId}
          >
            ?
          </button>
          <span
            id={tipId}
            role="tooltip"
            className="pointer-events-none absolute left-0 top-full z-20 mt-1.5 w-60 max-w-[min(15rem,calc(100vw-2rem))] rounded border border-line bg-surface-raised px-2.5 py-2 text-left text-xs leading-snug text-ink shadow-[var(--shadow-lift)] opacity-0 transition-opacity group-hover:opacity-100 group-focus-within:opacity-100"
          >
            {description}
          </span>
        </span>
      ) : null}
    </span>
  );

  return (
    <PapitaFormField
      label={labelNode}
      id={controlId}
      className={`vp-field flex flex-col gap-1.5 min-w-0 ${className}`}
    >
      {children}
    </PapitaFormField>
  );
}
