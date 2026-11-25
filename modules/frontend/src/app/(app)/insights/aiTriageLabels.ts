/** Locale maps for AI triage / deep-analysis machine keys (never show raw English snake_case). */

export type AiLabelMaps = {
  aiBottlenecks: Record<string, string>;
  aiDispositions: Record<string, string>;
  aiAspects: Record<string, string>;
};

function humanizeKey(value: string): string {
  return value.replace(/_/g, " ");
}

export function bottleneckLabel(key: string, maps: AiLabelMaps): string {
  return maps.aiBottlenecks[key] ?? humanizeKey(key);
}

export function dispositionLabel(key: string, maps: AiLabelMaps): string {
  return maps.aiDispositions[key] ?? humanizeKey(key);
}

export function aspectLabel(name: string, maps: AiLabelMaps): string {
  return maps.aiAspects[name] ?? name;
}

/** Deep links that match backend triage_verbalizer._STATIC_DEEP_LINKS (+ common extras). */
export function bottleneckDeepLinks(
  bottleneck: string,
): { href: string; label_key: string }[] {
  if (bottleneck === "stock_out") {
    return [
      { href: "/insights/stock", label_key: "primary" },
      { href: "/replenishment", label_key: "replenishment" },
    ];
  }
  if (bottleneck === "excess") {
    return [
      { href: "/insights/stock", label_key: "primary" },
      { href: "/transfers", label_key: "secondary" },
    ];
  }
  if (bottleneck === "waste_rate") {
    return [
      { href: "/insights/waste", label_key: "primary" },
      { href: "/counts", label_key: "secondary" },
    ];
  }
  if (bottleneck === "ppv") {
    return [
      { href: "/insights/purchasing", label_key: "primary" },
      { href: "/procurement", label_key: "secondary" },
    ];
  }
  if (bottleneck === "expiring") {
    return [
      { href: "/insights/expiry", label_key: "primary" },
      { href: "/compliance", label_key: "secondary" },
    ];
  }
  if (bottleneck === "bought_ahead") {
    return [
      { href: "/insights/purchasing", label_key: "primary" },
      { href: "/insights/stock", label_key: "secondary" },
    ];
  }
  return [];
}
