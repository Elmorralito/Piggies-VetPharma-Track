"use client";

import { cloneElement, isValidElement, useId, type ReactElement, type ReactNode } from "react";

import { useMessages } from "@/i18n/LocaleProvider";

type Props = {
  label: string;
  description?: string;
  children: ReactNode;
  className?: string;
  /** When children wrap the control (e.g. password + reveal), pass the input id here. */
  controlId?: string;
};

const LABELABLE_TAGS = new Set(["input", "select", "textarea"]);

/** Label with a "?" hover tooltip beside it; control as children. */
export function FormField({
  label,
  description,
  children,
  className = "",
  controlId: controlIdProp,
}: Props) {
  const t = useMessages();
  const tipId = useId();
  const generatedId = useId();

  let control = children;
  let controlId: string | undefined = controlIdProp;
  if (
    !controlId &&
    isValidElement(children) &&
    typeof children.type === "string" &&
    LABELABLE_TAGS.has(children.type)
  ) {
    const element = children as ReactElement<{ id?: string }>;
    controlId = element.props.id ?? generatedId;
    control = cloneElement(element, { id: controlId });
  }

  return (
    <div className={`vp-field flex flex-col gap-1.5 min-w-0 ${className}`}>
      <div className="flex items-center gap-1.5">
        <label htmlFor={controlId} className="text-sm font-medium text-ink tracking-tight">
          {label}
        </label>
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
      </div>
      {control}
    </div>
  );
}
