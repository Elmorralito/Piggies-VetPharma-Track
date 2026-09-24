/** Prefer a single label when name and code are the same. */
export function locationLabel(node: { name: string; code: string }): string {
  return node.name === node.code ? node.name : `${node.name} (${node.code})`;
}
