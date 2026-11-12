"use client";

import { useId, useMemo } from "react";

import { useHelpContent } from "@/content/help";
import type { HelpSlug } from "@/lib/modules";
import { useMessages } from "@/i18n/LocaleProvider";

type Props = {
  /** Manual page that owns the KPI definition. */
  slug: HelpSlug;
  /** Section id under that page (e.g. `kpis`). */
  sectionId: string;
  /** Field `name` in a `fields` block — must match the help copy exactly. */
  fieldName: string;
  /** Localized label for the accessible name (defaults to fieldName). */
  label?: string;
};

/**
 * ⓘ control whose body is the matching user-manual field text, so the UI and
 * help center cannot drift (issue #148 / strategy AC3).
 */
export function KpiExplainer({ slug, sectionId, fieldName, label }: Props) {
  const copy = useMessages().insights;
  const help = useHelpContent();
  const panelId = useId();
  const text = useMemo(() => {
    const guide = help.modules[slug];
    if (!guide) return null;
    const section = guide.sections.find((row) => row.id === sectionId);
    if (!section) return null;
    for (const block of section.blocks) {
      if (block.kind !== "fields") continue;
      const row = block.rows.find((entry) => entry.name === fieldName);
      if (row) return row.text;
    }
    return null;
  }, [help.modules, slug, sectionId, fieldName]);

  if (!text) return null;

  const accessible = label ?? fieldName;

  return (
    <details className="inline-block align-baseline">
      <summary
        className="cursor-pointer list-none text-ink-muted hover:text-ink focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal [&::-webkit-details-marker]:hidden"
        aria-controls={panelId}
        aria-label={`${copy.explainerLabel}: ${accessible}`}
        title={copy.explainerLabel}
      >
        <span aria-hidden className="inline-flex size-4 items-center justify-center rounded-full border border-line text-[0.65rem] font-semibold leading-none">
          i
        </span>
      </summary>
      <p id={panelId} className="mt-1 max-w-xs text-pretty text-xs text-ink-muted">
        {text}
      </p>
    </details>
  );
}
