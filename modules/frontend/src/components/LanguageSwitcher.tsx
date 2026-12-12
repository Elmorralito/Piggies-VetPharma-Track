"use client";


import { Select } from "@/components/Select";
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
  /** Short-code control. The closed face shows EN or ES. */
  compact?: boolean;
  /** Box size for the compact control. */
  boxClass?: string;
};

function languageOption(lang: { code: string; native_name: string }) {
  const shortCode = lang.code.toUpperCase();
  const locale = LANGUAGE_TO_LOCALE[lang.code as "en" | "es"];
  const fullName = locale ? LOCALE_LABELS[locale] : lang.native_name;
  return {
    shortCode,
    fullName,
    title: `${shortCode} → ${fullName}`,
  };
}

export function LanguageSwitcher({ className, compact = false, boxClass = "h-9 w-9" }: Props) {
  const { locale, setLocale, messages } = useLocale();
  const current = enabledLanguages.find(
    (lang) => LANGUAGE_TO_LOCALE[lang.code as "en" | "es"] === locale,
  );
  const currentOption = current ? languageOption(current) : null;
  const title = currentOption
    ? `${messages.language}: ${currentOption.title}`
    : messages.language;

  if (compact) {
    return (
      <label
        className={`group relative inline-flex ${boxClass} shrink-0 items-center justify-center rounded-sm border border-line bg-surface-raised/60 text-xs font-medium text-ink hover:bg-teal-soft/70 transition-colors ${className ?? ""}`}
      >
        <span className="pointer-events-none select-none" aria-hidden>
          {currentOption?.shortCode ?? LOCALE_TO_LANGUAGE[locale].toUpperCase()}
        </span>
        {currentOption ? (
          <span
            role="tooltip"
            className="pointer-events-none absolute bottom-full left-1/2 z-30 mb-1.5 -translate-x-1/2 whitespace-nowrap rounded-sm border border-line bg-ink px-2.5 py-1.5 text-xs font-medium text-surface-raised opacity-0 shadow-[0_8px_20px_-12px_rgba(0,0,0,0.45)] transition-opacity group-hover:opacity-100 group-focus-within:opacity-100"
          >
            {currentOption.title}
          </span>
        ) : null}
        <Select
          value={locale}
          onChange={(event) => setLocale(event.target.value as Locale)}
          className="absolute inset-0 cursor-pointer opacity-0"
          aria-label={title}
        >
          {enabledLanguages.map((lang) => {
            const code = LANGUAGE_TO_LOCALE[lang.code as "en" | "es"];
            if (!code) return null;
            const option = languageOption(lang);
            return (
              <option key={lang.code} value={code} title={option.title}>
                {option.shortCode} · {option.fullName}
              </option>
            );
          })}
        </Select>
      </label>
    );
  }

  return (
    <label className={`flex flex-col gap-1.5 text-xs text-ink-muted ${className ?? ""}`}>
      <span className="tracking-wide">{messages.language}</span>
      <Select
        value={locale}
        onChange={(event) => setLocale(event.target.value as Locale)}
        className="vp-input min-h-11 border border-line bg-surface-raised px-2.5 py-1.5 text-sm text-ink rounded-sm"
        aria-label={title}
        title={title}
      >
        {enabledLanguages.map((lang) => {
          const code = LANGUAGE_TO_LOCALE[lang.code as "en" | "es"];
          if (!code) return null;
          const option = languageOption(lang);
          return (
            <option key={lang.code} value={code} title={option.title}>
              {option.shortCode}
            </option>
          );
        })}
      </Select>
    </label>
  );
}
