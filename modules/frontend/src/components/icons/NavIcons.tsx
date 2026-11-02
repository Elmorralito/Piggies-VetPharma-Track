/** Inline nav icons — stroke SVGs matching workbench weight. */

import type { ReactNode } from "react";

type IconProps = {
  className?: string;
};

function strokeIcon(paths: ReactNode, { className }: IconProps) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      aria-hidden
    >
      {paths}
    </svg>
  );
}

export function HamburgerIcon(props: IconProps) {
  return strokeIcon(
    <>
      <path d="M4 7h16" />
      <path d="M4 12h16" />
      <path d="M4 17h16" />
    </>,
    props,
  );
}

export function HomeIcon(props: IconProps) {
  return strokeIcon(
    <>
      <path d="M4 10.5 12 4l8 6.5" />
      <path d="M6.5 9.5V20h11V9.5" />
    </>,
    props,
  );
}

export function LocationsIcon(props: IconProps) {
  return strokeIcon(
    <>
      <path d="M12 21s-6-5.2-6-10a6 6 0 1 1 12 0c0 4.8-6 10-6 10Z" />
      <circle cx="12" cy="11" r="2.25" />
    </>,
    props,
  );
}

export function CatalogIcon(props: IconProps) {
  return strokeIcon(
    <>
      <path d="M5 5.5A2.5 2.5 0 0 1 7.5 3H19v16H7.5A2.5 2.5 0 0 0 5 21.5Z" />
      <path d="M5 5.5V21.5" />
      <path d="M9 8h6" />
      <path d="M9 12h6" />
    </>,
    props,
  );
}

export function SuppliersIcon(props: IconProps) {
  return strokeIcon(
    <>
      <path d="M4 20h16" />
      <path d="M6 20V9l6-4 6 4v11" />
      <path d="M10 20v-5h4v5" />
      <path d="M9 12h.01" />
      <path d="M15 12h.01" />
    </>,
    props,
  );
}

export function ConsumeIcon(props: IconProps) {
  return strokeIcon(
    <>
      <path d="M8 4v7a4 4 0 0 0 8 0V4" />
      <path d="M10 4h4" />
      <path d="M12 15v5" />
      <path d="M9 20h6" />
    </>,
    props,
  );
}

export function ProcurementIcon(props: IconProps) {
  return strokeIcon(
    <>
      <circle cx="9" cy="19" r="1.5" />
      <circle cx="17" cy="19" r="1.5" />
      <path d="M3 4h2l2.2 10.2a2 2 0 0 0 2 1.6h7.6a2 2 0 0 0 2-1.5L20 8H7" />
    </>,
    props,
  );
}

export function ReceiptIntakeIcon(props: IconProps) {
  return strokeIcon(
    <>
      <path d="M6 3.5h9l4 4v13l-2-1.5-2 1.5-2-1.5-2 1.5-2-1.5-2 1.5-1-.75V3.5Z" />
      <path d="M15 3.5v4h4" />
      <path d="M9 11h6" />
      <path d="M9 14.5h6" />
    </>,
    props,
  );
}

export function TransfersIcon(props: IconProps) {
  return strokeIcon(
    <>
      <path d="M7 8h12l-3-3" />
      <path d="M17 16H5l3 3" />
    </>,
    props,
  );
}

export function LedgerIcon(props: IconProps) {
  return strokeIcon(
    <>
      <rect x="5" y="3.5" width="14" height="17" rx="1.5" />
      <path d="M9 8h6" />
      <path d="M9 12h6" />
      <path d="M9 16h4" />
    </>,
    props,
  );
}

export function ReplenishmentIcon(props: IconProps) {
  return strokeIcon(
    <>
      <path d="M4 12a8 8 0 0 1 13.5-5.8" />
      <path d="M18 4v4h-4" />
      <path d="M20 12a8 8 0 0 1-13.5 5.8" />
      <path d="M6 20v-4h4" />
    </>,
    props,
  );
}

export function ComplianceIcon(props: IconProps) {
  return strokeIcon(
    <>
      <path d="M12 3 5 6.5v5.2c0 4.3 2.9 7.4 7 8.8 4.1-1.4 7-4.5 7-8.8V6.5L12 3Z" />
      <path d="m9.5 12 1.8 1.8 3.7-3.8" />
    </>,
    props,
  );
}

export function FeedMillIcon(props: IconProps) {
  return strokeIcon(
    <>
      <path d="M4 20h16" />
      <path d="M6 20V10l5-4v14" />
      <path d="M11 20V8.5l7 4V20" />
      <path d="M14.5 11.5v2" />
    </>,
    props,
  );
}

export function AdminIcon(props: IconProps) {
  return strokeIcon(
    <>
      <circle cx="12" cy="12" r="3" />
      <path d="M12 3.5v2.2M12 18.3v2.2M4.9 6.5l1.6 1.6M17.5 16l1.6 1.6M3.5 12h2.2M18.3 12h2.2M4.9 17.5l1.6-1.6M17.5 8l1.6-1.6" />
    </>,
    props,
  );
}

export function HelpIcon(props: IconProps) {
  return strokeIcon(
    <>
      <circle cx="12" cy="12" r="8.5" />
      <path d="M9.6 9.4a2.5 2.5 0 0 1 4.85.85c0 1.65-2.45 2.2-2.45 3.6" />
      <path d="M12 16.9h.01" />
    </>,
    props,
  );
}

export function AccountIcon(props: IconProps) {
  return strokeIcon(
    <>
      <circle cx="12" cy="8" r="3.25" />
      <path d="M5.5 19.5c1.4-3.2 3.7-4.75 6.5-4.75s5.1 1.55 6.5 4.75" />
    </>,
    props,
  );
}

export function PlusIcon(props: IconProps) {
  return strokeIcon(
    <>
      <path d="M12 5v14" />
      <path d="M5 12h14" />
    </>,
    props,
  );
}

export function CloseIcon(props: IconProps) {
  return strokeIcon(
    <>
      <path d="M6 6l12 12" />
      <path d="M18 6 6 18" />
    </>,
    props,
  );
}

export function SwitchOrganizationIcon(props: IconProps) {
  return strokeIcon(
    <>
      <path d="M8 7.5h9.5" />
      <path d="m15 4.5 3 3-3 3" />
      <path d="M16 16.5H6.5" />
      <path d="m9.5 13.5-3 3 3 3" />
    </>,
    props,
  );
}

export function SignOutIcon(props: IconProps) {
  return strokeIcon(
    <>
      <path d="M10 7V5.5A1.5 1.5 0 0 1 11.5 4H18a1.5 1.5 0 0 1 1.5 1.5v13A1.5 1.5 0 0 1 18 20h-6.5A1.5 1.5 0 0 1 10 18.5V17" />
      <path d="M14 12H4.5" />
      <path d="m7 9-3 3 3 3" />
    </>,
    props,
  );
}

export function EyeIcon(props: IconProps) {
  return strokeIcon(
    <>
      <path d="M2.5 12s3.5-6.5 9.5-6.5S21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12Z" />
      <circle cx="12" cy="12" r="2.75" />
    </>,
    props,
  );
}
