"use client";

import { useState } from "react";

import { useMessages } from "@/i18n/LocaleProvider";
import { formatApiError } from "@/lib/api";
import { type CustomCodeEntity, saveCustomCode } from "@/lib/customCodes";

type Props = {
  entity: CustomCodeEntity;
  entityId: string;
  value: string | undefined;
  /** Hide the save control for read-only viewers. */
  canEdit?: boolean;
  onSaved: () => void | Promise<void>;
};

/** Inline editor for one entity's custom code. The internal ID is never touched. */
export function CustomCodeEditor({ entity, entityId, value, canEdit = true, onSaved }: Props) {
  const t = useMessages();
  const c = t.common;
  const [draft, setDraft] = useState(value ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const dirty = draft.trim() !== (value ?? "");

  if (!canEdit) return <span className="code">{value || "—"}</span>;

  return (
    <form
      className="space-y-1"
      onSubmit={(event) => {
        event.preventDefault();
        void (async () => {
          setBusy(true);
          setError(null);
          try {
            await saveCustomCode(entity, entityId, draft);
            await onSaved();
          } catch (err) {
            setError(formatApiError(err).guidance);
          } finally {
            setBusy(false);
          }
        })();
      }}
    >
      <div className="flex items-center gap-2">
        <input
          aria-label={c.customCode}
          value={draft}
          maxLength={64}
          autoComplete="off"
          spellCheck={false}
          placeholder={c.customCodePlaceholder}
          onChange={(event) => setDraft(event.target.value)}
          className="vp-input min-h-9 min-w-0 flex-1 px-2.5 py-1.5 text-sm"
        />
        <button
          type="submit"
          disabled={busy || !dirty}
          className="min-h-9 border border-line px-3 text-sm disabled:opacity-40"
        >
          {c.save}
        </button>
      </div>
      {error ? <p className="text-xs text-block">{error}</p> : null}
    </form>
  );
}
