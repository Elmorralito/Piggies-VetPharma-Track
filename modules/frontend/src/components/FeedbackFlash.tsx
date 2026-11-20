"use client";

import { FocusAlert } from "@/components/FocusAlert";

type Props = {
  text: string;
  tone: "ok" | "warn" | "exists" | "error" | string;
  className?: string;
};

/** Inline save/create feedback: success stays quiet; warn/error scrolls + focuses. */
export function FeedbackFlash({ text, tone, className }: Props) {
  if (tone === "ok") {
    return (
      <p
        role="status"
        className={className ?? "text-sm font-semibold tracking-tight vp-success"}
      >
        {text}
      </p>
    );
  }
  const warnClass =
    className ??
    (tone === "error"
      ? "text-sm font-semibold tracking-tight text-block"
      : "text-sm font-semibold tracking-tight vp-warn");
  return (
    <FocusAlert focusKey={`${tone}:${text}`} className={warnClass}>
      {text}
    </FocusAlert>
  );
}
