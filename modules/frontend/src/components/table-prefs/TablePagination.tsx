"use client";

import type { ReactNode } from "react";

import type { TablePaginationLabels } from "./types";

type IndexPaginationProps = {
  mode?: "index";
  labels: TablePaginationLabels;
  /** 0-based page index. */
  pageIndex: number;
  pageCount: number;
  /** Total rows across all pages (after filter). */
  total: number;
  pageSize: number;
  onPageChange: (pageIndex: number) => void;
  className?: string;
  busy?: boolean;
};

type CursorPaginationProps = {
  mode: "cursor";
  labels: TablePaginationLabels;
  /** Rows on the current server page. */
  count: number;
  hasPrevious: boolean;
  hasNext: boolean;
  onPrevious: () => void;
  onNext: () => void;
  className?: string;
  busy?: boolean;
};

export type TablePaginationProps = IndexPaginationProps | CursorPaginationProps;

function ChevronLeft({ className }: { className?: string }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      aria-hidden
    >
      <path d="m15 6-6 6 6 6" />
    </svg>
  );
}

function ChevronRight({ className }: { className?: string }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      aria-hidden
    >
      <path d="m9 6 6 6-6 6" />
    </svg>
  );
}

function PagerButton({
  disabled,
  onClick,
  ariaLabel,
  children,
}: {
  disabled: boolean;
  onClick: () => void;
  ariaLabel: string;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      disabled={disabled}
      aria-label={ariaLabel}
      onClick={onClick}
      className="inline-flex h-9 min-w-9 items-center justify-center gap-1.5 rounded-sm border border-line/80 bg-surface-raised/70 px-2.5 text-xs font-medium text-ink transition-[color,background-color,border-color,transform] duration-150 hover:border-teal/40 hover:bg-teal-soft/70 active:translate-y-px disabled:pointer-events-none disabled:opacity-40 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal"
    >
      {children}
    </button>
  );
}

function PagerShell({
  className,
  busy,
  navLabel,
  status,
  showControls,
  children,
}: {
  className?: string;
  busy?: boolean;
  navLabel: string;
  status: string;
  showControls: boolean;
  children: ReactNode;
}) {
  return (
    <div
      className={`vp-prefs-pager mt-3 flex flex-wrap items-center justify-between gap-x-4 gap-y-2 pt-3 ${className ?? ""}`}
      aria-busy={busy || undefined}
    >
      <p
        className="vp-prefs-pager__status text-xs text-pretty tabular-nums tracking-wide"
        aria-live="polite"
      >
        {status}
      </p>
      {showControls ? (
        <nav aria-label={navLabel} className="vp-prefs-pager__nav flex items-center gap-1.5">
          {children}
        </nav>
      ) : null}
    </div>
  );
}

/** Previous / next for index-paged or cursor-paged tables (platform-wide). */
export function TablePagination(props: TablePaginationProps) {
  if (props.mode === "cursor") {
    const { labels, count, hasPrevious, hasNext, onPrevious, onNext, className, busy } = props;
    if (count === 0 && !hasPrevious && !hasNext) return null;
    const canPage = hasPrevious || hasNext;
    const status = canPage
      ? labels.statusPage.replace("{count}", String(count))
      : labels.statusCount.replace("{count}", String(count));
    return (
      <PagerShell
        className={className}
        busy={busy}
        navLabel={labels.navAria}
        status={status}
        showControls={canPage}
      >
        <PagerButton
          disabled={!hasPrevious || Boolean(busy)}
          onClick={onPrevious}
          ariaLabel={labels.previous}
        >
          <ChevronLeft className="h-4 w-4" />
          <span className="max-sm:sr-only">{labels.previous}</span>
        </PagerButton>
        <PagerButton
          disabled={!hasNext || Boolean(busy)}
          onClick={onNext}
          ariaLabel={labels.next}
        >
          <span className="max-sm:sr-only">{labels.next}</span>
          <ChevronRight className="h-4 w-4" />
        </PagerButton>
      </PagerShell>
    );
  }

  const { labels, pageIndex, pageCount, total, pageSize, onPageChange, className, busy } = props;
  if (total === 0) return null;

  const from = pageIndex * pageSize + 1;
  const to = Math.min(total, (pageIndex + 1) * pageSize);
  const canPage = pageCount > 1;
  const status = canPage
    ? `${labels.status
        .replace("{from}", String(from))
        .replace("{to}", String(to))
        .replace("{total}", String(total))} · ${labels.pageOf
        .replace("{page}", String(pageIndex + 1))
        .replace("{pages}", String(pageCount))}`
    : labels.statusCount.replace("{count}", String(total));

  return (
    <PagerShell
      className={className}
      busy={busy}
      navLabel={labels.navAria}
      status={status}
      showControls={canPage}
    >
      <PagerButton
        disabled={pageIndex <= 0 || Boolean(busy)}
        onClick={() => onPageChange(pageIndex - 1)}
        ariaLabel={labels.previous}
      >
        <ChevronLeft className="h-4 w-4" />
        <span className="max-sm:sr-only">{labels.previous}</span>
      </PagerButton>
      <PagerButton
        disabled={pageIndex >= pageCount - 1 || Boolean(busy)}
        onClick={() => onPageChange(pageIndex + 1)}
        ariaLabel={labels.next}
      >
        <span className="max-sm:sr-only">{labels.next}</span>
        <ChevronRight className="h-4 w-4" />
      </PagerButton>
    </PagerShell>
  );
}
