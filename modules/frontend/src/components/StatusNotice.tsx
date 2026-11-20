"use client";

import Link from "next/link";

import { useFocusAlert } from "@/lib/useFocusAlert";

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

/** Operate callout for non-error feedback — matches ErrorPanel weight, not color-only text. */
export function StatusNotice({ notice }: Props) {
  const tone = notice.tone ?? "ok";
  const isWarn = tone === "warn";
  const rootRef = useFocusAlert(true, `${tone}:${notice.text}:${notice.actionHref ?? ""}`);

  return (
    <div
      ref={rootRef}
      tabIndex={-1}
      role={isWarn ? "alert" : "status"}
      aria-live={isWarn ? "assertive" : "polite"}
      className={`vp-status-notice vp-status-notice--${tone} outline-none focus-visible:ring-2 focus-visible:ring-teal/50 focus-visible:ring-offset-2`}
    >
      <p className="text-sm font-medium leading-relaxed text-pretty">{notice.text}</p>
      {notice.actionHref && notice.actionLabel ? (
        <p className="mt-2 text-sm">
          <Link
            href={notice.actionHref}
            className="font-semibold underline underline-offset-2 hover:opacity-90"
          >
            {notice.actionLabel}
          </Link>
        </p>
      ) : null}
    </div>
  );
}

export function statusNotice(
  text: string,
  extras?: Omit<StatusNoticeModel, "text">,
): StatusNoticeModel {
  return { text, tone: "ok", ...extras };
}
