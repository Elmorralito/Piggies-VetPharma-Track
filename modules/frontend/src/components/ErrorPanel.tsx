"use client";

import Link from "next/link";

type Props = {
  title: string;
  guidance: string;
  complianceHref?: boolean;
};

export function ErrorPanel({ title, guidance, complianceHref }: Props) {
  return (
    <div
      role="alert"
      className="border border-block bg-block-soft px-4 py-3 text-ink"
    >
      <p className="font-medium text-block">{title}</p>
      <p className="text-sm mt-1">{guidance}</p>
      {complianceHref ? (
        <p className="text-sm mt-2">
          <Link href="/compliance" className="underline text-teal-deep">
            Open Compliance to issue or select a VFD
          </Link>
        </p>
      ) : null}
    </div>
  );
}
