"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";

import {
  DEFAULT_LOCALE,
  LOCALE_STORAGE_KEY,
  type Locale,
  isLocale,
  resolveLocale,
} from "@/i18n/locales";
import { en_US, type MessageCatalog } from "@/i18n/messages/en_US";
import { es_LATAM } from "@/i18n/messages/es_LATAM";

const catalogs: Record<Locale, MessageCatalog> = {
  en_US,
  es_LATAM,
};

let activeMessages: MessageCatalog = en_US;
let activeLocale: Locale = DEFAULT_LOCALE;

export function getActiveMessages(): MessageCatalog {
  return activeMessages;
}

export function getActiveLocale(): Locale {
  return activeLocale;
}

type LocaleContextValue = {
  locale: Locale;
  messages: MessageCatalog;
  setLocale: (locale: Locale) => void;
  /** Apply tenant default only when the user has no personal preference stored. */
  applyTenantDefaultLocale: (locale: Locale) => void;
};

const LocaleContext = createContext<LocaleContextValue>({
  locale: DEFAULT_LOCALE,
  messages: en_US,
  setLocale: () => undefined,
  applyTenantDefaultLocale: () => undefined,
});

export function LocaleProvider({ children }: { children: React.ReactNode }) {
  const [locale, setLocaleState] = useState<Locale>(DEFAULT_LOCALE);

  useEffect(() => {
    const resolved = resolveLocale(window.localStorage.getItem(LOCALE_STORAGE_KEY));
    setLocaleState(resolved);
    activeLocale = resolved;
    activeMessages = catalogs[resolved];
  }, []);

  useEffect(() => {
    document.documentElement.lang = locale === "es_LATAM" ? "es" : "en";
    activeLocale = locale;
    activeMessages = catalogs[locale];
  }, [locale]);

  const setLocale = useCallback((next: Locale) => {
    setLocaleState(next);
    window.localStorage.setItem(LOCALE_STORAGE_KEY, next);
  }, []);

  const applyTenantDefaultLocale = useCallback((next: Locale) => {
    const stored = window.localStorage.getItem(LOCALE_STORAGE_KEY);
    if (stored && isLocale(stored)) return;
    setLocaleState(next);
  }, []);

  const value = useMemo(
    () => ({
      locale,
      messages: catalogs[locale],
      setLocale,
      applyTenantDefaultLocale,
    }),
    [locale, setLocale, applyTenantDefaultLocale],
  );

  return <LocaleContext.Provider value={value}>{children}</LocaleContext.Provider>;
}

export function useLocale() {
  return useContext(LocaleContext);
}

export function useMessages(): MessageCatalog {
  return useContext(LocaleContext).messages;
}
