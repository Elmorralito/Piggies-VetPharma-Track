"use client";

import { useEffect, useId, useRef, type ReactNode } from "react";

import { CloseIcon } from "@/components/icons/NavIcons";

type DetailDialogProps = {
  open: boolean;
  title: string;
  onClose: () => void;
  closeLabel: string;
  wide?: boolean;
  children: ReactNode;
};

export function DetailDialog({ open, title, onClose, closeLabel, wide = false, children }: DetailDialogProps) {
  const titleId = useId();
  const closeRef = useRef<HTMLButtonElement>(null);
  const previouslyFocused = useRef<HTMLElement | null>(null);
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;

  useEffect(() => {
    if (!open) return;
    previouslyFocused.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    closeRef.current?.focus();

    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        event.preventDefault();
        onCloseRef.current();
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
  }, [open]);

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
        className={`relative z-[61] w-full ${wide ? "max-w-2xl" : "max-w-lg"} max-h-[min(90vh,40rem)] overflow-y-auto overflow-x-hidden rounded-lg border border-line/80 bg-surface-raised shadow-lg vp-detail-dialog`}
      >
        <div className="sticky top-0 z-10 flex items-start justify-between gap-3 border-b border-line/80 bg-surface-raised px-4 py-3">
          <h2 id={titleId} className="font-medium text-ink leading-snug min-w-0">
            {title}
          </h2>
          <button
            ref={closeRef}
            type="button"
            onClick={onClose}
            aria-label={closeLabel}
            title={closeLabel}
            className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-sm border border-line/80 bg-surface-raised/70 text-ink-muted transition-colors hover:bg-teal-soft/70 hover:text-ink focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal"
          >
            <CloseIcon className="h-4 w-4" />
          </button>
        </div>
        <div className="px-4 py-4 space-y-4">{children}</div>
      </div>
    </div>
  );
}
