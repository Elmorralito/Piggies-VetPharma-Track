/** Filter glyphs — 24×24, 1.75 stroke, same family as ExportIcons. Decorative (aria-hidden). */
type IconProps = { className?: string };

function Glyph({ className, children }: IconProps & { children: React.ReactNode }) {
  return (
    <svg
      className={className}
      viewBox="0 0 24 24"
      width="18"
      height="18"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      {children}
    </svg>
  );
}

/** Funnel — scope / catalog filters. */
export function FilterFunnelIcon({ className }: IconProps) {
  return (
    <Glyph className={className}>
      <path d="M3 5h18l-7 8v6l-4-2v-4L3 5Z" />
    </Glyph>
  );
}

/** Calendar — chart time window. */
export function FilterCalendarIcon({ className }: IconProps) {
  return (
    <Glyph className={className}>
      <rect x="3.5" y="5" width="17" height="15.5" rx="2" />
      <path d="M3.5 10h17M8 3v4M16 3v4" />
    </Glyph>
  );
}

/** Sliders — alert bands, table and charts. */
export function FilterSlidersIcon({ className }: IconProps) {
  return (
    <Glyph className={className}>
      <path d="M4 7h9M17 7h3M4 17h3M11 17h9" />
      <circle cx="15" cy="7" r="2" />
      <circle cx="9" cy="17" r="2" />
    </Glyph>
  );
}
