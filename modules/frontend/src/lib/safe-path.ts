/**
 * Client+server safe helpers for auth redirects.
 * Reject protocol-relative, absolute, and backslash-smuggled paths.
 */
export function safeInternalPath(
  raw: string | null | undefined,
  fallback = "/",
): string {
  if (raw == null) return fallback;
  const value = raw.trim();
  if (!value.startsWith("/")) return fallback;
  if (value.startsWith("//") || value.startsWith("/\\")) return fallback;
  if (value.includes("\\") || value.includes("://")) return fallback;
  if (/[\u0000-\u001F\u007F]/.test(value)) return fallback;

  try {
    const parsed = new URL(value, "http://vp.local");
    if (parsed.origin !== "http://vp.local") return fallback;
    if (parsed.username || parsed.password) return fallback;
    const safe = `${parsed.pathname}${parsed.search}${parsed.hash}`;
    return safe.startsWith("/") ? safe : fallback;
  } catch {
    return fallback;
  }
}

/** Post-login destinations: app pages only (never API or auth chrome). */
export function safePostLoginPath(
  raw: string | null | undefined,
  fallback = "/",
): string {
  const path = safeInternalPath(raw, fallback);
  const pathname = path.split(/[?#]/, 1)[0] ?? fallback;
  if (pathname === "/api" || pathname.startsWith("/api/")) return fallback;
  if (pathname.startsWith("/_next")) return fallback;
  if (pathname === "/login") return fallback;
  return path;
}
