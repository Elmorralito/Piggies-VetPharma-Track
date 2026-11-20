"use client";

import type { ReactNode } from "react";

import { useFocusAlert } from "@/lib/useFocusAlert";

type Props = {
  children: ReactNode;
  className?: string;
  /** Re-focus when this identity changes (message text, id, …). */
  focusKey: string;
  /** Default assertive alert; set false for polite status banners. */
  assertive?: boolean;
};

/**
 * Platform warn/error banner shell: scrolls into view and takes focus on appear.
 * Prefer ErrorPanel / StatusNotice for new work; use this for one-off callouts.
 */
export function FocusAlert({ children, className, focusKey, assertive = true }: Props) {
  const ref = useFocusAlert(true, focusKey);
  return (
    <div
      ref={ref}
      tabIndex={-1}
      role={assertive ? "alert" : "status"}
      aria-live={assertive ? "assertive" : "polite"}
      className={`outline-none focus-visible:ring-2 focus-visible:ring-warn/45 focus-visible:ring-offset-2 ${className ?? ""}`}
    >
      {children}
    </div>
  );
}
