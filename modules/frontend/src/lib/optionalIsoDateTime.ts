/** Parse optional datetime-local input; empty → undefined (server uses now()). */
export function optionalIsoDateTime(raw: FormDataEntryValue | null | undefined): string | undefined {
  if (raw == null) return undefined;
  const value = String(raw).trim();
  if (!value) return undefined;
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return undefined;
  return parsed.toISOString();
}
