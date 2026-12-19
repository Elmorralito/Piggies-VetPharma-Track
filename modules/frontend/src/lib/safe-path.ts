import { safeRedirectPath } from "@papita/next-bff";

/**
 * Client+server safe helpers for auth redirects.
 * Reject protocol-relative, absolute, and backslash-smuggled paths.
 */
export function safeInternalPath(
  raw: string | null | undefined,
  fallback = "/",
): string {
  if (raw == null) return fallback;
  return safeRedirectPath(raw.trim(), { fallback, disallowPrefixes: [] });
}

/** Post-login destinations: app pages only (never API or auth chrome). */
export function safePostLoginPath(
  raw: string | null | undefined,
  fallback = "/",
): string {
  if (raw == null) return fallback;
  return safeRedirectPath(raw.trim(), {
    fallback,
    disallowPrefixes: ["/api", "/_next", "/login"],
  });
}
