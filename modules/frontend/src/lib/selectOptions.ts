export type SelectOption = { value: string; label: string; disabled?: boolean };

/** Lowercase + strip diacritics so "echo" matches "Écho". */
export function normalizeSearch(text: string): string {
  return text.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase();
}

/** Empty-value (placeholder / "All") options first; the rest A–Z by label unless keepOrder. */
export function orderOptions<T extends SelectOption>(options: readonly T[], keepOrder = false): T[] {
  const pinned = options.filter((o) => o.value === "");
  const rest = options.filter((o) => o.value !== "");
  if (!keepOrder) {
    rest.sort((a, b) => a.label.localeCompare(b.label, undefined, { numeric: true, sensitivity: "base" }));
  }
  return [...pinned, ...rest];
}

export function filterOptions<T extends SelectOption>(options: readonly T[], query: string): T[] {
  const q = normalizeSearch(query.trim());
  return q ? options.filter((o) => normalizeSearch(o.label).includes(q)) : [...options];
}
