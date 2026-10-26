/**
 * Resolve the Cognito ID token after Envoy OIDC.
 * Prefer a plaintext IdToken-* cookie (disableTokenEncryption) or the
 * x-oidc-id-token header Envoy forwards to the upstream.
 */
export function idTokenFromEdge(request: Request): string | null {
  const header = request.headers.get("x-oidc-id-token")?.trim();
  if (header && header.length >= 20 && header.split(".").length === 3) {
    return header;
  }

  const cookieHeader = request.headers.get("cookie") ?? "";
  for (const part of cookieHeader.split(";")) {
    const trimmed = part.trim();
    const eq = trimmed.indexOf("=");
    if (eq <= 0) continue;
    const name = trimmed.slice(0, eq);
    if (!name.startsWith("IdToken")) continue;
    const value = decodeURIComponent(trimmed.slice(eq + 1).trim());
    if (value.length >= 20 && value.split(".").length === 3) {
      return value;
    }
  }
  return null;
}
