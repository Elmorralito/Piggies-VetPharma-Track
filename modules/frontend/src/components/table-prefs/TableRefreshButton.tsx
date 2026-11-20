"use client";

type TableRefreshButtonProps = {
  label: string;
  busyLabel?: string;
  busy?: boolean;
  disabled?: boolean;
  onClick: () => void;
  className?: string;
};

function RefreshIcon({ className, spinning }: { className?: string; spinning?: boolean }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={`${className ?? ""} ${spinning ? "vp-refresh-spin" : ""}`}
      aria-hidden
    >
      <path d="M21 12a9 9 0 0 0-9-9 9.75 9.75 0 0 0-6.74 2.74L3 8" />
      <path d="M3 3v5h5" />
      <path d="M3 12a9 9 0 0 0 9 9 9.75 9.75 0 0 0 6.74-2.74L21 16" />
      <path d="M16 16h5v5" />
    </svg>
  );
}

/** Square icon control that matches ``TablePrefsControl`` chrome for list refresh. */
export function TableRefreshButton({
  label,
  busyLabel,
  busy = false,
  disabled = false,
  onClick,
  className,
}: TableRefreshButtonProps) {
  const title = busy && busyLabel ? busyLabel : label;
  return (
    <button
      type="button"
      className={`inline-flex h-9 w-9 items-center justify-center rounded-sm border border-line/80 bg-surface-raised/70 text-ink transition-colors hover:bg-teal-soft/70 disabled:pointer-events-none disabled:opacity-40 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal ${className ?? ""}`}
      aria-label={title}
      title={title}
      aria-busy={busy || undefined}
      disabled={disabled || busy}
      onClick={onClick}
    >
      <RefreshIcon className="h-4 w-4" spinning={busy} />
    </button>
  );
}
