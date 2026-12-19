"use client";

import { FocusAlert as PapitaFocusAlert, StatusNotice as PapitaStatusNotice } from "@papita/ui";
import Link from "next/link";

export type StatusNoticeTone = "ok" | "info" | "warn";

export type StatusNoticeModel = {
  text: string;
  tone?: StatusNoticeTone;
  actionHref?: string;
  actionLabel?: string;
};

type Props = {
  notice: StatusNoticeModel;
};

/** Operate callout for non-error feedback backed by `@papita/ui` primitives. */
export function StatusNotice({ notice }: Props) {
  const tone = notice.tone ?? "ok";
  const focusKey = `${tone}:${notice.text}:${notice.actionHref ?? ""}`;
  const action =
    notice.actionHref && notice.actionLabel ? (
      <Link
        href={notice.actionHref}
        className="font-semibold underline underline-offset-2 hover:opacity-90"
      >
        {notice.actionLabel}
      </Link>
    ) : null;

  if (tone === "warn") {
    return (
      <PapitaFocusAlert
        tone="warn"
        focusKey={focusKey}
        className="vp-status-notice vp-status-notice--warn"
      >
        <p className="text-sm font-medium leading-relaxed text-pretty">{notice.text}</p>
        {action ? <p className="mt-2 text-sm">{action}</p> : null}
      </PapitaFocusAlert>
    );
  }

  return (
    <PapitaStatusNotice
      tone={tone}
      actions={action}
      className={`vp-status-notice vp-status-notice--${tone}`}
    >
      <p className="text-sm font-medium leading-relaxed text-pretty">{notice.text}</p>
    </PapitaStatusNotice>
  );
}

export function statusNotice(
  text: string,
  extras?: Omit<StatusNoticeModel, "text">,
): StatusNoticeModel {
  return { text, tone: "ok", ...extras };
}
