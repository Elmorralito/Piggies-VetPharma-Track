"use client";

import type { ReactNode } from "react";

import { HelpLink } from "@/components/help/HelpLink";
import { useMessages } from "@/i18n/LocaleProvider";
import type { HelpAnchor, HelpSlug } from "@/lib/modules";

type Props<S extends HelpSlug> = {
  title: ReactNode;
  helpSlug: S;
  helpAnchor?: HelpAnchor<S>;
  /** Module name used in the help control's accessible label when ``title`` is not plain text. */
  helpName?: string;
  className?: string;
  headingClassName?: string;
};

/** Page heading with the "?" control beside it, linking to the module's manual page. */
export function ModuleTitle<S extends HelpSlug>({
  title,
  helpSlug,
  helpAnchor,
  helpName,
  className = "",
  headingClassName = "text-3xl font-bold tracking-tight",
}: Props<S>) {
  const t = useMessages();
  const name = helpName ?? (typeof title === "string" ? title : t.help.title);
  return (
    <div className={`flex items-center gap-2.5 min-w-0 ${className}`}>
      <h2 className={`min-w-0 ${headingClassName}`}>{title}</h2>
      <HelpLink
        slug={helpSlug}
        anchor={helpAnchor}
        label={t.help.openManualFor.replace("{module}", name)}
      />
    </div>
  );
}
