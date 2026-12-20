"use client";

import { FocusAlert as PapitaFocusAlert, StatusNotice as PapitaStatusNotice } from "@papita/ui";
import type { ReactNode } from "react";

type Props = {
  children: ReactNode;
  className?: string;
  /** Re-focus when this identity changes (message text, id, …). */
  focusKey: string;
  /** Default assertive alert; set false for polite status banners. */
  assertive?: boolean;
};

/**
 * Platform warn/error banner shell backed by `@papita/ui`'s `FocusAlert` / `StatusNotice`.
 * Prefer ErrorPanel / StatusNotice for new work; use this for one-off callouts.
 */
export function FocusAlert({ children, className, focusKey, assertive = true }: Props) {
  if (!assertive) {
    return (
      <PapitaStatusNotice tone="info" className={className}>
        {children}
      </PapitaStatusNotice>
    );
  }
  return (
    <PapitaFocusAlert tone="warn" focusKey={focusKey} className={className}>
      {children}
    </PapitaFocusAlert>
  );
}
