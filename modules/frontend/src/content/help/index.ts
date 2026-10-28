"use client";

import { useCallback, useMemo } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { useLocale } from "@/i18n/LocaleProvider";
import type { Locale } from "@/i18n/locales";
import {
  HELP_ENTRIES,
  helpEntry,
  moduleAccessDecision,
  type AccessDecision,
  type HelpEntry,
  type HelpSlug,
} from "@/lib/modules";

import { help_en } from "./en_US";
import { help_es } from "./es_LATAM";
import type { GlossaryId, HelpContent, HelpModuleContent, HelpSection } from "./types";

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
  const content = useHelpContent();
  const decide = useCallback(
    (slug: string): HelpAccess => {
      const entry = helpEntry(slug);
      if (!entry) return "missing";
      return moduleAccessDecision(entry.access, auth, settings);
    },
    [auth, settings],
  );
  const sectionAllowed = useCallback(
    (section: HelpSection<string>): boolean => {
      if (!section.access) return true;
      return moduleAccessDecision(section.access, auth, settings) === "allowed";
    },
    [auth, settings],
  );
  const visibleEntries: HelpEntry[] = useMemo(
    () => HELP_ENTRIES.filter((entry) => decide(entry.slug) === "allowed"),
    [decide],
  );
  const visibleSlugs = useMemo(
    () => new Set(visibleEntries.map((entry) => entry.slug)),
    [visibleEntries],
  );
  const visibleSections = useCallback(
    <S extends HelpSlug>(slug: S): HelpModuleContent<S>["sections"] => {
      const guide = content.modules[slug];
      return guide.sections.filter((section) => sectionAllowed(section));
    },
    [content.modules, sectionAllowed],
  );
  const glossaryVisible = useCallback(
    (termId: GlossaryId): boolean => {
      const term = content.glossary[termId];
      if (!term) return false;
      return term.modules.some((slug) => visibleSlugs.has(slug));
    },
    [content.glossary, visibleSlugs],
  );
  return { decide, sectionAllowed, visibleEntries, visibleSlugs, visibleSections, glossaryVisible };
}

/** Case- and accent-insensitive comparison key for filtering. */
export function foldText(value: string): string {
  return value
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();
}
