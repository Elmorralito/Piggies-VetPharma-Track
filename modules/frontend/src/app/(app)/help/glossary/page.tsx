"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";

import { HelpText } from "@/components/help/HelpBlocks";
import { foldText, useHelpAccess, useHelpContent } from "@/content/help";
import type { GlossaryId } from "@/content/help/types";
import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import { helpHref } from "@/lib/modules";

export default function HelpGlossaryPage() {
  const h = useMessages().help;
  const { locale } = useLocale();
  const content = useHelpContent();
  const { decide, glossaryVisible } = useHelpAccess();
  const [filter, setFilter] = useState("");

  const terms = useMemo(() => {
    const collator = new Intl.Collator(locale === "es_LATAM" ? "es" : "en", { sensitivity: "base" });
    return (Object.keys(content.glossary) as GlossaryId[])
      .filter((id) => glossaryVisible(id))
      .map((id) => ({ id, ...content.glossary[id] }))
      .sort((a, b) => collator.compare(a.term, b.term));
  }, [content, glossaryVisible, locale]);

  const needle = foldText(filter.trim());
  const shown = needle
    ? terms.filter((term) => foldText(`${term.term} ${term.definition} ${term.example ?? ""}`).includes(needle))
    : terms;

  useEffect(() => {
    const id = decodeURIComponent(window.location.hash.slice(1));
    if (id) document.getElementById(id)?.scrollIntoView({ block: "start" });
  }, []);

  return (
    <div className="w-full min-w-0 max-w-4xl space-y-6">
      <header className="space-y-2">
        <p className="text-sm">
          <Link href="/help" className="underline text-teal">
            {h.title}
          </Link>
          <span className="text-ink-muted"> / </span>
          <span className="text-ink-muted">{h.glossaryTitle}</span>
        </p>
        <h2 className="text-3xl font-bold tracking-tight">{h.glossaryTitle}</h2>
        <p className="text-ink-muted leading-relaxed max-w-3xl">{h.glossarySubtitle}</p>
      </header>

      <div className="vp-panel space-y-2">
        <label className="block space-y-1.5">
          <span className="text-sm font-medium">{h.glossaryFilterLabel}</span>
          <input
            type="search"
            value={filter}
            onChange={(event) => setFilter(event.target.value)}
            placeholder={h.glossaryFilterPlaceholder}
            className="w-full border border-line px-2.5 py-2"
          />
        </label>
        <p className="text-xs text-ink-muted" aria-live="polite">
          {h.glossaryCount.replace("{count}", String(shown.length))}
        </p>
      </div>

      {shown.length === 0 ? (
        <p className="text-sm text-ink-muted">{h.glossaryNoMatch}</p>
      ) : (
        <dl className="vp-list divide-y divide-line">
          {shown.map((term) => {
            const usedIn = term.modules.filter((slug) => decide(slug) === "allowed");
            return (
              <div key={term.id} id={term.id} className="vp-help-section scroll-mt-24 px-4 py-3.5 space-y-1.5">
                <dt className="font-semibold text-ink">
                  <a href={`#${term.id}`} className="hover:text-teal-deep">
                    {term.term}
                  </a>
                </dt>
                <dd className="text-sm leading-relaxed text-ink/90">
                  <HelpText text={term.definition} />
                </dd>
                {term.example ? (
                  <dd className="text-sm text-ink-muted">
                    <span className="font-medium">{h.glossaryExample}: </span>
                    <HelpText text={term.example} />
                  </dd>
                ) : null}
                {usedIn.length > 0 ? (
                  <dd className="text-xs text-ink-muted flex flex-wrap items-center gap-1.5">
                    <span>{h.glossaryUsedIn}:</span>
                    {usedIn.map((slug) => (
                      <Link
                        key={slug}
                        href={helpHref(slug)}
                        className="border border-line bg-surface-raised px-1.5 py-px text-ink hover:bg-teal-soft/70"
                      >
                        {content.modules[slug].title}
                      </Link>
                    ))}
                  </dd>
                ) : null}
              </div>
            );
          })}
        </dl>
      )}
    </div>
  );
}
