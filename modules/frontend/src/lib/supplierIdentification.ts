/** Value formats for a supplier identification type. Stored text is still a string. */

export type IdentifierDataType = "alphanumeric" | "numeric" | "numeric_check_digit";

const ALPHANUMERIC = /^[A-Za-z0-9]+$/;
const NUMERIC = /^[0-9]+$/;
/** Body digits, hyphen, and a single verification digit (format only; no checksum). */
const CHECK_DIGIT = /^[0-9]{9,15}-[0-9]$/;

export function identificationNumberIssue(
  value: string,
  dataType: string | undefined,
): IdentifierDataType | null {
  const text = value.trim();
  if (!text || !dataType) return null;
  if (text.length > 64) return dataType as IdentifierDataType;
  if (dataType === "alphanumeric") return ALPHANUMERIC.test(text) ? null : "alphanumeric";
  if (dataType === "numeric") return NUMERIC.test(text) ? null : "numeric";
  if (dataType === "numeric_check_digit") return CHECK_DIGIT.test(text) ? null : "numeric_check_digit";
  return null;
}
