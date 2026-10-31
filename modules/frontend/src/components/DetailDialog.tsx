"use client";

import { useEffect, useId, useRef, type ReactNode } from "react";

type DetailDialogProps = {
  open: boolean;
  title: string;
  onClose: () => void;
  closeLabel: string;
  children: ReactNode;
};

export function DetailDialog({ open, title, onClose, closeLabel, children }: DetailDialogProps) {
  const titleId = useId();
  const closeRef = useRef<HTMLButtonElement>(null);
  const previouslyFocused = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (!open) return;
    previouslyFocused.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    closeRef.current?.focus();

    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        event.preventDefault();
        onClose();
      }
    }
    document.addEventListener("keydown", onKeyDown);
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      document.body.style.overflow = prevOverflow;
      previouslyFocused.current?.focus();
    };
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-[60] flex items-end justify-center sm:items-center p-3 sm:p-6">
      <button
        type="button"
        className="absolute inset-0 bg-ink/45 backdrop-blur-[2px]"
        aria-label={closeLabel}
        onClick={onClose}
      />
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className="relative z-[61] w-full max-w-lg max-h-[min(90vh,40rem)] overflow-y-auto border border-line/80 bg-surface-raised shadow-lg vp-detail-dialog"
      >
        <div className="sticky top-0 z-10 flex items-start justify-between gap-3 border-b border-line/80 bg-surface-raised px-4 py-3">
          <h2 id={titleId} className="font-medium text-ink leading-snug min-w-0">
            {title}
          </h2>
          <button
            ref={closeRef}
            type="button"
            onClick={onClose}
            className="shrink-0 border border-line/80 px-2.5 py-1 text-sm text-ink-muted hover:bg-teal-soft/70 hover:text-ink"
          >
            {closeLabel}
          </button>
        </div>
        <div className="px-4 py-4 space-y-4">{children}</div>
      </div>
    </div>
  );
}
