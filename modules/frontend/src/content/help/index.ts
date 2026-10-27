"use client";

import { useCallback } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { useLocale } from "@/i18n/LocaleProvider";
import type { Locale } from "@/i18n/locales";
import {
  HELP_ENTRIES,
  helpEntry,
  moduleAccessDecision,
  type AccessDecision,
  type HelpEntry,
} from "@/lib/modules";

import { help_en } from "./en_US";
import { help_es } from "./es_LATAM";
import type { HelpContent } from "./types";

const CONTENT: Record<Locale, HelpContent> = {
  en_US: help_en,
  es_LATAM: help_es,
};

export function useHelpContent(): HelpContent {
  return CONTENT[useLocale().locale];
}

export type HelpAccess = AccessDecision | "missing";

/** Manual visibility mirrors the sidebar: same roles, permissions, and tenant module switches. */
export function useHelpAccess() {
  const { auth, settings } = useSelectedBin();
  const decide = useCallback(
    (slug: string): HelpAccess => {
      const entry = helpEntry(slug);
      if (!entry) return "missing";
      return moduleAccessDecision(entry.access, auth, settings);
    },
    [auth, settings],
  );
  const visibleEntries: HelpEntry[] = HELP_ENTRIES.filter((entry) => decide(entry.slug) === "allowed");
  return { decide, visibleEntries };
}

/** Case- and accent-insensitive comparison key for filtering. */
export function foldText(value: string): string {
  return value
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();
}
