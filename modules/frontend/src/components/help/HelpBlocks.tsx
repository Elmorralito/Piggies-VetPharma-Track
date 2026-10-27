"use client";

import { Fragment } from "react";
import Image from "next/image";

import type { ManualFigure } from "@/content/help/figures";
import type { HelpBlock } from "@/content/help/types";
import { useMessages } from "@/i18n/LocaleProvider";

const INLINE_TOKEN = /(`[^`]+`|\*\*[^*]+\*\*)/;

/** Renders `backtick` spans as on-screen labels / codes and **double-star** spans as bold. */
export function HelpText({ text }: { text: string }) {
  const parts = text.split(INLINE_TOKEN);
  return (
    <>
      {parts.map((part, index) => {
        if (part.startsWith("`") && part.endsWith("`") && part.length > 1) {
          return (
            <code
              key={index}
              className="code rounded-sm border border-line/70 bg-surface-sunken px-1 py-px text-[0.85em] text-ink"
            >
              {part.slice(1, -1)}
            </code>
          );
        }
        if (part.startsWith("**") && part.endsWith("**") && part.length > 3) {
          return (
            <strong key={index} className="font-semibold text-ink">
              {part.slice(2, -2)}
            </strong>
          );
        }
        return <Fragment key={index}>{part}</Fragment>;
      })}
    </>
  );
}

/**
 * Shows the screenshot that matches the reader's own window width: a phone-width
 * capture below the app's `lg` breakpoint, the desktop capture from `lg` up. Both
 * are the same screen, captured at the width where the app's layout actually
 * changes, so the picture always matches what the reader sees on their device.
 */
export function HelpFigure({ figure }: { figure: ManualFigure }) {
  return (
    <figure className="max-w-4xl space-y-2">
      <Image
        src={figure.mobileSrc}
        alt={figure.alt}
        width={390}
        height={844}
        className="block h-auto w-full max-w-xs border border-line bg-surface-raised lg:hidden"
      />
      <Image
        src={figure.src}
        alt={figure.alt}
        width={1440}
        height={900}
        className="hidden h-auto w-full border border-line bg-surface-raised lg:block"
      />
      <figcaption className="text-sm leading-relaxed text-ink-muted">
        <HelpText text={figure.caption} />
      </figcaption>
    </figure>
  );
}

const NOTE_STYLES = {
  note: "border-teal/40 bg-teal-soft/40",
  tip: "border-ok/40 bg-ok-soft/50",
  warn: "border-warn/50 bg-warn-soft/70",
} as const;

function HelpBlockView({ block }: { block: HelpBlock }) {
  const h = useMessages().help;
  switch (block.kind) {
    case "p":
      return (
        <p className="text-sm leading-relaxed text-ink/90 max-w-3xl">
          <HelpText text={block.text} />
        </p>
      );
    case "subheading":
      return (
        <h4 className="text-sm font-semibold text-ink pt-1">
          <HelpText text={block.text} />
        </h4>
      );
    case "steps":
      return (
        <ol className="list-decimal space-y-1.5 pl-5 text-sm leading-relaxed text-ink/90 max-w-3xl marker:font-semibold marker:text-teal-deep">
          {block.items.map((item, index) => (
            <li key={index} className="pl-1">
              <HelpText text={item} />
            </li>
          ))}
        </ol>
      );
    case "list":
      return (
        <ul className="list-disc space-y-1.5 pl-5 text-sm leading-relaxed text-ink/90 max-w-3xl marker:text-teal">
          {block.items.map((item, index) => (
            <li key={index} className="pl-1">
              <HelpText text={item} />
            </li>
          ))}
        </ul>
      );
    case "note": {
      const label = block.tone === "warn" ? h.warnLabel : block.tone === "tip" ? h.tipLabel : h.noteLabel;
      return (
        <div className={`rounded border px-3.5 py-2.5 text-sm leading-relaxed max-w-3xl ${NOTE_STYLES[block.tone]}`}>
          <span className="font-semibold">{label}: </span>
          <HelpText text={block.text} />
        </div>
      );
    }
    case "fields":
      return (
        <div className="vp-list overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-left text-ink-muted bg-surface-sunken/60">
              <tr>
                <th scope="col" className="px-3 py-2 font-medium w-1/3">{h.fieldColumn}</th>
                <th scope="col" className="px-3 py-2 font-medium">{h.descriptionColumn}</th>
              </tr>
            </thead>
            <tbody>
              {block.rows.map((row) => (
                <tr key={row.name} className="border-t border-line align-top">
                  <td className="px-3 py-2">
                    <span className="font-medium">
                      <HelpText text={row.name} />
                    </span>
                    <span
                      className={`ml-1.5 text-[11px] uppercase tracking-wide ${
                        row.required ? "text-block" : "text-ink-muted"
                      }`}
                    >
                      {row.required ? h.fieldRequired : h.fieldOptional}
                    </span>
                  </td>
                  <td className="px-3 py-2 leading-relaxed">
                    <HelpText text={row.text} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
    case "statuses":
      return (
        <div className="vp-list overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-left text-ink-muted bg-surface-sunken/60">
              <tr>
                <th scope="col" className="px-3 py-2 font-medium w-1/4">{h.statusColumn}</th>
                <th scope="col" className="px-3 py-2 font-medium">{h.meaningColumn}</th>
              </tr>
            </thead>
            <tbody>
              {block.rows.map((row) => (
                <tr key={row.status} className="border-t border-line align-top">
                  <td className="px-3 py-2">
                    <code className="code text-xs">{row.status}</code>
                  </td>
                  <td className="px-3 py-2 leading-relaxed">
                    <HelpText text={row.text} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
    case "errors":
      return (
        <div className="vp-list overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-left text-ink-muted bg-surface-sunken/60">
              <tr>
                <th scope="col" className="px-3 py-2 font-medium">{h.errorCodeColumn}</th>
                <th scope="col" className="px-3 py-2 font-medium">{h.errorMeaningColumn}</th>
                <th scope="col" className="px-3 py-2 font-medium">{h.errorFixColumn}</th>
              </tr>
            </thead>
            <tbody>
              {block.rows.map((row) => (
                <tr key={row.code} className="border-t border-line align-top">
                  <td className="px-3 py-2">
                    <code className="code text-xs text-block break-all">{row.code}</code>
                  </td>
                  <td className="px-3 py-2 leading-relaxed">
                    <HelpText text={row.meaning} />
                  </td>
                  <td className="px-3 py-2 leading-relaxed">
                    <HelpText text={row.fix} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
  }
}

export function HelpBlocks({ blocks }: { blocks: readonly HelpBlock[] }) {
  return (
    <div className="space-y-3">
      {blocks.map((block, index) => (
        <HelpBlockView key={index} block={block} />
      ))}
    </div>
  );
}
