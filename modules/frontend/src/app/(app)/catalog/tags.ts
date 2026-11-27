export const MAX_PRODUCT_TAGS = 20;
export const MAX_TAG_LENGTH = 64;
/** Enough for 20×64 tags plus separators in the free-text field. */
export const TAGS_INPUT_MAX_LENGTH = MAX_PRODUCT_TAGS * (MAX_TAG_LENGTH + 2);

export function normalizeTagToken(raw: string): string {
  return raw.trim().toLowerCase().replace(/\s+/g, " ");
}

export function parseTagsInput(raw: string): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const part of raw.split(/[,;]+/)) {
    const tag = normalizeTagToken(part);
    if (!tag || tag.length > MAX_TAG_LENGTH || seen.has(tag)) continue;
    seen.add(tag);
    out.push(tag);
    if (out.length >= MAX_PRODUCT_TAGS) break;
  }
  return out;
}

export function toggleTagInInput(raw: string, tag: string): string {
  const target = normalizeTagToken(tag);
  if (!target) return raw;
  const current = parseTagsInput(raw);
  const exists = current.includes(target);
  const next = exists
    ? current.filter((entry) => entry !== target)
    : current.length < MAX_PRODUCT_TAGS
      ? [...current, target]
      : current;
  return next.join(", ");
}

export function trailingTagFragment(raw: string): string {
  const parts = raw.split(/[,;]/);
  return normalizeTagToken(parts[parts.length - 1] ?? "");
}

export function tagSuggestions(
  raw: string,
  tenantTags: readonly string[],
  limit = 8,
): string[] {
  if (tenantTags.length === 0) return [];
  const selected = new Set(parseTagsInput(raw));
  const fragment = trailingTagFragment(raw);
  const trailingRaw = raw.split(/[,;]/).pop() ?? "";
  // Don't double-suggest an already-complete trailing tag unless the user hasn't typed a separator yet.
  const committed = new Set(
    parseTagsInput(raw.slice(0, Math.max(0, raw.length - trailingRaw.length))),
  );
  const out: string[] = [];
  for (const candidate of tenantTags) {
    const normalized = normalizeTagToken(candidate);
    if (!normalized) continue;
    if (committed.has(normalized)) continue;
    if (selected.has(normalized) && normalized === fragment) continue;
    if (fragment && !normalized.includes(fragment)) continue;
    out.push(normalized);
    if (out.length >= limit) break;
  }
  return out;
}

export function applyTagSuggestion(raw: string, suggestion: string): string {
  const target = normalizeTagToken(suggestion);
  if (!target) return raw;
  const trailingRaw = raw.split(/[,;]/).pop() ?? "";
  const prefixRaw = raw.slice(0, Math.max(0, raw.length - trailingRaw.length));
  const next = parseTagsInput(prefixRaw);
  if (!next.includes(target) && next.length < MAX_PRODUCT_TAGS) {
    next.push(target);
  }
  return next.length < MAX_PRODUCT_TAGS ? `${next.join(", ")}, ` : next.join(", ");
}
