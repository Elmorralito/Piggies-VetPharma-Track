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

/**
 * Keep the loopback host the browser used when it matches the listen port.
 * Inside Docker the listen address is 0.0.0.0, which redirects would otherwise
 * rewrite to 127.0.0.1 and leave a localhost tab on a different cookie jar.
 * Any non-loopback Host is ignored.
 */
export function browserLoopbackOrigin(listenOrigin: string, hostHeader: string | null): string | null {
  if (!hostHeader || hostHeader.length > 255 || /[\s/@\\]/.test(hostHeader)) return null;
  try {
    const listen = new URL(listenOrigin);
    const browser = new URL(`${listen.protocol}//${hostHeader}`);
    if (browser.username || browser.password || browser.pathname !== "/" || browser.search || browser.hash) {
      return null;
    }
    if (!isLoopbackHostname(browser.hostname)) return null;
    if (effectivePort(browser) !== effectivePort(listen)) return null;
    return browser.origin;
  } catch {
    return null;
  }
}
