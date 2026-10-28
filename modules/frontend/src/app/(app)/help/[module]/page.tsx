"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect } from "react";

import { ErrorPanel } from "@/components/ErrorPanel";
import { HelpBlocks, HelpFigure, HelpText } from "@/components/help/HelpBlocks";
import { useHelpAccess, useHelpContent } from "@/content/help";
import { guideFigures } from "@/content/help/figures";
import type { HelpModuleContent } from "@/content/help/types";
import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import { helpEntry, helpHref, type HelpSlug } from "@/lib/modules";

/** Direct loads arrive before the workbench renders, so the browser cannot scroll to the hash on its own. */
function useScrollToHash(ready: boolean) {
  useEffect(() => {
    if (!ready) return;
    function scroll() {
      const id = decodeURIComponent(window.location.hash.slice(1));
      if (!id) return;
      document.getElementById(id)?.scrollIntoView({ block: "start" });
    }
    scroll();
    window.addEventListener("hashchange", scroll);
    return () => window.removeEventListener("hashchange", scroll);
  }, [ready]);
}

export default function HelpModulePage() {
  const h = useMessages().help;
  const { locale } = useLocale();
  const content = useHelpContent();
  const { decide, visibleEntries, visibleSections, glossaryVisible } = useHelpAccess();
  const params = useParams<{ module: string }>();
  const slug = params.module ?? "";
  const access = decide(slug);
  useScrollToHash(access === "allowed");

  if (access !== "allowed") {
    const panel =
      access === "missing"
        ? { title: h.notFoundTitle, guidance: h.notFoundGuidance }
        : access === "disabled"
          ? { title: h.disabledTitle, guidance: h.disabledGuidance }
          : { title: h.forbiddenTitle, guidance: h.forbiddenGuidance };
    return (
      <div className="max-w-xl space-y-4">
        <ErrorPanel title={panel.title} guidance={panel.guidance} />
        <Link href="/help" className="text-sm text-teal underline underline-offset-2">
          {h.allGuides}
        </Link>
      </div>
    );
  }

  const entry = helpEntry(slug)!;
  const guide = content.modules[entry.slug] as HelpModuleContent<HelpSlug>;
  const sections = visibleSections(entry.slug);
  const position = visibleEntries.findIndex((item) => item.slug === entry.slug);
  const previous = position > 0 ? visibleEntries[position - 1] : null;
  const next = position >= 0 && position < visibleEntries.length - 1 ? visibleEntries[position + 1] : null;
  const related = guide.related.filter((relatedSlug) => decide(relatedSlug) === "allowed");
  const terms = guide.terms.filter((termId) => glossaryVisible(termId));

  return (
    <div className="w-full min-w-0 max-w-6xl space-y-6">
      <header className="space-y-2">
        <p className="text-sm">
          <Link href="/help" className="underline text-teal">
            {h.title}
          </Link>
          <span className="text-ink-muted"> / </span>
          <span className="text-ink-muted">{guide.title}</span>
        </p>
        <h2 className="text-3xl font-bold tracking-tight">{guide.title}</h2>
        <p className="text-ink-muted leading-relaxed max-w-3xl">
          <HelpText text={guide.summary} />
        </p>
        <p className="text-sm text-ink/80">
          <HelpText text={guide.audience} />
        </p>
        {entry.href ? (
          <Link
            href={entry.href}
            className="inline-block text-sm font-medium text-teal-deep underline underline-offset-2"
          >
            {h.openModule.replace("{module}", guide.title)} →
          </Link>
        ) : null}
        <div className="space-y-5 pt-2">
          {guideFigures(locale, entry.slug).map((figure) => (
            <HelpFigure key={figure.src} figure={figure} />
          ))}
        </div>
      </header>

      <div className="grid gap-6 lg:grid-cols-[14rem_minmax(0,1fr)] lg:items-start">
        <nav aria-label={h.onThisPage} className="vp-panel py-3 lg:sticky lg:top-20">
          <p className="text-xs uppercase tracking-wide text-ink-muted mb-2">{h.onThisPage}</p>
          <ol className="space-y-1 text-sm">
            {sections.map((section) => (
              <li key={section.id}>
                <a href={`#${section.id}`} className="block rounded-sm px-1.5 py-1 text-ink/85 hover:bg-teal-soft/70 hover:text-ink">
                  {section.title}
                </a>
              </li>
            ))}
          </ol>
        </nav>

        <div className="space-y-8 min-w-0">
          {sections.map((section) => (
            <section
              key={section.id}
              id={section.id}
              aria-labelledby={`${section.id}-heading`}
              className="vp-help-section scroll-mt-24 space-y-3"
            >
              <h3 id={`${section.id}-heading`} className="text-xl font-semibold tracking-tight">
                <a href={`#${section.id}`} className="hover:text-teal-deep">
                  {section.title}
                </a>
              </h3>
              <HelpBlocks blocks={section.blocks} />
            </section>
          ))}

          <footer className="space-y-5 border-t border-line pt-5">
            {related.length > 0 ? (
              <div className="space-y-2">
                <p className="text-sm font-semibold">{h.relatedGuides}</p>
                <ul className="flex flex-wrap gap-2">
                  {related.map((relatedSlug) => (
                    <li key={relatedSlug}>
                      <Link
                        href={helpHref(relatedSlug)}
                        className="inline-flex border border-line bg-surface-raised px-2.5 py-1 text-sm hover:bg-teal-soft/70"
                      >
                        {content.modules[relatedSlug].title}
                      </Link>
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}

            {terms.length > 0 ? (
              <div className="space-y-2">
                <p className="text-sm font-semibold">{h.relatedTerms}</p>
                <ul className="flex flex-wrap gap-2">
                  {terms.map((termId) => (
                    <li key={termId}>
                      <Link
                        href={`/help/glossary#${termId}`}
                        className="inline-flex border border-line/80 bg-surface-sunken/60 px-2 py-0.5 text-xs hover:bg-teal-soft/70"
                      >
                        {content.glossary[termId].term}
                      </Link>
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}

            <nav aria-label={h.allGuides} className="flex flex-wrap items-center justify-between gap-3 text-sm">
              {previous ? (
                <Link href={helpHref(previous.slug)} className="underline text-teal">
                  ← {h.previous}: {content.modules[previous.slug].title}
                </Link>
              ) : (
                <span />
              )}
              <Link href="/help" className="underline text-ink-muted hover:text-ink">
                {h.allGuides}
              </Link>
              {next ? (
                <Link href={helpHref(next.slug)} className="underline text-teal">
                  {h.next}: {content.modules[next.slug].title} →
                </Link>
              ) : (
                <span />
              )}
            </nav>
          </footer>
        </div>
      </div>
    </div>
  );
}
