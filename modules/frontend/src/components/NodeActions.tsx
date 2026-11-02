"use client";

function PencilIcon({ className }: { className?: string }) {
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
      <path d="M12 20h9" />
      <path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z" />
    </svg>
  );
}

type Props = {
  busy: boolean;
  isActive: boolean;
  editing?: boolean;
  onEdit?: () => void;
  onDeactivate: () => void;
  onActivate: () => void;
  editLabel?: string;
  deactivateLabel: string;
  activateLabel: string;
  activeLabel: string;
  inactiveLabel: string;
};

/** Compact edit + active switch used on location tree and admin list rows. */
export function NodeActions({
  busy,
  isActive,
  editing = false,
  onEdit,
  onDeactivate,
  onActivate,
  editLabel,
  deactivateLabel,
  activateLabel,
  activeLabel,
  inactiveLabel,
}: Props) {
  const showEdit = typeof onEdit === "function" && Boolean(editLabel);
  return (
    <div className="flex flex-nowrap items-center justify-end gap-2 shrink-0">
      {showEdit ? (
        <button
          type="button"
          className={`inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-sm border text-ink transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal disabled:opacity-40 ${
            editing
              ? "border-teal bg-teal/10 text-teal-deep"
              : "border-line/80 bg-surface-raised/70 hover:bg-teal-soft/70 active:bg-teal-soft"
          }`}
          aria-expanded={editing}
          aria-label={editLabel}
          title={editLabel}
          disabled={busy}
          onClick={onEdit}
        >
          <PencilIcon className="h-4 w-4" />
        </button>
      ) : null}
      <button
        type="button"
        role="switch"
        aria-checked={isActive}
        aria-label={isActive ? deactivateLabel : activateLabel}
        title={isActive ? deactivateLabel : activateLabel}
        disabled={busy}
        onClick={() => (isActive ? onDeactivate() : onActivate())}
        className="inline-flex shrink-0 items-center gap-2 rounded-sm border border-line/80 bg-surface-raised/70 px-2 py-1.5 min-h-9 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal disabled:opacity-50"
      >
        <span
          className={`relative inline-flex h-5 w-9 shrink-0 items-center rounded-full transition-colors ${
            isActive ? "bg-teal" : "bg-line"
          }`}
          aria-hidden
        >
          <span
            className={`inline-block h-4 w-4 rounded-full bg-surface-raised shadow-sm transition-transform ${
              isActive ? "translate-x-4" : "translate-x-0.5"
            }`}
          />
        </span>
        <span className="text-xs text-ink-muted whitespace-nowrap">
          {isActive ? activeLabel : inactiveLabel}
        </span>
      </button>
    </div>
  );
}
