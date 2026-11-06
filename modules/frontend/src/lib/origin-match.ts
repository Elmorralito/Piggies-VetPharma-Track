/** Loopback hostnames that browsers treat as distinct cookie jars but are local-dev aliases. */
function isLoopbackHostname(hostname: string): boolean {
  const host = hostname.toLowerCase().replace(/^\[|\]$/g, "");
  return host === "localhost" || host === "127.0.0.1" || host === "::1";
}

function effectivePort(url: URL): string {
  if (url.port) return url.port;
  return url.protocol === "https:" ? "443" : "80";
}

/**
 * True when two origins are the same site for auth checks.
 * Treats localhost / 127.0.0.1 / ::1 on the same scheme+port as equivalent (local dev).
 */
export function originsMatch(left: string, right: string): boolean {
  if (left === right) return true;
  try {
    const a = new URL(left);
    const b = new URL(right);
    if (a.protocol !== b.protocol) return false;
    if (effectivePort(a) !== effectivePort(b)) return false;
    if (a.hostname === b.hostname) return true;
    return isLoopbackHostname(a.hostname) && isLoopbackHostname(b.hostname);
  } catch {
    return false;
  }
}

export function isLoopbackOrigin(origin: string): boolean {
  try {
    return isLoopbackHostname(new URL(origin).hostname);
  } catch {
    return false;
  }
}
