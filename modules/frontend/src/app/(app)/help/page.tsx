"use client";

import Image from "next/image";
import Link from "next/link";

import { ModuleTitle } from "@/components/ModuleTitle";
import { HelpText } from "@/components/help/HelpBlocks";
import { useHelpAccess, useHelpContent } from "@/content/help";
import { cardFigure } from "@/content/help/figures";
import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import { helpHref, type HelpEntry } from "@/lib/modules";
import type { GlossaryId } from "@/content/help/types";

function GuideCard({ entry }: { entry: HelpEntry }) {
  const h = useMessages().help;
  const { locale } = useLocale();
  const content = useHelpContent().modules[entry.slug];
  const figure = cardFigure(locale, entry.slug);
  return (
    <li className="flex flex-col gap-2 border-t border-line/70 pt-4">
      {figure ? (
        <Link href={helpHref(entry.slug)} className="block">
          <Image
            src={figure.src}
            alt=""
            width={1440}
            height={900}
            className="h-40 w-full object-cover object-left-top border border-line"
          />
        </Link>
      ) : null}
      <Link
        href={helpHref(entry.slug)}
        className="font-semibold text-ink hover:text-teal-deep underline-offset-2 hover:underline"
      >
        {content.title}
      </Link>
      <p className="text-sm text-ink/85 leading-relaxed flex-1">
        <HelpText text={content.summary} />
      </p>
      <p className="text-sm text-ink-muted">
        <HelpText text={content.audience} />
      </p>
      {entry.href ? (
        <Link href={entry.href} className="text-sm text-teal underline underline-offset-2 self-start">
          {h.openModule.replace("{module}", content.title)}
        </Link>
      ) : null}
    </li>
  );
}

export default function HelpIndexPage() {
  const h = useMessages().help;
  const content = useHelpContent();
  const { visibleEntries, glossaryVisible } = useHelpAccess();
  const start = visibleEntries.filter((entry) => entry.href === null);
  const modules = visibleEntries.filter((entry) => entry.href !== null);
  const glossaryCount = (Object.keys(content.glossary) as GlossaryId[]).filter((id) =>
    glossaryVisible(id),
  ).length;

  return (
    <div className="space-y-8 w-full min-w-0 max-w-6xl">
      <header>
        <ModuleTitle title={h.title} helpSlug="getting-started" />
        <p className="text-ink-muted mt-1.5 leading-relaxed max-w-2xl">{h.subtitle}</p>
      </header>

      <section aria-labelledby="help-start" className="space-y-3">
        <h3 id="help-start" className="text-lg font-semibold tracking-tight">{h.startHeading}</h3>
        <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {start.map((entry) => (
            <GuideCard key={entry.slug} entry={entry} />
          ))}
        </ul>
      </section>

      <section aria-labelledby="help-modules" className="space-y-3">
        <div>
          <h3 id="help-modules" className="text-lg font-semibold tracking-tight">{h.modulesHeading}</h3>
          <p className="text-sm text-ink-muted mt-1 max-w-3xl">{h.modulesHelp}</p>
        </div>
        <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {modules.map((entry) => (
            <GuideCard key={entry.slug} entry={entry} />
          ))}
        </ul>
      </section>

      <section aria-labelledby="help-reference" className="space-y-3">
        <h3 id="help-reference" className="text-lg font-semibold tracking-tight">{h.referenceHeading}</h3>
        <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          <li className="flex flex-col gap-2 border-t border-line/70 pt-4">
            <Link
              href="/help/glossary"
              className="font-semibold text-ink hover:text-teal-deep underline-offset-2 hover:underline"
            >
              {h.glossaryTitle}
            </Link>
            <p className="text-sm text-ink/85 leading-relaxed">{h.glossarySubtitle}</p>
            <p className="text-sm text-ink-muted">
              {h.glossaryCount.replace("{count}", String(glossaryCount))}
            </p>
          </li>
        </ul>
      </section>
    </div>
  );
}
