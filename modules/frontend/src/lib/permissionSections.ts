/** Group authorization catalog codes into module sections for the custom-role checklist. */

export type PermissionCatalogItem = {
  code: string;
  label: string;
};

export type PermissionSection = {
  id: string;
  items: PermissionCatalogItem[];
};

/** Stable section order for the admin checklist. */
export const PERMISSION_SECTION_ORDER = [
  "locations",
  "catalog",
  "suppliers",
  "stock",
  "procurement",
  "transfers",
  "ledger",
  "counts",
  "replenishment",
  "compliance",
  "feed_mill",
  "receipts",
  "grants",
  "insights",
  "api_tokens",
] as const;

export type PermissionSectionId = (typeof PERMISSION_SECTION_ORDER)[number];

export function permissionSectionId(code: string): PermissionSectionId | "other" {
  const root = code.split(".")[0] ?? "";
  if ((PERMISSION_SECTION_ORDER as readonly string[]).includes(root)) {
    return root as PermissionSectionId;
  }
  return "other";
}

/**
 * Capability label inside a section (module name lives on the heading).
 * Falls back to the API label with a leading "Module — " prefix stripped.
 */
export function permissionCapabilityLabel(
  code: string,
  apiLabel: string,
  labels: { read: string; write: string },
): string {
  if (code.endsWith(".read")) return labels.read;
  if (code.endsWith(".write")) return labels.write;
  if (code === "insights.view") return labels.read;
  const dash = apiLabel.indexOf(" — ");
  if (dash >= 0) return apiLabel.slice(dash + 3).trim() || apiLabel;
  // Drop a leading module word when the API still uses a long sentence label.
  const stripped = apiLabel
    .replace(/^View insights\s+/i, "")
    .replace(/^Configure insights$/i, "Configure")
    .replace(/^Assign insights scope$/i, "Assign scope")
    .replace(/^Export insights$/i, "Export")
    .replace(/^Approve purchase requests$/i, "Approve requests")
    .replace(/^Approve replenishment$/i, "Approve")
    .trim();
  return stripped || apiLabel;
}

export function groupPermissionsBySection(
  catalog: readonly PermissionCatalogItem[],
): PermissionSection[] {
  const buckets = new Map<string, PermissionCatalogItem[]>();
  for (const item of catalog) {
    const id = permissionSectionId(item.code);
    const list = buckets.get(id) ?? [];
    list.push(item);
    buckets.set(id, list);
  }
  const ordered: PermissionSection[] = [];
  for (const id of PERMISSION_SECTION_ORDER) {
    const items = buckets.get(id);
    if (items?.length) ordered.push({ id, items });
  }
  const other = buckets.get("other");
  if (other?.length) ordered.push({ id: "other", items: other });
  return ordered;
}
