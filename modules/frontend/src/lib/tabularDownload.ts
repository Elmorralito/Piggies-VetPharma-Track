/** Build and download tabular files (CSV / Excel SpreadsheetML) in the browser. */

export type TabularCell = string | number | null | undefined;
export type TabularRow = readonly TabularCell[];

export type TabularSheet = {
  /** Sheet / file stem used in the download name. */
  name: string;
  /** Header row, then data rows. Every row should share the same length. */
  rows: readonly TabularRow[];
};

function cellText(value: TabularCell): string {
  if (value == null) return "";
  if (typeof value === "number") {
    if (!Number.isFinite(value)) return "";
    return String(value);
  }
  return value;
}

const SIGNED_NUMBER_RE = /^[+-]\d+(?:\.\d+)?$/;

function neutralizeFormulaCell(text: string): string {
  if (!text) return text;
  if (text[0] === "\t" || text[0] === "\r" || text[0] === "\n") return `'${text}`;
  const trimmed = text.trimStart();
  if (trimmed && "=+-@".includes(trimmed[0]) && !SIGNED_NUMBER_RE.test(text)) {
    return `'${text}`;
  }
  return text;
}

/** RFC 4180 CSV cell; neutralizes spreadsheet formula triggers and quotes when needed. */
export function csvEscape(value: TabularCell): string {
  const raw = cellText(value);
  const text = typeof value === "string" ? neutralizeFormulaCell(raw) : raw;
  if (/[",\r\n]/.test(text)) return `"${text.replaceAll('"', '""')}"`;
  return text;
}

export function toCsv(rows: readonly TabularRow[]): string {
  return rows.map((row) => row.map(csvEscape).join(",")).join("\r\n");
}

function xmlEscape(value: string): string {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

/** Excel-readable SpreadsheetML (opens as .xls without a zip/xlsx dependency). */
export function toSpreadsheetMl(sheet: TabularSheet): string {
  const body = sheet.rows
    .map((row) => {
      const cells = row
        .map((value) => {
          if (typeof value === "number" && Number.isFinite(value)) {
            return `<Cell><Data ss:Type="Number">${value}</Data></Cell>`;
          }
          const text = xmlEscape(
            typeof value === "string" ? neutralizeFormulaCell(cellText(value)) : cellText(value),
          );
          return `<Cell><Data ss:Type="String">${text}</Data></Cell>`;
        })
        .join("");
      return `<Row>${cells}</Row>`;
    })
    .join("");
  const safeName = xmlEscape(sheet.name.slice(0, 31) || "Sheet1");
  return (
    `<?xml version="1.0"?>` +
    `<?mso-application progid="Excel.Sheet"?>` +
    `<Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet" ` +
    `xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet">` +
    `<Worksheet ss:Name="${safeName}"><Table>${body}</Table></Worksheet>` +
    `</Workbook>`
  );
}

function triggerDownload(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  anchor.rel = "noopener";
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1_000);
}

export function downloadCsv(sheet: TabularSheet, filename: string) {
  // BOM so Excel on Windows recognises UTF-8.
  const blob = new Blob(["\uFEFF", toCsv(sheet.rows)], { type: "text/csv;charset=utf-8" });
  triggerDownload(blob, filename.endsWith(".csv") ? filename : `${filename}.csv`);
}

/** Download server-generated CSV (RFC 4180) with a UTF-8 BOM for Excel. */
export function downloadCsvText(filename: string, csv: string) {
  const blob = new Blob(["\uFEFF", csv], { type: "text/csv;charset=utf-8" });
  triggerDownload(blob, filename.endsWith(".csv") ? filename : `${filename}.csv`);
}

/** Save a blob returned from ``apiFetchBlob`` (attachment responses). */
export function downloadBlob(blob: Blob, filename: string) {
  triggerDownload(blob, filename.endsWith(".csv") ? filename : `${filename}.csv`);
}

export function downloadExcel(sheet: TabularSheet, filename: string) {
  const blob = new Blob([toSpreadsheetMl(sheet)], {
    type: "application/vnd.ms-excel;charset=utf-8",
  });
  triggerDownload(blob, filename.endsWith(".xls") ? filename : `${filename}.xls`);
}
