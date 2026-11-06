/** Value formats for a supplier identification type. Stored text is still a string. */

export type IdentifierDataType = "alphanumeric" | "numeric" | "numeric_check_digit";

const ALPHANUMERIC = /^[A-Za-z0-9]+$/;
const NUMERIC = /^[0-9]+$/;
const CHECK_DIGIT = /^[0-9]{9,15}-[0-9]$/;
/** DIAN mod 11, from the right. The 10th digit uses 43. */
const CHECK_WEIGHTS = [3, 7, 13, 17, 19, 23, 29, 37, 41, 43, 47, 53, 59, 67, 71];

function verificationDigit(body: string): string {
  let total = 0;
  for (let index = 0; index < body.length; index += 1) {
    total += CHECK_WEIGHTS[index] * Number(body[body.length - 1 - index]);
  }
  const remainder = total % 11;
  return String(remainder < 2 ? remainder : 11 - remainder);
}

export function identificationNumberIssue(
  value: string,
  dataType: string | undefined,
): IdentifierDataType | null {
  const text = value.trim();
  if (!text || !dataType) return null;
  if (text.length > 64) return dataType as IdentifierDataType;
  if (dataType === "alphanumeric") return ALPHANUMERIC.test(text) ? null : "alphanumeric";
  if (dataType === "numeric") return NUMERIC.test(text) ? null : "numeric";
  if (dataType === "numeric_check_digit") {
    const [body, digit] = text.split("-");
    const matches = CHECK_DIGIT.test(text) && digit === verificationDigit(body);
    return matches ? null : "numeric_check_digit";
  }
  return null;
}
