"use client";

import { FormField } from "@/components/FormField";
import { PlusIcon } from "@/components/icons/NavIcons";
import { useMessages } from "@/i18n/LocaleProvider";
import { LOCALE_LABELS, type Locale } from "@/i18n/locales";
import {
  OVERRIDE_LOCALES,
  availableLocalesForRow,
  newLocaleNameRow,
  type LocaleNameRow,
} from "@/lib/localeNameOverrides";

type Props = {
  rows: LocaleNameRow[];
  onChange: (next: LocaleNameRow[]) => void;
  blockId: string;
  locked?: boolean;
  tenantDefaultLocale?: Locale;
  className?: string;
};

export function LocaleNameAddOns({
  rows,
  onChange,
  blockId,
  locked = false,
  tenantDefaultLocale,
  className = "sm:col-span-2",
}: Props) {
  const t = useMessages();
  const a = t.admin;
  const canAdd = rows.length < OVERRIDE_LOCALES.length;

  function valueHelp(loc: Locale | ""): string {
    if (!loc) return a.localeNameHelp;
    return tenantDefaultLocale === loc ? a.localeNameHelpTenantDefault : a.localeNameHelp;
  }

  function updateRow(key: string, patch: Partial<Pick<LocaleNameRow, "locale" | "value">>) {
    onChange(rows.map((row) => (row.key === key ? { ...row, ...patch } : row)));
  }

  return (
    <div className={`space-y-3 min-w-0 ${className}`}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <p className="text-xs text-ink-muted text-pretty leading-relaxed max-w-prose">
          {a.localeNamesHint}
        </p>
        {canAdd ? (
          <button
            type="button"
            title={a.localeNameAdd}
            aria-label={a.localeNameAdd}
            disabled={locked}
            className="inline-flex shrink-0 items-center justify-center gap-1.5 min-h-11 min-w-11 px-3 text-sm rounded-sm border border-line bg-surface-raised/70 text-ink transition-[color,background-color,border-color,transform] hover:bg-teal-soft/80 hover:border-teal/50 active:bg-teal-soft active:scale-[0.98] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal disabled:opacity-50"
            onClick={() => onChange([...rows, newLocaleNameRow()])}
          >
            <PlusIcon className="h-5 w-5" />
            <span className="sr-only sm:not-sr-only sm:inline">{a.localeNameAdd}</span>
          </button>
        ) : null}
      </div>
      {rows.length > 0 ? (
        <ul className="space-y-3 min-w-0" aria-label={a.localeNameAdd}>
          {rows.map((row) => {
            const localeOptions = availableLocalesForRow(rows, row.key);
            const selectId = `${blockId}-${row.key}-locale`;
            const valueId = `${blockId}-${row.key}-value`;
            const removeLabel = row.locale
              ? `${a.localeNameRemove}: ${LOCALE_LABELS[row.locale]}`
              : a.localeNameRemove;
            return (
              <li
                key={row.key}
                className="grid gap-3 min-w-0 sm:grid-cols-[minmax(11rem,15rem)_minmax(0,1fr)_auto] sm:items-end"
              >
                <FormField
                  label={a.localeNameSelect}
                  description={a.localeNameAddPrompt}
                  controlId={selectId}
                >
                  <select
                    id={selectId}
                    value={row.locale}
                    disabled={locked}
                    required
                    className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
                    onChange={(event) =>
                      updateRow(row.key, { locale: event.target.value as Locale | "" })
                    }
                  >
                    <option value="">{a.localeNameAddPrompt}</option>
                    {localeOptions.map((loc) => (
                      <option key={loc} value={loc}>
                        {LOCALE_LABELS[loc]}
                      </option>
                    ))}
                  </select>
                </FormField>
                <FormField
                  label={a.localeNameValue}
                  description={valueHelp(row.locale)}
                  controlId={valueId}
                >
                  <input
                    id={valueId}
                    value={row.value}
                    onChange={(event) => updateRow(row.key, { value: event.target.value })}
                    maxLength={128}
                    disabled={locked || !row.locale}
                    className="vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm"
                  />
                </FormField>
                <button
                  type="button"
                  title={removeLabel}
                  aria-label={removeLabel}
                  disabled={locked}
                  className="inline-flex shrink-0 items-center justify-center min-h-11 px-3 text-sm rounded-sm border border-line/80 bg-surface-raised/70 text-ink-muted transition-colors hover:bg-block-soft/70 hover:text-block hover:border-block/40 active:bg-block-soft focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal disabled:opacity-50 w-full sm:w-auto"
                  onClick={() => onChange(rows.filter((item) => item.key !== row.key))}
                >
                  {t.common.remove}
                </button>
              </li>
            );
          })}
        </ul>
      ) : null}
    </div>
  );
}
