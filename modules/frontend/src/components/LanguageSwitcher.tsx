"use client";

import { enabledLanguages } from "@/data/reference";
import {
  LANGUAGE_TO_LOCALE,
  LOCALE_LABELS,
  LOCALE_TO_LANGUAGE,
  type Locale,
} from "@/i18n/locales";
import { useLocale } from "@/i18n/LocaleProvider";

type Props = {
  className?: string;
  /** Icon-rail mode: short code control that fits the collapsed nav width. */
  compact?: boolean;
};

export function LanguageSwitcher({ className, compact = false }: Props) {
  const { locale, setLocale, messages } = useLocale();
  const shortCode = LOCALE_TO_LANGUAGE[locale].toUpperCase();

  if (compact) {
    return (
      <label
        className={`relative inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-sm border border-line bg-surface-raised/60 text-xs font-medium text-ink hover:bg-teal-soft/70 transition-colors ${className ?? ""}`}
        title={`${messages.language}: ${LOCALE_LABELS[locale]}`}
      >
        <span className="pointer-events-none select-none" aria-hidden>
          {shortCode}
        </span>
        <select
          value={locale}
          onChange={(event) => setLocale(event.target.value as Locale)}
          className="absolute inset-0 cursor-pointer opacity-0"
          aria-label={messages.language}
        >
          {enabledLanguages.map((lang) => {
            const code = LANGUAGE_TO_LOCALE[lang.code as "en" | "es"];
            if (!code) return null;
            return (
              <option key={lang.code} value={code}>
                {LOCALE_LABELS[code]}
              </option>
            );
          })}
        </select>
      </label>
    );
  }

  return (
    <label className={`flex flex-col gap-1.5 text-xs text-ink-muted ${className ?? ""}`}>
      <span className="tracking-wide">{messages.language}</span>
      <select
        value={locale}
        onChange={(event) => setLocale(event.target.value as Locale)}
        className="vp-input border border-line bg-surface-raised px-2.5 py-1.5 text-sm text-ink rounded-sm"
        aria-label={messages.language}
      >
        {enabledLanguages.map((lang) => {
          const code = LANGUAGE_TO_LOCALE[lang.code as "en" | "es"];
          if (!code) return null;
          const label =
            lang.native_name && lang.native_name !== lang.name
              ? `${lang.native_name} (${LOCALE_LABELS[code]})`
              : LOCALE_LABELS[code];
          return (
            <option key={lang.code} value={code}>
              {label}
            </option>
          );
        })}
      </select>
      <span className="sr-only">{LOCALE_TO_LANGUAGE[locale]}</span>
    </label>
  );
}
