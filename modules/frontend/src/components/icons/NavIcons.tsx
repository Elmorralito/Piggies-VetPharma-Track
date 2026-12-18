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

/** Correct / amend a ledger entry — struck line + reverse-posting arrow. */
export function LedgerCorrectionIcon(props: IconProps) {
  return strokeIcon(
    <>
      <rect x="3.5" y="3.5" width="11.5" height="17" rx="1.5" />
      <path d="M6.75 8h5" />
      <path d="M6.75 12h5" />
      <path d="M6.2 10.85 12.3 13.15" />
      <path d="M6.75 16.25h3.75" />
      <path d="M16.25 7.25c2.55.35 4 2.15 4 4.35 0 2.55-1.85 4.4-4.25 4.4" />
      <path d="M17.85 14.15 16 16.25 14.2 14.35" />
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

export function FeedStorageIcon(props: IconProps) {
  return strokeIcon(
    <>
      <path d="M5 10c0-3 2.7-5.5 6-5.5s6 2.5 6 5.5v6.5H5V10Z" />
      <path d="M8 20h6" />
      <path d="M11 16.5V20" />
      <path d="M17 10.5h3v9h-3" />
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

export function ChevronDownIcon(props: IconProps) {
  return strokeIcon(<path d="m6 9 6 6 6-6" />, props);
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
      <rect x="2.75" y="3.5" width="8" height="6.25" rx="1" />
      <path d="M12.25 6.6h8" />
      <path d="m17.75 4.15 2.5 2.45-2.5 2.45" />
      <rect x="13.25" y="14.25" width="8" height="6.25" rx="1" />
      <path d="M11.75 17.4H3.75" />
      <path d="m6.25 14.9-2.5 2.5 2.5 2.45" />
    </>,
    props,
  );
}

export function SignOutIcon(props: IconProps) {
  return strokeIcon(
    <>
      <path d="M13.5 6.25V5.1A1.35 1.35 0 0 0 12.15 3.75H6.1A1.35 1.35 0 0 0 4.75 5.1v13.8a1.35 1.35 0 0 0 1.35 1.35h6.05a1.35 1.35 0 0 0 1.35-1.35v-1.15" />
      <path d="M10 12h9" />
      <path d="m16.25 8.75 3 3.25-3 3.25" />
    </>,
    props,
  );
}

export function ApproveIcon(props: IconProps) {
  return strokeIcon(<path d="M5 12.5 9.5 17 19 7" />, props);
}

export function ThumbUpIcon(props: IconProps) {
  return strokeIcon(
    <>
      <path d="M7 10v12" />
      <path d="M15 5.88 14 10h5.83a2 2 0 0 1 1.92 2.56l-2.33 8A2 2 0 0 1 17.5 22H4a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2h2.76a2 2 0 0 0 1.79-1.11L12 2h0a3.13 3.13 0 0 1 3 3.88Z" />
    </>,
    props,
  );
}

export function ThumbDownIcon(props: IconProps) {
  return strokeIcon(
    <>
      <path d="M17 14V2" />
      <path d="M9 18.12 10 14H4.17a2 2 0 0 1-1.92-2.56l2.33-8A2 2 0 0 1 6.5 2H20a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-2.76a2 2 0 0 0-1.79 1.11L12 22h0a3.13 3.13 0 0 1-3-3.88Z" />
    </>,
    props,
  );
}

export function CancelOrderIcon(props: IconProps) {
  return strokeIcon(
    <>
      <path d="M7 3.5h7l4 4V20.5H7Z" />
      <path d="M14 3.5V8h4" />
      <path d="M9.5 12.5 14.5 17.5" />
      <path d="M14.5 12.5 9.5 17.5" />
    </>,
    props,
  );
}

export function CancelLineIcon(props: IconProps) {
  return strokeIcon(
    <>
      <path d="M4 8h9" />
      <path d="M4 12h6" />
      <path d="M4 16h5" />
      <path d="M15.5 10.5 20 15" />
      <path d="M20 10.5 15.5 15" />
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

export function TrashIcon(props: IconProps) {
  return strokeIcon(
    <>
      <path d="M3.5 6.5h17" />
      <path d="M8.5 6.5V4.75h7V6.5" />
      <path d="M18.25 6.5 17.2 20.5H6.8L5.75 6.5" />
      <path d="M10 11v5.5" />
      <path d="M14 11v5.5" />
    </>,
    props,
  );
}

export function OrderDetailIcon(props: IconProps) {
  return strokeIcon(
    <>
      <path d="M7 3.5h7l4 4V20.5H7Z" />
      <path d="M14 3.5V8h4" />
      <path d="M10 12.5h5" />
      <path d="M10 16h4" />
    </>,
    props,
  );
}

export function ReceiveArrivalIcon(props: IconProps) {
  return strokeIcon(
    <>
      <path d="M12 3.5v8" />
      <path d="M8.25 8.25 12 12l3.75-3.75" />
      <path d="M4.5 14.5h15V20h-15Z" />
    </>,
    props,
  );
}

/** Insights Overview — compact report board. */
export function InsightsOverviewIcon(props: IconProps) {
  return strokeIcon(
    <>
      <rect x="4" y="4" width="7" height="7" rx="1" />
      <rect x="13" y="4" width="7" height="7" rx="1" />
      <rect x="4" y="13" width="7" height="7" rx="1" />
      <path d="M13 14.5h7" />
      <path d="M13 18h5" />
    </>,
    props,
  );
}

/** Insights Month-by-month — calendar with a spend mark. */
export function InsightsMonthlyIcon(props: IconProps) {
  return strokeIcon(
    <>
      <rect x="4" y="5" width="16" height="15" rx="1.5" />
      <path d="M8 3.5v3" />
      <path d="M16 3.5v3" />
      <path d="M4 9.5h16" />
      <path d="M9 14h2" />
      <path d="M13 14h2" />
      <path d="M9 17h6" />
    </>,
    props,
  );
}

/** Insights Stock — stacked inventory shelves. */
export function InsightsStockIcon(props: IconProps) {
  return strokeIcon(
    <>
      <path d="M4 7.5 12 4l8 3.5V11l-8 3.5L4 11Z" />
      <path d="M4 11v5.5L12 20l8-3.5V11" />
      <path d="M12 14.5V20" />
    </>,
    props,
  );
}

/** Insights Waste — discard chute (not a destructive trash control). */
export function InsightsWasteIcon(props: IconProps) {
  return strokeIcon(
    <>
      <path d="M8 7h8l1.5 12.5H6.5Z" />
      <path d="M9.5 7V5.5A1.5 1.5 0 0 1 11 4h2a1.5 1.5 0 0 1 1.5 1.5V7" />
      <path d="M10 11v5" />
      <path d="M14 11v5" />
    </>,
    props,
  );
}

/** Insights Expiry — lot clock for FEFO windows. */
export function InsightsExpiryIcon(props: IconProps) {
  return strokeIcon(
    <>
      <circle cx="12" cy="13" r="7" />
      <path d="M12 10v3.5l2.5 1.5" />
      <path d="M9 4.5h6" />
      <path d="M12 4.5V3" />
    </>,
    props,
  );
}

/** Insights Balance — trend with band window. */
export function InsightsBalanceIcon(props: IconProps) {
  return strokeIcon(
    <>
      <path d="M4 17.5h16" />
      <path d="M5 14.5c2.2-3 4-4.5 7-4.5s4.8 1.5 7 4.5" />
      <path d="M5 11c2.2-2.2 4-3.2 7-3.2s4.8 1 7 3.2" opacity="0.55" />
      <path d="M12 7.8V5.5" />
      <path d="M10.5 5.5h3" />
    </>,
    props,
  );
}

/** Insights deep analysis — report bars with a scan lens over the signal peak. */
export function DeepAnalysisIcon({ className, analyzing = false }: IconProps & { analyzing?: boolean }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={`vp-deep-icon${analyzing ? " vp-deep-icon--analyzing" : ""}${className ? ` ${className}` : ""}`}
      aria-hidden
    >
      <g className="vp-deep-icon__bars">
        <path d="M4.5 19.5V11" />
        <path d="M9.5 19.5V7.5" />
        <path d="M14.5 19.5v-5" />
      </g>
      <g className="vp-deep-icon__lens">
        <circle cx="16.75" cy="7.25" r="3.25" />
        <path d="M19.1 9.6 21.5 12" />
      </g>
    </svg>
  );
}

export function LayersIcon(props: IconProps) {
  return strokeIcon(
    <>
      <path d="m12 3 8 4.5-8 4.5-8-4.5L12 3Z" />
      <path d="m4 12 8 4.5 8-4.5" />
      <path d="m4 16.5 8 4.5 8-4.5" />
    </>,
    props,
  );
}

export function BrowserIcon(props: IconProps) {
  return strokeIcon(
    <>
      <rect x="3" y="4" width="18" height="16" rx="2" />
      <path d="M3 9h18" />
      <path d="M7 6.5h.01" />
      <path d="M10 6.5h.01" />
    </>,
    props,
  );
}

export function ServerIcon(props: IconProps) {
  return strokeIcon(
    <>
      <rect x="3" y="4" width="18" height="7" rx="1.5" />
      <rect x="3" y="13" width="18" height="7" rx="1.5" />
      <path d="M7 7.5h.01" />
      <path d="M7 16.5h.01" />
    </>,
    props,
  );
}

export function CodeIcon(props: IconProps) {
  return strokeIcon(
    <>
      <path d="m8 8-4 4 4 4" />
      <path d="m16 8 4 4-4 4" />
      <path d="m13.5 5-3 14" />
    </>,
    props,
  );
}

export function HeartPulseIcon(props: IconProps) {
  return strokeIcon(
    <>
      <path d="M3 12h4l2.5-6 4 12 2.5-6H21" />
    </>,
    props,
  );
}

export function ExternalLinkIcon(props: IconProps) {
  return strokeIcon(
    <>
      <path d="M14 4h6v6" />
      <path d="M10 14 20 4" />
      <path d="M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5" />
    </>,
    props,
  );
}
