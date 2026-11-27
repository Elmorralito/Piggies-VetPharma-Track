/** Shared export glyphs — 24×24, 1.75 stroke, matches Insights action icons. */

type IconProps = { className?: string };

export function CsvExportIcon({ className = "size-5" }: IconProps) {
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
      <path d="M8 3.5h6.25L17.5 6.75V14.5" />
      <path d="M14.25 3.5v3.25h3.25" />
      <path d="M8 8.25h4.5" />
      <path d="M8 11.25h4.75" />
      <path d="M8 3.5v14h5" />
      <path d="M15.25 16.5v4.25" />
      <path d="M13.25 18.75 15.25 20.75 17.25 18.75" />
    </svg>
  );
}

/** Grid workbook + download — distinct from the CSV sheet glyph. */
export function ExcelExportIcon({ className = "size-5" }: IconProps) {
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
      <path d="M7 4.25h7.25L17.5 7.5V13" />
      <path d="M14.25 4.25V7.5h3.25" />
      <path d="M7 4.25v11.5h6" />
      <path d="M9.25 9h3.5M9.25 11.75h3.5" />
      <path d="M11 9v5.5" />
      <path d="M15.25 15.75v4.5" />
      <path d="M13.25 18.25 15.25 20.25 17.25 18.25" />
    </svg>
  );
}
